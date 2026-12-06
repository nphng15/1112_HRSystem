"""Illustrative profiles and anchors; require technical reviewer approval before use."""

PROFILES = {
    "java_junior": {
        "level": "junior", "skills": ["Java", "Exceptions", "REST", "SQL"],
        "stages": [
            {"id": "java_fundamentals", "min_turns": 2, "max_turns": 5,
             "goal": "Explain Java objects and exception handling", "criterion_skills": ["Java", "Exceptions"]},
            {"id": "project_api", "min_turns": 2, "max_turns": 5,
             "goal": "Explain an API and its database access", "criterion_skills": ["REST", "SQL"]},
        ],
    },
    "senior_backend": {
        "level": "senior", "skills": ["Java", "Kafka", "SQL"],
        "stages": [
            {"id": "project_deep_dive", "min_turns": 2, "max_turns": 5,
             "goal": "Explore a real project, bottleneck, solution and trade-off",
             "probing_style": "challenge_assumptions",
             "exit_criteria": "A bottleneck, chosen solution and its trade-off are explained."},
            {"id": "system_design", "min_turns": 3, "max_turns": 6,
             "goal": "Design a job-related scalable service", "probing_style": "constraint_escalation",
             "exit_criteria": "Data model, scaling strategy and failure handling are explained."},
        ],
    },
}

# Each tuple describes levels 1..5 for one skill, not a global hiring score.
ANCHORS = {
    "junior": {
        "java": ("Confuses class and object in a concrete example", "Identifies an object but incorrectly describes its state", "Explains class, instance and fields correctly", "Explains encapsulation with a concrete example", "Explains an appropriate object model and a relevant limitation"),
        "exceptions": ("Claims exceptions never affect control flow", "Recognizes failure but proposes an invalid handling approach", "Explains try/catch and a relevant recovery", "Explains appropriate handling and resource cleanup", "Explains propagation, cleanup and a relevant test"),
        "rest": ("Confuses a request with its response in a concrete explanation", "Describes a route but gives an incorrect handling sequence", "Explains controller, processing and response", "Explains input validation and client error handling", "Explains request flow, errors and a relevant API test"),
        "sql": ("Gives a concretely incorrect query interpretation", "Recognizes tables but incorrectly describes filtering or joins", "Explains a correct query and result", "Explains a join or transaction with a valid example", "Explains a correct query, edge case and verification"),
    },
    "senior": {
        "java": ("Proposes a demonstrably unsafe concurrency approach", "Explains a mechanism but misidentifies a relevant failure", "Explains a valid implementation and its constraints", "Compares valid approaches using workload evidence", "Explains trade-offs, failure modes, measurement and rollout"),
        "kafka": ("Makes a demonstrably incorrect delivery guarantee", "Describes messaging but proposes an unsafe failure response", "Explains partitions, consumers and a valid failure response", "Explains ordering, retries and idempotency trade-offs", "Connects throughput, delivery semantics, observability and recovery"),
        "sql": ("Proposes a demonstrably incorrect consistency solution", "Recognizes a bottleneck but proposes an invalid remedy", "Explains a valid schema or query plan with constraints", "Compares indexing, transactions or scaling alternatives", "Connects workload evidence, consistency, failures and rollout"),
    },
}


def rubric_for(skill, level):
    anchors = ANCHORS.get(level, {}).get(skill.casefold())
    if anchors is None:
        anchors = (f"A demonstrably incorrect explanation of {skill}",
                   f"A specific explanation with material errors about {skill}",
                   f"A correct explanation of {skill} at {level} level",
                   f"A correct application of {skill} with reasoning",
                   f"A correct application of {skill}, constraints and verification")
    return {str(i): text for i, text in enumerate(anchors, 1)}
