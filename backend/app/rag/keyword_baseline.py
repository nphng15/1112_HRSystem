"""
Module: KeywordBaselineMatcher
Description: Baseline đối chứng thứ 2 của Module 1 — Keyword Exact Matching truyền thống.
So khớp từ khóa/kỹ năng của JD với CV sau khi tokenize + lemmatize (dùng TextCleaner).

Điểm = |keywords(JD) ∩ tokens(CV)| / |keywords(JD)|   (tỷ lệ bao phủ từ khóa JD).
Nguồn keyword của JD: ưu tiên cột `job_skills` (đã bóc tách sẵn), nếu không thì lấy
token sạch của JD text. Đây chính là dạng ATS keyword-match cổ điển dùng làm đối chứng.
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from typing import List, Dict, Any, Set

import pandas as pd

from backend.app.parser.text_cleaner import TextCleaner


def _split_skills(skills_field: str) -> Set[str]:
    """Tách chuỗi 'a, b, c' thành set token chuẩn hóa (lowercase, strip)."""
    out = set()
    for s in str(skills_field).split(","):
        s = s.strip().lower()
        if s:
            out.add(s)
    return out


class KeywordBaselineMatcher:
    def __init__(self):
        self.cleaner = TextCleaner()

    def _cv_tokens(self, text: str) -> Set[str]:
        """Token sạch của CV (sau TextCleaner, đã lowercase + lemmatize)."""
        return set(self.cleaner.clean_text(text).split())

    def rank_candidates(
        self,
        resumes_df: pd.DataFrame,
        job_skills: str,
        job_text: str = "",
        text_column: str = "Resume_str",
        id_column: str = "ID",
        category_column: str = "Category",
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Xếp hạng Top-K ứng viên theo tỷ lệ bao phủ từ khóa JD.

        Args:
            resumes_df : DataFrame hồ sơ
            job_skills : chuỗi kỹ năng JD ('Python, SQL, ...') — nguồn keyword chính
            job_text   : văn bản JD (fallback nếu job_skills rỗng)
        """
        if resumes_df.empty:
            return []

        jd_keywords = _split_skills(job_skills)
        if not jd_keywords and job_text:
            jd_keywords = set(self.cleaner.clean_text(job_text).split())
        if not jd_keywords:
            return []

        results = []
        for idx, row in resumes_df.iterrows():
            cv_tokens = self._cv_tokens(str(row[text_column]))
            # khớp nếu: token CV chứa keyword (unigram) HOẶC cụm keyword xuất hiện trong text
            hits = 0
            for kw in jd_keywords:
                if " " in kw:  # cụm nhiều từ -> so chuỗi
                    if kw in str(row[text_column]).lower():
                        hits += 1
                elif kw in cv_tokens:
                    hits += 1
            score = hits / len(jd_keywords)

            res_id = str(row[id_column]) if id_column in row else f"RESUME_{idx}"
            cat = str(row[category_column]) if category_column in row else "N/A"
            results.append({
                "resume_id": res_id,
                "category": cat,
                "keyword_score": round(score, 4),
                "matched_keywords": hits,
                "total_keywords": len(jd_keywords),
            })

        results.sort(key=lambda r: r["keyword_score"], reverse=True)
        for rank, r in enumerate(results[:top_k], start=1):
            r["rank"] = rank
        return results[:top_k]
