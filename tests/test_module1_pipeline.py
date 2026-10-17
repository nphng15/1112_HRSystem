"""Smoke test các module Phase 2: file_parser, embedder (fallback ok), greedy, keyword.
Chạy: python -m pytest tests/test_module1_pipeline.py"""
import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd
from backend.app.parser.file_parser import detect_format, extract_text
from backend.app.rag.embedder import Embedder
from backend.app.rag.greedy_matching import GreedyMatcher
from backend.app.rag.keyword_baseline import KeywordBaselineMatcher


def test_detect_format():
    assert detect_format("a.pdf") == "pdf"
    assert detect_format("b.docx") == "docx"
    assert detect_format("c.txt") == "txt"
    assert detect_format("x.xyz") is None


def test_extract_txt(tmp_path):
    f = tmp_path / "cv.txt"
    f.write_text("Data Scientist with Python and SQL", encoding="utf-8")
    assert "Data Scientist" in extract_text(str(f))


def test_extract_docx(tmp_path):
    from docx import Document
    f = tmp_path / "cv.docx"
    d = Document(); d.add_paragraph("Python developer, ML experience"); d.save(str(f))
    assert "Python developer" in extract_text(str(f))


def test_embedder_fallback_encode():
    e = Embedder(prefer_sbert=False)   # ép fallback hashing để test không phụ thuộc model
    v = e.encode(["data scientist python", "machine learning engineer"])
    assert v.shape[0] == 2 and v.shape[1] == 384
    assert e.backend == "hashing"
    sim = e.cosine(e.encode("data scientist"), e.encode("data scientist"))
    assert abs(sim - 1.0) < 1e-4


def test_keyword_matcher():
    df = pd.DataFrame({
        "ID": [1, 2],
        "Category": ["IT", "CHEF"],
        "Resume_str": ["Python developer with SQL and machine learning",
                        "Cook specialized in french cuisine and baking"],
    })
    m = KeywordBaselineMatcher()
    res = m.rank_candidates(df, job_skills="Python, SQL, Machine Learning", top_k=2)
    assert res[0]["resume_id"] == "1"           # IT khớp keyword hơn chef
    assert res[0]["keyword_score"] > res[1]["keyword_score"]


def test_greedy_matching_logic():
    """Greedy phải nhận diện kỹ năng tương đương (transferable) và coverage trong [0,1]."""
    gm = GreedyMatcher(embedder=Embedder(prefer_sbert=False), match_threshold=0.0)
    # dùng cùng token để fallback hashing cho similarity cao
    cov, pairs = gm.greedy_match(
        cv_skills=["python", "sql", "machine learning"],
        jd_skills=["python", "sql", "machine learning"],
    )
    assert cov > 0 and len(pairs) == 3
    # one-to-one: mỗi bên chỉ ghép 1 lần
    assert len(set(p["jd_skill"] for p in pairs)) == len(pairs)
    assert len(set(p["cv_skill"] for p in pairs)) == len(pairs)


def test_greedy_rank_candidates():
    df = pd.DataFrame({
        "ID": [10, 11],
        "Category": ["INFORMATION-TECHNOLOGY", "CHEF"],
        "Resume_str": ["Experienced python sql machine learning engineer",
                        "professional chef cooking kitchen cuisine"],
    })
    gm = GreedyMatcher(embedder=Embedder(prefer_sbert=False), match_threshold=0.0)
    res = gm.rank_candidates(df, "Need python sql engineer",
                              job_skills="python, sql, machine learning", top_k=2)
    assert res[0]["resume_id"] == "10"
    assert res[0]["matched_skills"]
