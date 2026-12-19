"""Views for AI model evaluation metrics, live triage preview, and retraining."""

import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import role_required
from complaints.models import AuditLog, Complaint, SystemConfiguration
from .classification.classifier import (
    get_category_metrics,
    predict_category,
    train_and_evaluate as train_cat,
)
from .duplicates.detector import find_similar_complaints
from .models import AIPrediction
from .priority.predictor import (
    get_priority_metrics,
    predict_priority,
    train_and_evaluate as train_prio,
)


@role_required("STAFF", "ADMIN", "SUPER_ADMIN")
def ai_insights_view(request):
    cat_metrics = get_category_metrics()
    prio_metrics = get_priority_metrics()
    recent_predictions = AIPrediction.objects.select_related(
        "complaint", "predicted_category", "recommended_department"
    )[:20]
    review_queue_count = AIPrediction.objects.filter(
        needs_human_review=True,
        accepted_by_staff=False,
    ).count()
    accepted_count = AIPrediction.objects.filter(accepted_by_staff=True).count()
    total_predictions = AIPrediction.objects.count()
    acceptance_rate = round((accepted_count / total_predictions) * 100, 1) if total_predictions else 0.0

    return render(
        request,
        "ai_engine/ai_insights.html",
        {
            "cat_metrics": cat_metrics,
            "prio_metrics": prio_metrics,
            "recent_predictions": recent_predictions,
            "review_queue_count": review_queue_count,
            "accepted_count": accepted_count,
            "total_predictions": total_predictions,
            "acceptance_rate": acceptance_rate,
        },
    )


@role_required("ADMIN", "SUPER_ADMIN")
@require_POST
def retrain_models_view(request):
    """Retrain models incorporating staff-confirmed database complaints (active learning)."""
    extra_cat = []
    extra_prio = []
    confirmed = Complaint.objects.filter(
        confirmed_category__isnull=False
    ).select_related("confirmed_category")
    for c in confirmed:
        text = f"{c.title}. {c.description}".strip()
        extra_cat.append((text, c.confirmed_category.name))
        extra_prio.append((text, c.confirmed_priority))

    cat_metrics = train_cat(extra_samples=extra_cat or None)
    prio_metrics = train_prio(extra_samples=extra_prio or None)
    AuditLog.record(
        actor=request.user,
        action="AI_MODELS_RETRAINED",
        target_type="AIEngine",
        target_id="v1.0",
        details={
            "confirmed_db_samples": len(extra_cat),
            "category_accuracy": cat_metrics["accuracy"],
            "category_macro_f1": cat_metrics["macro_f1"],
            "priority_accuracy": prio_metrics["accuracy"],
        },
    )
    messages.success(
        request,
        f"AI models retrained with {len(extra_cat)} confirmed case(s)! "
        f"Category Macro F1: {cat_metrics['macro_f1']:.1%}, "
        f"Priority Accuracy: {prio_metrics['accuracy']:.1%}.",
    )
    return redirect("ai_engine:insights")


@login_required
@require_POST
def live_triage_preview_view(request):
    """Live category hint & privacy-safe duplicate check while drafting a complaint."""
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        payload = request.POST

    title = str(payload.get("title", "")).strip()
    description = str(payload.get("description", "")).strip()
    full_text = f"{title}. {description}".strip()
    if len(full_text) < 15:
        return JsonResponse({"ready": False})

    sys_cfg = SystemConfiguration.get_solo()
    cat_res = predict_category(full_text)
    prio_res = predict_priority(full_text)

    if request.user.can_handle_complaints:
        candidates = Complaint.objects.order_by("-created_at")[:150]
        similar = find_similar_complaints(
            full_text, candidates, threshold=sys_cfg.ai_duplicate_threshold, top_k=3
        )
        community_match_count = len(similar)
    else:
        # Citizens see their own similar tickets directly, plus an anonymized count of matching community reports
        own_candidates = Complaint.objects.filter(user=request.user).order_by("-created_at")[:50]
        similar = find_similar_complaints(
            full_text, own_candidates, threshold=sys_cfg.ai_duplicate_threshold, top_k=3
        )
        other_candidates = Complaint.objects.exclude(user=request.user).order_by("-created_at")[:150]
        other_matches = find_similar_complaints(
            full_text, other_candidates, threshold=sys_cfg.ai_duplicate_threshold, top_k=5
        )
        community_match_count = len(other_matches)

    return JsonResponse(
        {
            "ready": True,
            "predicted_category": cat_res["category"],
            "category_confidence_pct": int(round(cat_res["confidence"] * 100)),
            "predicted_priority": prio_res["priority"],
            "own_similar_complaints": similar,
            "community_match_count": community_match_count,
        }
    )
