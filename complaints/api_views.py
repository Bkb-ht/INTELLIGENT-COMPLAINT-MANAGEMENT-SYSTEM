"""DRF API views for complaints, departments, notifications, and AI triage."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import (
    ComplaintObjectPermission,
    IsStaffOrAdmin,
    user_can_view_complaint,
)
from ai_engine.pipeline import run_ai_triage
from analytics.services import compute_analytics_summary, filtered_complaints
from assignments.services import assign_complaint_to_staff
from departments.models import Category, Department
from notifications.models import Notification
from notifications.services import notify_user
from .models import AuditLog, Comment, Complaint, ComplaintAttachment, Feedback, StatusHistory
from .serializers import (
    AIPredictionSerializer,
    CategorySerializer,
    CommentSerializer,
    ComplaintAttachmentSerializer,
    ComplaintCreateSerializer,
    ComplaintSerializer,
    DepartmentSerializer,
    FeedbackSerializer,
    NotificationSerializer,
    UserProfileAPISerializer,
    UserRegistrationAPISerializer,
)
from .validators import validate_attachment_file
from .views import _scoped_complaints_queryset


class ComplaintViewSet(viewsets.ModelViewSet):
    """REST endpoint for complaint creation, retrieval, triage, comments, and feedback."""

    permission_classes = [permissions.IsAuthenticated, ComplaintObjectPermission]
    lookup_field = "reference_no"

    def get_queryset(self):
        qs = _scoped_complaints_queryset(self.request.user)
        status_param = self.request.query_params.get("status")
        priority_param = self.request.query_params.get("priority")
        dept_param = self.request.query_params.get("department")
        if status_param:
            qs = qs.filter(status=status_param)
        if priority_param:
            qs = qs.filter(confirmed_priority=priority_param)
        if dept_param and dept_param.isdigit():
            qs = qs.filter(department_id=int(dept_param))
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return ComplaintCreateSerializer
        return ComplaintSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        complaint = serializer.save(user=request.user)
        if complaint.category_hint and not complaint.department:
            complaint.department = complaint.category_hint.department
            complaint.save(update_fields=["department"])
        StatusHistory.objects.create(
            complaint=complaint,
            old_status="",
            new_status=Complaint.Status.SUBMITTED,
            changed_by=request.user,
            note="Submitted via REST API.",
        )
        prediction = run_ai_triage(complaint, apply_initial_routing=True)
        notify_user(
            user=request.user,
            title=f"Complaint {complaint.reference_no} received",
            message=(
                f"Your complaint '{complaint.title}' has been logged. "
                f"AI suggested category: {prediction.predicted_category_name}."
            ),
            complaint=complaint,
            level=Notification.Level.SUCCESS,
        )
        if prediction.needs_human_review or prediction.predicted_priority == Complaint.Priority.CRITICAL:
            for admin_user in User.objects.filter(
                is_active=True, role__in=[User.Role.ADMIN, User.Role.SUPER_ADMIN]
            ):
                notify_user(
                    user=admin_user,
                    title=f"Triage Review Needed: {complaint.reference_no}",
                    message=f"Priority: {prediction.predicted_priority}. {prediction.review_reason}",
                    complaint=complaint,
                    level=Notification.Level.WARNING,
                )
        AuditLog.record(
            actor=request.user,
            action="COMPLAINT_SUBMITTED",
            target_type="Complaint",
            target_id=complaint.reference_no,
            details={"source": "api", "ai_category": prediction.predicted_category_name},
        )
        out = ComplaintSerializer(complaint, context={"request": request})
        return Response(out.data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        instance = self.get_object()
        old_status = instance.status
        updated = serializer.save()
        if updated.status == Complaint.Status.RESOLVED and not updated.resolved_at:
            updated.resolved_at = timezone.now()
            updated.is_overdue = False
            updated.save(update_fields=["resolved_at", "is_overdue"])
        elif updated.status == Complaint.Status.CLOSED and not updated.closed_at:
            updated.closed_at = timezone.now()
            updated.is_overdue = False
            updated.save(update_fields=["closed_at", "is_overdue"])
        if old_status != updated.status:
            StatusHistory.objects.create(
                complaint=updated,
                old_status=old_status,
                new_status=updated.status,
                changed_by=self.request.user,
                note="Status updated via API.",
            )

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated, IsStaffOrAdmin])
    def analyze(self, request, reference_no=None):
        complaint = self.get_object()
        prediction = run_ai_triage(complaint, apply_initial_routing=False)
        return Response(AIPredictionSerializer(prediction).data)

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated, IsStaffOrAdmin])
    def assign(self, request, reference_no=None):
        complaint = self.get_object()
        staff_id = request.data.get("staff_id")
        if not staff_id:
            return Response({"detail": "staff_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        staff_user = get_object_or_404(
            User,
            pk=staff_id,
            is_active=True,
            role__in=[User.Role.STAFF, User.Role.ADMIN],
        )
        assignment = assign_complaint_to_staff(
            complaint=complaint,
            staff_user=staff_user,
            assigned_by=request.user,
            note=request.data.get("note", ""),
        )
        return Response(
            {
                "reference_no": complaint.reference_no,
                "assigned_to": assignment.staff.email,
                "status": complaint.status,
            }
        )

    @action(detail=True, methods=["get", "post"], permission_classes=[permissions.IsAuthenticated])
    def comments(self, request, reference_no=None):
        complaint = get_object_or_404(Complaint, reference_no=reference_no)
        if not user_can_view_complaint(request.user, complaint):
            return Response({"detail": "Forbidden."}, status=status.HTTP_403_FORBIDDEN)

        if request.method == "GET":
            qs = complaint.comments.select_related("author")
            if request.user.is_citizen:
                qs = qs.filter(is_internal=False)
            return Response(CommentSerializer(qs, many=True).data)

        serializer = CommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_internal = bool(serializer.validated_data.get("is_internal", False))
        is_info_request = bool(serializer.validated_data.get("is_info_request", False))
        if request.user.is_citizen:
            is_internal = False
            is_info_request = False
        comment = serializer.save(
            complaint=complaint,
            author=request.user,
            is_internal=is_internal,
            is_info_request=is_info_request,
        )
        return Response(CommentSerializer(comment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def feedback(self, request, reference_no=None):
        complaint = get_object_or_404(Complaint, reference_no=reference_no)
        if complaint.user_id != request.user.id:
            return Response({"detail": "Only the complainant can submit feedback."}, status=status.HTTP_403_FORBIDDEN)
        if complaint.status not in {Complaint.Status.RESOLVED, Complaint.Status.CLOSED}:
            return Response(
                {"detail": "Feedback is allowed only after resolution."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if hasattr(complaint, "feedback"):
            return Response({"detail": "Feedback already exists."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = FeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fb = serializer.save(complaint=complaint, submitted_by=request.user)
        return Response(FeedbackSerializer(fb).data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["get", "post"],
        permission_classes=[permissions.IsAuthenticated],
        parser_classes=[MultiPartParser, FormParser],
    )
    def attachments(self, request, reference_no=None):
        complaint = get_object_or_404(Complaint, reference_no=reference_no)
        if not user_can_view_complaint(request.user, complaint):
            return Response({"detail": "Forbidden."}, status=status.HTTP_403_FORBIDDEN)
        if request.method == "GET":
            return Response(ComplaintAttachmentSerializer(complaint.attachments.all(), many=True).data)

        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"detail": "file field is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_attachment_file(uploaded)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        att = ComplaintAttachment.objects.create(
            complaint=complaint,
            uploaded_by=request.user,
            file=uploaded,
            original_filename=uploaded.name,
            file_size=uploaded.size,
        )
        return Response(ComplaintAttachmentSerializer(att).data, status=status.HTTP_201_CREATED)


class DepartmentViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Department.objects.filter(active=True)
    serializer_class = DepartmentSerializer
    permission_classes = [permissions.IsAuthenticated]


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.filter(active=True).select_related("department")
    serializer_class = CategorySerializer
    permission_classes = [permissions.IsAuthenticated]


class NotificationListAPIView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return self.request.user.notifications.select_related("complaint").all()


class NotificationMarkReadAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk: int):
        notif = get_object_or_404(Notification, pk=pk, user=request.user)
        notif.is_read = True
        notif.save(update_fields=["is_read"])
        return Response({"id": notif.pk, "is_read": True})


class RegisterAPIView(generics.CreateAPIView):
    serializer_class = UserRegistrationAPISerializer
    permission_classes = [permissions.AllowAny]


class CurrentUserAPIView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileAPISerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class AnalyticsSummaryAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsStaffOrAdmin]

    def get(self, request):
        qs = filtered_complaints(request.query_params)
        return Response(compute_analytics_summary(qs))
