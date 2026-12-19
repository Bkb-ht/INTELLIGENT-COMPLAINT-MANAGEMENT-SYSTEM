"""TF-IDF + Logistic Regression baseline for complaint category prediction."""

import json
from pathlib import Path
import joblib
from django.conf import settings
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from ai_engine.training_data import TRAINING_CORPUS


def _artifacts_dir() -> Path:
    path = Path(getattr(settings, "AI_ARTIFACTS_DIR", Path(__file__).resolve().parent.parent / "artifacts"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _model_path() -> Path:
    return _artifacts_dir() / "category_model.joblib"


def _metrics_path() -> Path:
    return _artifacts_dir() / "category_metrics.json"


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
                    C=5.0,
                    class_weight="balanced",
                    random_state=42,
                ),
            ),
        ]
    )


def train_and_evaluate(extra_samples: list[tuple[str, str]] | None = None) -> dict:
    """Train category classifier, evaluate on stratified split, and persist artifact + metrics."""
    samples = [(text, cat) for text, cat, _ in TRAINING_CORPUS]
    if extra_samples:
        samples.extend(extra_samples)

    texts = [s[0] for s in samples]
    labels = [s[1] for s in samples]

    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.25, random_state=42, stratify=labels
    )

    eval_pipeline = build_pipeline()
    eval_pipeline.fit(X_train, y_train)
    y_pred = eval_pipeline.predict(X_test)

    classes = sorted(set(labels))
    report = classification_report(y_test, y_pred, labels=classes, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_test, y_pred, labels=classes).tolist()
    macro_f1 = float(f1_score(y_test, y_pred, average="macro", zero_division=0))

    # Fit production model on full corpus
    full_pipeline = build_pipeline()
    full_pipeline.fit(texts, labels)
    joblib.dump(full_pipeline, _model_path())
    _MODEL_CACHE["pipeline"] = full_pipeline
    _MODEL_CACHE["mtime"] = _model_path().stat().st_mtime

    metrics = {
        "model_type": "TF-IDF + LogisticRegression",
        "total_samples": len(samples),
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "macro_f1": round(macro_f1, 4),
        "accuracy": round(float(report.get("accuracy", 0.0)), 4),
        "classes": classes,
        "per_class": {
            cls: {
                "precision": round(float(report[cls]["precision"]), 4),
                "recall": round(float(report[cls]["recall"]), 4),
                "f1": round(float(report[cls]["f1-score"]), 4),
                "support": int(report[cls]["support"]),
            }
            for cls in classes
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


def get_category_metrics() -> dict:
    metrics_file = _metrics_path()
    if not metrics_file.exists():
        return train_and_evaluate()
    return json.loads(metrics_file.read_text(encoding="utf-8"))


def predict_category(text: str) -> dict:
    """Predict complaint category and confidence probability distribution."""
    pipeline = load_or_train_model()
    probs = pipeline.predict_proba([text])[0]
    classes = list(pipeline.classes_)
    ranked = sorted(
        zip(classes, probs),
        key=lambda item: item[1],
        reverse=True,
    )
    best_category, best_conf = ranked[0]
    return {
        "category": str(best_category),
        "confidence": round(float(best_conf), 4),
        "alternatives": [
            {"category": str(c), "confidence": round(float(p), 4)}
            for c, p in ranked[:3]
        ],
    }
