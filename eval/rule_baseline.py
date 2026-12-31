"""Chấm theo luật (đếm từ, khớp từ khóa), chỉ làm mốc so sánh trong benchmark. Backend không dùng."""
import re

from backend.app.agents.evaluator import _clamp01, _weighted_interview_score


def rule_score(question, answer, jd_skills=()):
    words = answer.split()
    n, low = len(words), answer.lower()
    asked = {t.strip("?.,").lower() for t in question.split() if len(t) > 3}
    overlap = len(asked & {w.lower() for w in words}) / max(1, len(asked))
    hits = sum(s.lower() in low for s in jd_skills)
    sentences = [s for s in re.split(r"[.!?]+", answer) if s.strip()]
    scores = {
        "relevance": round(_clamp01(0.4 * overlap + 0.6 * min(hits / 3, 1.0)), 4),
        "completeness": round(_clamp01(min(n / 60.0, 1.0) * (0.8 + 0.2 * any(c.isdigit() for c in answer))), 4),
        "coherence": round(_clamp01(0.4 + 0.15 * min(len(sentences), 4)), 4),
        "accuracy": round(0.5 if n >= 8 else _clamp01(n / 16.0), 4),
    }
    return {**scores, "s_interview": _weighted_interview_score(scores, "answered")}
