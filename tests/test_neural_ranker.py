"""Test nhỏ cho NeuralRanker: 1 JD, 3 CV giả. Tự bỏ qua nếu chưa có mô hình Cross-Encoder.
Chạy: python -m pytest tests/test_neural_ranker.py"""
import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd
import pytest
from backend.app.rag.neural_ranker import NeuralRanker, cv_chunks, jd_chunks

CE = os.environ.get("NEURAL_CE_PATH")
need_model = pytest.mark.skipif(not (CE and os.path.isdir(CE)), reason="chưa có mô hình: đặt NEURAL_CE_PATH")

JD = "We need a Python data engineer with SQL, Airflow and ETL pipeline experience."
CVS = pd.DataFrame({
    "ID": ["a", "b", "c"],
    "Category": ["IT", "IT", "CHEF"],
    "Resume_str": [
        "Summary\nData engineer.\nSkills\nPython, SQL, Airflow, ETL.\nExperience\nBuilt ETL pipelines in Python.",
        "Summary\nWeb designer.\nSkills\nPhotoshop, CSS.\nExperience\nDesigned landing pages.",
        "Summary\nHead chef.\nExperience\nManaged a restaurant kitchen and menu.",
    ],
})


def test_chunking_does_not_need_model():
    assert cv_chunks(CVS.Resume_str[0]) and jd_chunks(JD)
    assert all(len(c.split()) <= 200 for c in cv_chunks("word " * 450))


@need_model
def test_rank_candidates_shape_and_order():
    res = NeuralRanker().rank_candidates(CVS, JD, top_k=10)
    assert [r["rank"] for r in res] == [1, 2, 3]
    for k in ("resume_id", "category", "s_cv", "doc_sim", "skill_coverage", "matched_skills", "ce_score", "stage", "n_chunks"):
        assert k in res[0]
    assert all(0.0 <= r["s_cv"] <= 1.0 and r["stage"] == "ce" for r in res)
    assert res[0]["resume_id"] == "a"   # CV khớp nhất phải đứng đầu


@need_model
def test_stage1_appends_rest_at_end():
    r = NeuralRanker(top_k_stage1=2).rank_candidates(CVS, JD, top_k=10)
    assert [x["stage"] for x in r] == ["ce", "ce", "bi"] and r[2]["s_cv"] is None and r[2]["doc_sim"] is not None
    assert len(NeuralRanker(top_k_stage1=2).rank_candidates(CVS, JD, top_k=2)) == 2
