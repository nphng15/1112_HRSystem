"""Test ConfitRanker và cách nối vào API, dùng encoder giả nên không cần tải mô hình.
Chạy: python -m pytest tests/test_confit_ranker.py"""
import os
import sqlite3
import sys
import time

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest

from backend.app import db as dbx
from backend.app.rag.confit_ranker import ConfitRanker, format_job, hyre_prompt
from backend.app.rag.confit_store import ConfitStore

RESUME = "Data engineer resume. " * 20


class FakeEncoder:
    """Vector 2 chiều: [có 'spark', còn lại], đủ để biết thứ tự đúng."""
    model_id, revision, _model = "someone/model", "a" * 40, None

    def __init__(self):
        self.cv, self.jd = [], []

    def revision_pinned(self):
        return True

    def _vec(self, t):
        v = np.array([1.0, 0.0] if "spark" in t.lower() else [-0.6, 0.8], dtype=np.float32)
        return v

    def encode_cv(self, t):
        self.cv.append(t)
        return self._vec(t)

    def encode_jd(self, t):
        self.jd.append(t)
        return self._vec(t)


class FakeLLM:
    provider, model = "fake", "m1"

    def __init__(self, answer=RESUME):
        self.answer, self.calls = answer, []

    def chat(self, system, user, temperature=None, max_tokens=None):
        self.calls.append((user, temperature, max_tokens))
        return self.answer


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    monkeypatch.setenv("HR_DB_PATH", str(path))
    conn = sqlite3.connect(path)
    conn.executescript(open(os.path.join("backend", "app", "db", "schema.sql"), encoding="utf-8").read())
    conn.commit()
    conn.close()
    with dbx.get_conn() as c:
        job = dbx.create_job(c, "Data Engineer", "Spark pipelines")
        ids = [dbx.create_resume(c, dbx.create_candidate(c), anonymized_text=t) for t in ("Chef", "Spark dev", " ")]
    return job, pd.DataFrame({"ID": ids, "T": ["Chef", "Spark dev", " "], "Category": ["a", "b", "c"]})


def test_ranks_scores_and_skips_empty_cv(db):
    job, df = db
    out = ConfitRanker(FakeEncoder()).rank_candidates(df, "Spark role", text_column="T", top_k=10)
    assert [r["resume_id"] for r in out] == [df["ID"][1], df["ID"][0]] and [r["rank"] for r in out] == [1, 2]
    assert [r["s_cv"] for r in out] == [1.0, 0.0]           # cosine -0.6 bị chặn về 0
    assert out[0]["model_version"] == "confit-v2@aaaaaaaa+nohyre"
    assert len(ConfitRanker(FakeEncoder()).rank_candidates(df, "Spark role", text_column="T", top_k=1)) == 1
    assert ConfitRanker(FakeEncoder()).rank_candidates(df, "  ", text_column="T") == []


def test_hyre_is_appended_to_jd_and_everything_is_cached(db):
    job, df = db
    enc, llm = FakeEncoder(), FakeLLM()
    r = ConfitRanker(enc, ConfitStore())
    kw = dict(text_column="T", job_id=job, llm=llm)
    first = r.rank_candidates(df, "Spark role", **kw)
    assert enc.jd == ["Spark role\n[An Example Resume]\n" + RESUME]
    assert first[0]["model_version"].endswith("+hyre")
    assert llm.calls[0][1] == 0.0 and "Spark role" in llm.calls[0][0]
    assert r.rank_candidates(df, "Spark role", **kw) == first
    assert len(llm.calls) == 1 and len(enc.cv) == 2          # lần hai không gọi lại LLM, không mã hóa lại CV
    df.loc[0, "T"] = "Chef, edited"
    r.rank_candidates(df, "Spark role v2", **kw)
    assert len(llm.calls) == 2 and enc.cv[2:] == ["Chef, edited"]   # nguồn đổi thì tính lại đúng phần đó


def test_llm_failure_falls_back_and_is_not_cached(db):
    job, df = db
    r, llm = ConfitRanker(FakeEncoder(), ConfitStore()), FakeLLM("")
    kw = dict(text_column="T", job_id=job, llm=llm)
    assert r.rank_candidates(df, "Spark role", **kw)[0]["model_version"].endswith("+nohyre")
    llm.answer = RESUME
    assert r.rank_candidates(df, "Spark role", **kw)[0]["model_version"].endswith("+hyre")


def test_cache_is_deleted_with_its_source(db):
    job, df = db
    ConfitRanker(FakeEncoder(), ConfitStore()).rank_candidates(df, "Spark role", text_column="T", job_id=job, llm=FakeLLM())
    count = lambda c, t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    with dbx.get_conn() as c:
        assert (count(c, "confit_cv_vectors"), count(c, "confit_hyre")) == (2, 1)
        dbx.clear_database(c)
        assert (count(c, "confit_cv_vectors"), count(c, "confit_hyre")) == (0, 0)


def test_job_text_follows_training_layout():
    assert format_job("QA", "Test apps", "SQL") == "Job Title: QA\n\nRequired Skills:\nSQL\n\nJob Description:\nTest apps"
    assert "Required Skills" not in format_job("QA", "Test apps", " ")
    assert hyre_prompt("TARGET").endswith("[The start of the target job]\nTARGET\n[The end of the target job]")


def test_screening_api_with_confit(db, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import main as m
    enc, llm = FakeEncoder(), FakeLLM()
    monkeypatch.setattr(m, "_confit", ConfitRanker(enc, ConfitStore()))
    monkeypatch.setattr(m, "_llm", llm)
    with TestClient(m.app) as c:
        job = c.post("/api/v1/jobs", json={"title": "Data Engineer", "description": "Build pipelines",
                                           "required_skills": "Spark"}).json()["job_id"]
        for i, text in enumerate(("Head chef, menu planning", "Spark developer")):
            r = c.post("/api/v1/resumes", files={"file": ("cv.txt", text, "text/plain")},
                       data={"full_name": "A B", "email": f"c{i}@x.com", "job_id": job})
            assert r.status_code == 201, r.text
        run = c.post(f"/api/v1/screening/top-k/{job}", json={"top_k": 50, "ranker": "confit-v2"}).json()["run_id"]
        for _ in range(100):
            st = c.get(f"/api/v1/screening/run/{run}").json()
            if st["status"] in ("done", "error"):
                break
            time.sleep(0.05)
        assert st["status"] == "done", st
        rows = c.get(f"/api/v1/screening/{job}").json()["results"]
    assert [r["rank"] for r in rows] == [1, 2] and rows[0]["s_cv_final"] == 1.0
    assert {r["ranker_name"] for r in rows} == {"confit-v2"} and rows[0]["s_cv_sbert"] is None
    assert rows[0]["model_version"] == "confit-v2@aaaaaaaa+hyre"
    assert enc.jd[0].startswith("Job Title: Data Engineer\n\nRequired Skills:\nSpark\n\nJob Description:\nBuild pipelines")
