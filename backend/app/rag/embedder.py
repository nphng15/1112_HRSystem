"""
Module: Embedder
Description: Sinh vector nhúng (dense embeddings) cho Resume & Job Description phục vụ
đối sánh ngữ nghĩa (Module 1 - TASK-2.3).

Backend:
  - Ưu tiên: Sentence-BERT `all-MiniLM-L6-v2` qua `sentence-transformers` (lazy import —
    chỉ nạp model khi encode lần đầu để không chặn import module).
  - Fallback (offline / khi sentence-transformers lỗi): HashingVectorizer (scikit-learn)
    -> dense vector. KHÔNG phải embedding ngữ nghĩa — chỉ để pipeline/test chạy được;
    điểm số không dùng cho kết luận khoa học. Bật `Embedder._backend` để biết đang dùng gì.

API chính:
    emb = Embedder()                    # tự chọn backend
    v = emb.encode(["text a", "text b"])  # np.ndarray (n, dim), đã L2-normalize
    sim = emb.cosine(a, b)              # cosine similarity giữa 2 vector/ma trận
"""

import os
from typing import List, Union

import numpy as np

DEFAULT_MODEL = os.environ.get("HR_EMBED_MODEL", "all-MiniLM-L6-v2")


class Embedder:
    def __init__(self, model_name: str = DEFAULT_MODEL, prefer_sbert: bool = True):
        self.model_name = model_name
        self._model = None          # sentence-transformers model (lazy)
        self._backend = None        # 'sbert' | 'hashing'
        self._prefer_sbert = prefer_sbert
        # hashing fallback
        self._hasher = None

    # ------------------------------------------------------------------ load
    def _load_sbert(self) -> bool:
        """Thử nạp sentence-transformers. Trả False nếu môi trường thiếu."""
        if self._model is not None:
            return True
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
            self._backend = "sbert"
            return True
        except Exception:
            self._model = None
            return False

    def _load_hasher(self):
        from sklearn.feature_extraction.text import HashingVectorizer
        self._hasher = HashingVectorizer(
            n_features=384,           # khớp chiều MiniLM cho tiện thay thế
            alternate_sign=False,
            norm="l2",
            ngram_range=(1, 2),
        )
        self._backend = "hashing"

    @property
    def backend(self) -> str:
        """Backend đang dùng — 'sbert' hoặc 'hashing'. Nạp lười khi encode đầu tiên."""
        return self._backend or "uninitialized"

    # ----------------------------------------------------------------- encode
    def encode(
        self,
        texts: Union[str, List[str]],
        batch_size: int = 32,
        normalize: bool = True,
    ) -> np.ndarray:
        """
        Mã hóa danh sách văn bản thành ma trận embedding (n, dim).

        Args:
            texts: chuỗi đơn hoặc list chuỗi
            batch_size: batch khi dùng SBERT
            normalize: L2-normalize (để dot product = cosine)
        """
        single = isinstance(texts, str)
        if single:
            texts = [texts]
        texts = [t if isinstance(t, str) else "" for t in texts]

        if self._prefer_sbert and self._load_sbert():
            emb = self._model.encode(
                texts,
                batch_size=batch_size,
                convert_to_numpy=True,
                normalize_embeddings=normalize,
                show_progress_bar=False,
            )
            emb = np.asarray(emb, dtype=np.float32)
        else:
            if self._hasher is None:
                self._load_hasher()
            mat = self._hasher.transform(texts)  # sparse (n, 384), đã L2 norm
            emb = np.asarray(mat.todense(), dtype=np.float32)
            if not normalize:
                # hashing luôn norm; không cần xử lý thêm
                pass

        if normalize and self._backend == "hashing":
            pass  # HashingVectorizer đã norm='l2'

        return emb[0] if single else emb

    # ----------------------------------------------------------------- cosine
    @staticmethod
    def cosine(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """
        Cosine similarity giữa a và b.
        - a: (d,) hoặc (m, d); b: (d,) hoặc (n, d)
        - Trả (m, n) nếu cả hai là 2D; scalar nếu cả hai 1D.
        """
        a = np.asarray(a, dtype=np.float32)
        b = np.asarray(b, dtype=np.float32)

        def _norm(x):
            return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-12)

        a1 = a if a.ndim == 2 else a.reshape(1, -1)
        b1 = b if b.ndim == 2 else b.reshape(1, -1)
        sim = _norm(a1) @ _norm(b1).T
        if a.ndim == 1 and b.ndim == 1:
            return float(sim[0, 0])
        return sim


if __name__ == "__main__":
    e = Embedder()
    cv = "Experienced data scientist skilled in machine learning, Python and SQL"
    jd = "Looking for a data scientist with Python, ML and SQL experience"
    v_cv = e.encode(cv)
    v_jd = e.encode(jd)
    print(f"backend={e.backend} dim={v_cv.shape}")
    print(f"cosine(cv, jd) = {e.cosine(v_cv, v_jd):.4f}")
