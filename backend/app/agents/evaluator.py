from typing import Dict, Optional, List

import json

from backend.app.agents.prompts import EVALUATOR_PROMPT, CRITERION_EVALUATOR_PROMPT, EVIDENCE_SYNTHESIS_PROMPT, STAGE_EXIT_PROMPT
from backend.app.agents.llm import LLM


_CRITERIA = ("relevance", "completeness", "coherence", "accuracy")


def _clamp01(x) -> float:
    try:
        return max(0.0, min(1.0, float(x)))
    except Exception:
        return 0.0


class EvaluatorAgent:
    def __init__(self, llm: Optional[LLM] = None, use_llm: bool = True):
        self.llm = llm or LLM()
        self.use_llm = use_llm

    def _heuristic_score(self, question: str, answer: str, jd_skills: List[str]) -> Dict:
        """Chấm điểm offline theo heuristics — chỉ để demo/test, không dùng kết luận."""
        ans = answer or ""
        words = ans.split()
        n = len(words)
        ans_low = ans.lower()

        q_toks = {t.strip("?.,").lower() for t in question.split() if len(t) > 3}
        a_toks = set(w.lower() for w in words)
        q_overlap = len(q_toks & a_toks) / max(1, len(q_toks))
        skill_hits = sum(1 for s in jd_skills if s.lower() in ans_low)
        relevance = _clamp01(0.4 * q_overlap + 0.6 * min(skill_hits / 3, 1.0))

        has_num = any(ch.isdigit() for ch in ans)
        completeness = _clamp01(min(n / 60.0, 1.0) * (0.8 + 0.2 * has_num))

        import re as _re
        sentences = [s for s in _re.split(r'[.!?]+', ans) if s.strip()]
        coherence = _clamp01(0.4 + 0.15 * min(len(sentences), 4))

        accuracy = 0.5 if n >= 8 else _clamp01(n / 16.0)

        s = round((relevance + completeness + coherence + accuracy) / 4.0, 4)
        return {
            "relevance": round(relevance, 4),
            "completeness": round(completeness, 4),
            "coherence": round(coherence, 4),
            "accuracy": round(accuracy, 4),
            "s_interview": s,
            "rationale": f"heuristic: {n} words, {skill_hits} jd-skill hits",
            "source": "heuristic",
        }

    def assess_criterion(self, question: str, answer: str, criterion: Dict) -> Dict:
        """Use only validated, answer-linked model output; offline is not assessed."""
        unavailable = {"status": "uncertain", "rating": None, "evidence": "", "reason": "assessment unavailable"}
        if not (self.use_llm and self.llm.available()):
            return unavailable
        payload = json.dumps({"question": question, "answer": answer, "skill": criterion["skill"],
                              "rubric": criterion["rubric"]}, ensure_ascii=False)
        data = self.llm.parse_json(self.llm.chat(CRITERION_EVALUATOR_PROMPT, payload,
                                                  temperature=0.0, max_tokens=200))
        if not isinstance(data, dict) or data.get("status") not in ("sufficient", "partial", "off_topic", "uncertain"):
            return unavailable
        evidence, rating = data.get("evidence"), data.get("rating")
        if not isinstance(evidence, str) or not evidence.strip() or evidence not in answer:
            return unavailable
        if data["status"] == "sufficient":
            if type(rating) is not int or str(rating) not in criterion["rubric"]:
                return unavailable
        elif rating is not None:
            return unavailable
        return {"status": data["status"], "rating": rating, "evidence": evidence,
                "reason": str(data.get("reason", ""))[:300]}

    def synthesize_criterion(self, criterion: Dict, transcript: List[Dict]) -> Optional[Dict]:
        """Aggregate cited answers; model errors leave previous evidence unassessed."""
        if not (self.use_llm and self.llm.available()):
            return None
        evidence = criterion.get("evidence", [])
        if len(evidence) < 2 or any(item.get("action") == "STEP_DOWN" for item in evidence):
            return None
        answers = {t["turn_index"]: t.get("content", "") for t in transcript if t.get("speaker") == "candidate"}
        payload = json.dumps({"skill": criterion["skill"], "rubric": criterion["rubric"],
                              "evidence": evidence}, ensure_ascii=False)
        data = self.llm.parse_json(self.llm.chat(EVIDENCE_SYNTHESIS_PROMPT, payload, temperature=0.0, max_tokens=250))
        if not isinstance(data, dict) or data.get("status") not in ("sufficient", "partial", "contradictory"):
            return None
        rating, citations = data.get("rating"), data.get("citations")
        if data["status"] == "sufficient":
            if type(rating) is not int or str(rating) not in criterion["rubric"]:
                return None
        elif rating is not None:
            return None
        allowed = {(e["turn_index"], e["quote"]) for e in evidence}
        if not isinstance(citations, list) or len(citations) < 2:
            return None
        for c in citations:
            if (not isinstance(c, dict) or type(c.get("turn_index")) is not int
                    or not isinstance(c.get("quote"), str)
                    or (c["turn_index"], c["quote"]) not in allowed):
                return None
            if c["quote"] not in answers.get(c["turn_index"], ""):
                return None
        if len({c["turn_index"] for c in citations}) < 2:
            return None
        return {"status": data["status"], "rating": rating, "evidence": "", "citations": citations,
                "reason": str(data.get("reason", ""))[:300]}

    def assess_stage_exit(self, stage: Dict, transcript: List[Dict]) -> Dict:
        """Treat missing or invalid model output as insufficient evidence."""
        if not stage.get("exit_criteria"):
            return {"met": True, "citations": []}
        if not (self.use_llm and self.llm.available()):
            return {"met": False, "citations": []}
        answers = {t["turn_index"]: t.get("content", "") for t in transcript
                   if t.get("speaker") == "candidate" and t.get("stage_id") == stage["id"]
                   and not t.get("injection_flag")}
        payload = json.dumps({"exit_criteria": stage["exit_criteria"], "answers": answers}, ensure_ascii=False)
        data = self.llm.parse_json(self.llm.chat(STAGE_EXIT_PROMPT, payload, temperature=0.0, max_tokens=250))
        if not isinstance(data, dict) or data.get("met") is not True:
            return {"met": False, "citations": []}
        citations = data.get("citations")
        if not isinstance(citations, list) or not citations:
            return {"met": False, "citations": []}
        for c in citations:
            if not isinstance(c, dict) or type(c.get("turn_index")) is not int:
                return {"met": False, "citations": []}
            quote = c.get("quote")
            if not isinstance(quote, str) or not quote.strip() or quote not in answers.get(c["turn_index"], ""):
                return {"met": False, "citations": []}
        return {"met": True, "citations": citations}

    def score(self, question: str, answer: str, jd_skills: Optional[List[str]] = None) -> Dict:

        jd_skills = jd_skills or []
        if not (answer and answer.strip()):
            return {**{c: 0.0 for c in _CRITERIA}, "s_interview": 0.0,
                    "rationale": "empty answer", "source": "rule"}

        if self.use_llm and self.llm.available():
            prompt = EVALUATOR_PROMPT.format(
                question=question, answer=answer, jd_skills=", ".join(jd_skills)[:300])
            out = self.llm.chat(prompt, "Score the answer now.", temperature=0.0, max_tokens=150)
            data = self.llm.parse_json(out)
            if data:
                scores = {c: round(_clamp01(data.get(c, 0.0)), 4) for c in _CRITERIA}
                s = round(sum(scores.values()) / 4.0, 4)
                return {**scores, "s_interview": s,
                        "rationale": str(data.get("rationale", ""))[:300],
                        "source": "llm"}

        return self._heuristic_score(question, answer, jd_skills)


if __name__ == "__main__":
    ev = EvaluatorAgent(llm=LLM(), use_llm=False)
    print(ev.score("Describe your Spark experience.",
                   "I built a Spark ETL pipeline processing 2TB/day, cut cost 30%.",
                   ["Spark", "ETL"]))
