import os

import numpy as np
import pandas as pd
import pytest

from backend.app.rag.fsegnn_pjf_ranker import FSEGNNPJFRanker, tokenize


def test_tokenize_matches_training_notebook():
    assert tokenize("Python's ETL: 5-years!") == ["python's", "etl", "5", "years"]
    assert len(tokenize("word " * 500)) == 384


def test_adjacency_matches_training_notebook_all_position_policy():
    ids = [2, 3, 4, 5]
    adjacency = FSEGNNPJFRanker._adj(ids, {(2, 5): 1.25})

    assert adjacency[0, 3] == pytest.approx(1.25)
    assert adjacency[0, 1] == 0
    assert np.diag(adjacency).sum() == 0


def test_stage1_sends_only_top_30_to_fsegnn(monkeypatch):
    rows = pd.DataFrame({
        "ID": [str(index) for index in range(31)],
        "Category": ["IT"] * 31,
        "Resume_str": [f"Skills\nPython SQL candidate {index}" for index in range(31)],
    })
    ranker = FSEGNNPJFRanker(top_k_stage1=30)
    monkeypatch.setattr(ranker, "_stage1", lambda *_: np.arange(31, dtype=float))
    seen = []
    def fake_predict(texts, _jd):
        seen.extend(texts)
        return np.arange(len(texts), dtype=float) / 100
    monkeypatch.setattr(ranker, "_predict", fake_predict)

    out = ranker.rank_candidates(rows, "Python SQL role", top_k=30)

    assert len(seen) == len(out) == 30
    assert all("candidate 0" not in text for text in seen)
    assert any("candidate 30" in text for text in seen)
    assert all(item["stage"] == "fsegnn" and item["doc_sim"] is not None for item in out)


@pytest.mark.skipif(not os.environ.get("FSEGNN_PJF_MODEL_PATH"), reason="set FSEGNN_PJF_MODEL_PATH to run checkpoint test")
def test_rank_candidates_returns_fit_probabilities():
    rows = pd.DataFrame({"ID": ["a", "b"], "Category": ["IT", "OTHER"], "Resume_str": ["Python SQL ETL data pipelines", "restaurant chef menu"]})
    out = FSEGNNPJFRanker().rank_candidates(rows, "Data engineer with Python SQL ETL", top_k=2)
    assert [item["rank"] for item in out] == [1, 2]
    assert all(0 <= item["s_cv"] <= 1 and item["model"] == "fsegnn-pjf" for item in out)
    assert all(item["model_version"] == "fsegnn-pjf-fold-2-384-v1" for item in out)


@pytest.mark.skipif(not os.environ.get("FSEGNN_PJF_MODEL_PATH"), reason="set FSEGNN_PJF_MODEL_PATH to run checkpoint test")
def test_real_minilm_top_30_then_fsegnn_rerank():
    rows = pd.DataFrame({
        "ID": [str(index) for index in range(31)],
        "Category": ["IT"] * 31,
        "Resume_str": [f"Skills\nPython SQL ETL candidate {index}" for index in range(31)],
    })

    out = FSEGNNPJFRanker().rank_candidates(rows, "Data engineer with Python SQL ETL", top_k=30)

    assert len(out) == 30
    assert all(item["stage"] == "fsegnn" and item["doc_sim"] is not None for item in out)
    assert all(0 <= item["s_cv"] <= 1 for item in out)
