from typing import Annotated, TypedDict, List, Dict, Any, Optional
import operator
import time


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
    s_interview: Optional[float]
    score_status: str
    deadline: float
    answer_receipts: Dict[str, Any]
    question_id: str
    probe_count: int
    done: bool
    max_questions: int
    seniority: str            # C2: entry | mid | senior | lead
    company_context: str       # B: văn hóa/đội nhóm/phúc lợi công ty
    must_have: List[str]       # B: kỹ năng bắt buộc — hỏi trước
    nice_to_have: List[str]    # B: kỹ năng thêm — hỏi sau
    criteria: List[Dict[str, Any]]
    criterion_index: int
    next_action: str
    step_down_used: bool
    step_down_reason: str
    redirect_used: bool
    probe_used: bool
    stages: List[Dict[str, Any]]
    stage_index: int
    verify_used: bool
    verify_count: int


def new_state(session_id: str, jd_text: str, cv_text: str,
              jd_skills: Optional[List[str]] = None, max_questions: int = 6,
              seniority: str = "mid",
              company_context: str = "", must_have: Optional[List[str]] = None,
              nice_to_have: Optional[List[str]] = None,
              stages: Optional[List[Dict[str, Any]]] = None,
              timeout_seconds: int = 1800) -> InterviewState:
    from backend.app.agents.interview_policy import create_stages
    stage_list = create_stages(stages, must_have or [], jd_skills or [], max_questions, seniority)
    stage_list[0]["status"] = "in_progress"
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
        s_interview=None,
        score_status="awaiting_review",
        deadline=time.time() + timeout_seconds,
        answer_receipts={},
        probe_count=0,
        done=False,
        max_questions=max_questions,
        seniority=seniority,
        company_context=company_context,
        must_have=must_have or [],
        nice_to_have=nice_to_have or [],
        criteria=stage_list[0]["criteria"],
        stages=stage_list,
        stage_index=0,
        verify_used=False,
        verify_count=0,
        criterion_index=0,
        next_action="INITIAL",
        step_down_used=False,
        step_down_reason="",
        redirect_used=False,
        probe_used=False,
    )
