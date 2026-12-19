"""Unified AI analysis pipeline for incoming and re-evaluated complaints."""

from django.conf import settings
from departments.models import Category
from complaints.models import Complaint, SystemConfiguration
from .classification.classifier import predict_category
from .duplicates.detector import find_similar_complaints
from .models import AIPrediction
from .priority.predictor import predict_priority
from .sentiment.analyzer import analyze_sentiment
from .summarization.summarizer import summarize_complaint


def run_ai_triage(complaint: Complaint, apply_initial_routing: bool = False) -> AIPrediction:
    """
    Analyze a complaint and persist an AIPrediction record separately from confirmed fields.

    When apply_initial_routing=True on a newly submitted complaint AND confidence meets threshold,
    set the initial department if not already chosen, while still keeping AI predictions visible
    for staff confirmation/override.
    """
    full_text = f"{complaint.title}. {complaint.description}".strip()

    cat_result = predict_category(full_text)
    prio_result = predict_priority(full_text)
    sent_result = analyze_sentiment(full_text)
    summary_text = summarize_complaint(complaint.title, complaint.description)

    sys_cfg = SystemConfiguration.get_solo()
    dup_threshold = sys_cfg.ai_duplicate_threshold
    threshold = sys_cfg.ai_confidence_threshold

    candidates = (
        Complaint.objects.exclude(pk=complaint.pk)
        .order_by("-created_at")[:250]
    )
    similar = find_similar_complaints(full_text, candidates, threshold=dup_threshold)

    matched_category = Category.objects.select_related("department").filter(
        name__iexact=cat_result["category"],
        active=True,
    ).first()
    recommended_dept = matched_category.department if matched_category else None

    reasons = []
    if cat_result["confidence"] < threshold:
        reasons.append(f"Low category confidence ({cat_result['confidence']:.0%} < {threshold:.0%})")
    if prio_result["confidence"] < threshold:
        reasons.append(f"Low priority confidence ({prio_result['confidence']:.0%} < {threshold:.0%})")
    if similar:
        reasons.append(f"{len(similar)} potential duplicate(s) detected")
    if prio_result["priority"] == "CRITICAL":
        reasons.append("Critical urgency flagged for immediate supervisor/staff review")

    prediction = AIPrediction.objects.create(
        complaint=complaint,
        predicted_category=matched_category,
        predicted_category_name=cat_result["category"],
        category_confidence=cat_result["confidence"],
        predicted_priority=prio_result["priority"],
        priority_confidence=prio_result["confidence"],
        priority_rule_triggered=prio_result["rule_triggered"],
        recommended_department=recommended_dept,
        sentiment=sent_result["label"],
        sentiment_score=sent_result["score"],
        summary=summary_text,
        similar_complaints=similar,
        needs_human_review=bool(reasons),
        review_reason="; ".join(reasons),
        model_version=getattr(settings, "AI_MODEL_VERSION", "v1.0-tfidf-logreg"),
    )

    if apply_initial_routing and sys_cfg.auto_route_enabled:
        updated_fields = []
        if not complaint.department and recommended_dept and cat_result["confidence"] >= threshold:
            complaint.department = recommended_dept
            updated_fields.append("department")
        if updated_fields:
            complaint.due_at = complaint.compute_due_at()
            updated_fields.append("due_at")
            complaint.save(update_fields=updated_fields)

    return prediction
