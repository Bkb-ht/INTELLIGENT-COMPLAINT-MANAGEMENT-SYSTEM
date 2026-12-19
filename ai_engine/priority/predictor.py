"""Hybrid ML + explicit rule-based urgency/priority prediction."""

import json
import re
from pathlib import Path
import joblib
from django.conf import settings
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from ai_engine.training_data import TRAINING_CORPUS

PRIORITY_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]

CRITICAL_PATTERNS = [
    (r"\b(exposed\s+live\s+wires?|live\s+electrical|electrocution)\b", "Safety: live electrical hazard"),
    (r"\b(gas\s+leak|chemical\s+leak|toxic\s+fumes?)\b", "Safety: hazardous leak"),
    (r"\b(water\s+main\s+burst|flooding\s+street|sewage\s+overflow|wastewater\s+backup)\b", "Utility emergency: burst/sewage"),
    (r"\b(data\s+leak|exposed\s+personal|phishing|fraudulent\s+transaction|security\s+breach)\b", "Security/Fraud emergency"),
    (r"\b(bribe|cash\s+fee\s+to\s+speed|extortion|disclosed\s+my\s+private)\b", "Integrity/Privacy violation"),
    (r"\b(emergency\s+exit.*chained|collapsed|landslide|syringes|broken\s+glass\s+in\s+play)\b", "Immediate physical danger"),
    (r"\b(traffic\s+signal\s+(completely\s+)?out|missing\s+stop\s+sign)\b", "Traffic life-safety failure"),
]

HIGH_PATTERNS = [
    (r"\b(charged\s+twice|double\s+charge|unauthorized\s+.*fee|refund\s+.*not\s+arrived)\b", "Financial impact"),
    (r"\b(500\s+server\s+error|locked\s+out|two-factor|cannot\s+log\s*in)\b", "Service access blocked"),
    (r"\b(no\s+water|discolored\s+water|leaking\s+fire\s+hydrant|bins\s+are\s+overflowing)\b", "Essential service disruption"),
    (r"\b(deep\s+pothole|damaged\s+.*tires|streetlights.*dark|drainage\s+grate\s+missing)\b", "Infrastructure safety hazard"),
    (r"\b(mold\s+growth|stray\s+aggressive|expired\s+inspection|slip\s+hazard)\b", "Health compliance risk"),
]


def _artifacts_dir() -> Path:
    path = Path(getattr(settings, "AI_ARTIFACTS_DIR", Path(__file__).resolve().parent.parent / "artifacts"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _model_path() -> Path:
    return _artifacts_dir() / "priority_model.joblib"


def _metrics_path() -> Path:
    return _artifacts_dir() / "priority_metrics.json"


def build_pipeline() -> Pipeline:
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    stop_words="english",
                    sublinear_tf=True,
                    min_df=1,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    max_iter=1000,
                    C=2.0,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ]
    )


def train_and_evaluate(extra_samples: list[tuple[str, str]] | None = None) -> dict:
    """Train priority classifier, evaluate recall/precision, and save model + metrics."""
    samples = [(text, prio) for text, _, prio in TRAINING_CORPUS]
    if extra_samples:
        samples.extend(extra_samples)

    texts = [s[0] for s in samples]
    labels = [s[1] for s in samples]

    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.25, random_state=42, stratify=labels
    )

    eval_pipeline = build_pipeline()
    eval_pipeline.fit(X_train, y_train)
    ml_preds = eval_pipeline.predict(X_test)
    # Evaluate hybrid ML + explicit rule system
    y_pred = []
    for text, ml_prio in zip(X_test, ml_preds):
        rule_prio, _ = _match_explicit_rule(text)
        if rule_prio and PRIORITY_ORDER.index(rule_prio) >= PRIORITY_ORDER.index(ml_prio):
            y_pred.append(rule_prio)
        else:
            y_pred.append(ml_prio)

    report = classification_report(
        y_test, y_pred, labels=PRIORITY_ORDER, output_dict=True, zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred, labels=PRIORITY_ORDER).tolist()

    full_pipeline = build_pipeline()
    full_pipeline.fit(texts, labels)
    joblib.dump(full_pipeline, _model_path())
    _MODEL_CACHE["pipeline"] = full_pipeline
    _MODEL_CACHE["mtime"] = _model_path().stat().st_mtime

    metrics = {
        "model_type": "TF-IDF + LogisticRegression + Explicit Urgency Rules",
        "total_samples": len(samples),
        "accuracy": round(float(report.get("accuracy", 0.0)), 4),
        "classes": PRIORITY_ORDER,
        "per_class": {
            cls: {
                "precision": round(float(report[cls]["precision"]), 4),
                "recall": round(float(report[cls]["recall"]), 4),
                "f1": round(float(report[cls]["f1-score"]), 4),
                "support": int(report[cls]["support"]),
            }
            for cls in PRIORITY_ORDER
            if cls in report
        },
        "confusion_matrix": cm,
    }
    _metrics_path().write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


_MODEL_CACHE: dict = {"pipeline": None, "mtime": None}


def load_or_train_model() -> Pipeline:
    model_file = _model_path()
    if model_file.exists():
        mtime = model_file.stat().st_mtime
        if _MODEL_CACHE["pipeline"] is not None and _MODEL_CACHE["mtime"] == mtime:
            return _MODEL_CACHE["pipeline"]
        pipeline = joblib.load(model_file)
        _MODEL_CACHE["pipeline"] = pipeline
        _MODEL_CACHE["mtime"] = mtime
        return pipeline
    train_and_evaluate()
    return _MODEL_CACHE["pipeline"]


def get_priority_metrics() -> dict:
    metrics_file = _metrics_path()
    if not metrics_file.exists():
        return train_and_evaluate()
    return json.loads(metrics_file.read_text(encoding="utf-8"))


def _match_explicit_rule(text: str) -> tuple[str | None, str]:
    lowered = text.lower()
    for pattern, label in CRITICAL_PATTERNS:
        if re.search(pattern, lowered):
            return "CRITICAL", label
    for pattern, label in HIGH_PATTERNS:
        if re.search(pattern, lowered):
            return "HIGH", label
    return None, ""


def predict_priority(text: str) -> dict:
    """Combine ML classifier prediction with explicit urgency guardrails."""
    pipeline = load_or_train_model()
    probs = pipeline.predict_proba([text])[0]
    classes = list(pipeline.classes_)
    ranked = sorted(zip(classes, probs), key=lambda item: item[1], reverse=True)
    ml_priority, ml_conf = ranked[0]

    rule_priority, rule_reason = _match_explicit_rule(text)
    final_priority = str(ml_priority)
    final_conf = float(ml_conf)

    # Explicit safety/urgency rule upgrades lower ML predictions to ensure urgent recall
    if rule_priority:
        if PRIORITY_ORDER.index(rule_priority) >= PRIORITY_ORDER.index(final_priority):
            final_priority = rule_priority
            final_conf = max(final_conf, 0.90 if rule_priority == "CRITICAL" else 0.80)

    return {
        "priority": final_priority,
        "confidence": round(final_conf, 4),
        "ml_priority": str(ml_priority),
        "rule_triggered": rule_reason,
    }
