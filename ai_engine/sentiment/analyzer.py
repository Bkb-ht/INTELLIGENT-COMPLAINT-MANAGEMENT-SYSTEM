"""Lexicon-based sentiment tone estimator (explicitly decoupled from urgency)."""

import re

NEGATIVE_WORDS = {
    "broken": -1.2,
    "damaged": -1.3,
    "rude": -1.6,
    "unacceptable": -1.7,
    "terrible": -1.8,
    "horrible": -1.8,
    "angry": -1.5,
    "frustrated": -1.4,
    "furious": -1.8,
    "useless": -1.5,
    "worst": -1.8,
    "failed": -1.2,
    "error": -0.9,
    "locked": -1.0,
    "overdue": -1.1,
    "charged": -0.7,
    "twice": -0.8,
    "unsafe": -1.5,
    "hazard": -1.5,
    "leak": -1.2,
    "flooding": -1.5,
    "overflowing": -1.3,
    "dismissive": -1.5,
    "refused": -1.3,
    "ignored": -1.3,
    "fraudulent": -1.8,
    "bribe": -2.0,
    "dark": -0.8,
    "missing": -1.0,
    "delay": -1.0,
    "delayed": -1.0,
    "complaint": -0.5,
}

POSITIVE_WORDS = {
    "thank": 1.3,
    "thanks": 1.3,
    "polite": 1.4,
    "helpful": 1.4,
    "appreciate": 1.4,
    "commend": 1.6,
    "good": 1.0,
    "great": 1.4,
    "excellent": 1.7,
    "resolved": 1.1,
    "kind": 1.2,
    "prompt": 1.2,
    "please": 0.4,
    "clarify": 0.3,
}


def analyze_sentiment(text: str) -> dict:
    """Estimate Positive, Neutral, or Negative tone with normalized score in [-1.0, 1.0]."""
    tokens = re.findall(r"[a-z']+", text.lower())
    if not tokens:
        return {"label": "Neutral", "score": 0.0}

    total = 0.0
    hits = 0
    for token in tokens:
        if token in NEGATIVE_WORDS:
            total += NEGATIVE_WORDS[token]
            hits += 1
        elif token in POSITIVE_WORDS:
            total += POSITIVE_WORDS[token]
            hits += 1

    if hits == 0:
        return {"label": "Neutral", "score": 0.0}

    normalized = max(-1.0, min(1.0, total / (hits + 1.5)))
    if normalized <= -0.15:
        label = "Negative"
    elif normalized >= 0.15:
        label = "Positive"
    else:
        label = "Neutral"
    return {"label": label, "score": round(normalized, 3)}
