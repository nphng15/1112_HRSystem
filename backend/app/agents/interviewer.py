
import random
from typing import List, Optional

from backend.app.agents.prompts import INTERVIEWER_PROMPT
from backend.app.agents.llm import LLM
from backend.app.agents.state import InterviewState


_OPEN_TEMPLATES = [
    "Can you walk me through your experience with {skill}?",
    "Tell me about a project where you used {skill} — what was your specific role?",
    "What was the hardest technical problem you solved involving {skill}?",
    "How do you stay current with {skill}? Any recent example?",
    "Describe a time {skill} didn't go as planned. What did you learn?",
]
_FOLLOWUP = "Can you give me a concrete metric or number from that work?"


def _history_text(transcript: List[dict], last_n: int = 4) -> str:
    tail = transcript[-last_n:] if transcript else []
    lines = []
    for t in tail:
        who = "Interviewer" if t.get("speaker") == "agent" else "Candidate"
        lines.append(f"{who}: {t.get('content','')}")
    return "\n".join(lines) or "(no prior turns)"


class InterviewerAgent:
    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or LLM()
        self._asked: set = set()

    def _fallback_question(self, state: InterviewState) -> str:
        """Sinh câu hỏi theo template khi LLM offline — B: ưu tiên must_have trước."""
        asked = set()
        for t in state.get("transcript", []):
            if t.get("speaker") == "agent":
                for s in (state.get("jd_skills") or []):
                    if s.lower() in t.get("content", "").lower():
                        asked.add(s.lower())
        # B: ưu tiên must_have trước, rồi jd_skills, rồi nice_to_have
        ordered = (state.get("must_have") or []) + \
                  [s for s in (state.get("jd_skills") or [])
                   if s not in (state.get("must_have") or [])] + \
                  (state.get("nice_to_have") or [])
        pool = [s for s in ordered if s.lower() not in asked] or ordered or ["the role"]
        skill = random.choice(pool)
        tmpl = random.choice(_OPEN_TEMPLATES)
        return tmpl.format(skill=skill)

    def generate(self, state: InterviewState) -> str:
        """
        Sinh câu hỏi tiếp theo.
        - Lượt đầu (chưa có câu hỏi): câu mở đầu.
        - Nếu câu trả lời trước bị flag evasion/injection -> hỏi lại/follow-up.
        - LLM available -> dùng INTERVIEWER_PROMPT; offline -> fallback.
        """
        criteria = state.get("criteria") or []
        if criteria:
            skill = criteria[state.get("criterion_index", 0)]["skill"]
            action = state.get("next_action", "INITIAL")
            prompts = {
                "INITIAL": f"How have you used {skill}, or how would you apply it in a project?",
                "NEXT_CRITERION": f"How have you used {skill}, or how would you apply it in a project?",
                "STEP_DOWN": f"What basic purpose does {skill} serve?",
                "PROBE": f"Could you give a specific example of how you would use {skill}?",
                "REDIRECT": f"Could you explain how {skill} relates to the question?",
            }
            # shortcut: fixed, job-related questions until a reviewed question bank exists.
            return prompts.get(action, prompts["INITIAL"])

        transcript = state.get("transcript", [])
        asked_q = sum(1 for t in transcript if t.get("speaker") == "agent")

        last_ans = next((t for t in reversed(transcript) if t.get("speaker") == "candidate"), None)
        if last_ans and last_ans.get("injection_flag"):
            return "Let's keep this on-topic. Could you directly answer the previous question about your relevant experience?"

        if self.llm.available():
            prompt = INTERVIEWER_PROMPT.format(
                job_title=state.get("jd_text", "")[:60] or "the role",
                jd_skills=", ".join(state.get("jd_skills") or [])[:300],
                cv_summary=state.get("cv_text", "")[:400],
                seniority=state.get("seniority", "mid"),   # C2
                must_have=", ".join(state.get("must_have") or []),        # B
                nice_to_have=", ".join(state.get("nice_to_have") or []),  # B
                company_context=state.get("company_context", "")[:400],   # B
                history=_history_text(transcript),
            )
            out = self.llm.chat(prompt, "Generate the next interview question.",
                                temperature=0.6, max_tokens=80)
            if out:
                q = out.split("\n")[0].strip().lstrip("0123456789. )-:")
                if q:
                    return q
        return self._fallback_question(state)


if __name__ == "__main__":
    from backend.app.agents.state import new_state
    iv = InterviewerAgent(llm=LLM())
    st = new_state("s1", "Data Engineer", "5 yrs python etl spark", jd_skills=["Spark", "ETL", "SQL"])
    print("Q1:", iv.generate(st))
