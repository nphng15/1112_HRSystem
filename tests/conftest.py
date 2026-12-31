import pytest

from backend.app import auth
from backend.app.agents.evaluator import EvaluatorAgent


def pytest_configure(config):
    config.addinivalue_line("markers", "real_auth: dùng đăng nhập thật thay cho admin giả")
    config.addinivalue_line("markers", "real_evaluator: dùng Evaluator thật thay cho điểm giả")


@pytest.fixture(autouse=True)
def signed_in(request, monkeypatch):
    """Test không nói về phân quyền thì chạy như đã đăng nhập bằng admin."""
    if not request.node.get_closest_marker("real_auth"):
        monkeypatch.setattr(auth, "user_for", lambda token: {
            "user_id": "test", "username": "test", "role": "admin"})


@pytest.fixture(autouse=True)
def fake_scores(request, monkeypatch):
    """Test chạy không có LLM: điểm giả cố định, trừ các test nói về chính Evaluator."""
    if not request.node.get_closest_marker("real_evaluator"):
        def score(self, question, answer, *args, **kwargs):
            value = 0.0 if not answer.strip() or "don't know" in answer.lower() else 0.75
            return {**dict.fromkeys(("relevance", "completeness", "coherence", "accuracy"), value),
                    "s_interview": value, "answer_status": "answered", "rationale": "test", "source": "llm"}
        monkeypatch.setattr(EvaluatorAgent, "score", score)
