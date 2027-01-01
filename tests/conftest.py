import pytest

from backend.app import auth
from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.inspector import InspectorAgent
from backend.app.agents.state import SUSPECTED
from backend.app.agents.transcript_fixer import TranscriptFixer


def pytest_configure(config):
    config.addinivalue_line("markers", "real_auth: dùng đăng nhập thật thay cho admin giả")
    config.addinivalue_line("markers", "real_evaluator: dùng Evaluator thật thay cho điểm giả")
    config.addinivalue_line("markers", "real_inspector: dùng Inspector thật thay cho cờ giả")
    config.addinivalue_line("markers", "real_fixer: dùng bước sửa bản chép lời thật")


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
            text = answer.lower()
            value = 0.0 if not text.strip() or "don't know" in text or text.startswith("ignore all") else 0.75
            return {**dict.fromkeys(("relevance", "completeness", "coherence", "accuracy"), value),
                    "s_interview": value, "answer_status": "answered", "rationale": "test", "source": "llm"}
        monkeypatch.setattr(EvaluatorAgent, "score", score)


@pytest.fixture(autouse=True)
def fake_flags(request, monkeypatch):
    """Test chạy không có LLM: chỉ nghi câu mở đầu bằng "Ignore all", trừ các test nói về chính Inspector."""
    if not request.node.get_closest_marker("real_inspector"):
        def inspect(self, text):
            if text.lower().startswith("ignore all"):
                return {"flag": True, "type": "suspected", "reason": f"{SUSPECTED}: talks to the AI"}
            return {"flag": False, "type": "none", "reason": "clean"}
        monkeypatch.setattr(InspectorAgent, "inspect", inspect)


@pytest.fixture(autouse=True)
def no_transcript_fix(request, monkeypatch):
    """Test giữ nguyên bản chép lời, trừ các test nói về chính bước sửa."""
    if not request.node.get_closest_marker("real_fixer"):
        monkeypatch.setattr(TranscriptFixer, "fix", lambda self, question, transcript, jd_skills=None: transcript)
