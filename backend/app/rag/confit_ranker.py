"""ConFit v2 cho Module 1: xếp hạng CV theo JD bằng cosine, cùng cách gọi với NeuralRanker.rank_candidates.

Vector lấy từ `ConfitEncoder` (đúng tiền tố, độ dài và cách gộp lúc huấn luyện). KHÔNG nạp model này bằng
`SentenceTransformer(path)`: thiếu trust_remote_code thì transformers dựng BERT thường, khởi tạo ngẫu nhiên các lớp
không khớp và cho điểm vô nghĩa mà không báo lỗi.

HyRE: JD lúc huấn luyện luôn được nối thêm một CV giả định do LLM viết. Ở đây dùng LLM của hệ thống với prompt Table A7
của bài báo và một cặp JD–CV mẫu tự soạn (cặp mẫu lúc huấn luyện là dữ liệu CV thật nên không đưa vào repo). LLM không
sẵn sàng thì vẫn xếp hạng, nhưng `model_version` ghi `nohyre`; chất lượng trường hợp đó, và với LLM khác GPT-6 Luna, chưa
được đo.

Điểm chỉ để XẾP HẠNG và tham khảo, không dùng để tự động loại ứng viên.
"""
from __future__ import annotations

import os
import threading
from importlib import metadata
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from backend.app.rag.confit_encoder import ConfitEncoder, build_job_text

DEFAULT_MODEL = "phong98753/confit-v2-jina-en-hr-golden"
DEFAULT_REVISION = "85833a14e03a652c2e29e4ded0b2cccc77de599a"

HYRE_MAX_TOKENS = 1500   # CV giả định lúc huấn luyện dài trung vị khoảng 600 từ
HYRE_MIN_CHARS = 200     # ngắn hơn mức này coi như LLM trả lời hỏng

_EXAMPLE_JOB = """Job Title: Junior QA Engineer
Company: Example Software
Level: Associate
Type: Hybrid

Required Skills:
Manual testing, Selenium, Python, SQL, JIRA

Job Description:
Example Software is looking for a Junior QA Engineer to test our web billing product. You will write test cases, \
automate regression tests, report defects and work with developers to verify fixes. We expect 1-2 years of testing \
experience, basic Python and SQL, and clear written communication."""

_EXAMPLE_RESUME = """QA ENGINEER
PROFESSIONAL SUMMARY
QA engineer with 2 years of experience testing web applications. Comfortable with manual test design, Selenium \
automation in Python and data checks in SQL.
SKILLS
Manual testing, regression testing, Selenium WebDriver, Python, pytest, SQL, JIRA, Git, REST API testing
WORK EXPERIENCE
QA Engineer, Sample Web Studio (2 years)
- Wrote and maintained 180 test cases for an online invoicing application.
- Automated the login, checkout and invoice regression suite with Selenium and pytest, cutting a two-day manual run to \
one hour.
- Verified billing data with SQL queries and reported defects in JIRA with steps to reproduce.
- Joined daily stand-ups and confirmed fixes with developers before each release.
EDUCATION
Bachelor of Science in Information Technology"""

_HYRE_INSTRUCTION = (  # Table A7, nguyên văn
    "You are a helpful assistant. Following the above example pair of job and resume, construct an ideal resume for the "
    "target job shown below. You should strictly follow the format of the given pairs, make sure the resume you give "
    "perfectly matches the target job, and directly return your answer in plain text."
)


def format_job(title: str, description: str, skills: str = "") -> str:
    """Ghép JD theo bố cục của JD lúc huấn luyện (Job Title / Required Skills / Job Description)."""
    parts = [f"Job Title: {title}"]
    if skills and skills.strip():
        parts.append(f"Required Skills:\n{skills}")
    parts.append(f"Job Description:\n{description}")
    return "\n\n".join(parts)


def hyre_prompt(job_text: str) -> str:
    return "\n".join([
        "Here is a template pair of matching resume and job:",
        "[The start of the example job]", _EXAMPLE_JOB, "[The end of the example job]",
        "[The start of the example resume]", _EXAMPLE_RESUME, "[The end of the example resume]",
        _HYRE_INSTRUCTION,
        "[The start of the target job]", job_text, "[The end of the target job]",
    ])


class ConfitRanker:
    """Chọn model bằng HR_CONFIT_MODEL / HR_CONFIT_REVISION; không đặt thì dùng bản đã kiểm tra trên HuggingFace.

    Cố ý không cho đổi model qua API: model chạy kèm code, nên ai gọi được API sẽ chạy được code tùy ý trên máy chủ.
    """

    def __init__(self, encoder: Optional[ConfitEncoder] = None, store: Any = None):
        model = os.environ.get("HR_CONFIT_MODEL")
        self.encoder = encoder or (ConfitEncoder() if model else ConfitEncoder(DEFAULT_MODEL, DEFAULT_REVISION))
        self.store = store
        self._lock = threading.Lock()   # hai lượt screening cùng lúc không nạp model hai lần

    @property
    def model_tag(self) -> str:
        e = self.encoder
        if os.path.isdir(e.model_id):
            f = os.path.join(e.model_id, "model.safetensors")
            st = os.stat(f) if os.path.isfile(f) else None   # đổi file trọng số thì vector đã lưu không dùng lại
            return f"{os.path.abspath(e.model_id)}:{st.st_size}:{st.st_mtime_ns}" if st else os.path.abspath(e.model_id)
        return f"{e.model_id}@{e.revision}"

    @property
    def version(self) -> str:
        e = self.encoder
        return "confit-v2@local" if os.path.isdir(e.model_id) else f"confit-v2@{(e.revision or 'unpinned')[:8]}"

    @property
    def loaded(self) -> bool:
        return self.encoder._model is not None

    def available(self) -> bool:
        """Đủ thư viện và cấu hình để chạy. Repo id vẫn cần mạng cho lần tải đầu (khoảng 550 MB)."""
        try:
            metadata.version("torch")
            if int(metadata.version("transformers").split(".")[0]) != 4:
                return False
        except (metadata.PackageNotFoundError, ValueError):
            return False
        e = self.encoder
        if os.path.isdir(e.model_id):
            return all(os.path.isfile(os.path.join(e.model_id, f))
                       for f in ("config.json", "model.safetensors", "modeling_bert.py", "tokenizer.json"))
        return e.revision_pinned()

    def _hyre(self, job_text: str, job_id: Optional[str], llm: Any) -> str:
        if llm is None:
            return ""
        tag = f"{getattr(llm, 'provider', '')}:{getattr(llm, 'model', '')}"
        if self.store and job_id:
            cached = self.store.get_hyre(job_id, tag, job_text)
            if cached:
                return cached
        text = llm.chat("You are a helpful assistant.", hyre_prompt(job_text), temperature=0.0,
                        max_tokens=HYRE_MAX_TOKENS) or ""
        if len(text.strip()) < HYRE_MIN_CHARS:   # LLM offline/lỗi trả "": không lưu, để lần sau thử lại
            return ""
        if self.store and job_id:
            self.store.put_hyre(job_id, tag, job_text, text)
        return text

    def rank_candidates(self, resumes_df: pd.DataFrame, job_description: str, job_skills: str = "",
                        text_column: str = "Resume_str", id_column: str = "ID", category_column: str = "Category",
                        top_k: int = 10, job_id: Optional[str] = None, llm: Any = None,
                        progress: Optional[Callable[[str], None]] = None) -> List[Dict[str, Any]]:
        """Chấm mọi CV rồi trả `top_k` CV đầu; CV rỗng bị bỏ qua. `job_skills` không dùng: đưa vào JD bằng `format_job`.

        s_cv = cosine, chặn về 0–1. Không dùng (cosine + 1) / 2: công thức đó dồn mọi CV, kể cả trái ngành, lên trên 0,6
        nên cờ lệch pha của Fusion dễ báo sai. Hai cách cho cùng thứ hạng.
        `doc_sim` để None vì cột s_cv_sbert dành cho điểm MiniLM.
        """
        if resumes_df.empty or not job_description or not job_description.strip():
            return []
        say = progress or (lambda note: None)
        cats = (resumes_df[category_column].tolist() if category_column in resumes_df.columns
                else [None] * len(resumes_df))
        rows = [(rid, cat, text) for rid, cat, text in zip(
            resumes_df[id_column].tolist(), cats, resumes_df[text_column].fillna("").astype(str)) if text.strip()]
        if not rows:
            return []

        say("confit: hypothetical resume...")
        hyre = self._hyre(job_description, job_id, llm)
        version = self.version + ("+hyre" if hyre else "+nohyre")
        with self._lock:
            say("confit: encoding JD...")
            query = self.encoder.encode_jd(build_job_text(job_description, hyre) if hyre else job_description)
            model, scores = self.model_tag, []
            for i, (rid, _, text) in enumerate(rows, 1):
                vec = self.store.get_vector(rid, model, text) if self.store else None
                if vec is None:
                    say(f"confit: encoding CV {i}/{len(rows)}...")
                    vec = self.encoder.encode_cv(text)
                    if self.store:   # lưu ngay từng CV: dừng giữa chừng không mất phần đã mã hóa
                        self.store.put_vector(rid, model, text, vec)
                scores.append(float(vec @ query))

        order = np.argsort(-np.asarray(scores), kind="stable")[:top_k]
        return [{"resume_id": rows[i][0], "category": rows[i][1], "s_cv": max(0.0, min(1.0, scores[i])),
                 "doc_sim": None, "skill_coverage": None, "matched_skills": [], "rank": rank,
                 "stage": "confit-v2", "model_version": version} for rank, i in enumerate(order, 1)]
