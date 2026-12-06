"""Small, bounded interview policy; criterion ratings require human review."""

import re


def create_criteria(must_have, jd_skills):
    """Keep each mandatory skill as an independently traceable criterion."""
    skills = must_have or jd_skills or ["the role"]
    result, seen = [], set()
    for item in skills:
        skill = item.strip()
        if not skill or skill.casefold() in seen:
            continue
        seen.add(skill.casefold())
        result.append({
            "skill": skill,
            "status": "not_observed",
            "rating": None,
            "evidence": [],
            "rubric": {
                "1": f"A specific, demonstrably incorrect explanation of {skill}.",
                "2": f"A correct basic explanation or relevant example of {skill}.",
                "3": f"A correct applied example of {skill} with relevant reasoning.",
            },
        })
    if result:
        return result
    if must_have:
        return create_criteria([], jd_skills)
    return create_criteria([], ["the role"])


def doesnt_know(answer):
    # Match an explicit standalone admission, not a sentence that also contains evidence.
    return bool(re.fullmatch(
        r"\s*(?:i\s+(?:do\s+not|don't|dont)\s+know(?:\s+(?:how|this|the answer))?|"
        r"i\s+have\s+no\s+idea|no\s+idea|idk|i\s+don't\s+know\s+how\s+(?:i\s+would\s+handle\s+that|to\s+answer)|"
        r"(?:(?:em|tôi|mình)\s+)?không\s+biết(?:\s+(?:cách\s+trả\s+lời|câu\s+này))?(?:\s+(?:ạ|nữa))?)\s*[.!?]*\s*",
        answer or "", re.IGNORECASE,
    ))


def route(state, assessment):
    """Choose one action; max_questions always wins after the answer is processed."""
    if state.get("question_count", 0) >= state.get("max_questions", 6):
        return "END"
    if assessment.get("status") == "dont_know" and not state.get("step_down_used"):
        return "STEP_DOWN"
    if assessment.get("status") == "off_topic" and not state.get("redirect_used"):
        return "REDIRECT"
    if assessment.get("status") == "partial" and not state.get("probe_used"):
        return "PROBE"
    return "NEXT_CRITERION"
