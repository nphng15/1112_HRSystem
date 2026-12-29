"""Test hotswap API cho CV Matching / Screening Ranker (/api/v1/ranker/config)."""
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.app import main as app_main


client = TestClient(app_main.app)


def test_default_confit():
    assert app_main.RankerConfigIn().ranker == "confit-v2"
    if not os.environ.get("HR_RANKER"):
        assert client.get("/api/v1/ranker/config").json()["ranker"] == "confit-v2"


def test_get_and_hotswap_ranker_config():
    orig_ranker = app_main._ACTIVE_RANKER
    orig_ce_path = app_main._neural.ce_path
    try:
        r0 = client.get("/api/v1/ranker/config")
        assert r0.status_code == 200
        data0 = r0.json()
        assert data0["ranker"] in ("greedy", "neural", "fsegnn-pjf", "confit-v2")
        ids = {rk["id"] for rk in data0["rankers"]}
        assert ids == {"greedy", "neural", "fsegnn-pjf", "confit-v2"}

        # Hotswap sang neural
        r1 = client.post("/api/v1/ranker/config", json={"ranker": "neural"})
        assert r1.status_code == 200
        assert r1.json()["ranker"] == "neural"
        assert app_main._ACTIVE_RANKER == "neural"

        # Hotswap sang confit-v2: chi doi cau hinh, chua nap model
        rc = client.post("/api/v1/ranker/config", json={"ranker": "confit-v2"})
        assert rc.status_code == 200 and rc.json()["ranker"] == "confit-v2"
        assert not app_main._confit.loaded

        # Hotswap ve greedy
        r2 = client.post("/api/v1/ranker/config", json={"ranker": "greedy"})
        assert r2.status_code == 200
        assert r2.json()["ranker"] == "greedy"
        assert app_main._ACTIVE_RANKER == "greedy"

        # Health endpoint phan anh active ranker
        rh = client.get("/health")
        assert rh.status_code == 200
        assert rh.json()["ranker"] == "greedy"

        # Ranker khong hop le -> 400
        r_bad = client.post("/api/v1/ranker/config", json={"ranker": "invalid-model"})
        assert r_bad.status_code == 400
    finally:
        app_main._ACTIVE_RANKER = orig_ranker
        app_main._neural = app_main.NeuralRanker(ce_path=orig_ce_path)
