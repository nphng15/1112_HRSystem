import json
import re
from typing import Dict, Optional, List

from backend.app.agents.prompts import EVALUATOR_PROMPT, SPOKEN_ANSWER_RULES
from backend.app.agents.llm import LLM, LLMUnavailable


_CRITERIA = ("relevance", "completeness", "coherence", "accuracy")
_VALID_STATUSES = {"answered", "dont_know", "off_topic", "empty"}


def _clamp01(x) -> float:
    try:
        return max(0.0, min(1.0, float(x)))
    except Exception:
        return 0.0


def _norm_space(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _verify_quote(quote: str, answer: str) -> bool:
    q = _norm_space(quote)
    if not q:
        return False
    return q in _norm_space(answer)


def _weighted_interview_score(scores: Dict[str, float], answer_status: str) -> float:
    """s_interview = trung bình đều bốn tiêu chí + gating: câu trôi chảy nhưng sai kiến thức không được điểm cao."""
    if answer_status in ("dont_know", "empty"):
        return 0.0
    raw = sum(scores[c] for c in _CRITERIA) / len(_CRITERIA)
    if answer_status == "off_topic":
        raw = min(raw, 0.20)
    elif scores["accuracy"] <= 0.25:
        raw = min(raw, 0.35)
    return round(_clamp01(raw), 4)


def _extract_valid_scores(data: Optional[dict]) -> Optional[Dict[str, float]]:
    """Chỉ chấp nhận khi đủ cả 4 khóa số hợp lệ (không âm thầm điền 0.0 nếu thiếu khóa)."""
    if not isinstance(data, dict):
        return None
    out: Dict[str, float] = {}
    for c in _CRITERIA:
        if c not in data or data[c] is None or isinstance(data[c], bool):
            return None
        try:
            v = float(data[c])
        except (TypeError, ValueError):
            return None
        # Nếu model trả thang 0..5 (vd khi chấm Mohler), tự chuẩn hóa về 0..1
        if 1.0 < v <= 5.0:
            v = v / 5.0
        out[c] = round(_clamp01(v), 4)
    return out


class EvaluatorUnavailable(LLMUnavailable):
    """Không có điểm từ LLM. Không thay bằng cách chấm nào khác."""


class EvaluatorAgent:
    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or LLM()

    def score(
        self,
        question: str,
        answer: str,
        jd_skills: Optional[List[str]] = None,
        seniority: str = "mid",
        prev_context: str = "",
        reference_answer: Optional[str] = None,
        spoken: bool = False,
    ) -> Dict:
        jd_skills = jd_skills or []
        if not (answer and answer.strip()):
            return {
                **{c: 0.0 for c in _CRITERIA},
                "s_interview": 0.0,
                "answer_status": "empty",
                "evidence_quote": "",
                "evidence_verified": False,
                "review_required": False,
                "rationale": "empty answer",
                "source": "rule",
            }

        if not self.llm.available():
            raise EvaluatorUnavailable("Không kết nối được LLM để chấm câu trả lời.")

        payload = {
            "question": question,
            "answer": answer,
            "jd_skills": jd_skills[:20],
            "seniority": seniority,
        }
        if prev_context:
            payload["prev_context"] = prev_context[:600]
        if reference_answer:
            payload["reference_answer"] = reference_answer[:800]

        user_msg = json.dumps(payload, ensure_ascii=False)
        data = None
        scores = None
        for attempt in range(2):
            msg = user_msg if attempt == 0 else (
                user_msg + "\n\nReminder: return ONLY a valid JSON object with "
                "answer_status, evidence_quote, rationale, relevance, completeness, coherence, accuracy."
            )
            out = self.llm.chat(
                EVALUATOR_PROMPT + (SPOKEN_ANSWER_RULES if spoken else ""),
                msg,
                temperature=0.0,
                max_tokens=280,
                json_mode=True,
            )
            data = self.llm.parse_json(out)
            scores = _extract_valid_scores(data)
            if scores is not None:
                break

        if scores is not None and data is not None:
            status = str(data.get("answer_status", "answered")).strip().lower()
            if status not in _VALID_STATUSES:
                status = "answered"
            if status in ("dont_know", "empty"):
                scores["relevance"] = 0.0
                scores["completeness"] = 0.0
                scores["accuracy"] = 0.0
            quote = str(data.get("evidence_quote", "") or "").strip()[:240]
            verified = _verify_quote(quote, answer)
            s = _weighted_interview_score(scores, status)
            return {
                **scores,
                "s_interview": s,
                "answer_status": status,
                "evidence_quote": quote if verified else "",
                "evidence_verified": verified,
                "review_required": (bool(quote) and not verified),
                "rationale": str(data.get("rationale", ""))[:350],
                "source": "llm",
            }

        raise EvaluatorUnavailable("LLM không trả về điểm hợp lệ sau 2 lần thử.")
