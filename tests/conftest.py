import pytest

from backend.app import auth


def pytest_configure(config):
    config.addinivalue_line("markers", "real_auth: dùng đăng nhập thật thay cho admin giả")


@pytest.fixture(autouse=True)
def signed_in(request, monkeypatch):
    """Test không nói về phân quyền thì chạy như đã đăng nhập bằng admin."""
    if not request.node.get_closest_marker("real_auth"):
        monkeypatch.setattr(auth, "user_for", lambda token: {
            "user_id": "test", "username": "test", "role": "admin"})