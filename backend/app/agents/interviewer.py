
import random
import json
from typing import List, Optional

from backend.app.agents.prompts import INTERVIEWER_PROMPT, ADAPTIVE_QUESTION_PROMPT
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
    def __init__(self, llm: Optional[LLM] = None, use_llm: bool = True):
        self.llm = llm or LLM()
        self.use_llm = use_llm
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
                "VERIFY": [
                    f"What limitation should be considered when using {skill}?",
                    f"How would you check that {skill} is working as intended?",
                    f"What situation could make {skill} unsuitable?",
                ][min(max(state.get("verify_count", 1) - 1, 0), 2)],
            }
            if self.use_llm and self.llm.available():
                stage = state["stages"][state.get("stage_index", 0)]
                history = state.get("transcript", [])
                last_answer = next((t.get("content", "") for t in reversed(history)
                                    if t.get("speaker") == "candidate" and not t.get("injection_flag")), "")
                payload = json.dumps({"skill": skill, "action": action, "stage_goal": stage["goal"],
                                      "probing_style": stage["probing_style"], "allow_hints": stage["allow_hints"],
                                      "level": state.get("seniority", "mid"), "job": state.get("jd_text", "")[:1000],
                                      "candidate_context": state.get("cv_text", "")[:1000],
                                      "last_answer": last_answer}, ensure_ascii=False)
                question = self.llm.chat(ADAPTIVE_QUESTION_PROMPT, payload, temperature=0.3, max_tokens=100)
                previous_questions = {t.get("content", "").strip().casefold() for t in history
                                      if t.get("speaker") == "agent"}
                if (self._valid_question(question, skill, stage["allow_hints"]
                                         ) and question.strip().casefold() not in previous_questions):
                    return question.strip()
            # shortcut: fixed fallback until a reviewed question bank exists.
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

    @staticmethod
    def _valid_question(question: str, skill: str, allow_hints: bool) -> bool:
        """Check format and basic grounding; semantic safety requires human review."""
        if not isinstance(question, str):
            return False
        q = question.strip()
        if not q or "\n" in q or len(q) > 300 or q.count("?") != 1 or not q.endswith("?"):
            return False
        if skill.casefold() not in q.casefold():
            return False
        if not allow_hints and any(term in q.casefold() for term in ("for example,", "the answer is", "hint:")):
            return False
        return True


if __name__ == "__main__":
    from backend.app.agents.state import new_state
    iv = InterviewerAgent(llm=LLM())
    st = new_state("s1", "Data Engineer", "5 yrs python etl spark", jd_skills=["Spark", "ETL", "SQL"])
    print("Q1:", iv.generate(st))
