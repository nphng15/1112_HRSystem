"""Encoder ConFit v2 (Jina v2 base-en, tinh chỉnh trên hr_golden v3): CV và JD -> vector 768 chiều, đã chuẩn hóa L2.

Dùng bởi ranker `confit-v2` (confit_ranker.py); không thay `Embedder` của ranker greedy.

Cách tạo vector giống hệt code gốc jasonyux/ConFit-v2 @ 8022a9e lúc test (encode_all, cấu hình recruiting_data_v2):
  CV: "Resume Content: section text_resume:\\n{cv}\\n" -> strip -> tối đa 2000 token
  JD: "Job Information: section text_job:\\n{jd}\\n"   -> strip -> tối đa 3200 token
  -> last_hidden_state -> trung bình theo attention mask -> chuẩn hóa L2. Điểm = tích vô hướng (= cosine).
Đổi định dạng này sẽ làm lệch vector so với lúc huấn luyện. Kiểm tra khớp: scripts/check_confit_parity.py.

JD lúc huấn luyện và test luôn có thêm CV giả định (HyRE) do LLM sinh; ghép bằng `build_job_text`. JD không có HyRE
vẫn mã hóa được, nhưng chất lượng xếp hạng ở trường hợp đó chưa được đo.

Điểm chỉ để XẾP HẠNG hỗ trợ HR, không dùng để tự động loại hay quyết định tuyển dụng.

Cấu hình (không đặt token trong code; huggingface_hub tự đọc HF_TOKEN hoặc phiên `huggingface-cli login`):
  HR_CONFIT_MODEL     repo id trên HuggingFace, hoặc thư mục model đã tải về
  HR_CONFIT_REVISION  commit hash đủ 40 ký tự, bắt buộc khi HR_CONFIT_MODEL là repo id: model chạy kèm code
                      (trust_remote_code), nên phải ghim đúng phiên bản đã kiểm tra
Cần transformers 4.x: code mô hình của Jina import `transformers.onnx`, đã bị bỏ ở transformers 5.
"""
from __future__ import annotations

import os
import re
from typing import List, Optional, Union

import numpy as np

from backend.app.rag.model_lock import exclusive_load

CV_TEMPLATE = "Resume Content: section text_resume:\n{text}\n"
JD_TEMPLATE = "Job Information: section text_job:\n{text}\n"
CV_MAX_TOKENS = 2000
JD_MAX_TOKENS = 3200
HYRE_SEPARATOR = "\n[An Example Resume]\n"
DIM = 768


def format_cv(text: str) -> str:
    return CV_TEMPLATE.format(text=text).strip()


def format_jd(text: str) -> str:
    return JD_TEMPLATE.format(text=text).strip()


def build_job_text(job_text: str, hypothetical_resume: str) -> str:
    """Ghép JD với CV giả định (HyRE) đúng như dữ liệu huấn luyện. Kết quả đưa vào `encode_jd`."""
    return job_text + HYRE_SEPARATOR + hypothetical_resume


class ConfitEncoder:
    """Nạp mô hình lười ở lần mã hóa đầu tiên."""

    def __init__(self, model: Optional[str] = None, revision: Optional[str] = None, device: Optional[str] = None):
        self.model_id = model or os.environ.get("HR_CONFIT_MODEL")
        self.revision = revision or os.environ.get("HR_CONFIT_REVISION")
        self._device = device
        self._tok = None
        self._model = None

    def revision_pinned(self) -> bool:
        return bool(re.fullmatch(r"[0-9a-f]{40}", self.revision or ""))

    @exclusive_load
    def load(self) -> "ConfitEncoder":
        if self._model is not None:
            return self
        if not self.model_id:
            raise RuntimeError("Chưa cấu hình mô hình ConFit: đặt HR_CONFIT_MODEL (repo id hoặc thư mục).")
        kw = {}
        if not os.path.isdir(self.model_id):
            if not self.revision_pinned():
                raise RuntimeError("HR_CONFIT_REVISION phải là commit hash đủ 40 ký tự khi nạp từ HuggingFace.")
            kw["revision"] = self.revision
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._device = self._device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._tok = AutoTokenizer.from_pretrained(self.model_id, **kw)
        # Bảng vị trí ALiBi mặc định dựng cho 8192 token (hơn 6 GB RAM lúc nạp). Module chỉ dùng tới 3200 token; phần
        # bảng được dùng giống hệt nhau, nên vector không đổi.
        model = AutoModel.from_pretrained(self.model_id, trust_remote_code=True, torch_dtype=torch.float32,
                                          max_position_embeddings=JD_MAX_TOKENS, **kw)
        self._model = model.to(self._device).eval()
        return self

    def _encode(self, texts: List[str], max_tokens: int, batch_size: int) -> np.ndarray:
        import torch

        if batch_size < 1:
            raise ValueError("batch_size phải >= 1.")
        self.load()
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # gom văn bản dài gần nhau để ít padding
        for s in range(0, len(order), batch_size):
            idx = order[s:s + batch_size]
            # padding động: attention mask che phần đệm, nên cùng kết quả với padding="max_length" của code gốc
            enc = self._tok([texts[i] for i in idx], padding=True, truncation=True, max_length=max_tokens,
                            return_tensors="pt").to(self._device)
            with torch.no_grad():
                hidden = self._model(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).to(hidden.dtype)
            vec = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
            out[idx] = torch.nn.functional.normalize(vec, p=2, dim=1).float().cpu().numpy()
        return out

    def _run(self, texts, fmt, max_tokens, batch_size):
        single = isinstance(texts, str)
        items = [texts] if single else list(texts)
        if any(not isinstance(t, str) or not t.strip() for t in items):
            raise ValueError("Văn bản cần mã hóa phải là chuỗi không rỗng.")
        vec = self._encode([fmt(t) for t in items], max_tokens, batch_size)
        return vec[0] if single else vec

    def encode_cv(self, texts: Union[str, List[str]], batch_size: int = 1) -> np.ndarray:
        """Văn bản CV -> (768,) nếu đưa vào một chuỗi, (n, 768) nếu đưa vào danh sách."""
        return self._run(texts, format_cv, CV_MAX_TOKENS, batch_size)

    def encode_jd(self, texts: Union[str, List[str]], batch_size: int = 1) -> np.ndarray:
        """Văn bản JD (nên đã ghép HyRE bằng `build_job_text`) -> (768,) hoặc (n, 768)."""
        return self._run(texts, format_jd, JD_MAX_TOKENS, batch_size)
