"""Unit and evaluation tests for the AI & NLP triage engine."""

import pytest
from django.utils.text import slugify

from accounts.models import User
from ai_engine.classification.classifier import predict_category, train_and_evaluate as train_cat
from ai_engine.duplicates.detector import find_similar_complaints
from ai_engine.pipeline import run_ai_triage
from ai_engine.priority.predictor import predict_priority, train_and_evaluate as train_prio
from ai_engine.sentiment.analyzer import analyze_sentiment
from ai_engine.summarization.summarizer import summarize_complaint
from complaints.models import Complaint
from departments.models import Category, Department


@pytest.mark.django_db
def test_category_classifier_metrics_and_prediction():
    metrics = train_cat()
    assert metrics["macro_f1"] >= 0.70
    assert metrics["accuracy"] >= 0.70

    res = predict_category("I was charged twice on my monthly invoice and need a refund.")
    assert res["category"] == "Billing & Payments"
    assert res["confidence"] > 0.3


@pytest.mark.django_db
def test_priority_predictor_hybrid_guardrails():
    metrics = train_prio()
    assert "CRITICAL" in metrics["per_class"]

    critical = predict_priority("Exposed live electrical wires hanging low over the sidewalk.")
    assert critical["priority"] == "CRITICAL"
    assert critical["rule_triggered"]

    high = predict_priority("Portal throws 500 server error when uploading PDF evidence.")
    assert high["priority"] in {"HIGH", "CRITICAL"}


def test_sentiment_and_summarizer():
    neg = analyze_sentiment("This is terrible, unacceptable, and the pipe is broken and flooding.")
    assert neg["label"] == "Negative"
    assert neg["score"] < 0

    pos = analyze_sentiment("Thank you for the prompt and polite help.")
    assert pos["label"] == "Positive"

    long_desc = (
        "Yesterday morning around 7 AM, the main water pipe near Elm Street started leaking heavily. "
        "By noon, water began pooling near the bus stop and across the pedestrian walkway. "
        "Several neighbors reported low tap water pressure in their apartments. "
        "Please dispatch a repair crew before evening traffic freezes the water."
    )
    summary = summarize_complaint("Water pipe leak on Elm Street", long_desc, max_sentences=2)
    assert len(summary) < len(long_desc)
    assert len(summary) > 20


@pytest.mark.django_db
def test_duplicate_detection_and_pipeline():
    dept = Department.objects.create(name="Public Utilities", code="UTIL", default_sla_hours=24)
    Category.objects.create(
        name="Water & Sanitation",
        slug=slugify("Water & Sanitation"),
        department=dept,
        sla_hours=24,
    )
    citizen = User.objects.create_user(
        email="dup@icms.local", full_name="Dup Tester", password="Password123!"
    )

    c1 = Complaint.objects.create(
        user=citizen,
        title="Water main burst flooding Oak Avenue",
        description="Major water main burst outside 412 Oak Avenue flooding the street.",
    )
    c2 = Complaint.objects.create(
        user=citizen,
        title="Water main burst flooding Oak Avenue again",
        description="Major water main burst outside 412 Oak Avenue flooding the street and sidewalk.",
    )

    matches = find_similar_complaints(f"{c2.title} {c2.description}", [c1], threshold=0.35)
    assert len(matches) == 1
    assert matches[0]["reference_no"] == c1.reference_no

    pred = run_ai_triage(c2, apply_initial_routing=True)
    assert pred.predicted_category_name == "Water & Sanitation"
    assert pred.similar_complaints
    assert pred.needs_human_review is True
    # Confirm AI does not overwrite confirmed_category automatically
    c2.refresh_from_db()
    assert c2.confirmed_category is None
