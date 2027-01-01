
import random
import re
from typing import List, Optional

from backend.app.agents.prompts import INTERVIEWER_PROMPT
from backend.app.agents.llm import LLM
from backend.app.agents.state import InterviewState


# Nói thẳng là không biết. "I don't know if/whether..." là đang bàn tiếp, không phải bỏ cuộc.
_DONT_KNOW_RE = re.compile(
    r"\b(?:don'?t|do\s+not)\s+(?:really\s+|actually\s+)?know\b(?!\s+(?:if|whether))"
    r"|\bdunno\b|\bidk\b|\bno\s+idea\b|không\s+biết|ko\s+biết",
    re.IGNORECASE,
)
# Chưa từng làm: chỉ tính khi cả câu trả lời ngắn, vì câu dài thường kể tiếp cách làm khác.
_NO_EXPERIENCE_RE = re.compile(
    r"\b(?:not|never)\s+(?:familiar|used|tried|worked\s+with)\b"
    r"|\b(?:haven'?t|have\s+not)\s+(?:tried|used|worked|done|experienced)\b"
    r"|\bno\s+(?:experience|knowledge)\b"
    r"|chưa\s+(?:biết|làm|thử|dùng|có\s+kinh\s+nghiệm)",
    re.IGNORECASE,
)
# Xin bỏ qua: phải là toàn bộ câu trả lời. "We skip null values" hay "pass the object" là nội dung kỹ thuật.
_SKIP_RE = re.compile(
    r"\W*(?:(?:ok(?:ay)?|sorry|um+|uh+|well|so|please|maybe|i|we|you|can|could|let'?s|want|would|like|to|i'?d|i'?ll|will|just)\W+)*"
    r"(?:skip|pass|move\s+on|next(?:\s+question)?|not\s+sure|bỏ\s+qua|chuyển\s+(?:câu|chủ\s+đề))"
    r"(?:\W+(?:this|that|it|one|the|question|topic|to|next|on|and|move|please|thanks?|thank\s+you|khác|này|câu))*\W*",
    re.IGNORECASE,
)
_CONTRAST_RE = re.compile(r"\b(?:but|however|although|instead|nhưng)\b", re.IGNORECASE)


def _is_dont_know(text: str) -> bool:
    """Ứng viên thực sự không trả lời được, không phải chỉ có chữ "skip" hay "pass" trong câu."""
    text = (text or "").replace("’", "'")
    if _SKIP_RE.fullmatch(text):
        return True
    words = text.split()
    opening = " ".join(words[:25])
    if _CONTRAST_RE.search(opening):   # "I don't know X, but I did Y": có nội dung để hỏi tiếp
        return False
    return bool(_DONT_KNOW_RE.search(" ".join(words[:12]))
                or (len(words) <= 15 and _NO_EXPERIENCE_RE.search(opening)))


# Xin làm rõ câu hỏi, chưa trả lời. "which part" chỉ tính khi là câu hỏi, vì câu trả lời kỹ thuật cũng hay có cụm này.
_CLARIFICATION_RE = re.compile(
    r"\b(?:could|can|would)\s+you\s+(?:please\s+)?(?:clarify|specify|rephrase|repeat|narrow(?:\s+down)?"
    r"|elaborate\s+on\s+what|explain\s+(?:the|your)\s+question)\b"
    r"|\bwhat\s+do\s+you\s+mean\b"
    r"|\bdo\s+you\s+want\s+me\s+to\s+(?:explain|focus\s+on|cover)\b"
    r"|\bwhich\s+(?:aspect|part|topic|area|detail)\b[^.?]*\?"
    r"|làm\s+rõ\s+(?:câu\s+hỏi|giúp)|khía\s+cạnh\s+nào",
    re.IGNORECASE,
)


def _is_clarification(text: str) -> bool:
    text = text or ""
    return len(text.split()) <= 30 and bool(_CLARIFICATION_RE.search(text))


_IMPERATIVE_RE = re.compile(
    r"\b(?:describe|explain|tell|walk|give|share|compare|discuss|outline|talk)\b", re.IGNORECASE)


def _is_question(text: str) -> bool:
    """Chặn câu cụt do LLM trả về, ví dụ chỉ có chữ "Java"."""
    n = len((text or "").split())
    return (n >= 3 and "?" in text) or (n >= 5 and bool(_IMPERATIVE_RE.search(text)))


# Hỏi lại sau câu bị gắn cờ injection. Câu trả lời tiếp theo được chấm theo câu hỏi gốc.
REDIRECT = "Let's keep this on-topic. Could you directly answer the previous question about your relevant experience?"

_OPEN_TEMPLATES = [
    "Can you walk me through your experience with {skill}?",
    "Tell me about a project where you used {skill} — what was your specific role?",
    "What was the hardest technical problem you solved involving {skill}?",
    "How do you stay current with {skill}? Any recent example?",
    "Describe a time {skill} didn't go as planned. What did you learn?",
]
_FOLLOWUP = "Can you give me a concrete metric or number from that work?"


def _history_text(transcript: List[dict], last_n: int = 6) -> str:
    tail = transcript[-last_n:] if transcript else []
    lines = []
    for t in tail:
        who = "Interviewer" if t.get("speaker") == "agent" else "Candidate"
        lines.append(f"{who}: {t.get('content','')}")
    return "\n".join(lines) or "(no prior turns)"


def _format_eval_feedback(last_ans: Optional[dict]) -> str:
    if not last_ans:
        return "(no candidate answer yet — this is the opening question)"
    sc = last_ans.get("scores") or {}
    rat = last_ans.get("rationale") or sc.get("rationale") or ""
    if not sc and not rat:
        return "(no evaluator scores yet)"
    parts = [
        f"{k}={sc[k]:.2f}"
        for k in ("relevance", "completeness", "coherence", "accuracy", "s_interview")
        if isinstance(sc.get(k), (int, float))
    ]
    summary = ", ".join(parts) if parts else "n/a"
    return f"Scores: {summary}\nEvaluator rationale: {rat or 'n/a'}"


def _ordered_skills(state: InterviewState) -> List[str]:
    """Kỹ năng theo thứ tự ưu tiên: bắt buộc, còn lại trong JD, ưu tiên thêm. Bỏ trùng không phân biệt hoa thường."""
    out, seen = [], set()
    for s in (state.get("must_have") or []) + (state.get("jd_skills") or []) + (state.get("nice_to_have") or []):
        key = s.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(s)
    return out


def _covered_skills(state: InterviewState) -> List[str]:
    """Kỹ năng đã hỏi. Phiên mở trước khi có `covered_skills` thì dò theo nội dung câu hỏi."""
    if state.get("covered_skills"):
        return list(state["covered_skills"])
    asked = " ".join(t.get("content", "").lower() for t in state.get("transcript", []) if t.get("speaker") == "agent")
    return [s for s in _ordered_skills(state) if s.lower() in asked]


def _uncovered(state: InterviewState, skills: List[str]) -> List[str]:
    covered = {s.strip().lower() for s in _covered_skills(state)}
    return [s for s in skills if s.strip().lower() not in covered]


def _planned_skills(state: InterviewState) -> List[str]:
    """Kỹ năng phải hỏi trong phiên. Chừa khoảng 1/3 số câu để hỏi thêm; nhiều kỹ năng bắt buộc thì vẫn chừa 1 câu."""
    total = int(state.get("max_questions", 6))
    size = max(total - total // 3, len(state.get("must_have") or []))
    return _ordered_skills(state)[:max(1, min(size, total - 1))]


def _take_next_skill(state: InterviewState) -> str:
    """Chọn kỹ năng chưa hỏi kế tiếp và ghi nhận là đã hỏi."""
    ordered = _ordered_skills(state)
    target = (_uncovered(state, ordered) or ordered or ["core role responsibilities"])[0]
    covered = _covered_skills(state)
    if target.strip().lower() not in {s.strip().lower() for s in covered}:
        covered.append(target)
    state["covered_skills"] = covered
    state["current_skill"] = target
    state["followup_streak"] = 0
    return target


class InterviewerAgent:
    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or LLM()
        self._asked: set = set()

    def _decide_strategy(self, state: InterviewState, last_ans: Optional[dict]) -> tuple[str, str]:
        """Chọn kiểu câu hỏi theo điểm câu trước và số câu còn lại so với số kỹ năng chưa hỏi."""
        if not last_ans:
            target = _take_next_skill(state)
            return (
                "OPENING",
                f"OPENING: Ask an engaging first question targeting must-have skill '{target}', grounded in the candidate's CV background.",
            )

        if not last_ans.get("content", "").strip() or _is_dont_know(last_ans["content"]):
            target = _take_next_skill(state)
            return (
                "MOVE_ON_NEW_TOPIC",
                f"MOVE_ON_NEW_TOPIC: The candidate honestly said they do not know or haven't tried the previous topic. Do NOT ask any more follow-up questions about that topic or mention it again. Briefly say 'No problem, let's move on.' and ask a fresh question about a DIFFERENT requirement: '{target}'.",
            )

        streak = int(state.get("followup_streak", 0))
        current = state.get("current_skill") or "the previous topic"
        remaining = int(state.get("max_questions", 6)) - int(state.get("question_count", 0))
        pending = _uncovered(state, _planned_skills(state))
        can_stay = remaining > len(pending)   # mỗi kỹ năng chưa hỏi được giữ lại ít nhất một câu

        if can_stay and streak < 1 and _is_clarification(last_ans["content"]):
            state["followup_streak"] = streak + 1
            return (
                "FOLLOW_UP_PROBE",
                f"FOLLOW_UP_PROBE (clarification): The candidate asked for clarification and has not answered yet. Do NOT say 'you mentioned ...'. Rephrase and narrow your previous question about '{current}' concretely.",
            )

        sc = last_ans.get("scores") or {}
        comp = float(sc.get("completeness", 0.7))
        acc = float(sc.get("accuracy", 0.7))
        rel = float(sc.get("relevance", 0.7))
        overall = float(sc.get("s_interview", (comp + acc + rel) / 3.0))

        if can_stay and streak < (1 if pending else 2) and (comp < 0.65 or acc < 0.65 or rel < 0.60):
            state["followup_streak"] = streak + 1
            weak = []
            if comp < 0.65:
                weak.append("missing specifics/metrics/exact role")
            if acc < 0.65:
                weak.append("technical inaccuracy or shaky explanation")
            if rel < 0.60:
                weak.append("partially off-target answer")
            return (
                "FOLLOW_UP_PROBE",
                f"FOLLOW_UP_PROBE ({', '.join(weak)}): Stay on '{current}'. Reference ONLY details actually stated in the candidate's last answer and ask a sharp follow-up to clarify the gap noted by the evaluator.",
            )

        if can_stay and streak == 0 and overall >= 0.78:
            state["followup_streak"] = 1
            return (
                "DEEPEN_TRADE_OFF",
                f"DEEPEN_TRADE_OFF: The candidate answered well on '{current}'. Ask ONE deeper follow-up building directly on their last answer (edge cases, failure modes, scaling tradeoffs, or architectural decisions suited for '{state.get('seniority', 'mid')}' level).",
            )

        target = _take_next_skill(state)
        return (
            "NEXT_SKILL",
            f"NEXT_SKILL: Transition smoothly to the next uncovered requirement '{target}' (or role-fit using company context), ideally linking back to their CV or earlier answer.",
        )

    def _fallback_question(self, state: InterviewState) -> str:
        """Câu mẫu khi LLM không trả về câu hỏi hợp lệ. Hỏi đúng kỹ năng vừa chọn; đang hỏi thêm thì sang kỹ năng mới."""
        skill = (_take_next_skill(state) if state.get("followup_streak") else state.get("current_skill") or "").strip()
        # Không chèn câu dài hoặc tiếng Việt vào câu mẫu tiếng Anh.
        if not skill or len(skill.split()) > 5 or len(skill) > 40 or not skill.isascii():
            skill = "your technical experience"
        return random.choice(_OPEN_TEMPLATES).format(skill=skill)

    def generate(self, state: InterviewState) -> str:
        """
        Sinh câu hỏi tiếp theo theo vòng phản hồi Evaluator -> Interviewer (Hướng 1).
        """
        transcript = state.get("transcript", [])
        last_ans = next((t for t in reversed(transcript) if t.get("speaker") == "candidate"), None)
        # Inspector nghi chèn lệnh và Evaluator thấy không có gì để chấm: hỏi lại câu cũ.
        if last_ans and last_ans.get("flag_type") == "suspected" and not last_ans["scores"].get("s_interview"):
            return REDIRECT

        strategy, directive = self._decide_strategy(state, last_ans)
        state["last_strategy"] = strategy

        if self.llm.available():
            prompt = INTERVIEWER_PROMPT.format(
                job_title=state.get("jd_text", "")[:80] or "the role",
                jd_skills=", ".join(state.get("jd_skills") or [])[:350],
                cv_summary=state.get("cv_text", "")[:900],
                seniority=state.get("seniority", "mid"),
                must_have=", ".join(state.get("must_have") or []),
                nice_to_have=", ".join(state.get("nice_to_have") or []),
                company_context=state.get("company_context", "")[:400],
                history=_history_text(transcript, last_n=6),
                eval_feedback=_format_eval_feedback(last_ans),
                strategy_directive=directive,
            )
            for _attempt in range(2):
                out = self.llm.chat(
                    prompt,
                    "Output ONLY the single interview question in English (no preamble like 'Okay, let's start').",
                    temperature=0.55,
                    max_tokens=140,
                )
                if out:
                    lines = [ln.strip().lstrip("0123456789. )-:").strip("\"' ") for ln in out.splitlines() if ln.strip()]
                    q = next((ln for ln in lines if "?" in ln), lines[-1] if lines else "")
                    if _is_question(q):
                        return q
        return self._fallback_question(state)


if __name__ == "__main__":
    from backend.app.agents.state import new_state
    iv = InterviewerAgent(llm=LLM())
    st = new_state("s1", "Data Engineer", "5 yrs python etl spark", jd_skills=["Spark", "ETL", "SQL"])
    print("Q1:", iv.generate(st))
