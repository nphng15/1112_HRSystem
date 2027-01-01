from typing import Annotated, TypedDict, List, Dict, Any, Optional
import operator


def _append(old: List, new: List) -> List:
    """Reducer: nối dài danh sách message/turn (append-only)."""
    return (old or []) + (new or [])

# Đầu `injection_reason` khi chỉ LLM nghi ngờ: câu vẫn được chấm, HR xem lại.
SUSPECTED = "suspected injection"


class Turn(TypedDict, total=False):
    turn_index: int
    speaker: str            # 'agent' | 'candidate'
    content: str
    raw_content: str        # bản Whisper chép, khi có từ được sửa
    injection_flag: bool    # verdict Inspector
    injection_reason: str
    flag_type: str          # injection | suspected; '' nếu sạch (phiên cũ còn gaming | evasion | offtopic)
    scores: Dict[str, float]  # relevance/completeness/coherence/accuracy + s_interview
    rationale: str


class InterviewState(TypedDict, total=False):
    session_id: str
    jd_text: str
    cv_text: str
    jd_skills: List[str]
    transcript: Annotated[List[Turn], _append]
    pending_answer: str
    next_question: str
    question_count: Annotated[int, operator.add]
    flags: Annotated[List[str], _append]
    s_interview: float
    done: bool
    max_questions: int
    seniority: str            # C2: entry | mid | senior | lead
    company_context: str       # B: văn hóa/đội nhóm/phúc lợi công ty
    must_have: List[str]       # B: kỹ năng bắt buộc — hỏi trước
    nice_to_have: List[str]    # B: kỹ năng thêm — hỏi sau
    followup_streak: int       # Hướng 1: số lượt follow-up liên tiếp trên cùng chủ đề
    last_strategy: str         # OPENING | FOLLOW_UP_PROBE | DEEPEN_TRADE_OFF | NEXT_SKILL | MOVE_ON_NEW_TOPIC
    covered_skills: List[str]  # Kỹ năng đã hỏi trong phiên
    current_skill: str         # Kỹ năng đang hỏi


def new_state(session_id: str, jd_text: str, cv_text: str,
              jd_skills: Optional[List[str]] = None, max_questions: int = 6,
              seniority: str = "mid",
              company_context: str = "", must_have: Optional[List[str]] = None,
              nice_to_have: Optional[List[str]] = None) -> InterviewState:
    return InterviewState(
        session_id=session_id,
        jd_text=jd_text,
        cv_text=cv_text,
        jd_skills=jd_skills or [],
        transcript=[],
        pending_answer="",
        next_question="",
        question_count=0,
        flags=[],
        s_interview=0.0,
        done=False,
        max_questions=max_questions,
        seniority=seniority,
        company_context=company_context,
        must_have=must_have or [],
        nice_to_have=nice_to_have or [],
        followup_streak=0,
        last_strategy="OPENING",
        covered_skills=[],
        current_skill="",
    )
