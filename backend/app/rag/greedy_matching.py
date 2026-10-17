"""
Module: GreedyMatcher
Description: Thuật toán Greedy One-to-One Matching kết hợp ma trận Cosine Similarity
giữa tập kỹ năng ứng viên (S_CV) và yêu cầu công việc (S_JD) — TASK-2.4.

Ý tưởng:
  - Tách danh sách kỹ năng của CV và JD.
  - Embed từng kỹ năng (SBERT) -> ma trận tương đồng cosine (|S_JD| x |S_CV|).
  - Greedy matching: lặp chọn cặp (jd_skill, cv_skill) có similarity cao nhất còn lại,
    mỗi bên chỉ ghép 1 lần. Ngưỡng `threshold` loại cặp yếu.
  - Điểm bao phủ yêu cầu: coverage = sum(sim của cặp đã ghép) / |S_JD|.
    -> nhận diện transferable skills (vd Hadoop <-> Big Data) mà keyword-match bỏ sót.

Kết hợp điểm document-level (cosine toàn văn) thành S_CV:
    s_cv = w_doc * cosine(cv_emb, jd_emb) + w_skill * coverage
Trả về Top-K ứng viên + matched_skills làm bằng chứng giải trình.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from typing import List, Dict, Any, Tuple

import numpy as np
import pandas as pd

from backend.app.parser.text_cleaner import TextCleaner
from backend.app.rag.embedder import Embedder
from backend.app.rag.skills_vocab import (
    extract_skills as _extract_canonical,
    normalize_skill_list as _normalize_skills,
)


def _split_skills(skills_field: str) -> List[str]:
    """Tách chuỗi 'a, b, c' thành list kỹ năng sạch (giữ nguyên case cho readability)."""
    return [s.strip() for s in str(skills_field).split(",") if s.strip()]


def _extract_cv_skills(clean_text: str, jd_skill_set: set, vocab_extra: List[str]) -> List[str]:
    """
    Improve A: trích kỹ năng ứng viên theo CANONICAL form.

    - Chuẩn hóa JD skills + vocab_extra về canonical qua skills_vocab.
    - extract_skills() dùng word-boundary multi-word match + synonym alias
      -> bắt được paraphrase ("PyTorch" ≈ "deep learning framework").
    - Trả về list canonical unique — Greedy sau đó embed trên canonical.
    """
    candidates = _normalize_skills(list(jd_skill_set) + list(vocab_extra))
    return _extract_canonical(clean_text, vocab_extra=candidates)


class GreedyMatcher:
    def __init__(
        self,
        embedder: Embedder = None,
        w_doc: float = 0.5,
        w_skill: float = 0.5,
        match_threshold: float = 0.5,
    ):
        """
        Args:
            embedder        : Embedder (SBERT hoặc fallback) dùng chung
            w_doc / w_skill : trọng số trộn điểm document-level và skill-level
            match_threshold : ngưỡng cosine tối thiểu để một cặp skill được chấp nhận
        """
        self.cleaner = TextCleaner()
        self.embedder = embedder or Embedder()
        assert abs(w_doc + w_skill - 1.0) < 1e-6, "w_doc + w_skill phải bằng 1"
        self.w_doc = w_doc
        self.w_skill = w_skill
        self.match_threshold = match_threshold

    # ------------------------------------------------------------- greedy core
    def greedy_match(
        self,
        cv_skills: List[str],
        jd_skills: List[str],
    ) -> Tuple[float, List[Dict[str, Any]]]:
        """
        Greedy one-to-one matching trên ma trận cosine (jd x cv).

        Returns:
            coverage (float): điểm bao phủ yêu cầu trong [0,1] — cao = CV đáp ứng tốt JD
            pairs (list): [{jd_skill, cv_skill, similarity}] các cặp đã ghép (bằng chứng)
        """
        if not jd_skills:
            return 0.0, []
        if not cv_skills:
            return 0.0, []

        cv_emb = self.embedder.encode(cv_skills)   # (n_cv, d)
        jd_emb = self.embedder.encode(jd_skills)   # (n_jd, d)
        sim = self.embedder.cosine(jd_emb, cv_emb)  # (n_jd, n_cv)
        sim = np.asarray(sim, dtype=np.float32)

        n_jd, n_cv = sim.shape
        used_jd, used_cv = np.zeros(n_jd, bool), np.zeros(n_cv, bool)
        pairs = []

        # Greedy: chọn cặp similarity cao nhất còn lại cho đến khi hết cặp hợp lệ
        while True:
            masked = sim.copy()
            masked[used_jd, :] = -1
            masked[:, used_cv] = -1
            i, j = np.unravel_index(np.argmax(masked), masked.shape)
            best = masked[i, j]
            if best < self.match_threshold or best < 0:
                break
            used_jd[i] = True
            used_cv[j] = True
            pairs.append({
                "jd_skill": jd_skills[i],
                "cv_skill": cv_skills[j],
                "similarity": round(float(best), 4),
            })
            if used_jd.all() or used_cv.all():
                break

        coverage = float(sum(p["similarity"] for p in pairs) / n_jd)
        coverage = min(max(coverage, 0.0), 1.0)
        return coverage, pairs

    # ------------------------------------------------------------ rank Top-K
    def rank_candidates(
        self,
        resumes_df: pd.DataFrame,
        job_description: str,
        job_skills: str = "",
        text_column: str = "Resume_str",
        id_column: str = "ID",
        category_column: str = "Category",
        skill_vocab: List[str] = None,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Xếp hạng Top-K ứng viên theo S_CV = w_doc*cosine(cv,jd) + w_skill*coverage.

        Args:
            job_skills: chuỗi kỹ năng JD (cột job_skills của dataset). Nếu rỗng,
                        fallback dùng token sạch của JD.
            skill_vocab: từ điển kỹ năng ngoài để rút skill từ CV (vd union job_skills
                        toàn dataset). None -> chỉ dùng kỹ năng của JD hiện tại.
        """
        if resumes_df.empty or not job_description:
            return []

        jd_skills = _normalize_skills(_split_skills(job_skills)) if job_skills else []
        if not jd_skills:
            jd_skills = _extract_canonical(
                self.cleaner.clean_text(job_description))
        vocab_extra = _normalize_skills(skill_vocab or [])

        cleaned_jd = self.cleaner.clean_text(job_description)
        jd_emb = self.embedder.encode(cleaned_jd)  # (d,)

        results = []
        for idx, row in resumes_df.iterrows():
            raw = str(row[text_column])
            clean_cv = self.cleaner.clean_text(raw)
            cv_emb = self.embedder.encode(clean_cv)
            doc_sim = float(self.embedder.cosine(jd_emb, cv_emb))

            cv_skills = _extract_cv_skills(clean_cv, set(jd_skills), vocab_extra)
            coverage, pairs = self.greedy_match(cv_skills, jd_skills)

            s_cv = self.w_doc * doc_sim + self.w_skill * coverage

            res_id = str(row[id_column]) if id_column in row else f"RESUME_{idx}"
            cat = str(row[category_column]) if category_column in row else "N/A"
            results.append({
                "resume_id": res_id,
                "category": cat,
                "doc_sim": round(doc_sim, 4),
                "skill_coverage": round(coverage, 4),
                "s_cv": round(s_cv, 4),
                "matched_skills": pairs,
                "n_matched": len(pairs),
                "n_jd_skills": len(jd_skills),
            })

        results.sort(key=lambda r: r["s_cv"], reverse=True)
        for rank, r in enumerate(results[:top_k], start=1):
            r["rank"] = rank
        return results[:top_k]
