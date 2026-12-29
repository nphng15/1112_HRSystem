"""Neural Ranking hai tầng (Module 2), cùng cách gọi với GreedyMatcher.rank_candidates.

Tầng 1: MiniLM gốc (all-MiniLM-L6-v2) chấm theo đoạn, gộp `max`, lấy Top-K (K = 30).
Tầng 2: Cross-Encoder tinh chỉnh (NB04 v2, `ce_doan_seed13`) chấm từng cặp JD–đoạn CV,
        gộp `mean` theo `best.json` (variant = doan, how = mean).
Nếu số CV <= K thì bỏ Tầng 1 và Cross-Encoder chấm hết.

Vì sao seed 13: trong bảng theo seed của NB04 (`ce_dev_per_seed.csv`, doan / mean), seed 13 có
NDCG@10 trên dev cao nhất (0,7506; seed 7 là 0,7442, seed 42 là 0,7342). Chọn theo dev, không theo test.

Tiền xử lý giống hệt lúc huấn luyện (build_nb01.py): chuẩn hóa văn bản, tách CV thành 5 trường,
chia đoạn 200 từ; JD chỉ chia đoạn (cho Tầng 1), còn Cross-Encoder đọc toàn văn JD đã chuẩn hóa
ghép với từng đoạn CV, cắt `longest_first` ở 512 token (như train_utils.ce_predict).

LƯU Ý khi đọc điểm: điểm chỉ để XẾP HẠNG và tham khảo. Điểm phụ thuộc mạnh vào từng JD, nên KHÔNG dùng ngưỡng cố
định để kết luận "phù hợp / không phù hợp".
"""
from __future__ import annotations

import math
import os
import re
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from backend.app.rag.model_lock import exclusive_load

# ---------------------------------------------------------------- tiền xử lý
# Sao chép nguyên văn từ research/neural_ranking/notebooks_v2/build_nb01.py. KHÔNG sửa riêng ở đây:
# đổi cách tiền xử lý so với lúc huấn luyện sẽ làm lệch điểm của mô hình.
CHUNK_WORDS = 200
FIELDS = ["summary", "skills", "experience", "education", "other"]
HEADERS = [  # (tiêu đề, trường) – xếp tiêu đề dài trước để khớp đúng
    ("Professional Summary", "summary"), ("Executive Summary", "summary"), ("Summary of Qualifications", "skills"),
    ("Career Overview", "summary"), ("Career Focus", "summary"), ("Professional Background", "summary"), ("Background", "summary"), ("Professional Profile", "summary"),
    ("Summary", "summary"), ("Profile", "summary"), ("Objective", "summary"),
    ("Skill Highlights", "skills"), ("Core Qualifications", "skills"), ("Core Competencies", "skills"),
    ("Technical Skills", "skills"), ("Areas of Expertise", "skills"), ("Highlights", "skills"),
    ("Qualifications", "skills"), ("Skills", "skills"),
    ("Professional Experience", "experience"), ("Work Experience", "experience"), ("Work History", "experience"),
    ("Employment History", "experience"), ("Experience", "experience"), ("Projects", "experience"),
    ("Education and Training", "education"), ("Educational Background", "education"), ("Education", "education"),
    ("Certifications", "education"), ("Certification", "education"), ("Licenses", "education"),
    ("Accomplishments", "other"), ("Achievements", "other"), ("Awards", "other"), ("Publications", "other"),
    ("Languages", "other"), ("Interests", "other"), ("Additional Information", "other"),
    ("Affiliations", "other"), ("Volunteer", "other"),
]
HEADERS.sort(key=lambda h: -len(h[0]))


def norm(s) -> str:
    s = str(s).replace("\r", "\n").replace(" ", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def header_of(line):
    for h, f in HEADERS:
        if line.startswith(h):
            nxt = line[len(h):len(h) + 1]
            if nxt.islower() and h != "Skills":
                continue
            return h, f
    return None, None


def split_fields(text):
    out = {f: [] for f in FIELDS}
    cur = "other"
    for line in text.split("\n"):
        h, f = header_of(line)
        if h:
            cur = f
            line = line[len(h):].lstrip(" :-–,")
        if line:
            out[cur].append(line)
    return {f: " ".join(v) for f, v in out.items()}


def to_chunks(text, n=CHUNK_WORDS):
    sents = re.split(r"(?<=[.;!?])\s+", text)
    out, cur = [], []
    for s in sents:
        w = s.split()
        while len(w) > n:
            if cur:
                out.append(" ".join(cur))
                cur = []
            out.append(" ".join(w[:n]))
            w = w[n:]
        if len(cur) + len(w) > n and cur:
            out.append(" ".join(cur))
            cur = []
        cur += w
    if cur:
        out.append(" ".join(cur))
    return out


def cv_chunks(text: str) -> List[str]:
    f = split_fields(norm(text))
    return [c for k in FIELDS if f[k] for c in to_chunks(f[k])]


def jd_chunks(text: str) -> List[str]:
    return to_chunks(norm(text).replace("\n", " "))


# ------------------------------------------------------------------- lớp chính
class NeuralRanker:
    """Xếp hạng CV theo JD bằng MiniLM (Tầng 1) + Cross-Encoder tinh chỉnh (Tầng 2). Nạp mô hình lười."""

    MAX_SEQ = 512  # max_seq_length của MiniLM, như NB05/NB13
    CE_MAX_LEN = 512

    def __init__(self, ce_path: Optional[str] = None,
                 bi_model: str = "sentence-transformers/all-MiniLM-L6-v2",
                 top_k_stage1: int = 30, device: Optional[str] = None):
        self.ce_path = ce_path or os.environ.get("NEURAL_CE_PATH")
        self.bi_model = bi_model
        self.top_k_stage1 = top_k_stage1
        self._device = device
        self._bi = None
        self._ce_tok = None
        self._ce = None

    # ---- nạp lười
    @property
    def device(self) -> str:
        if self._device is None:
            import torch
            self._device = "cuda" if torch.cuda.is_available() else "cpu"
        return self._device

    @exclusive_load
    def _load_bi(self):
        if self._bi is None:
            from sentence_transformers import SentenceTransformer
            self._bi = SentenceTransformer(self.bi_model, device=self.device)
            self._bi.max_seq_length = self.MAX_SEQ
        return self._bi

    @exclusive_load
    def _load_ce(self):
        if self._ce is None:
            if not self.ce_path or not os.path.isdir(self.ce_path):
                raise FileNotFoundError(
                    "Chưa có mô hình Cross-Encoder. Đặt biến môi trường NEURAL_CE_PATH "
                    "(hoặc tham số ce_path) trỏ tới thư mục ce_doan_seed13. Xem docs/NEURAL_RANKER.md.")
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            self._ce_tok = AutoTokenizer.from_pretrained(self.ce_path)
            self._ce = AutoModelForSequenceClassification.from_pretrained(self.ce_path, num_labels=1)
            self._ce.to(self.device).eval()
        return self._ce_tok, self._ce

    # ---- hai tầng
    def _stage1(self, jd: str, chunks_per_cv: List[List[str]]) -> np.ndarray:
        """Điểm MiniLM: cosine giữa vector JD (trung bình các đoạn JD) và đoạn CV khớp nhất (max)."""
        m = self._load_bi()
        enc = lambda t: m.encode(t, normalize_embeddings=True, batch_size=128,
                                 convert_to_numpy=True, show_progress_bar=False)
        q = enc(jd_chunks(jd)).mean(axis=0)
        q /= np.linalg.norm(q)
        flat = [c for cs in chunks_per_cv for c in cs]
        sims = enc(flat) @ q if flat else np.array([])
        out, i = np.full(len(chunks_per_cv), -np.inf), 0
        for k, cs in enumerate(chunks_per_cv):
            if cs:
                out[k] = sims[i:i + len(cs)].max()
            i += len(cs)
        return out

    def _stage2(self, jd: str, chunks_per_cv: List[List[str]], batch_size: int = 64) -> np.ndarray:
        """Logit Cross-Encoder trung bình trên các đoạn của từng CV (mean, như best.json của NB04)."""
        import torch
        tok, mdl = self._load_ce()
        jd_text = norm(jd)
        pairs = [(jd_text, c) for cs in chunks_per_cv for c in cs]
        logits = []
        amp = self.device == "cuda"
        with torch.no_grad():
            for i in range(0, len(pairs), batch_size):
                ch = pairs[i:i + batch_size]
                enc = tok([a for a, _ in ch], [b for _, b in ch], truncation="longest_first",
                          max_length=self.CE_MAX_LEN, padding=True, return_tensors="pt").to(self.device)
                with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=amp):
                    logits.append(mdl(**enc).logits.squeeze(-1).float().cpu().numpy().reshape(-1))
        flat = np.concatenate(logits) if logits else np.array([])
        out, i = np.full(len(chunks_per_cv), np.nan), 0
        for k, cs in enumerate(chunks_per_cv):
            if cs:
                out[k] = flat[i:i + len(cs)].mean()
            i += len(cs)
        return out

    def rank_candidates(self, resumes_df: pd.DataFrame, job_description: str, job_skills: str = "",
                        text_column: str = "Resume_str", id_column: str = "ID",
                        category_column: str = "Category", top_k: int = 10) -> List[Dict[str, Any]]:
        """Xếp hạng CV theo JD; cùng tham số và cùng dạng kết quả với GreedyMatcher.rank_candidates.

        `job_skills` được nhận cho giống Module 1 nhưng KHÔNG dùng (mô hình đọc toàn văn JD).

        Mỗi phần tử trả về: resume_id, category, s_cv (0–1, sigmoid của logit Cross-Encoder),
        doc_sim (cosine MiniLM của Tầng 1), skill_coverage (None), matched_skills ([]), rank,
        ce_score (logit gộp), stage ("ce" nếu qua Tầng 2, "bi" nếu chỉ qua Tầng 1), n_chunks.

        - Số CV <= top_k_stage1: bỏ Tầng 1, Cross-Encoder chấm hết, doc_sim = None.
        - Ngược lại chỉ Top-K của Tầng 1 được Cross-Encoder xếp lại và đứng đầu danh sách. Nếu `top_k`
          lớn hơn K, các CV còn lại được thêm vào cuối, xếp theo điểm MiniLM, với s_cv = ce_score = None
          và stage = "bi".
        - Điểm chỉ để xếp hạng và tham khảo; không dùng ngưỡng cố định để kết luận phù hợp (điểm phụ
          thuộc JD, xem NB07).
        """
        if resumes_df.empty or not job_description:
            return []
        n = len(resumes_df)
        chunks = [cv_chunks(t) for t in resumes_df[text_column].fillna("").astype(str)]
        ids = resumes_df[id_column].tolist()
        cats = resumes_df[category_column].tolist() if category_column in resumes_df.columns else [None] * n

        if n <= self.top_k_stage1:
            bi, cand = None, list(range(n))
        else:
            bi = self._stage1(job_description, chunks)
            cand = [int(i) for i in np.argsort(-bi, kind="stable")[:self.top_k_stage1]]
        cand = [i for i in cand if chunks[i]]  # CV rỗng không chấm được
        ce = self._stage2(job_description, [chunks[i] for i in cand]) if cand else np.array([])

        def row(i, ce_logit=None):
            return {"resume_id": ids[i], "category": cats[i],
                    "s_cv": None if ce_logit is None else 1.0 / (1.0 + math.exp(-ce_logit)),
                    "doc_sim": None if bi is None else float(bi[i]),
                    "skill_coverage": None, "matched_skills": [],
                    "ce_score": ce_logit, "stage": "bi" if ce_logit is None else "ce",
                    "n_chunks": len(chunks[i])}

        ranked = [row(i, float(s)) for i, s in sorted(zip(cand, ce), key=lambda x: (-x[1], x[0]))]
        if bi is not None and top_k > len(ranked):
            done = set(cand)
            rest = [i for i in np.argsort(-bi, kind="stable") if int(i) not in done and chunks[int(i)]]
            ranked += [row(int(i)) for i in rest]
        ranked = ranked[:top_k]
        for r, d in enumerate(ranked, 1):
            d["rank"] = r
        return ranked
