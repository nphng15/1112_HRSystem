"""Test độ đo máy-người và phần chạy của eval/run_eval_interview.py, dùng dữ liệu và LLM giả."""
import json
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import cohen_kappa_score

from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.llm import LLM
from eval import run_eval_interview as ev
from eval.metrics import cluster_bootstrap_ci, mean_absolute_error, mean_bias, quadratic_weighted_kappa, to_levels

pytestmark = pytest.mark.real_evaluator

REPLY = json.dumps({"answer_status": "answered", "evidence_quote": "", "rationale": "r",
                    "relevance": 1, "completeness": 1, "coherence": 1, "accuracy": 1})


# ---------------------------------------------------------------- độ đo
def test_mae_and_bias():
    assert mean_absolute_error([0.0, 1.0], [0.5, 0.5]) == 0.5
    assert mean_bias([0.0, 1.0], [0.5, 0.5]) == 0.0
    assert mean_bias([1.0, 1.0], [0.5, 0.7]) == pytest.approx(-0.4)   # máy chặt tay hơn -> âm


def test_levels_round_half_up():
    assert to_levels([0, 0.1, 0.3, 0.5, 0.7, 0.9, 1]).tolist() == [0, 1, 2, 3, 4, 5, 5]
    assert to_levels([0.0999, 0.675, 0.35]).tolist() == [0, 3, 2]


def test_qwk_matches_sklearn_with_fixed_labels():
    rng = np.random.default_rng(0)
    for _ in range(20):
        a = rng.integers(2, 6, 40)               # không có mức 0, 1: nhãn vẫn cố định 0..5
        b = np.clip(a + rng.integers(-2, 2, 40), 0, 5)
        assert quadratic_weighted_kappa(a, b) == pytest.approx(
            cohen_kappa_score(a, b, weights="quadratic", labels=list(range(6))))
    assert quadratic_weighted_kappa([0, 5, 3], [0, 5, 3]) == 1
    assert quadratic_weighted_kappa([0, 5], [5, 0]) == -1
    assert quadratic_weighted_kappa([1, 3, 5], [4, 4, 4]) == 0
    assert np.isnan(quadratic_weighted_kappa([5, 5], [5, 5]))


def test_cluster_bootstrap_resamples_whole_groups():
    groups, x = ["a"] * 50 + ["b"] * 50, np.array([0.0] * 50 + [1.0] * 50)
    seen = set()
    lo, hi = cluster_bootstrap_ci(groups, lambda i: seen.add(round(x[i].mean(), 3)) or x[i].mean(), 300, 1)
    assert seen == {0.0, 0.5, 1.0} and (lo, hi) == (0.0, 1.0)   # bootstrap theo dòng sẽ ra khoảng 0,4-0,6
    again = cluster_bootstrap_ci(groups, lambda i: x[i].mean(), 300, 1)
    assert again.tolist() == [0.0, 1.0]
    assert cluster_bootstrap_ci(groups, lambda i: [x[i].mean(), np.nan if i[0] else 2.0], 50, 1).shape == (2, 2)


# ---------------------------------------------------------------- dữ liệu
def raw(**change):
    d = {"id": ["E01.Q01.A00", "E01.Q01.A01", "E11.Q01.A00"], "question": ["q1", "q1", "q2"], "instructor_answer": ["k"] * 3,
         "student_answer": ["a", "b", "c"], "score_grader_1": [5.0, 2.0, 7.5], "score_grader_2": [4.0, 3.0, 3.0],
         "score_avg": [4.5, 2.5, 3.0]}
    return pd.DataFrame({**d, **change})


def test_exams_graded_out_of_ten_are_rescaled(tmp_path):
    raw().to_pickle(tmp_path / "d")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(pd, "read_parquet", pd.read_pickle)
        d = ev.load_data(tmp_path / "d")
        assert d["human"].tolist() == pytest.approx([0.9, 0.5, 0.6])
        assert d["grader_1"].tolist() == pytest.approx([1.0, 0.4, 0.75]) and d["grader_2"].tolist() == pytest.approx([0.8, 0.6, 0.3])
        raw(score_grader_1=[9.0, 2.0, 7.5]).to_pickle(tmp_path / "bad")
        with pytest.raises(ValueError, match="ngoài thang"):
            ev.load_data(tmp_path / "bad")
        raw(score_avg=[1.0, 2.5, 3.0]).to_pickle(tmp_path / "bad")
        with pytest.raises(ValueError, match="không khớp"):
            ev.load_data(tmp_path / "bad")


# ---------------------------------------------------------------- chạy, chạy tiếp, lỗi
def frame(n=4):
    return pd.DataFrame({"id": [f"i{k}" for k in range(n)], "question": [f"q{k % 2}" for k in range(n)],
                         "instructor_answer": [f"key{k}" for k in range(n)], "student_answer": [f"answer {k}" for k in range(n)]})


def agent(chat):
    llm = LLM(provider="ollama")
    llm.available, llm.chat = lambda: True, chat
    return EvaluatorAgent(llm=llm)


def test_resume_after_interruption_and_config_input(tmp_path):
    path, calls = str(tmp_path / "r.jsonl"), []

    def chat(system, user, **k):
        calls.append(json.loads(user))
        return REPLY
    ev.run_config(agent(chat), frame(), "main", "K", path)
    assert len(calls) == 4 and all("reference_answer" not in c and c["jd_skills"] == [] and c["seniority"] == "mid" for c in calls)
    lines = open(path, encoding="utf-8").read().splitlines()
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines[:2]) + "\n" + lines[2][:20])   # tắt máy khi đang ghi câu 3
    calls.clear()
    rows = ev.run_config(agent(chat), frame(), "main", "K", path)
    assert [c["answer"] for c in calls] == ["answer 2", "answer 3"] and len(rows) == 4
    assert ev.load_rows(path, "khóa khác") == {}
    calls.clear()
    ev.run_config(agent(chat), frame(1), "reference", "R", str(tmp_path / "ref.jsonl"))
    assert calls[0]["reference_answer"] == "key0"


def test_ungradable_answer_is_counted_not_zeroed(tmp_path):
    chat = lambda system, user, **k: "OK" if user == "ping" else ("không phải JSON" if "answer 1" in user else REPLY)
    rows = ev.run_config(agent(chat), frame(), "main", "K", str(tmp_path / "r.jsonl"))
    assert rows["i1"]["score"] is None and rows["i1"]["source"] == "unavailable" and rows["i0"]["score"] == 1.0


def test_stops_when_llm_is_gone(tmp_path):
    path = str(tmp_path / "r.jsonl")
    with pytest.raises(SystemExit, match="Mất kết nối"):
        ev.run_config(agent(lambda *a, **k: ""), frame(), "main", "K", path)
    assert ev.load_rows(path, "K") == {}   # không ghi câu nào là "không chấm được"
    offline = agent(lambda *a, **k: "")
    offline.llm.available = lambda: False
    with pytest.raises(SystemExit, match="Mất kết nối"):
        ev.run_config(offline, frame(), "main", "K", path)


def test_key_changes_with_model_prompt_and_config(monkeypatch):
    base = ev.run_key({"model": "a"}, "main", "d")
    others = [ev.run_key({"model": "b"}, "main", "d"), ev.run_key({"model": "a"}, "reference", "d"), ev.run_key({"model": "a"}, "main", "e")]
    monkeypatch.setattr(ev.evaluator_module, "EVALUATOR_PROMPT", "x")
    others.append(ev.run_key({"model": "a"}, "main", "d"))
    assert len({base, *others}) == 5


# ---------------------------------------------------------------- tổng hợp
def test_summary_and_report():
    n = 40
    human = np.tile([0.2, 0.6, 0.8, 1.0], 10)
    df = pd.DataFrame({"id": [f"i{k}" for k in range(n)], "question": [f"q{k // 8}" for k in range(n)], "instructor_answer": "k | x",
                       "student_answer": ["w " * (k % 7 + 1) for k in range(n)], "human": human, "grader_1": human, "grader_2": human - 0.1})
    systems = {"main": human - 0.2, "reference": human, "rule": 1 - human}
    res = ev.summarize(df, systems)
    assert res["main"]["spearman"]["point"] == 1 and res["main"]["mae"]["point"] == pytest.approx(0.2)
    assert res["main"]["bias"]["point"] == pytest.approx(-0.2) and res["reference"]["qwk"]["point"] == 1
    assert res["human_human"]["mae"]["point"] == pytest.approx(0.1)
    assert res["main - rule"]["spearman"]["point"] == 2 and "spearman" not in res["median"] and set(res["length"]) == {"spearman"}
    rows = {c: {i: {"status": "answered", "rationale": "why", **{k: 0.5 for k in ev.CRITERIA}} for i in df["id"]} for c in ev.CONFIGS}
    meta = {"model": {"model": "m", "provider": "p", "quantization": "q", "digest": "d" * 20}, "commit": "c" * 40, "prompt_sha": "s" * 64,
            "n_sample": n, "n_total": n, "errors": {"main": 0, "reference": 1}, "sec": {"main": 1.0, "reference": 1.0}, "command": "cmd"}
    text = ev.report(df, rows, systems, res, meta)
    assert text.count("Lý do của máy") == 10 and "reference 1 (không gán 0 điểm" in text and "k \\| x" in text


def test_git_commit_is_a_hash():
    assert len(ev.git_commit()) == 40
