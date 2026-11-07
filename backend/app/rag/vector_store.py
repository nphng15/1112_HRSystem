"""
Module: VectorStore — B3
Lưu trữ + truy vấn embedding CV trong Qdrant để cache & scale pool lớn.

Chế độ:
  - :memory:   — dev/test (mặc định khi QDRANT_URL không set)
  - remote     — Qdrant server (docker `qdrant/qdrant`) khi QDRANT_URL set

API:
    vs = VectorStore()                          # auto chọn memory/remote
    vs.upsert_resume(resume_id, vector, payload)
    vs.get_resume_vector(resume_id) -> np.array | None
    vs.search(query_vector, top_k, filter) -> [{resume_id, score, payload}]
    vs.count() -> int
    vs.clear()

Field `sbert_embedding_ref` trong resumes trỏ point id -> tái dùng cho GĐ6 cache.
"""

import os
import numpy as np
from typing import Optional, List, Dict, Any

COLLECTION = os.environ.get("HR_QDRANT_COLLECTION", "resumes")
# A1 — dim theo model hiện tại (bge-m3 = 1024, MiniLM = 384)
_EMBED_DIMS = {
    "BAAI/bge-m3": 1024,
    "all-MiniLM-L6-v2": 384,
    "paraphrase-multilingual-mpnet-base-v2": 768,
}
_DIM = _EMBED_DIMS.get(os.environ.get("HR_EMBED_MODEL", "BAAI/bge-m3"), 1024)


class VectorStore:
    def __init__(self, url: Optional[str] = None, api_key: Optional[str] = None):
        self.url = url or os.environ.get("QDRANT_URL", "")
        self.api_key = api_key or os.environ.get("QDRANT_API_KEY")
        self._client = None
        self._in_memory = not self.url

    # ------------------------------------------------------------------ load
    def _get(self):
        if self._client is not None:
            return self._client
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import Distance, VectorParams
            if self._in_memory:
                self._client = QdrantClient(":memory:")
            else:
                self._client = QdrantClient(url=self.url, api_key=self.api_key)
            # ensure collection
            if not self._client.collection_exists(COLLECTION):
                self._client.create_collection(
                    COLLECTION,
                    vectors_config=VectorParams(size=_DIM, distance=Distance.COSINE))
            return self._client
        except Exception:
            return None

    @property
    def backend(self) -> str:
        return "memory" if self._in_memory else f"qdrant:{self.url}"

    def available(self) -> bool:
        return self._get() is not None

    # --------------------------------------------------------------- upsert
    def upsert_resume(self, resume_id: str, vector: np.ndarray,
                      payload: Optional[Dict[str, Any]] = None) -> bool:
        c = self._get()
        if not c:
            return False
        try:
            from qdrant_client.models import PointStruct
            point_id = abs(hash(resume_id)) % (10 ** 12)   # int id từ resume_id
            c.upsert(COLLECTION, [PointStruct(
                id=point_id, vector=np.asarray(vector, np.float32).tolist(),
                payload={**(payload or {}), "resume_id": resume_id})])
            return True
        except Exception:
            return False

    def upsert_many(self, items: List[Dict[str, Any]]) -> int:
        """items: [{resume_id, vector, payload}] -> số điểm upsert thành công."""
        c = self._get()
        if not c:
            return 0
        try:
            from qdrant_client.models import PointStruct
            pts = [PointStruct(id=abs(hash(it["resume_id"])) % (10 ** 12),
                               vector=np.asarray(it["vector"], np.float32).tolist(),
                               payload={**(it.get("payload") or {}),
                                        "resume_id": it["resume_id"]})
                   for it in items]
            c.upsert(COLLECTION, pts)
            return len(pts)
        except Exception:
            return 0

    # ------------------------------------------------------------------ read
    def get_resume_vector(self, resume_id: str) -> Optional[np.ndarray]:
        c = self._get()
        if not c:
            return None
        try:
            point_id = abs(hash(resume_id)) % (10 ** 12)
            res = c.retrieve(COLLECTION, [point_id], with_vectors=True)
            if not res:
                return None
            return np.asarray(res[0].vector, np.float32)
        except Exception:
            return None

    def search(self, query_vector: np.ndarray, top_k: int = 10,
               filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Cosine search — trả [{resume_id, score, payload}]."""
        c = self._get()
        if not c:
            return []
        try:
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            qfilter = None
            if filters:
                qfilter = Filter(must=[
                    FieldCondition(key=k, match=MatchValue(value=v))
                    for k, v in filters.items()])
            # qdrant-client >=1.10 đổi search -> query_points; hỗ trợ cả 2
            if hasattr(c, "query_points"):
                res = c.query_points(
                    COLLECTION,
                    query=np.asarray(query_vector, np.float32).tolist(),
                    limit=top_k, query_filter=qfilter).points
            else:
                res = c.search(
                    COLLECTION,
                    query_vector=np.asarray(query_vector, np.float32).tolist(),
                    limit=top_k, query_filter=qfilter)
            return [{"resume_id": r.payload.get("resume_id"),
                     "score": float(r.score), "payload": r.payload}
                    for r in res]
        except Exception:
            return []

    # ------------------------------------------------------------------ util
    def count(self) -> int:
        c = self._get()
        if not c:
            return 0
        try:
            return c.count(COLLECTION).count
        except Exception:
            return 0

    def clear(self) -> bool:
        c = self._get()
        if not c:
            return False
        try:
            c.delete_collection(COLLECTION)
            self._client = None       # force recreate lần sau
            return True
        except Exception:
            return False


# singleton dùng chung (lazy)
_store: Optional[VectorStore] = None


def get_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store


if __name__ == "__main__":
    vs = VectorStore()
    print("backend:", vs.backend, "| available:", vs.available())
    vs.upsert_resume("cv1", np.random.rand(_DIM).astype(np.float32),
                     {"name": "Alice"})
    vs.upsert_resume("cv2", np.random.rand(_DIM).astype(np.float32))
    print("count:", vs.count())
    hits = vs.search(np.random.rand(_DIM).astype(np.float32), top_k=2)
    print("search:", [(h["resume_id"], round(h["score"], 3)) for h in hits])
