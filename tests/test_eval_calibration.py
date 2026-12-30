"""Test phần hiệu chỉnh điểm (eval/run_eval_calibration.py) và công thức cũ dùng để so sánh."""
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest

from eval import run_eval_calibration as cal
from eval import run_eval_interview as ev


def test_calibration_matches_human_mean_and_sd():
    machine, human = np.array([0.2, 0.4, 0.6]), np.array([0.5, 0.6, 0.7])
    out = cal.apply_params(machine, cal.fit_params(machine, human))
    assert out == pytest.approx(human)
    assert cal.apply_params([0.0, 1.0], {"machine_mean": 0.5, "machine_sd": 0.1, "human_mean": 0.8, "human_sd": 0.2}).tolist() == [0.0, 1.0]


def test_cross_validation_never_uses_the_scored_question():
    questions = np.repeat([f"q{i}" for i in range(10)], 4)
    rng = np.random.default_rng(0)
    machine, human = rng.uniform(0.2, 0.6, 40), rng.uniform(0.5, 0.9, 40)
    before = cal.cross_validated(machine, human, questions)
    human[questions == "q3"] = 0.0   # đổi điểm người của q3 không được làm đổi điểm hiệu chỉnh của chính q3
    after = cal.cross_validated(machine, human, questions)
    assert after[questions == "q3"] == pytest.approx(before[questions == "q3"])
    assert not np.allclose(after[questions != "q3"], before[questions != "q3"])


def test_confirm_set_has_only_new_questions_and_answers(monkeypatch):
    data = pd.DataFrame({"id": [f"i{k}" for k in range(600)], "question": [f"q{k % 30}" for k in range(600)]})
    fit = data[data["question"].isin([f"q{k}" for k in range(20)])]
    monkeypatch.setattr(cal, "fit_set", lambda d: (fit, None))
    got = cal.confirm_set(data)
    assert len(got) and not set(got["question"]) & set(fit["question"])
    assert not set(got["id"]) & set(ev.sample(data, 200)["id"])


def test_old_formula_is_unchanged():
    s = {"accuracy": 0.75, "completeness": 0.75, "relevance": 1.0, "coherence": 1.0}
    assert ev.old_score(s, "answered") == 0.8375
    assert ev.old_score(s, "dont_know") == 0 and ev.old_score(s, "off_topic") == 0.2
    assert ev.old_score({**s, "accuracy": 0.25}, "answered") == 0.35
    assert ev.old_score({**s, "accuracy": None}, "uncertain") is None
