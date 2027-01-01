"""Chia số câu hỏi cho các kỹ năng. Chạy offline, không cần LLM."""
from itertools import product

import pytest

from backend.app.agents.interviewer import InterviewerAgent, _is_clarification
from backend.app.agents.state import new_state

SKILLS = ["Java objects", "Exception handling", "REST API", "SQL joins"]
ANSWERS = {"weak": 0.25, "medium": 0.7, "strong": 1.0, "dont_know": 0.0}


def _answer(kind):
    text = "I don't know." if kind == "dont_know" else "I used it in my last project."
    return {"speaker": "candidate", "content": text,
            "scores": dict.fromkeys(("relevance", "completeness", "accuracy", "s_interview"), ANSWERS[kind])}


def _run(kinds, questions=6, **skills):
    agent, state = InterviewerAgent(), new_state("s", "JD", "cv", max_questions=questions, **skills)
    strategies = [agent._decide_strategy(state, None)[0]]
    for asked, kind in enumerate(kinds, 1):
        state["question_count"] = asked
        strategies.append(agent._decide_strategy(state, _answer(kind))[0])
    return state, strategies


@pytest.mark.parametrize("questions", [6, 7])
def test_every_answer_pattern_covers_all_four_skills(questions):
    for kinds in product(ANSWERS, repeat=questions - 1):
        state, _ = _run(kinds, questions, jd_skills=SKILLS)
        assert set(state["covered_skills"]) == set(SKILLS), kinds


def test_long_job_description_still_gets_follow_ups():
    skills = ["Python", "SQL", "Spark", "ETL", "Airflow", "Kafka", "AWS", "Data Warehousing"]
    for kinds in product(ANSWERS, repeat=5):
        state, strategies = _run(kinds, jd_skills=skills, must_have=["Python", "SQL", "Spark"])
        assert state["covered_skills"][:4] == ["Python", "SQL", "Spark", "ETL"], kinds
        if kinds[0] == "weak":
            assert strategies[1] == "FOLLOW_UP_PROBE"
        if kinds[0] == "strong":
            assert strategies[1] == "DEEPEN_TRADE_OFF"


def test_must_have_skills_come_first_without_duplicates():
    state, _ = _run(["medium"] * 5, jd_skills=["python", "Go", "SQL"], must_have=["SQL", "Python"], nice_to_have=["AWS"])
    assert state["covered_skills"] == ["SQL", "Python", "Go", "AWS"]


def test_clarification_request_rephrases_the_same_question():
    agent, state = InterviewerAgent(), new_state("s", "JD", "cv", jd_skills=SKILLS)
    agent._decide_strategy(state, None)
    state["question_count"] = 1
    ask = {"speaker": "candidate", "content": "Could you clarify which aspect you would like me to explain?", "scores": {}}
    strategy, directive = agent._decide_strategy(state, ask)
    assert strategy == "FOLLOW_UP_PROBE" and "Java objects" in directive and "Do NOT say 'you mentioned" in directive
    assert state["covered_skills"] == ["Java objects"]


@pytest.mark.parametrize("text, expected", [
    ("Can you repeat the question?", True), ("Sorry, what do you mean?", True), ("Which part do you want to hear about?", True),
    ("I decided which part of the data to cache.", False), ("I profiled the job to see which area was slow.", False),
])
def test_clarification_is_not_confused_with_an_answer(text, expected):
    assert _is_clarification(text) is expected


def test_session_saved_before_this_change_does_not_repeat_skills():
    agent, state = InterviewerAgent(), new_state("s", "JD", "cv", jd_skills=SKILLS)
    state.pop("covered_skills"), state.pop("current_skill")
    state["transcript"] = [{"speaker": "agent", "content": "How do you use Java objects?"}]
    state["question_count"] = 1
    agent._decide_strategy(state, _answer("dont_know"))
    assert state["covered_skills"] == ["Java objects", "Exception handling"]


def test_template_question_matches_the_recorded_skill():
    agent, state = InterviewerAgent(), new_state("s", "JD", "cv", jd_skills=SKILLS)
    agent.llm.available = lambda: False
    for asked, kind in enumerate([None, "weak", "medium"]):
        state["question_count"] = asked
        if kind:
            state["transcript"].append(_answer(kind))
        question = agent.generate(state)
        assert state["current_skill"] in question
    assert state["covered_skills"] == SKILLS[:3]
