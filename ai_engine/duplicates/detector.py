"""TF-IDF + cosine similarity search for detecting potentially similar complaints."""

from django.conf import settings
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def find_similar_complaints(
    query_text: str,
    candidate_complaints,
    threshold: float | None = None,
    top_k: int = 3,
) -> list[dict]:
    """Return up to top_k existing complaints whose TF-IDF cosine similarity >= threshold."""
    if threshold is None:
        threshold = float(getattr(settings, "AI_DUPLICATE_THRESHOLD", 0.35))

    candidates = list(candidate_complaints)
    if not candidates or not query_text.strip():
        return []

    corpus = [f"{c.title} {c.description}".strip() for c in candidates]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", min_df=1)
    try:
        matrix = vectorizer.fit_transform([query_text] + corpus)
    except ValueError:
        return []

    scores = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
    matches = []
    for idx, score in enumerate(scores):
        if float(score) >= threshold:
            c = candidates[idx]
            matches.append(
                {
                    "id": c.pk,
                    "reference_no": c.reference_no,
                    "title": c.title,
                    "status": c.status,
                    "similarity": round(float(score), 4),
                    "similarity_pct": int(round(float(score) * 100)),
                }
            )
    matches.sort(key=lambda item: item["similarity"], reverse=True)
    return matches[:top_k]
