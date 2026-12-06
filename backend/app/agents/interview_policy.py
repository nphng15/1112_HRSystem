"""Small, bounded interview policy; criterion ratings require human review."""

import copy
import re
from backend.app.agents.profiles import rubric_for


def create_criteria(must_have, jd_skills, seniority="mid"):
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
            "rubric": rubric_for(skill, "junior" if seniority == "entry" else seniority),
        })
    if result:
        return result
    if must_have:
        return create_criteria([], jd_skills, seniority)
    return create_criteria([], ["the role"], seniority)


def create_stages(config, must_have, jd_skills, max_questions, seniority="mid"):
    """Build independently assessed stages from explicitly supplied job skills."""
    skills = create_criteria(must_have, jd_skills, seniority)
    by_skill = {item["skill"].casefold(): item for item in skills}
    if config is None:
        config = [{"id": "skills", "min_turns": 1, "max_turns": max_questions}]
    if not isinstance(config, list) or not config:
        raise ValueError("stages must be a nonempty list")
    stages, ids = [], set()
    for spec in config:
        if not isinstance(spec, dict):
            raise ValueError("each stage must be an object")
        stage_id = spec.get("id")
        minimum, maximum = spec.get("min_turns", 1), spec.get("max_turns", max_questions)
        if not isinstance(stage_id, str) or not stage_id.strip() or stage_id in ids:
            raise ValueError("stage ids must be unique nonempty strings")
        if type(minimum) is not int or type(maximum) is not int or not 1 <= minimum <= maximum:
            raise ValueError("stage turns must satisfy 1 <= min_turns <= max_turns")
        if type(spec.get("allow_hints", False)) is not bool:
            raise ValueError("allow_hints must be a boolean")
        if type(spec.get("max_probes_per_criterion", 2)) is not int or not 0 <= spec.get("max_probes_per_criterion", 2) <= 5:
            raise ValueError("max_probes_per_criterion must be between 0 and 5")
        ids.add(stage_id)
        selected = spec.get("criterion_skills")
        if selected is None:
            criteria = copy.deepcopy(skills)
        else:
            if not isinstance(selected, list) or not selected or any(not isinstance(s, str) or s.casefold() not in by_skill for s in selected):
                raise ValueError("criterion_skills must be a nonempty list of known must-have skills")
            if len({s.casefold() for s in selected}) != len(selected):
                raise ValueError("criterion_skills must be unique")
            criteria = [copy.deepcopy(by_skill[s.casefold()]) for s in selected]
        stages.append({"id": stage_id, "goal": str(spec.get("goal", "Assess job skills")),
                       "min_turns": minimum, "max_turns": maximum,
                       "probing_style": str(spec.get("probing_style", "neutral")),
                       "allow_hints": bool(spec.get("allow_hints", False)),
                       "exit_criteria": str(spec.get("exit_criteria", "")),
                       "max_probes_per_criterion": spec.get("max_probes_per_criterion", 2),
                       "criteria": criteria, "turns_used": 0, "status": "pending", "exit_reason": None})
    return stages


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
    stage = state["stages"][state["stage_index"]]
    if stage["turns_used"] >= stage["max_turns"]:
        return "CLOSE_STAGE_MAX"
    if (assessment.get("status") == "sufficient" and assessment.get("rating") == 1
            and not state.get("step_down_used")):
        return "STEP_DOWN"
    if (stage["turns_used"] >= stage["min_turns"] and stage.get("exit_evaluation", {}).get("met", False)
            and all(c["status"] == "sufficient" for c in state["criteria"])):
        return "CLOSE_STAGE_COVERED"
    if assessment.get("status") == "dont_know" and not state.get("step_down_used"):
        return "STEP_DOWN"
    if assessment.get("status") == "dont_know" and state.get("step_down_used"):
        # A second explicit admission adds no evidence: stop pressing the candidate,
        # retain both answers for HR and move on, even if this exhausts the stage early.
        return "NEXT_CRITERION" if state["criterion_index"] + 1 < len(state["criteria"]) else "CLOSE_STAGE_EXHAUSTED"
    if assessment.get("status") == "off_topic" and not state.get("redirect_used"):
        return "REDIRECT"
    after_low_step_down = (state.get("next_action") == "STEP_DOWN"
                           and state.get("step_down_reason") == "low_rating")
    if (assessment.get("status") in ("partial", "contradictory")
            and state.get("probe_count", 0) < stage.get("max_probes_per_criterion", 2) and not after_low_step_down):
        return "PROBE"
    if (stage.get("exit_criteria") and not stage.get("exit_evaluation", {}).get("met", False)
            and assessment.get("status") == "sufficient" and state.get("probe_count", 0) < stage.get("max_probes_per_criterion", 2)):
        return "PROBE"
    if state["criterion_index"] + 1 < len(state["criteria"]):
        return "NEXT_CRITERION"
    if stage["turns_used"] < stage["min_turns"] and state.get("verify_count", int(state.get("verify_used", False))) < 3:
        return "VERIFY"
    return "CLOSE_STAGE_EXHAUSTED"
