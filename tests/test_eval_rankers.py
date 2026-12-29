"""Test phần tính metric và chạy tiếp của eval/run_eval_rankers.py, dùng dữ liệu giả."""
import json
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pytest

from eval import run_eval_rankers as ev

CVS = [f"c{i}" for i in range(12)]
DATA = {"cv": {c: f"text {c}" for c in CVS}, "pool": {"j1": CVS, "j2": CVS}, "pos": {"j1": {"c0"}, "j2": {"c1"}},
        "pairs": {"j1": {"c0": "pos", "c2": "easy", "c3": "hard"}, "j2": {"c1": "pos", "c4": "easy"}}}


def fake(order):
    def rank(df, j, k):
        ids = [c for c in order[j] if c in set(df["ID"])]
        return [{"resume_id": c, "s_cv": 1 - i / 20} for i, c in enumerate(ids)][:k]
    return rank


def test_metrics_and_resume(tmp_path):
    order = {"j1": ["c3", "c0"] + CVS[1:3] + CVS[4:], "j2": CVS[2:] + ["c1", "c0"]}   # hạng 2 và hạng 11
    ev.run_model("m", fake(order), DATA, str(tmp_path))
    path = tmp_path / "m.jsonl"
    lines = path.read_text().splitlines()
    path.write_text(lines[0] + "\n" + lines[1][:30])          # mô phỏng tắt máy khi đang ghi
    with open(path, "a") as f:
        f.write("\n")
    ev.run_model("m", fake(order), DATA, str(tmp_path))
    rows = ev.load_rows(path)
    assert set(rows) == {"j1", "j2"}
    m = ev.summarize({"m": rows, "n": rows}, DATA)
    p = {k: v["point"] for k, v in m["models"]["m"].items()}
    assert p["mrr"] == pytest.approx((1 / 2 + 1 / 11) / 2)
    assert p["recall@10"] == 0.5 and p["ndcg@10"] == pytest.approx(1 / np.log2(3) / 2)
    assert p["win_hard"] == 0 and p["win_easy"] == 0.5
    assert m["differences"]["n - m"]["mrr"] == {"point": 0.0, "ci95": [0.0, 0.0]}


def test_incomplete_model_is_rejected():
    with pytest.raises(ValueError, match="mới chấm 0/2"):
        ev.summarize({"m": {}}, DATA)


def test_cv_order_does_not_depend_on_input_order():
    assert list(ev.frame(DATA, CVS, "j1")["ID"]) == list(ev.frame(DATA, CVS[::-1], "j1")["ID"]) != CVS


def test_memo_encode_keeps_order_and_shape():
    calls = []
    enc = ev.MemoEncode(lambda ts: calls.append(list(ts)) or np.array([[len(t)] for t in ts], float))
    assert enc(["aa", "b", "aa"]).tolist() == [[2], [1], [2]] and enc("b").tolist() == [1] and calls == [["aa", "b"]]


def test_jd_split():
    m = ev.JD_RE.match("Job Title: QA\nCompany: X\n\nRequired Skills:\nSQL, Git\n\nJob Description:\nTest it")
    assert (m["title"], m["skills"], m["desc"]) == ("QA", "SQL, Git", "Test it")
    assert ev.JD_RE.match("Job Title: QA\nCompany: X\n\nJob Description:\nTest it")["skills"] is None
