
import random
import re
from typing import List, Optional

from backend.app.agents.prompts import INTERVIEWER_PROMPT
from backend.app.agents.llm import LLM
from backend.app.agents.state import InterviewState


_DONT_KNOW_RE = re.compile(
    r"(?:"
    r"\b(?:i\s+)?(?:don'?t|do\s+not|dont)\s+know\b"
    r"|\b(?:i\s+)?dunno\b"
    r"|\bidk\b"
    r"|\bno\s+idea\b"
    r"|\b(?:not|never)\s+(?:familiar|sure|used|tried|worked\s+with)\b"
    r"|\b(?:haven'?t|havent|have\s+not)\s+(?:tried|used|worked|done|experienced)\b"
    r"|\bno\s+(?:experience|knowledge)\b"
    r"|\b(?:skip|pass|next\s+question|move\s+on)\b"
    r"|không\s+biết|ko\s+biết|chưa\s+(?:biết|làm|thử|dùng|có\s+kinh\s+nghiệm)|bỏ\s+qua|chuyển\s+(?:câu|chủ\s+đề)"
    r")",
    re.IGNORECASE,
)


def _is_dont_know(text: str) -> bool:
    return bool(_DONT_KNOW_RE.search(text or ""))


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


def _next_uncovered_skill(state: InterviewState) -> str:
    asked_text = " ".join(
        t.get("content", "").lower()
        for t in state.get("transcript", [])
        if t.get("speaker") == "agent"
    )
    ordered = (
        (state.get("must_have") or [])
        + [s for s in (state.get("jd_skills") or []) if s not in (state.get("must_have") or [])]
        + (state.get("nice_to_have") or [])
    )
    for s in ordered:
        if s.lower() not in asked_text:
            return s
    return ordered[0] if ordered else "core role responsibilities"


class InterviewerAgent:
    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or LLM()
        self._asked: set = set()

    def _decide_strategy(self, state: InterviewState, last_ans: Optional[dict]) -> tuple[str, str]:
        """Hướng 1: Evaluator-guided adaptive follow-up controller."""
        if not last_ans:
            target = _next_uncovered_skill(state)
            state["followup_streak"] = 0
            return (
                "OPENING",
                f"OPENING: Ask an engaging first question targeting must-have skill '{target}', grounded in the candidate's CV background.",
            )

        if _is_dont_know(last_ans.get("content", "")):
            target = _next_uncovered_skill(state)
            state["followup_streak"] = 0
            return (
                "MOVE_ON_NEW_TOPIC",
                f"MOVE_ON_NEW_TOPIC: The candidate honestly said they do not know or haven't tried the previous topic. Do NOT ask any more follow-up questions about that topic or mention it again. Briefly say 'No problem, let's move on.' and ask a fresh question about a DIFFERENT requirement: '{target}'.",
            )

        sc = last_ans.get("scores") or {}
        comp = float(sc.get("completeness", 0.7))
        acc = float(sc.get("accuracy", 0.7))
        rel = float(sc.get("relevance", 0.7))
        overall = float(sc.get("s_interview", (comp + acc + rel) / 3.0))
        streak = int(state.get("followup_streak", 0))

        if streak < 2 and (comp < 0.65 or acc < 0.65 or rel < 0.60):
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
                f"FOLLOW_UP_PROBE ({', '.join(weak)}): Do NOT switch topics yet. Quote or reference a concrete detail from the candidate's last answer and ask a sharp follow-up to clarify the gap noted by the evaluator.",
            )

        if streak == 0 and overall >= 0.78:
            state["followup_streak"] = 1
            return (
                "DEEPEN_TRADE_OFF",
                f"DEEPEN_TRADE_OFF: The candidate answered well. Ask ONE deeper follow-up building directly on their last answer (edge cases, failure modes, scaling tradeoffs, or architectural decisions suited for '{state.get('seniority', 'mid')}' level).",
            )

        target = _next_uncovered_skill(state)
        state["followup_streak"] = 0
        return (
            "NEXT_SKILL",
            f"NEXT_SKILL: Transition smoothly to the next uncovered requirement '{target}' (or role-fit using company context), ideally linking back to their CV or earlier answer.",
        )

    def _fallback_question(self, state: InterviewState) -> str:
        """Sinh câu hỏi theo template khi LLM offline — lọc bỏ câu văn dài/non-skill."""
        asked = set()
        for t in state.get("transcript", []):
            if t.get("speaker") == "agent":
                for s in (state.get("jd_skills") or []):
                    if s.lower() in t.get("content", "").lower():
                        asked.add(s.lower())
<<<<<<< Updated upstream
=======

        def _is_clean_skill(s: str) -> bool:
            s = (s or "").strip()
            if not s or len(s.split()) > 5 or len(s) > 40:
                return False
            # Tránh chèn câu tiếng Việt dài vào template tiếng Anh
            return s.isascii()

>>>>>>> Stashed changes
        ordered = (state.get("must_have") or []) + \
                  [s for s in (state.get("jd_skills") or [])
                   if s not in (state.get("must_have") or [])] + \
                  (state.get("nice_to_have") or [])
        clean_ordered = [s.strip() for s in ordered if _is_clean_skill(s)]
        pool = [s for s in clean_ordered if s.lower() not in asked] or clean_ordered or ["your technical experience"]
        skill = random.choice(pool)
        tmpl = random.choice(_OPEN_TEMPLATES)
        return tmpl.format(skill=skill)

    def generate(self, state: InterviewState) -> str:
        """
        Sinh câu hỏi tiếp theo theo vòng phản hồi Evaluator -> Interviewer (Hướng 1).
        """
        transcript = state.get("transcript", [])
        last_ans = next((t for t in reversed(transcript) if t.get("speaker") == "candidate"), None)
        if last_ans and last_ans.get("injection_flag"):
            reason = (last_ans.get("injection_reason") or "").lower()
            is_honest_skip = _is_dont_know(last_ans.get("content", "")) and not any(
                k in reason for k in ("injection", "gaming")
            )
            if not is_honest_skip:
                return "Let's keep this on-topic. Could you directly answer the previous question about your relevant experience?"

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
<<<<<<< Updated upstream
            )
            out = self.llm.chat(
                prompt,
                "Output ONLY the single interview question itself (no preamble like 'Okay, let's start').",
                temperature=0.55,
                max_tokens=140,
            )
            if out:
                lines = [ln.strip().lstrip("0123456789. )-:").strip("\"' ") for ln in out.splitlines() if ln.strip()]
                q = next((ln for ln in lines if "?" in ln), lines[-1] if lines else "")
                if q:
                    return q
=======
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
                    if q:
                        return q
>>>>>>> Stashed changes
        return self._fallback_question(state)


if __name__ == "__main__":
    from backend.app.agents.state import new_state
    iv = InterviewerAgent(llm=LLM())
    st = new_state("s1", "Data Engineer", "5 yrs python etl spark", jd_skills=["Spark", "ETL", "SQL"])
    print("Q1:", iv.generate(st))
