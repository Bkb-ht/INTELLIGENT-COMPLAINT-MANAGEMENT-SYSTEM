"""Extractive TF-IDF sentence-scoring summarizer that retains the original complaint text."""

import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer


def summarize_complaint(title: str, description: str, max_sentences: int = 2) -> str:
    """Create a concise staff-facing extractive summary while keeping the full submission intact."""
    clean_desc = " ".join(description.strip().split())
    if not clean_desc:
        return title.strip()

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_desc) if s.strip()]
    if len(sentences) <= max_sentences:
        if len(clean_desc) <= 220:
            return clean_desc
        return clean_desc[:217].rstrip() + "..."

    try:
        vectorizer = TfidfVectorizer(stop_words="english")
        tfidf_matrix = vectorizer.fit_transform(sentences)
        # Score sentences by sum of TF-IDF weights, giving slight boost to first sentence
        scores = np.asarray(tfidf_matrix.sum(axis=1)).ravel()
        scores[0] *= 1.15
        top_indices = sorted(np.argsort(scores)[-max_sentences:].tolist())
        summary = " ".join(sentences[i] for i in top_indices)
        return summary
    except ValueError:
        return " ".join(sentences[:max_sentences])
