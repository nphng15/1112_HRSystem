from typing import Annotated, TypedDict, List, Dict, Any, Optional
import operator


def _append(old: List, new: List) -> List:
    """Reducer: nối dài danh sách message/turn (append-only)."""
    return (old or []) + (new or [])


class Turn(TypedDict, total=False):
    turn_index: int
    speaker: str            # 'agent' | 'candidate'
    content: str
    injection_flag: bool    # verdict Inspector
    injection_reason: str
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


def new_state(session_id: str, jd_text: str, cv_text: str,
              jd_skills: Optional[List[str]] = None, max_questions: int = 6,
              seniority: str = "mid") -> InterviewState:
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
    )
