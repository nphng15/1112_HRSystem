import pytest


def test_threshold():
    from backend.app.inference.confidence import fuse
    assert fuse(1, 2) == 1.5
    assert fuse(0, 0) == 0
    assert fuse(3, 3) == 3
    with pytest.raises(ValueError):
        fuse(-1, 2)


def test_missing_assets(monkeypatch):
    from backend.app.inference.confidence import available
    monkeypatch.delenv("CONFIDENCE_DIR", raising=False)
    assert available() is False


def test_attention_matches_training():
    """E2 was trained and evaluated on T4 with grouped-query SDPA switched off."""
    from transformers.integrations import sdpa_attention
    from backend.app.inference.confidence import training_attention
    with training_attention():
        assert sdpa_attention.use_gqa_in_sdpa(None, None) is False


def test_model_can_use_its_own_python(monkeypatch):
    import sys
    from backend.app.inference import confidence
    monkeypatch.delenv("CONFIDENCE_PYTHON", raising=False)
    assert confidence.command("a.webm")[0] == sys.executable
    monkeypatch.setenv("CONFIDENCE_PYTHON", "/opt/e2/bin/python")
    assert confidence.command("a.webm") == [
        "/opt/e2/bin/python", "-m", "backend.app.inference.confidence", "a.webm"]
