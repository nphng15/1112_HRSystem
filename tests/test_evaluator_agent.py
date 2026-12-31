"""Unit tests cho EvaluatorAgent (anchored rubric, weighted gating, retry, evidence check)."""
import json
import os
import sys

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.app.agents.evaluator import EvaluatorAgent, EvaluatorUnavailable
from backend.app.agents.llm import LLM

pytestmark = pytest.mark.real_evaluator


class _MockLLM(LLM):
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def available(self):
        return True

    def chat(self, system, user, temperature=0.0, max_tokens=280, json_mode=False):
        self.calls.append({"system": system, "user": user, "json_mode": json_mode})
        return self._responses.pop(0) if self._responses else ""


def test_weighted_scoring_and_evidence_verification():
    llm = _MockLLM([
        json.dumps({
            "answer_status": "answered",
            "evidence_quote": "reduced p99 latency from 800ms to 120ms",
            "rationale": "Strong concrete metric and clear explanation.",
            "relevance": 1.0,
            "completeness": 0.75,
            "coherence": 1.0,
            "accuracy": 0.75,
        })
    ])
    ev = EvaluatorAgent(llm=llm)
    ans = "We added Redis caching and reduced p99 latency from 800ms to 120ms."
    res = ev.score(
        "How did you optimize latency?",
        ans,
        jd_skills=["Redis", "Java"],
        seniority="senior",
        prev_context="Interviewer: Tell me about your API.",
        reference_answer="Use caching and measure latency improvement.",
    )
    assert res["source"] == "llm"
    assert res["evidence_verified"] is True
    assert res["review_required"] is False
    # (accuracy 0.75 + completeness 0.75 + relevance 1.0 + coherence 1.0) / 4
    assert res["s_interview"] == 0.875
    assert llm.calls[0]["json_mode"] is True
    # Answer must live in user JSON, never interpolated into system prompt
    assert "800ms" not in llm.calls[0]["system"]
    user_payload = json.loads(llm.calls[0]["user"])
    assert user_payload["seniority"] == "senior"
    assert "reference_answer" in user_payload
    assert "prev_context" in user_payload


def test_dont_know_and_low_accuracy_gating():
    llm = _MockLLM([
        json.dumps({
            "answer_status": "dont_know",
            "evidence_quote": "haven't tried it",
            "rationale": "Candidate admitted no knowledge.",
            "relevance": 0.25,
            "completeness": 0.0,
            "coherence": 0.75,
            "accuracy": 0.0,
        }),
        json.dumps({
            "answer_status": "answered",
            "evidence_quote": "TCP is stateless",
            "rationale": "Factually wrong about TCP.",
            "relevance": 0.75,
            "completeness": 0.5,
            "coherence": 1.0,
            "accuracy": 0.25,
        }),
    ])
    ev = EvaluatorAgent(llm=llm)

    r1 = ev.score("Explain locking.", "I don't know, haven't tried it before.")
    assert r1["s_interview"] == 0.0
    assert r1["accuracy"] == 0.0 and r1["relevance"] == 0.0

    r2 = ev.score("Explain TCP.", "TCP is stateless and never retries packets.")
    assert r2["s_interview"] <= 0.35


@pytest.mark.parametrize("available, reply", [(False, ""), (True, ""), (True, "not valid json"), (True, '{"relevance": 0.5}')])
def test_no_score_without_a_valid_llm_reply(available, reply):
    llm = _MockLLM([reply, reply])
    llm.available = lambda: available
    with pytest.raises(EvaluatorUnavailable):
        EvaluatorAgent(llm=llm).score("What is a binary tree?", "A tree with at most two children.")
    assert len(llm.calls) == (2 if available else 0)


def test_empty_answer_is_zero_without_calling_the_llm():
    llm = _MockLLM([])
    assert EvaluatorAgent(llm=llm).score("Q?", "  ")["s_interview"] == 0.0
    assert llm.calls == []
