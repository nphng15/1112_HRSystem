"""Hai mô hình không được nạp cùng lúc: transformers sẽ làm hỏng cả tiến trình (tensor meta)."""
import sys
import threading
import time
import types

from backend.app.rag.embedder import Embedder
from backend.app.rag.fsegnn_pjf_ranker import FSEGNNPJFRanker
from backend.app.rag.neural_ranker import NeuralRanker


def test_model_loads_never_overlap(monkeypatch):
    active, most, built = 0, 0, 0
    guard = threading.Lock()

    class Slow:
        def __init__(self, *args, **kwargs):
            nonlocal active, most, built
            with guard:
                active, built = active + 1, built + 1
                most = max(most, active)
            time.sleep(.05)
            with guard:
                active -= 1

    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=Slow))
    embedder = Embedder()
    loaders = [embedder._load_sbert, embedder._load_sbert,
               NeuralRanker(device="cpu")._load_bi, FSEGNNPJFRanker(device="cpu")._load_bi]
    threads = [threading.Thread(target=load) for load in loaders]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert most == 1
    assert built == 3  # hai yêu cầu cùng lúc dùng chung một SBERT
