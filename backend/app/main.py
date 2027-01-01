import os
import sys
import asyncio
import copy
import logging
import tempfile
import time
from typing import Optional, List, Dict, Any, Literal

from starlette.concurrency import run_in_threadpool

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

import pandas as pd

from backend.app import answer_clock, auth, contact
from backend.app import db as dbx
from backend.app.parser.file_parser import extract_text, detect_format
from backend.app.parser.pii_remover import PIIRemover
from backend.app.parser.text_cleaner import TextCleaner
from backend.app.rag.embedder import Embedder
from backend.app.rag.greedy_matching import GreedyMatcher
from backend.app.rag.neural_ranker import NeuralRanker
from backend.app.rag.fsegnn_pjf_ranker import FSEGNNPJFRanker
from backend.app.rag.confit_ranker import ConfitRanker, format_job
from backend.app.rag.confit_store import ConfitStore
from backend.app.rag.baseline_matching import TFIDFBaselineMatcher
from backend.app.rag.keyword_baseline import KeywordBaselineMatcher
from backend.app.rag.fusion import (
    fuse_scores, build_explainability, DISCREPANCY_THRESHOLD_PCT)
from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.graph import InterviewEngine, counts_in_score
from backend.app.agents.inspector import cv_injection_excerpt
from backend.app.agents.state import SUSPECTED
from backend.app.agents.state import new_state
from backend.app.agents.llm import LLM, LLMUnavailable
from backend.app.inference.stt_service import STTService
from backend.app.inference.tts_service import TTSService, TTSUnavailable


# =====================================================================
# App & shared resources (lazy singletons — nạp 1 lần, dùng chung)
# =====================================================================
from contextlib import asynccontextmanager
from fastapi import Request
from backend.app.agents import confidence_worker
from backend.app.inference import interview_video


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(auth.startup)
    await run_in_threadpool(confidence_worker.start)
    yield
    await run_in_threadpool(confidence_worker.stop)


app = FastAPI(title="HR System — Smart Recruitment API", version="0.4.0", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(contact.router)
app.add_middleware(auth.AccessControl)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get(
        "HR_CORS_ORIGINS", "http://localhost:3000").split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(LLMUnavailable)
async def llm_unavailable(request: Request, exc: LLMUnavailable):
    logging.getLogger(__name__).error("LLM: %s", exc)
    return JSONResponse(status_code=503, content={
        "detail": "Hệ thống chưa chấm được câu trả lời nên chưa lưu câu này. Hãy thử gửi lại sau ít phút."})

_VALID_RANKERS = ("greedy", "neural", "fsegnn-pjf", "confit-v2")
_DEFAULT_NEURAL_CE_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "models", "ce_doan_seed13")
)
_DEFAULT_FSEGNN_MODEL_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "fsegnn_pjf", "fsegnn_pjf.pt")
)


def _resolve_default_neural_path() -> Optional[str]:
    env_path = os.environ.get("NEURAL_CE_PATH")
    if env_path:
        return env_path
    if os.path.isdir(_DEFAULT_NEURAL_CE_PATH):
        return _DEFAULT_NEURAL_CE_PATH
    return None


def _resolve_default_fsegnn_path() -> str:
    env_path = os.environ.get("FSEGNN_PJF_MODEL_PATH")
    if env_path:
        return env_path
    if os.path.isfile(_DEFAULT_FSEGNN_MODEL_PATH):
        return _DEFAULT_FSEGNN_MODEL_PATH
    return "fsegnn_pjf/fsegnn_pjf.pt"


_DEFAULT_RANKER = "confit-v2"
_env_ranker = os.environ.get("HR_RANKER", "").strip().lower()
_ACTIVE_RANKER: str = _env_ranker if _env_ranker in _VALID_RANKERS else _DEFAULT_RANKER

_pii = PIIRemover()
_cleaner = TextCleaner()
_embedder = Embedder()
_greedy = GreedyMatcher(embedder=_embedder)
_neural = NeuralRanker(ce_path=_resolve_default_neural_path())   # nạp mô hình lười, ở lần xếp hạng đầu tiên
_fsegnn_pjf = FSEGNNPJFRanker(model_path=_resolve_default_fsegnn_path())  # checkpoint nạp ở lần xếp hạng đầu tiên
_confit = ConfitRanker(store=ConfitStore())   # model tải/nạp ở lần xếp hạng đầu tiên
_tfidf = TFIDFBaselineMatcher()
_keyword = KeywordBaselineMatcher()
_llm = LLM()
_stt = STTService()
_tts = TTSService()


def _free_gpu():
    """Card 4 GB không chứa đủ LLM, Whisper và E2 cùng lúc."""
    try:
        _llm.unload()
    finally:
        _stt.unload()


confidence_worker.free_gpu = _free_gpu

_ENGINES: Dict[str, Dict[str, Any]] = {}

class JobIn(BaseModel):
    title: str
    description: str
    required_skills: str = ""
    must_have_skills: str = ""      # B: bắt buộc (hỏi trước)
    nice_to_have: str = ""          # B: thêm (hỏi sau)
    company_context: str = ""       # B: văn hóa/đội nhóm/phúc lợi công ty
    alpha: float = 0.5
    beta: float = 0.5


class ScreeningRunIn(BaseModel):
    top_k: int = Field(default=10, ge=1, le=100)
    use_baselines: bool = True
    # None -> HR_RANKER, mặc định "confit-v2".
    ranker: Optional[str] = None


class InterviewStartIn(BaseModel):
    candidate_id: str
    job_id: str
    mode: Literal["text", "voice", "video"] = "text"
    max_questions: int = Field(default=6, ge=1, le=20)
    seniority: str = "mid"           # C2: entry | mid | senior | lead


class AnswerIn(BaseModel):
    text: str
    # C3 anti-cheat signals từ FE (nếu có)
    duration_ms: Optional[int] = None     
    paste_used: Optional[bool] = None    
    word_count: Optional[int] = None


class FuseIn(BaseModel):
    alpha: Optional[float] = None   
    beta: Optional[float] = None


class OverrideIn(BaseModel):
    """Bỏ trống một điểm nghĩa là giữ điểm AI. Điểm nào sửa thì phải có lý do riêng."""
    s_cv: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    s_interview: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    cv_reason: str = ""
    interview_reason: str = ""



@app.get("/livez")
def livez():
    """Không cần đăng nhập; dùng cho healthcheck của Docker."""
    return {"ok": True}


@app.get("/health")
def health():
    try:
        _embedder.encode("health")
    except Exception:
        pass
    try:
        _stt.available()          
    except Exception:
        pass
    return {
        "ok": True,
        "embedder": _embedder.backend,
        "ranker": _ACTIVE_RANKER,
        "llm": _llm.backend,
        "stt": _stt.backend or "unavailable",
        "db": dbx.DB_PATH,
    }


class RankerConfigIn(BaseModel):
    ranker: str = _DEFAULT_RANKER
    neural_ce_path: Optional[str] = None       # thư mục ce_doan_seed13
    fsegnn_model_path: Optional[str] = None    # đường dẫn checkpoint .pt


def _is_neural_available() -> bool:
    p = _neural.ce_path
    if not p or not os.path.isdir(p):
        return False
    has_cfg = os.path.isfile(os.path.join(p, "config.json"))
    has_weights = (
        os.path.isfile(os.path.join(p, "model.safetensors"))
        or os.path.isfile(os.path.join(p, "pytorch_model.bin"))
    )
    return has_cfg and has_weights


def _is_fsegnn_available() -> bool:
    p = _fsegnn_pjf.model_path
    return bool(p and os.path.isfile(p))


def _ranker_catalog() -> List[Dict[str, Any]]:
    return [
        {
            "id": "greedy",
            "label": "Greedy + SBERT",
            "hint": "Bộ xếp hạng gốc: Greedy One-to-One Skill Matching + Cosine Document Similarity (SBERT)",
            "available": True,
            "model_version": "greedy-v1",
            "loaded": True,
        },
        {
            "id": "neural",
            "label": "Neural Ranker (Cross-Encoder)",
            "hint": "2 tầng: MiniLM Top-30 + Cross-Encoder tinh chỉnh (ce_doan_seed13, gộp mean)",
            "available": _is_neural_available(),
            "model_version": "neural-minilm-ce-seed13",
            "model_path": _neural.ce_path or "",
            "loaded": _neural._ce is not None,
        },
        {
            "id": "fsegnn-pjf",
            "label": "FSE-GNN-PJF",
            "hint": "2 tầng: MiniLM Top-30 + Graph Neural Network & Cubic KAN checkpoint",
            "available": _is_fsegnn_available(),
            "model_version": _fsegnn_pjf._model_version or "fsegnn-pjf",
            "model_path": _fsegnn_pjf.model_path or "",
            "loaded": _fsegnn_pjf._model is not None,
        },
        {
            "id": "confit-v2",
            "label": "ConFit v2",
            "hint": "Bi-encoder tinh chỉnh (Jina v2) + CV giả định do LLM sinh (HyRE). Trên CPU mất vài giây mỗi CV ở lần đầu",
            "available": _confit.available(),
            "model_version": _confit.version,
            "model_path": _confit.encoder.model_id,
            "loaded": _confit.loaded,
        },
    ]


@app.get("/api/v1/ranker/config")
def get_ranker_config():
    """Đọc cấu hình bộ xếp hạng CV (matching model) hiện tại và trạng thái sẵn sàng."""
    catalog = _ranker_catalog()
    cur = next((c for c in catalog if c["id"] == _ACTIVE_RANKER), catalog[0])
    return {
        "ranker": _ACTIVE_RANKER,
        "available": cur["available"],
        "neural_ce_path": _neural.ce_path or "",
        "fsegnn_model_path": _fsegnn_pjf.model_path or "",
        "rankers": catalog,
    }


@app.post("/api/v1/ranker/config")
def set_ranker_config(body: RankerConfigIn):
    """Hotswap bộ xếp hạng CV runtime — đổi giữa greedy / neural / fsegnn-pjf / confit-v2 không cần restart server."""
    global _ACTIVE_RANKER, _neural, _fsegnn_pjf
    target = (body.ranker or "").strip().lower()
    if target not in _VALID_RANKERS:
        raise HTTPException(
            400, f"Không có mô hình xếp hạng {body.ranker!r} (chỉ có {', '.join(_VALID_RANKERS)})"
        )
    if body.neural_ce_path is not None:
        new_ce = body.neural_ce_path.strip() or _resolve_default_neural_path()
        if new_ce != _neural.ce_path:
            _neural = NeuralRanker(ce_path=new_ce)
    if body.fsegnn_model_path is not None:
        new_fg = body.fsegnn_model_path.strip() or _resolve_default_fsegnn_path()
        if new_fg != _fsegnn_pjf.model_path:
            _fsegnn_pjf = FSEGNNPJFRanker(model_path=new_fg)
    _ACTIVE_RANKER = target
    return get_ranker_config()


class LLMConfigIn(BaseModel):
    provider: str = "ollama"          # ollama | openai | lmstudio | vllm | gemini
    model: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None


_KEY_REQUIRED = {"openai", "openrouter", "vllm", "gemini"}


@app.get("/api/v1/llm/config")
def get_llm_config():
    """Đọc cấu hình LLM hiện tại — provider, backend thực tế, model."""
    avail = _llm.available()
    if _llm.provider in _KEY_REQUIRED and not _llm.api_key:
        avail = False                    
    return {
        "provider": _llm.provider,
        "backend": _llm.backend if avail else "rule",
        "model": _llm.model,
        "base_url": _llm.base_url,
        "available": avail,
        "needs_key": _llm.provider in _KEY_REQUIRED,
        "providers": ["ollama", "openai", "lmstudio", "vllm", "openrouter", "gemini", "rule"],
    }


@app.get("/api/v1/llm/models")
def list_llm_models():
    """List model của provider hiện tại (để FE chọn)."""
    return {"provider": _llm.provider, "models": _llm.list_models()}


_PROVIDER_DEFAULTS = {
    "ollama":    {"model": "qwen3:4b-instruct-2507-q4_K_M", "base_url": os.environ.get("OLLAMA_HOST") or "http://localhost:11434"},
    "lmstudio":  {"model": "local-model", "base_url": "http://localhost:1234/v1"},
    "openai":    {"model": "gpt-4o-mini", "base_url": "https://api.openai.com/v1"},
    "vllm":      {"model": "model-id", "base_url": "http://localhost:8001/v1"},
    "openrouter":{"model": "model-id", "base_url": "https://openrouter.ai/api/v1"},
    "gemini":    {"model": "gemini-3.5-flash-lite", "base_url": ""},
    "rule":      {"model": "", "base_url": ""},
}


@app.post("/api/v1/llm/config")
def set_llm_config(body: LLMConfigIn):
    """Hotswap provider/model runtime — áp dụng ngay cho cả phiên phỏng vấn đang mở lẫn phiên mới."""
    global _llm
    d = _PROVIDER_DEFAULTS.get(body.provider, {})
    _llm = LLM(provider=body.provider,
               model=body.model or d.get("model") or _llm.model,
               base_url=body.base_url or d.get("base_url") or _llm.base_url,
               api_key=body.api_key or _llm.api_key)
    # Hotswap trực tiếp vào mọi phiên phỏng vấn đang chạy trong RAM
    for sess in _ENGINES.values():
        eng = sess.get("engine")
        if eng is not None:
            eng.llm = _llm
            eng.interviewer.llm = _llm
            eng.inspector.llm = _llm
            eng.evaluator.llm = _llm
            eng.fixer.llm = _llm
    return get_llm_config()


@app.post("/api/v1/jobs", status_code=201)
def create_job(body: JobIn):
    with dbx.get_conn() as conn:
        job_id = dbx.create_job(
            conn, body.title, body.description,
            body.required_skills, body.alpha, body.beta,
            must_have_skills=body.must_have_skills,
            nice_to_have=body.nice_to_have,
            company_context=body.company_context)
        # B — index company_context vào VectorStore để interviewer retrieve
        try:
            from backend.app.rag.vector_store import get_store
            vs = get_store()
            if body.company_context and vs.available():
                emb = _embedder.encode(body.company_context)
                vs.upsert_resume(f"job_ctx:{job_id}", emb,
                                 {"type": "job_context", "job_id": job_id})
        except Exception:
            pass   # vector index là nice-to-have, không chặn tạo job
        return dbx.get_job(conn, job_id)


@app.get("/api/v1/jobs")
def list_jobs(status: Optional[str] = None):
    with dbx.get_conn() as conn:
        return dbx.list_jobs(conn, status=status)


@app.get("/api/v1/jobs/{job_id}")
def get_job(job_id: str):
    with dbx.get_conn() as conn:
        job = dbx.get_job(conn, job_id)
        if not job:
            raise HTTPException(404, "Không tìm thấy vị trí này.")
        return job


class JobStatusIn(BaseModel):
    status: Literal["open", "closed"]


@app.patch("/api/v1/jobs/{job_id}/status")
def set_job_status(job_id: str, body: JobStatusIn):
    with dbx.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        job = dbx.get_job(conn, job_id)
        if not job:
            raise HTTPException(404, "Không tìm thấy vị trí này.")
        if job["status"] == "draft":
            raise HTTPException(409, "Vị trí này đang ở dạng nháp.")
        if job["status"] != body.status:
            conn.execute("UPDATE jobs SET status=? WHERE job_id=?", (body.status, job_id))
            dbx.insert_audit(conn, actor=auth.actor(), action="job_status",
                             payload={"job_id": job_id, "status": body.status})
        return dbx.get_job(conn, job_id)


def _require_open_job(conn, job_id: str, *, writing: bool = False):
    # Kiểm tra lại ngay trước khi ghi vì JD có thể đã đóng trong lúc AI xử lý.
    if writing and not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    job = dbx.get_job(conn, job_id)
    if not job:
        raise HTTPException(404, "Không tìm thấy vị trí này.")
    if job["status"] != "open":
        raise HTTPException(409, "Vị trí này không còn tuyển dụng. Hãy tải lại trang.")
    return job


@app.post("/api/v1/db/clear")
def clear_db():
    """Xóa sạch toàn bộ dữ liệu trong SQLite và cache RAM (_ENGINES, _SCREENING_JOBS)."""
    with dbx.get_conn() as conn:
        deleted = dbx.clear_database(conn)
        dbx.insert_audit(conn, actor=auth.actor(), action="clear_database", payload=deleted)
    _ENGINES.clear()
    _SCREENING_JOBS.clear()
    confidence_worker.wake()  # xóa luôn các video không còn phiên
    return {"ok": True, "deleted": deleted}


@app.get("/api/v1/candidates")
def list_candidates(job_id: Optional[str] = None):
    """HR Dashboard: danh sách ứng viên (nếu có job_id thì xếp theo điểm matching giảm dần)."""
    with dbx.get_conn() as conn:
        return dbx.list_candidates(conn, job_id=job_id)


@app.get("/api/v1/interviews")
def list_interviews(job_id: Optional[str] = None):
    """HR Dashboard: phiên phỏng vấn kèm candidate/job/fusion flag."""
    with dbx.get_conn() as conn:
        return dbx.list_sessions(conn, job_id=job_id)


@app.post("/api/v1/resumes", status_code=201)
async def upload_resume(
    file: UploadFile = File(...),
    full_name: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    job_id: Optional[str] = Form(None),
):
    """Nhận file CV -> parse -> PII removal -> clean -> lưu DB.

    Trả về resume_id + các tầng text để debug. Nếu job_id != null thì CV được
    gắn vào job đó (else ở pool chung).
    """
    if job_id:
        with dbx.get_conn() as conn:
            _require_open_job(conn, job_id)
    if not file.filename:
        raise HTTPException(400, "Tệp không có tên.")
    suffix = os.path.splitext(file.filename)[1].lower()
    if detect_format("x" + suffix) is None:
        raise HTTPException(415, f"Không đọc được tệp {suffix or 'này'}. Hãy dùng PDF, DOCX hoặc TXT.")

    tmp_path = None
    try:
        content = await file.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tf:
            tf.write(content)
            tmp_path = tf.name

        raw = extract_text(tmp_path)
        if not raw.strip():
            raise HTTPException(422, "Không thể trích xuất văn bản. Kiểm tra xem CV có phải là ảnh hoặc bản quét không.")

        anonymized = _pii.remove_pii(raw)
        cleaned = _cleaner.clean_text(anonymized)
        excerpt = cv_injection_excerpt(raw)   # chỉ báo HR, không đổi điểm CV

        with dbx.get_conn() as conn:
            if job_id:
                _require_open_job(conn, job_id, writing=True)
            cid = dbx.create_candidate(conn, full_name, email, phone)
            rid = dbx.create_resume(
                conn, cid,
                original_filename=file.filename,
                file_format=suffix.lstrip("."),
                raw_text=raw, anonymized_text=anonymized,
                cleaned_text=cleaned, job_id=job_id, injection_excerpt=excerpt,
            )
            resume = dbx.get_resume(conn, rid)
            dbx.insert_audit(conn, actor=auth.actor(), action="upload_resume",
                             payload={"resume_id": rid, "filename": file.filename})
        return {
            "candidate_id": cid, "resume_id": rid, "injection_excerpt": excerpt,
            "lengths": {"raw": len(raw), "anonymized": len(anonymized),
                        "cleaned": len(cleaned)},
            "preview": {k: (resume[k] or "")[:200] for k in
                        ("raw_text", "anonymized_text", "cleaned_text")},
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


@app.get("/api/v1/resumes")
def list_resumes(job_id: Optional[str] = None):
    with dbx.get_conn() as conn:
        rows = dbx.list_resumes_for_job(conn, job_id=job_id)
        for r in rows:
            r["raw_len"] = len(r.pop("raw_text") or "")
            r["anonymized_len"] = len(r.pop("anonymized_text") or "")
            r["cleaned_len"] = len(r.pop("cleaned_text") or "")
        return rows



# B2 — screening chạy nền (tránh timeout khi pool lớn / model nặng)
_SCREENING_JOBS: Dict[str, Dict[str, Any]] = {}


def _do_screening(run_id: str, job_id: str, body: ScreeningRunIn):
    """Worker nền — encode CV 1 lần (cache embedding_vector) rồi match + persist."""
    _SCREENING_JOBS[run_id] = {"status": "running", "job_id": job_id,
                               "started": __import__("time").time()}
    try:
        import json as _json
        with dbx.get_conn() as conn:
            job = _require_open_job(conn, job_id)
            resumes = dbx.list_resumes_for_job(conn, job_id=job_id)
            if not resumes:
                resumes = dbx.list_resumes_for_job(conn, job_id=None)
            if not resumes:
                _SCREENING_JOBS[run_id].update(
                    status="error", note="no resumes")
                return

            df = pd.DataFrame([{
                "ID": r["resume_id"],
                "Resume_str": r["cleaned_text"] or r["anonymized_text"] or "",
                # NeuralRanker cần văn bản còn xuống dòng và chữ hoa (cleaned_text đã mất cả hai)
                "Resume_anon": r["anonymized_text"] or "",
                "Category": r["original_filename"] or "cv",
            } for r in resumes])
            df = df[df["Resume_str"].str.len() > 0]
            if df.empty:
                _SCREENING_JOBS[run_id].update(
                    status="error", note="resumes empty after cleaning")
                return

            jd_text = f"{job['title']}\n{job['description']}"
            jd_skills = job["required_skills"] or ""

            ranker = body.ranker or _ACTIVE_RANKER
            if ranker not in _VALID_RANKERS:
                raise ValueError(f"ranker không hợp lệ: {ranker!r}")

            if ranker == "greedy":  # các ranker khác tự mã hóa riêng
                # Cache embedding per CV: encode 1 lần, lưu DB, upsert VectorStore
                _SCREENING_JOBS[run_id]["note"] = "embedding..."
                texts = df["Resume_str"].tolist()
                embs = _embedder.encode(texts)
                id2emb = {rid: e for rid, e in zip(df["ID"].tolist(), embs)}
                try:
                    from backend.app.rag.vector_store import get_store
                    vs = get_store()
                    for rid, e in id2emb.items():
                        dbx.update_resume_embedding(
                            conn, rid, _json.dumps(np.asarray(e).tolist()))
                        if vs.available():
                            vs.upsert_resume(rid, np.asarray(e, np.float32),
                                             {"type": "cv"})
                except Exception:
                    pass

            _SCREENING_JOBS[run_id]["note"] = "matching..."
            if ranker == "neural":
                # top_k <= 30: từ hạng 31 trở đi NeuralRanker không có s_cv (None), fusion không đọc được
                top = _neural.rank_candidates(
                    df, job_description=jd_text, job_skills=jd_skills,
                    text_column="Resume_anon", id_column="ID",
                    category_column="Category", top_k=min(body.top_k, 30))
            elif ranker == "fsegnn-pjf":
                # Giữ cùng hợp đồng API với NeuralRanker: chỉ persist Top-30.
                top = _fsegnn_pjf.rank_candidates(
                    df, job_description=jd_text, job_skills=jd_skills,
                    text_column="Resume_anon", id_column="ID",
                    category_column="Category", top_k=min(body.top_k, 30))
            elif ranker == "confit-v2":
                # Chấm mọi CV nên không giới hạn Top-30. Truyền _llm lúc gọi vì /llm/config có thể thay đối tượng này.
                top = _confit.rank_candidates(
                    df, job_description=format_job(job["title"], job["description"], jd_skills),
                    text_column="Resume_anon", id_column="ID",
                    category_column="Category", top_k=body.top_k, job_id=job_id, llm=_llm,
                    progress=lambda note: _SCREENING_JOBS[run_id].update(note=note))
            else:
                top = _greedy.rank_candidates(
                    df, job_description=jd_text, job_skills=jd_skills,
                    text_column="Resume_str", id_column="ID",
                    category_column="Category", top_k=body.top_k)

            tfidf_map, kw_map = {}, {}
            baselines_ran = False
            if body.use_baselines:
                baselines_ran = True
                for r in _tfidf.rank_candidates(
                        df, jd_text, text_column="Resume_str",
                        id_column="ID", category_column="Category",
                        top_k=len(df)):
                    tfidf_map[r["resume_id"]] = r["tfidf_score"]
                for r in _keyword.rank_candidates(
                        df, jd_skills or jd_text, text_column="Resume_str",
                        id_column="ID", category_column="Category",
                        top_k=len(df)):
                    kw_map[r["resume_id"]] = r["keyword_score"]

            _require_open_job(conn, job_id, writing=True)
            excerpts = {r["resume_id"]: r.get("injection_excerpt") or "" for r in resumes}
            for res in top:
                rid = res["resume_id"]
                res["injection_excerpt"] = excerpts.get(rid, "")
                if res["s_cv"] is None:   # không lưu dòng không có điểm: fusion làm float(s_cv_final)
                    continue
                dbx.upsert_screening_result(
                    conn, job_id=job_id, resume_id=rid,
                    s_cv_tfidf=tfidf_map.get(rid) if baselines_ran else None,
                    s_cv_keyword=kw_map.get(rid) if baselines_ran else None,
                    s_cv_sbert=res["doc_sim"],
                    s_cv_greedy=res["skill_coverage"],
                    s_cv_final=res["s_cv"],
                    matched_skills=res["matched_skills"],
                    rank=res["rank"], ranker_name=ranker,
                    model_version=res.get("model_version") or (
                        "neural-minilm-ce-seed13" if ranker == "neural" else "greedy-v1"),
                )
            dbx.insert_audit(conn, actor=auth.actor(), action="run_screening",
                             payload={"job_id": job_id, "top_k": body.top_k,
                                      "n_resumes": len(df), "async": True})
        _SCREENING_JOBS[run_id].update(status="done", count=len(top),
                                       ranker=ranker, results=top)
    except Exception as e:
        _SCREENING_JOBS[run_id].update(status="error",
                                       note=f"{type(e).__name__}: {e}")


@app.post("/api/v1/screening/top-k/{job_id}")
async def run_screening(job_id: str, body: ScreeningRunIn):
    """B2 — screening chạy nền; trả run_id ngay để poll /screening/run/{id}."""
    with dbx.get_conn() as conn:
        _require_open_job(conn, job_id)
    run_id = dbx._new_id()
    _SCREENING_JOBS[run_id] = {"status": "queued", "job_id": job_id}
    asyncio.get_event_loop().run_in_executor(
        None, _do_screening, run_id, job_id, body)
    return {"run_id": run_id, "job_id": job_id, "status": "queued"}


@app.get("/api/v1/screening/run/{run_id}")
def get_screening_run(run_id: str):
    """Poll trạng thái screening nền."""
    st = _SCREENING_JOBS.get(run_id)
    if not st:
        raise HTTPException(404, "Không tìm thấy lần xếp hạng này.")
    return {"run_id": run_id, **st}


@app.get("/api/v1/screening/{job_id}")
def get_screening(job_id: str, top_k: Optional[int] = Query(None, ge=1)):
    with dbx.get_conn() as conn:
        return {"job_id": job_id,
                "results": dbx.list_screening_for_job(conn, job_id, top_k=top_k)}

def _session_or_404(session_id: str) -> Dict[str, Any]:
    """Lấy session đang mở; F — nếu không có trong RAM (server restart) thì
    thử khôi phục từ interview_sessions.state_json."""
    sess = _ENGINES.get(session_id)
    if sess:
        return sess
    with dbx.get_conn() as conn:
        db_sess = dbx.get_session(conn, session_id)
        if not db_sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        if db_sess["status"] not in ("active", "pending", "flagged"):
            raise HTTPException(404, "Phiên này đã kết thúc.")
        st_json = dbx.load_session_state(conn, session_id)
        if not st_json:
            raise HTTPException(404, "Phiên này không còn dữ liệu để làm tiếp.")
        engine = InterviewEngine(llm=_llm)
        st = new_state(session_id, st_json.get("jd_text", ""),
                       st_json.get("cv_text", ""),
                       jd_skills=st_json.get("jd_skills", []),
                       max_questions=st_json.get("max_questions", 6))
        st.update(st_json)  
        sess = {
            "engine": engine, "state": st,
            "candidate_id": db_sess["candidate_id"], "job_id": db_sess["job_id"],
            "mode": db_sess["mode"], "lock": asyncio.Lock(),
            "flag_count": len([f for f in st.get("flags", [])]),
            "restored": True,
        }
        _ENGINES[session_id] = sess
        return sess


@app.post("/api/v1/interview/start", status_code=201)
def start_interview(body: InterviewStartIn):
    if body.mode == "video":
        dbx.ensure_video_mode()
    with dbx.get_conn() as conn:
        job = _require_open_job(conn, body.job_id)
        cand = conn.execute(
            "SELECT * FROM candidates WHERE candidate_id=?",
            (body.candidate_id,)).fetchone()
        if not cand:
            raise HTTPException(404, "Không tìm thấy ứng viên.")
        r = conn.execute(
            "SELECT * FROM resumes WHERE candidate_id=? AND (job_id=? OR job_id IS NULL)"
            " ORDER BY created_at DESC LIMIT 1",
            (body.candidate_id, body.job_id)).fetchone()
        cv_text = (r["cleaned_text"] or r["anonymized_text"]) if r else ""
        jd_skills = [s.strip() for s in (job["required_skills"] or "").split(",")
                     if s.strip()]

    # LLM soạn câu hỏi ngoài giao dịch, để không khóa DB khi ứng viên khác đang trả lời.
    engine = InterviewEngine(llm=_llm)
    # B — must_have/nice_to_have tách từ job fields
    must = [s.strip() for s in (job.get("must_have_skills") or "").split(",")
            if s.strip()]
    nice = [s.strip() for s in (job.get("nice_to_have") or "").split(",")
            if s.strip()]
    st = new_state("",
                   jd_text=f"{job['title']}\n{job['description']}",
                   cv_text=cv_text, jd_skills=jd_skills,
                   max_questions=body.max_questions,
                   seniority=body.seniority,   # C2
                   company_context=job.get("company_context") or "",
                   must_have=must, nice_to_have=nice)
    q1 = engine.start(st)

    with dbx.get_conn() as conn:
        _require_open_job(conn, body.job_id, writing=True)
        session_id = st["session_id"] = dbx.create_session(conn, body.candidate_id, body.job_id,
                                                           mode=body.mode)
        dbx.update_session_status(conn, session_id, "active", set_started=True)
        link = auth.create_link(conn, session_id) if body.mode == "video" else None
        if body.mode == "video":
            conn.execute("INSERT INTO video_retention VALUES (?,?)", (session_id, dbx.get_video_policy(conn)))
        _ENGINES[session_id] = {
            "engine": engine, "state": st, "candidate_id": body.candidate_id,
            "job_id": body.job_id, "mode": body.mode,
            "lock": asyncio.Lock(),             
            "flag_count": 0,                   
        }
        dbx.save_session_state(conn, session_id, st) 
        dbx.insert_transcript(conn, session_id, 0, "agent", q1)
        dbx.insert_audit(conn, session_id=session_id, actor=auth.actor(),
                         action="start_interview",
                         payload={"mode": body.mode,
                                  "max_questions": body.max_questions})
        return {"session_id": session_id, "first_question": q1,
                "max_questions": body.max_questions, "mode": body.mode, "link": link}


@app.post("/api/v1/interview/{session_id}/link")
def renew_link(session_id: str):
    """Tạo liên kết mới cho ứng viên; link cũ hết tác dụng ngay."""
    with dbx.get_conn() as conn:
        sess = dbx.get_session(conn, session_id)
        if not sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        if sess["mode"] != "video" or sess["status"] == "completed":
            raise HTTPException(409, "Chỉ tạo được liên kết cho phiên video chưa hoàn tất.")
        link = auth.create_link(conn, session_id)
        dbx.insert_audit(conn, session_id=session_id, actor=auth.actor(), action="create_link")
    return link


@app.delete("/api/v1/interview/{session_id}/link")
def revoke_link(session_id: str):
    with dbx.get_conn() as conn:
        conn.execute("DELETE FROM interview_links WHERE session_id=?", (session_id,))
        dbx.insert_audit(conn, session_id=session_id, actor=auth.actor(), action="revoke_link")
    return {"ok": True}


def _process_answer(session_id: str, sess: Dict[str, Any], text: str,
                    body: Optional[AnswerIn] = None,
                    audio_bytes: Optional[bytes] = None,
                    audio_mime: str = "audio/webm",
                    audio_duration_ms: Optional[int] = None) -> Dict[str, Any]:
    """
    Nạp câu trả lời vào engine -> persist transcript/audio_recording/evaluation/session status.
    Dùng chung cho submit_answer (text) và submit_audio (STT->text + lưu voice raw vào DB).
    MUST be called under sess["lock"] để tránh race khi audio+text cùng session.
    """
    st = sess["state"]
    engine: InterviewEngine = sess["engine"]

    result = engine.answer(st, text, spoken=body is None)   # câu gõ tay luôn có body
    transcript = st["transcript"]

    last_cand = next((t for t in reversed(transcript)
                      if t.get("speaker") == "candidate"), None)
    last_agent = transcript[-1] if transcript and transcript[-1].get("speaker") == "agent" else None

    with dbx.get_conn() as conn:
        if last_cand is not None:
            tid = dbx.insert_transcript(
                conn, session_id, last_cand["turn_index"], "candidate", last_cand["content"],
                injection_flag=last_cand.get("injection_flag", False),
                injection_reason=last_cand.get("injection_reason", ""),
                raw_content=last_cand.get("raw_content", ""))
            result["transcript_id"] = tid
            if audio_bytes:
                aid = dbx.insert_audio_recording(
                    conn, session_id, tid, audio_bytes,
                    mime_type=audio_mime, duration_ms=audio_duration_ms)
                result["audio_id"] = aid
            if last_cand.get("scores") and counts_in_score(last_cand):
                dbx.insert_evaluation(conn, session_id, tid, last_cand["scores"])

        nxt = result.get("next_question")
        if nxt and last_agent is not None:
            dbx.insert_transcript(conn, session_id, last_agent["turn_index"],
                                  "agent", nxt)

        if result["done"]:
            dbx.update_session_status(conn, session_id, "completed",
                                      set_ended=True)
            dbx.insert_evaluation(conn, session_id, None,
                                  {"s_interview": st.get("s_interview", 0.0),
                                   "rationale": "session aggregate"})
        elif result["flagged"]:
            sess["flag_count"] = sess.get("flag_count", 0) + 1
            if sess["flag_count"] >= 3:
                dbx.update_session_status(conn, session_id, "flagged")
            else:
                dbx.update_session_status(conn, session_id, "active")

        cheat_flags: List[str] = []
        if body is not None and (body.duration_ms is not None or body.paste_used):
            wc = body.word_count or len(text.split())
            wpm = wc / (body.duration_ms / 60000.0) if body.duration_ms else None
            if body.paste_used:
                cheat_flags.append("paste")
            if wpm and wpm > 120:
                cheat_flags.append("fast_typing")
            if cheat_flags:
                st.setdefault("flags", []).append(f"anti_cheat:{','.join(cheat_flags)}")
                dbx.insert_audit(conn, session_id=session_id, actor="system",
                                 action="anti_cheat",
                                 payload={"flags": cheat_flags,
                                          "wpm": round(wpm or 0, 1),
                                          "word_count": wc,
                                          "duration_ms": body.duration_ms})
                result["anti_cheat"] = {
                    "flags": cheat_flags,
                    "wpm": round(wpm or 0, 1),
                    "note": "suspicious input pattern — flagged for HR review",
                }

        dbx.save_session_state(conn, session_id, st)

    return result


@app.post("/api/v1/interview/{session_id}/answer")
async def submit_answer(session_id: str, body: AnswerIn):
    sess = _session_or_404(session_id)
    if sess.get("mode") == "voice":
        raise HTTPException(400, "Phiên này chỉ nhận câu trả lời bằng giọng nói.")
    if sess.get("mode") == "video":
        raise HTTPException(400, "Phiên này chỉ nhận câu trả lời bằng video.")
    async with sess["lock"]:
        return await run_in_threadpool(_process_answer, session_id, sess, body.text, body)


@app.post("/api/v1/interview/{session_id}/transcribe")
async def transcribe_audio_only(
    session_id: str,
    file: UploadFile = File(...),
):
    """Chỉ phiên âm voice -> text để ứng viên xem và chỉnh sửa trước khi bấm Gửi."""
    _session_or_404(session_id)
    if not _stt.available():
        raise HTTPException(501, "STT backend unavailable (faster-whisper/model missing)")
    audio = await file.read()
    if not audio:
        raise HTTPException(400, "Tệp ghi âm không có dữ liệu.")
    text = await run_in_threadpool(_stt.transcribe, audio)
    return {"text": text}


@app.post("/api/v1/interview/{session_id}/audio")
async def submit_audio(
    session_id: str,
    file: UploadFile = File(...),
    text: Optional[str] = Form(None),
    duration_ms: Optional[int] = Form(None),
):
    """
    Nhận file voice raw (+ tùy chọn transcript `text` ứng viên đã kiểm tra/chỉnh sửa).
    Nếu `text` chưa truyền thì tự STT bằng faster-whisper (không chèn initial_prompt).
    Lưu cả transcript và voice raw (BLOB) vào SQLite DB rồi chạy pipeline chấm điểm & hỏi tiếp.
    """
    sess = _session_or_404(session_id)
    if sess.get("mode") == "video":
        raise HTTPException(400, "Phiên này chỉ nhận câu trả lời bằng video.")
    audio = await file.read()
    if not audio:
        raise HTTPException(400, "Tệp ghi âm không có dữ liệu.")
    mime_type = (file.content_type or "audio/webm").split(";")[0].strip() or "audio/webm"

    final_text = (text or "").strip()
    if not final_text:
        if not _stt.available():
            raise HTTPException(501, "STT backend unavailable (faster-whisper/model missing)")
        final_text = await run_in_threadpool(_stt.transcribe, audio)

    if not final_text.strip():
        return {"text": "", "audio_id": None, "transcript_id": None,
                "answer_result": None, "note": "no speech detected"}
    async with sess["lock"]:
        result = await run_in_threadpool(
            _process_answer, session_id, sess, final_text, None, audio, mime_type, duration_ms
        )
    return {
        "text": final_text,
        "audio_id": result.get("audio_id"),
        "transcript_id": result.get("transcript_id"),
        "answer_result": result,
    }


@app.get("/api/v1/candidate/{token}")
def candidate_room(token: str):
    """Phòng phỏng vấn của ứng viên. Không trả điểm, cờ, mã phiên hay câu hỏi chưa mở."""
    link = auth.resolve_link(token)
    with dbx.get_conn() as conn:
        turns = dbx.list_transcripts(conn, link["session_id"])
        question = sum(t["speaker"] == "agent" for t in turns)
        is_open = answer_clock.is_open(conn, link["session_id"], question)
    if turns and turns[-1]["speaker"] == "agent" and not is_open:
        turns.pop()
    return {"contact_submitted": bool(link["contact_submitted"]),
            "full_name": link["full_name"], "job_title": link["job_title"], "question": question, "opened": is_open,
            "transcript": [{"speaker": t["speaker"], "content": t["content"]} for t in turns]}


def _current_question(sess: Dict[str, Any], question: int) -> str:
    """Nội dung câu hỏi đang chờ trả lời; 409 nếu `question` không phải câu đó."""
    state = sess["state"]
    asked = [t for t in state["transcript"] if t.get("speaker") == "agent"]
    if state.get("done") or len(asked) != question:
        raise HTTPException(409, "Câu hỏi này đã có câu trả lời.")
    return asked[-1].get("content", "")


@app.post("/api/v1/candidate/{token}/question/{number}/open")
def open_question(token: str, number: int = PathParam(ge=1)):
    """Ứng viên bấm sang câu hỏi: từ lúc này họ mới biết nội dung."""
    session_id = auth.ready_session(token)
    content = _current_question(_session_or_404(session_id), number)
    with dbx.get_conn() as conn:
        answer_clock.open_question(conn, session_id, number)
        return {"content": content, "expired": answer_clock.expired(conn, session_id, number)}


def _require_open(conn, session_id: str, number: int) -> None:
    if not answer_clock.is_open(conn, session_id, number):
        raise HTTPException(409, "Câu hỏi này chưa được mở.")


@app.get("/api/v1/candidate/{token}/question/{number}/speech")
def candidate_question(token: str, number: int = PathParam(ge=1)):
    session_id = auth.ready_session(token)
    with dbx.get_conn() as conn:
        _require_open(conn, session_id, number)
    return read_question(session_id, number)


@app.post("/api/v1/candidate/{token}/question/{number}/start")
def start_question(token: str, number: int = PathParam(ge=1)):
    """AI đọc xong câu hỏi: đồng hồ chạy. Gọi lại nghĩa là ghi lại, xem `answer_clock`."""
    session_id = auth.ready_session(token)
    _current_question(_session_or_404(session_id), number)
    with dbx.get_conn() as conn:
        _require_open(conn, session_id, number)
        return {"remaining": answer_clock.start(conn, session_id, number)}


async def _finish_question(session_id: str, sess: Dict[str, Any], question: int, text: str,
                           silence: Optional[float], away: int, path=None) -> Dict[str, Any]:
    """Lưu và chấm câu trả lời. Giữ video `path` nếu có. MUST NOT hold sess["lock"]."""
    async with sess["lock"]:
        _current_question(sess, question)
        before = copy.deepcopy(sess["state"])
        try:
            result = await run_in_threadpool(_process_answer, session_id, sess, text)
        except Exception:
            # DB đã rollback; trả state về câu hỏi cũ để ứng viên gửi lại được.
            sess["state"] = before
            raise
    log = logging.getLogger(__name__)
    tid = result.get("transcript_id")
    if tid:
        def save_signals():
            with dbx.get_conn() as conn:
                answer_clock.finish(conn, session_id, question, tid, silence, away)
        try:
            await run_in_threadpool(save_signals)
        except Exception:  # câu trả lời đã lưu; thiếu dấu hiệu tham khảo không được chặn phỏng vấn
            log.exception("Could not save answer signals for %s", session_id)
        if path is not None:
            await run_in_threadpool(confidence_worker.hold, session_id, tid, path, bool(text))
        if result.get("done"):
            confidence_worker.wake()
            try:
                await run_in_threadpool(run_fusion, session_id, FuseIn())
            except Exception:  # câu trả lời đã lưu; HR vẫn tính lại được
                log.exception("Fusion failed for %s", session_id)
    if result.get("next_question"):
        try:  # đọc sẵn, để bấm sang câu mới là nghe được ngay
            await run_in_threadpool(_tts.speak, result["next_question"])
        except Exception as exc:
            log.warning("Question voice unavailable: %s", exc)
    # Ứng viên chỉ biết đã có câu mới hay chưa; điểm và cờ chỉ HR xem được.
    return {"text": text, "done": bool(result.get("done"))}


@app.post("/api/v1/candidate/{token}/question/{number}/skip")
async def skip_question(token: str, number: int = PathParam(ge=1), away: int = Query(0, ge=0, le=999)):
    """Hết giờ mà không có video nào, ví dụ đóng trang giữa chừng: ghi nhận là không trả lời."""
    session_id = await run_in_threadpool(auth.ready_session, token)
    sess = _session_or_404(session_id)
    _current_question(sess, number)

    def expired():
        with dbx.get_conn() as conn:
            return answer_clock.expired(conn, session_id, number)

    if not await run_in_threadpool(expired):
        raise HTTPException(425, "Câu hỏi này vẫn còn thời gian.")
    return await _finish_question(session_id, sess, number, "", None, away)


@app.post("/api/v1/candidate/{token}/video")
async def submit_video(token: str, request: Request, question: int, away: int = Query(0, ge=0, le=999)):
    """`question`: số câu hỏi ứng viên đang thấy. Lệch với phiên -> 409, không chấm lại."""
    session_id = await run_in_threadpool(auth.ready_session, token)
    sess = _session_or_404(session_id)
    path = interview_video.new_path()
    try:
        await asyncio.wait_for(interview_video.receive(request, path), timeout=90)
        _current_question(sess, question)
        signal = await run_in_threadpool(interview_video.decode, path)
        if not await run_in_threadpool(_stt.available):
            raise HTTPException(503, "Chưa bật nhận diện giọng nói.")
        silence = await run_in_threadpool(interview_video.speech_start, signal)
        text = (await run_in_threadpool(_stt.transcribe, signal)).strip()
        if text and silence:
            await run_in_threadpool(interview_video.skip_silence, path, signal, silence)
        return await _finish_question(session_id, sess, question, text, silence, away, path)
    except asyncio.TimeoutError:
        raise HTTPException(408, "Video tải lên quá lâu.")
    finally:
        interview_video.cleanup(path)  # không làm gì nếu video đã được giữ lại


class VideoPolicyIn(BaseModel):
    days: Literal[7, 14, 21]


@app.get("/api/v1/video-policy")
def get_video_policy():
    with dbx.get_conn() as conn:
        return {"days": dbx.get_video_policy(conn), "options": dbx.VIDEO_DAYS}


@app.put("/api/v1/video-policy")
def set_video_policy(body: VideoPolicyIn):
    """Chỉ áp dụng cho phiên tạo sau đó, phiên cũ giữ thời hạn lúc tạo."""
    with dbx.get_conn() as conn:
        before = dbx.get_video_policy(conn)
        dbx.set_video_policy(conn, body.days)
        dbx.insert_audit(conn, auth.actor(), "set_video_policy", payload={"before": before, "after": body.days})
    return get_video_policy()


def _review_clips(session_id: str):
    """Thời hạn của phiên và các video HR còn được xem: {transcript_id: (đường dẫn, giờ UNIX phải xóa)}."""
    with dbx.get_conn() as conn:
        days = dbx.get_session_video_days(conn, session_id)
        ids = [r[0] for r in conn.execute(
            "SELECT transcript_id FROM transcripts WHERE session_id=? AND speaker='candidate'"
            " ORDER BY turn_index", (session_id,))]
    clips = {}
    for tid in ids if days else ():
        path = interview_video.held_path(tid)
        try:
            deadline = interview_video.expires_at(path, days)
        except FileNotFoundError:
            continue
        if time.time() < deadline:  # quá hạn nhưng chưa tới lượt dọn thì cũng không cho xem
            clips[tid] = (path, deadline)
    return days, clips


@app.get("/api/v1/interview/{session_id}/videos")
def list_videos(session_id: str):
    days, clips = _review_clips(session_id)
    return {"days": days, "videos": [{"transcript_id": tid, "expires_at": int(deadline)}
                                     for tid, (_, deadline) in clips.items()]}


@app.get("/api/v1/interview/{session_id}/video/{transcript_id}")
def get_video(session_id: str, transcript_id: str):
    """HR xem lại video một câu trả lời, tua được."""
    clip = _review_clips(session_id)[1].get(transcript_id)
    if not clip:
        raise HTTPException(404, "Video không còn hoặc đã hết thời hạn lưu.")
    return FileResponse(interview_video.playable(clip[0]), media_type="video/webm",
                        headers={"Cache-Control": "no-store"})


@app.get("/api/v1/interview/{session_id}/question/{number}/speech")
def read_question(session_id: str, number: int = PathParam(ge=1)):
    """Câu hỏi thứ `number` của phiên dưới dạng WAV. Không nhận chữ tùy ý từ client."""
    with dbx.get_conn() as conn:
        row = conn.execute(
            "SELECT content FROM transcripts WHERE session_id=? AND speaker='agent'"
            " ORDER BY turn_index LIMIT 1 OFFSET ?", (session_id, number - 1)).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy câu hỏi.")
    try:
        return Response(_tts.speak(row["content"]), media_type="audio/wav")
    except TTSUnavailable as exc:
        logging.getLogger(__name__).warning("Question voice unavailable: %s", exc)
        raise HTTPException(503, "Chưa bật giọng đọc câu hỏi.")


@app.get("/api/v1/interview/{session_id}/confidence")
def list_confidence(session_id: str):
    # Đọc thư mục trước DB: kết quả luôn được ghi trước khi video bị xóa.
    held = interview_video.held()
    with dbx.get_conn() as conn:
        dbx.ensure_confidence(conn)
        rows = [dict(row) for row in conn.execute("""
            SELECT v.transcript_id, v.status, v.score FROM video_confidence v
            JOIN transcripts t ON t.transcript_id=v.transcript_id
            WHERE t.session_id=? ORDER BY t.turn_index
        """, (session_id,))]
    for row in rows:
        if row["status"] == "pending" and row["transcript_id"] not in held:
            row["status"] = "unavailable"
    return rows


@app.get("/api/v1/interview/audio/{audio_id}")
def get_interview_audio(audio_id: str):
    """Phát lại bản ghi âm voice raw đã lưu trong SQLite."""
    with dbx.get_conn() as conn:
        rec = dbx.get_audio_recording(conn, audio_id)
    if not rec or not rec.get("audio_blob"):
        raise HTTPException(404, "Không tìm thấy bản ghi âm.")
    return Response(
        content=bytes(rec["audio_blob"]),
        media_type=rec.get("mime_type") or "audio/webm",
        headers={
            "Accept-Ranges": "bytes",
            "Content-Disposition": f'inline; filename="voice_{audio_id[:8]}.webm"',
        },
    )


@app.get("/api/v1/interview/{session_id}/transcript")
def get_transcript(session_id: str):
    with dbx.get_conn() as conn:
        sess = dbx.get_session(conn, session_id)
        if not sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        return {"session": sess,
                "transcript": dbx.list_transcripts(conn, session_id),
                "evaluations": dbx.list_evaluations(conn, session_id)}
def _scored_transcript(conn, session_id: str) -> List[Dict[str, Any]]:
    """Transcript kèm điểm từng câu; câu không được tính điểm thì không có `scores`."""
    scores = {e["transcript_id"]: {k: e[k] for k in ("relevance", "completeness", "coherence",
                                                     "accuracy", "s_interview", "rationale")}
              for e in dbx.list_evaluations(conn, session_id) if e["transcript_id"]}
    turns = dbx.list_transcripts(conn, session_id)
    for t in turns:
        t["scores"] = scores.get(t["transcript_id"])
    return turns


def _latest_screening(conn, sess: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT sr.* FROM screening_results sr JOIN resumes r ON r.resume_id=sr.resume_id"
        " WHERE sr.job_id=? AND r.candidate_id=? ORDER BY sr.created_at DESC LIMIT 1",
        (sess["job_id"], sess["candidate_id"])).fetchone()
    return dict(row) if row else None


def _explain(conn, session_id: str, fusion: Dict[str, Any], scr: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return build_explainability(
        fusion, matched_skills=(dbx._json_loads(scr["matched_skills"]) or []) if scr else [],
        transcript_turns=_scored_transcript(conn, session_id), screening_row=scr)


@app.post("/api/v1/fusion/{session_id}")
def run_fusion(session_id: str, body: FuseIn):
    """Tính S_Final = α·S_CV + β·S_Interview; ghi fusion_results + trả explain JSON."""
    with dbx.get_conn() as conn:
        sess = dbx.get_session(conn, session_id)
        if not sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        job = dbx.get_job(conn, sess["job_id"])
        if not job:
            raise HTTPException(404, "Không tìm thấy vị trí này.")

        alpha = body.alpha if body.alpha is not None else job["alpha_weight"]
        beta = body.beta if body.beta is not None else job["beta_weight"]

        scr = _latest_screening(conn, sess)
        s_cv = float(scr["s_cv_final"]) if scr else 0.0
        s_interview = 0.0
        if session_id in _ENGINES:
            s_interview = float(_ENGINES[session_id]["state"].get("s_interview", 0.0))
        else:
            row = conn.execute(
                "SELECT s_interview FROM evaluations WHERE session_id=?"
                " AND transcript_id IS NULL ORDER BY created_at DESC LIMIT 1",
                (session_id,)).fetchone()
            if row and row["s_interview"] is not None:
                s_interview = float(row["s_interview"])
            else:
                row2 = conn.execute(
                    "SELECT AVG(s_interview) m FROM evaluations WHERE session_id=?"
                    " AND transcript_id IS NOT NULL", (session_id,)).fetchone()
                s_interview = float(row2["m"] or 0.0)

        fusion = fuse_scores(s_cv, s_interview, alpha, beta)
        dbx.upsert_fusion_result(
            conn, session_id, fusion["s_cv"], fusion["s_interview"],
            fusion["alpha"], fusion["beta"], fusion["s_final"],
            fusion["delta_pct"], fusion["is_discrepancy_flag"])
        old = dbx.get_fusion_for_session(conn, session_id)
        if old.get("hr_s_cv") is not None or old.get("hr_s_interview") is not None:   # trọng số có thể vừa đổi
            dbx.apply_hr_override(conn, session_id, old["hr_s_cv"], old["hr_s_interview"], _hr_total(old),
                                  old.get("hr_cv_reason"), old.get("hr_interview_reason"),
                                  old["hr_overridden_by"])
        dbx.insert_audit(conn, session_id=session_id, actor=auth.actor(),
                         action="run_fusion", payload=fusion)
        return {"session_id": session_id, "fusion": fusion,
                "explain": _explain(conn, session_id, fusion, scr)}


@app.get("/api/v1/fusion/{session_id}")
def get_fusion(session_id: str):
    with dbx.get_conn() as conn:
        sess = dbx.get_session(conn, session_id)
        if not sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        fusion = dbx.get_fusion_for_session(conn, session_id)
        if not fusion:
            raise HTTPException(404, "Phiên này chưa có điểm tổng.")
        return {"session_id": session_id, "fusion": fusion,
                "explain": _explain(conn, session_id, fusion, _latest_screening(conn, sess))}


def _hr_total(f: Dict[str, Any]) -> float:
    """Điểm tổng tính lại: điểm nào HR không sửa thì lấy điểm AI, trọng số giữ như lúc chấm."""
    cv = f["s_cv"] if f["hr_s_cv"] is None else f["hr_s_cv"]
    interview = f["s_interview"] if f["hr_s_interview"] is None else f["hr_s_interview"]
    return fuse_scores(cv, interview, f["alpha"], f["beta"])["s_final"]


@app.post("/api/v1/fusion/{session_id}/override")
def hr_override(session_id: str, body: OverrideIn):
    """HR sửa điểm CV, điểm phỏng vấn hoặc cả hai; điểm tổng tự tính lại, điểm của AI vẫn giữ.

    Nhật ký ghi cặp điểm AI - HR kèm tên mô hình, để sau này dùng hiệu chỉnh hai mô hình.
    """
    if body.s_cv is None and body.s_interview is None:
        raise HTTPException(400, "Hãy nhập điểm CV hoặc điểm phỏng vấn cần sửa.")
    cv_reason = body.cv_reason.strip() if body.s_cv is not None else None
    interview_reason = body.interview_reason.strip() if body.s_interview is not None else None
    if cv_reason == "" or interview_reason == "":
        raise HTTPException(400, "Hãy ghi lý do cho từng điểm đã sửa.")
    with dbx.get_conn() as conn:
        sess = dbx.get_session(conn, session_id)
        if not sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        f = dbx.get_fusion_for_session(conn, session_id)
        if not f:
            raise HTTPException(400, "Phiên này chưa có điểm tổng để sửa.")
        total = _hr_total({**f, "hr_s_cv": body.s_cv, "hr_s_interview": body.s_interview})
        dbx.apply_hr_override(conn, session_id, body.s_cv, body.s_interview, total,
                              cv_reason, interview_reason, auth.actor())
        scr = _latest_screening(conn, sess) or {}
        dbx.insert_audit(conn, session_id=session_id, actor=auth.actor(), action="override_score", payload={
            "ai": {"s_cv": f["s_cv"], "s_interview": f["s_interview"], "s_final": f["s_final"]},
            "hr": {"s_cv": body.s_cv, "s_interview": body.s_interview, "s_final": total},
            "cv_model": scr.get("model_version"), "cv_reason": cv_reason, "interview_reason": interview_reason})
        return dbx.get_fusion_for_session(conn, session_id)
@app.get("/api/v1/evaluations/{session_id}")
def get_evaluation(session_id: str):
    with dbx.get_conn() as conn:
        sess = dbx.get_session(conn, session_id)
        if not sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        return {
            "session": sess,
            "transcript": dbx.list_transcripts(conn, session_id),
            "evaluations": dbx.list_evaluations(conn, session_id),
            "fusion": dbx.get_fusion_for_session(conn, session_id),
            "audit": dbx.list_audit_for_session(conn, session_id),
            "signals": answer_clock.signals(conn, session_id),
        }


@app.get("/api/v1/status")
def get_status():
    """B6 — trạng thái + latency perkiraan từng service cho status page."""
    import time
    t0 = time.time()
    db_ok = False
    try:
        with dbx.get_conn() as conn:
            conn.execute("SELECT 1")
        db_ok = True
    except Exception:
        pass
    db_ms = round((time.time() - t0) * 1000, 1)

    t0 = time.time()
    llm_ok = _llm.available()
    llm_ms = round((time.time() - t0) * 1000, 1)

    t0 = time.time()
    emb_ok = False
    try:
        _embedder.encode("ping")
        emb_ok = True
    except Exception:
        pass
    emb_ms = round((time.time() - t0) * 1000, 1)

    t0 = time.time()
    vs_ok = False
    try:
        from backend.app.rag.vector_store import get_store
        vs_ok = get_store().available()
    except Exception:
        pass
    vs_ms = round((time.time() - t0) * 1000, 1)

    t0 = time.time()
    stt_ok = _stt.available()
    stt_ms = round((time.time() - t0) * 1000, 1)

    with dbx.get_conn() as conn:
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("jobs", "candidates", "resumes",
                            "screening_results", "interview_sessions",
                            "transcripts", "evaluations", "fusion_results")}

    return {
        "ok": db_ok and emb_ok,
        "version": "0.5.0",
        "services": [
            {"name": "database", "ok": db_ok, "ms": db_ms},
            {"name": "embedder", "ok": emb_ok, "ms": emb_ms, "backend": _embedder.backend},
            {"name": "llm", "ok": llm_ok, "ms": llm_ms, "backend": _llm.backend,
             "provider": _llm.provider, "model": _llm.model},
            {"name": "vector_store", "ok": vs_ok, "ms": vs_ms},
            {"name": "stt", "ok": stt_ok, "ms": stt_ms, "backend": _stt.backend or "none"},
        ],
        "counts": counts,
        "sessions_ram": len(_ENGINES),
    }
@app.post("/api/v1/resumes/bulk")
async def bulk_upload_resumes(
    files: List[UploadFile] = File(...),
    job_id: Optional[str] = Form(None),
    name_prefix: str = Form(""),
):
    """R1 — upload nhiều CV 1 lần. Trả per-file kết quả (ok/fail + lý do)."""
    results = []
    with dbx.get_conn() as conn:
        if job_id:
            _require_open_job(conn, job_id)
        for f in files:
            try:
                suffix = os.path.splitext(f.filename or "")[1].lower()
                fmt = detect_format("x" + suffix)
                if fmt is None:
                    results.append({"file": f.filename, "ok": False,
                                    "reason": f"unsupported {suffix}"})
                    continue
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
                tmp.write(await f.read()); tmp.close()
                raw = extract_text(tmp.name)
                try:
                    os.unlink(tmp.name)
                except OSError:
                    pass
                if not raw.strip():
                    results.append({"file": f.filename, "ok": False,
                                    "reason": "empty text"})
                    continue
                anon = _pii.remove_pii(raw)
                clean = _cleaner.clean_text(anon)
                excerpt = cv_injection_excerpt(raw)
                base_name = os.path.basename(f.filename or "cv")
                nm = base_name.rsplit(".", 1)[0][:40]
                slug = "".join(ch if ch.isalnum() else "_" for ch in nm.lower())[:16].strip("_") or "cv"
                unique_email = f"{slug}_{dbx._new_id()[:8]}@cv.local"
                if job_id and not conn.in_transaction:
                    _require_open_job(conn, job_id, writing=True)
                cid = dbx.create_candidate(conn, name_prefix + nm,
                                           unique_email, "")
                rid = dbx.create_resume(conn, cid, base_name,
                                        fmt, raw, anon, clean,
                                        job_id=job_id, injection_excerpt=excerpt)
                results.append({"file": f.filename, "ok": True,
                                "resume_id": rid, "candidate_id": cid,
                                "raw_len": len(raw), "injection_excerpt": excerpt})
            except HTTPException:
                raise
            except Exception as e:
                results.append({"file": f.filename, "ok": False,
                                "reason": f"{type(e).__name__}: {e}"})
        dbx.insert_audit(conn, actor=auth.actor(), action="bulk_upload",
                         payload={"n_files": len(files),
                                  "n_ok": sum(r["ok"] for r in results)})
    ok = sum(r["ok"] for r in results)
    return {"uploaded": ok, "failed": len(results) - ok, "results": results}
@app.get("/api/v1/evaluations/{session_id}/export")
def export_evaluation(session_id: str, fmt: str = "json"):
    """R4 — tải report đầy đủ (fusion + transcript + evals + audit + explain)
    dạng JSON hoặc text/markdown cho báo cáo."""
    with dbx.get_conn() as conn:
        sess = dbx.get_session(conn, session_id)
        if not sess:
            raise HTTPException(404, "Không tìm thấy phiên phỏng vấn.")
        ev = {
            "session": sess,
            "transcript": dbx.list_transcripts(conn, session_id),
            "evaluations": dbx.list_evaluations(conn, session_id),
            "fusion": dbx.get_fusion_for_session(conn, session_id),
            "audit": dbx.list_audit_for_session(conn, session_id),
        }
    if fmt == "md":
        f = ev["fusion"] or {}
        lines = [
            f"# Báo cáo phỏng vấn: {sess['full_name'] or 'Ứng viên ' + sess['candidate_id'][:8]}",
            "",
            f"Vị trí: {sess['job_title']}",
            "",
            "## Điểm",
            "",
        ]
        if f:
            lines += [f"- CV: {f['s_cv']} (tỷ trọng {f['alpha']})",
                      f"- Phỏng vấn: {f['s_interview']} (tỷ trọng {f['beta']})",
                      f"- Điểm tổng: {f['s_final']}"]
            if f.get("hr_override_score") is not None:
                parts = [f"{name} {f[key]} (lý do: {f[why]})" for name, key, why in (
                    ("CV", "hr_s_cv", "hr_cv_reason"), ("phỏng vấn", "hr_s_interview", "hr_interview_reason"))
                    if f.get(key) is not None]
                lines.append(f"- {f.get('hr_overridden_by') or 'HR'} sửa {', '.join(parts) or 'điểm tổng'}."
                             f" Điểm tổng sau khi sửa: {f['hr_override_score']}."
                             + (f" Lý do: {f['hr_override_reason']}" if f.get("hr_override_reason") else ""))
            lines.append(f"- Điểm CV và phỏng vấn lệch {f['delta_pct']}%"
                         + (", ngưỡng cảnh báo: 35%" if f["is_discrepancy_flag"] else ""))
        else:
            lines.append("Chưa có điểm tổng.")
        lines += ["", "## Câu hỏi và trả lời"]
        for t in ev["transcript"]:
            if t["speaker"] == "agent":
                lines += ["", f"### {t['content']}"]
                continue
            lines += ["", t["content"] or "Không có câu trả lời."]
            if t["injection_flag"]:
                suspected = (t["injection_reason"] or "").startswith(SUSPECTED)
                lines += ["", f"{'Cần HR xem lại' if suspected else 'Bị gắn cờ'}: {t['injection_reason']}"]
        from fastapi.responses import PlainTextResponse
        return PlainTextResponse("\n".join(lines),
                                 media_type="text/markdown")
    return ev
class InterviewStartInExt(InterviewStartIn):
    seniority: str = "mid"            # entry | mid | senior | lead
class TestIn(BaseModel):
    input: str = ""                 
    params: Dict[str, Any] = {}


_TEST_MODULES = [
    "parse", "pii", "clean", "skills", "embed",
    "greedy", "interviewer", "inspector", "evaluator",
    "llm", "stt", "fusion", "full_pipeline",
]


def _res(ok: bool, module: str, output: Any, note: str = "") -> Dict[str, Any]:
    return {"module": module, "ok": ok, "output": output, "note": note}


@app.get("/api/v1/test/modules")
def list_test_modules():
    """Các module có thể test trong Test Mode."""
    return {"modules": _TEST_MODULES}


@app.post("/api/v1/test/{module}")
def run_test(module: str, body: TestIn):
    """Chạy 1 module độc lập trên input để kiểm chứng (Tính năng 1).

    - parse: input=đường dẫn file -> raw text len + preview
    - pii:   input=text -> anonymized preview + số ký tự che
    - clean: input=text -> cleaned_text preview
    - skills:input=text -> canonical skills trích được
    - embed: input=text -> embedding dim + backend
    - greedy:input=text CV, params={jd_skills} -> matched_skills + coverage
    - interviewer: params={jd_text, jd_skills, cv_text} -> câu hỏi sinh ra
    - inspector: input=text -> {flag, type, reason}
    - evaluator: input=text, params={question,jd_skills} -> 4 tiêu chí
    - llm:   params={system,user} -> response + backend
    - stt:   params={sample_rate} -> trạng thái + transcribe silence
    - fusion:params={s_cv,s_interview,alpha,beta} -> S_Final + flag
    - full_pipeline: input=text CV -> parse->pii->clean->skills->embed->greedy
    """
    inp = body.input or ""
    p = body.params or {}

    try:
        if module == "parse":
            from backend.app.parser.file_parser import extract_text, detect_format
            fmt = detect_format(inp)
            if not fmt:
                return _res(False, module, None, "format không hỗ trợ hoặc thiếu đường dẫn")
            txt = extract_text(inp)
            return _res(bool(txt.strip()), module,
                        {"format": fmt, "len": len(txt), "preview": txt[:300]})

        if module == "pii":
            out = _pii.remove_pii(inp)
            return _res(len(out) < len(inp), module,
                        {"preview": out[:300], "removed_chars": len(inp) - len(out)})

        if module == "clean":
            out = _cleaner.clean_text(inp)
            return _res(bool(out), module, {"preview": out[:300], "len": len(out)})

        if module == "skills":
            from backend.app.rag.skills_vocab import extract_skills
            skills = extract_skills(inp)
            return _res(True, module, {"skills": skills, "count": len(skills)})

        if module == "embed":
            v = _embedder.encode(inp or "test")
            return _res(True, module,
                        {"backend": _embedder.backend, "dim": int(v.shape[-1])})

        if module == "greedy":
            jd_skills = p.get("jd_skills") or "Spark, SQL, ETL"
            jd_text = p.get("jd_text") or "Data Engineer with " + jd_skills
            df = pd.DataFrame([{"ID": "test", "Resume_str": inp, "Category": "test"}])
            res = _greedy.rank_candidates(
                df, jd_text, job_skills=jd_skills, top_k=1,
                text_column="Resume_str", id_column="ID", category_column="Category")
            return _res(bool(res), module, res[0] if res else {"matched": []})

        if module == "interviewer":
            from backend.app.agents.interviewer import InterviewerAgent
            from backend.app.agents.state import new_state
            ag = InterviewerAgent(llm=_llm)
            st = new_state("t", p.get("jd_text", "Data Engineer"),
                           inp or p.get("cv_text", ""),
                           jd_skills=p.get("jd_skills", ["Spark", "SQL"]).split(",") if isinstance(p.get("jd_skills"), str) else p.get("jd_skills", ["Spark", "SQL"]))
            q = ag.generate(st)
            return _res(bool(q), module, {"question": q, "backend": _llm.backend})

        if module == "inspector":
            from backend.app.agents.inspector import InspectorAgent
            ins = InspectorAgent(llm=_llm)
            v = ins.inspect(inp)
            return _res(True, module, v)

        if module == "evaluator":
            ev = EvaluatorAgent(llm=_llm)
            s = ev.score(p.get("question", "Tell me about your experience."),
                         inp, p.get("jd_skills", []))
            return _res(True, module, s)

        if module == "llm":
            system = p.get("system", "You are helpful.")
            user = p.get("user", "Say OK.")
            out = _llm.chat(system, user, max_tokens=60)
            return _res(bool(out), module,
                        {"backend": _llm.backend, "provider": _llm.provider,
                         "model": _llm.model, "response": out[:300]})

        if module == "stt":
            avail = _stt.available()
            import numpy as np
            txt = _stt.transcribe(np.zeros(16000, dtype=np.float32)) if avail else None
            return _res(avail, module,
                        {"backend": _stt.backend or "none",
                         "model": _stt.model_size, "silence_out": txt},
                        note="STT offline -> voice endpoint trả 501" if not avail else "")

        if module == "fusion":
            f = fuse_scores(float(p.get("s_cv", 0.7)),
                            float(p.get("s_interview", 0.5)),
                            float(p.get("alpha", 0.6)),
                            float(p.get("beta", 0.4)))
            return _res(True, module, f)

        if module == "full_pipeline":
            from backend.app.rag.skills_vocab import extract_skills
            raw = inp
            anon = _pii.remove_pii(raw)
            clean = _cleaner.clean_text(anon)
            skills = extract_skills(clean)
            emb = _embedder.encode(clean or "x")
            return _res(True, module, {
                "raw_len": len(raw), "anon_len": len(anon),
                "clean_len": len(clean), "skills": skills,
                "emb_dim": int(emb.shape[-1]), "emb_backend": _embedder.backend})

        return _res(False, module, None,
                    f"module '{module}' không tồn tại — xem /api/v1/test/modules")
    except Exception as e:
        return _res(False, module, None, f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host="0.0.0.0",
                port=int(os.environ.get("HR_API_PORT", "8000")), reload=True)
