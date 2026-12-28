"""Test cho ConfitEncoder, dùng văn bản giả. Phần cần mô hình tự bỏ qua nếu chưa đặt HR_CONFIT_MODEL.
Chạy: python -m pytest tests/test_confit_encoder.py"""
import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pytest
from backend.app.rag.confit_encoder import ConfitEncoder, build_job_text, format_cv, format_jd

need_model = pytest.mark.skipif(not os.environ.get("HR_CONFIT_MODEL"), reason="chưa đặt HR_CONFIT_MODEL")


def test_input_format_matches_training():
    assert format_cv("Python developer \n") == "Resume Content: section text_resume:\nPython developer"
    assert format_jd("Backend role") == "Job Information: section text_job:\nBackend role"
    assert build_job_text("JD", "CV") == "JD\n[An Example Resume]\nCV"
    assert format_cv("uses {braces}").endswith("uses {braces}")


def test_config_errors(monkeypatch):
    monkeypatch.delenv("HR_CONFIT_MODEL", raising=False)
    monkeypatch.delenv("HR_CONFIT_REVISION", raising=False)
    with pytest.raises(RuntimeError, match="HR_CONFIT_MODEL"):
        ConfitEncoder().load()
    for rev in (None, "main"):  # repo id mà không ghim commit thì từ chối
        with pytest.raises(RuntimeError, match="HR_CONFIT_REVISION"):
            ConfitEncoder("someone/some-model", rev).load()


@pytest.mark.parametrize("bad", ["", "  \n", None, ["ok", ""]])
def test_empty_text_is_rejected(bad):
    with pytest.raises((ValueError, TypeError)):
        ConfitEncoder("someone/some-model").encode_cv(bad)


@need_model
def test_encode_shape_norm_order_and_batching():
    e = ConfitEncoder()
    cvs = ["Python data engineer. SQL, Airflow, ETL pipelines. " * 6, "Head chef. Menu planning and kitchen staff."]
    one, two = e.encode_cv(cvs, batch_size=1), e.encode_cv(cvs, batch_size=2)
    assert one.shape == (2, 768) and one.dtype == np.float32
    assert np.allclose(np.linalg.norm(one, axis=1), 1, atol=1e-5)
    assert np.abs(one - two).max() < 1e-5            # padding không đổi kết quả
    jd = e.encode_jd("Data engineer: Python, SQL, Airflow and ETL experience required.")
    assert jd.shape == (768,) and one[0] @ jd > one[1] @ jd
