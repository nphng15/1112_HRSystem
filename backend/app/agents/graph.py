from typing import Dict, Any, Optional, List

from backend.app.agents.state import InterviewState, Turn
from backend.app.agents.llm import LLM
from backend.app.agents.inspector import InspectorAgent
from backend.app.agents.interviewer import REDIRECT, InterviewerAgent
from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.transcript_fixer import TranscriptFixer


def counts_in_score(turn: Turn) -> bool:
    """Câu sạch và câu nghi ngờ được chấm. Phiên cũ còn cờ "injection" (0 điểm) và các cờ khác (không tính điểm)."""
    return not turn.get("injection_flag") or turn.get("flag_type") in ("injection", "suspected")


class InterviewEngine:

    def __init__(self, llm: Optional[LLM] = None):
        self.llm = llm or LLM()
        self.interviewer = InterviewerAgent(llm=self.llm)
        self.inspector = InspectorAgent(llm=self.llm)
        self.evaluator = EvaluatorAgent(llm=self.llm)
        self.fixer = TranscriptFixer(llm=self.llm)

    # ------------------------------------------------------------- node: ask
    def node_ask(self, state: InterviewState) -> InterviewState:
        """Interviewer sinh câu hỏi -> append agent turn."""
        if state.get("done"):
            return state
        q = self.interviewer.generate(state)
        turn: Turn = {
            "turn_index": len(state.get("transcript", [])),
            "speaker": "agent",
            "content": q,
            "injection_flag": False,
        }
        state.setdefault("transcript", []).append(turn)
        state["next_question"] = q
        state["question_count"] = state.get("question_count", 0) + 1
        return state

    # ----------------------------------------------------- node: inspect+score
    def node_process_answer(self, state: InterviewState, answer: str, spoken: bool = False) -> InterviewState:
        """Inspector gắn cờ câu nghi chèn lệnh, Evaluator chấm mọi câu. Lời nói được sửa từ nghe nhầm trước khi chấm."""
        transcript = state.setdefault("transcript", [])
        # Câu hỏi thật gần nhất: bỏ qua câu nhắc "Let's keep this on-topic", vì nó không có nội dung để chấm.
        asked = [i for i, t in enumerate(transcript) if t.get("speaker") == "agent"]
        q_at = next((i for i in reversed(asked) if transcript[i].get("content") != REDIRECT),
                    asked[-1] if asked else 0)
        question = transcript[q_at].get("content", "") if asked else ""
        # Im lặng tới hết giờ không phải gian lận: chấm 0 điểm như một câu bỏ trống.
        verdict = self.inspector.inspect(answer) if answer.strip() else {"flag": False, "type": "none", "reason": ""}

        # Inspector đọc bản gốc; các bước sau đọc bản đã sửa.
        raw = answer
        if spoken and not verdict["flag"]:
            answer = self.fixer.fix(question, raw, state.get("jd_skills"))

        turn: Turn = {
            "turn_index": len(transcript),
            "speaker": "candidate",
            "content": answer,
            "raw_content": raw if raw != answer else "",
            "injection_flag": verdict["flag"],
            "injection_reason": verdict["reason"],
            "flag_type": verdict["type"] if verdict["flag"] else "",
        }

        # Hai lượt trước câu hỏi đó; câu chèn lệnh nằm sau nó nên không lọt vào prompt chấm.
        prev_turns = transcript[max(0, q_at - 2):q_at]
        prev_ctx = "\n".join(
            f"{'Interviewer' if t.get('speaker') == 'agent' else 'Candidate'}: {t.get('content', '')}"
            for t in prev_turns
        )
        sc = self.evaluator.score(
            question,
            answer,
            state.get("jd_skills") or [],
            seniority=state.get("seniority", "mid"),
            prev_context=prev_ctx,
            spoken=spoken,
        )
        turn["scores"] = sc
        turn["rationale"] = sc.get("rationale", "")

        # Ghi vào state sau khi chấm xong: LLM lỗi thì ứng viên gửi lại được câu này.
        if verdict["flag"]:
            state.setdefault("flags", []).append(verdict["type"])
        transcript.append(turn)

        scored = [t["scores"].get("s_interview", 0.0) for t in transcript
                  if t.get("speaker") == "candidate" and counts_in_score(t)]
        state["s_interview"] = round(sum(scored) / len(scored), 4) if scored else 0.0

        if state.get("question_count", 0) >= state.get("max_questions", 6):
            state["done"] = True
        return state

    # ------------------------------------------------------------ public API
    def start(self, state: InterviewState) -> str:
        """Bắt đầu phiên — sinh câu hỏi đầu tiên."""
        self.node_ask(state)
        return state["next_question"]

    def answer(self, state: InterviewState, text: str, spoken: bool = False) -> Dict[str, Any]:
        """
        Nạp câu trả lời ứng viên -> xử lý -> sinh câu hỏi tiếp (nếu chưa xong).
        Trả {flagged, flag_type, done, next_question?, s_interview}
        """
        self.node_process_answer(state, text, spoken)
        last = state["transcript"][-1]
        flagged = last.get("injection_flag", False)

        if not state.get("done"):
            self.node_ask(state)

        return {
            "flagged": flagged,
            "flag_type": last.get("injection_reason", "") if flagged else "",
            "done": state.get("done", False),
            "next_question": None if state.get("done") else state.get("next_question"),
            "s_interview": state.get("s_interview", 0.0),
        }

    def build_stategraph(self):
        """Dựng LangGraph StateGraph quanh các node (nếu cần checkpoint/visualize).
        Trả None nếu langgraph không khả dụng."""
        try:
            from langgraph.graph import StateGraph, END
        except Exception:
            return None

        g = StateGraph(InterviewState)
        g.add_node("ask", lambda s: self.node_ask(s))
        g.add_node("process", lambda s: self.node_process_answer(s, s.get("pending_answer", "")))
        g.add_edge("ask", "process")
        g.add_conditional_edges(
            "process",
            lambda s: "end" if s.get("done") else "ask",
            {"ask": "ask", "end": END},
        )
        g.set_entry_point("ask")
        return g.compile()
