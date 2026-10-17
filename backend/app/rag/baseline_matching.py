"""
Module: BaselineMatching (TF-IDF + Cosine Similarity)
Description: Pipeline đối chứng Baseline cho Module 1 (Semantic Resume Matching).
Sử dụng TF-IDF Vectorizer (Unigram + Bigram) và Cosine Similarity để tính điểm tương đồng
từ vựng giữa Hồ sơ ứng viên (Resumes Dataset) và Bản mô tả công việc (Data Science Job Postings 2024).
"""

import sys
import os

# Ensure project root is in sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from typing import List, Dict, Any, Tuple, Optional
import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.app.parser.text_cleaner import TextCleaner


class TFIDFBaselineMatcher:
    def __init__(
        self,
        max_features: int = 10000,
        ngram_range: Tuple[int, int] = (1, 2),
        sublinear_tf: bool = True
    ):
        """
        Khởi tạo TF-IDF Matcher với n-gram range (1, 2) giúp bắt được các cụm từ kỹ năng
        như 'machine learning', 'data science', 'deep learning', 'sql server'...
        """
        self.cleaner = TextCleaner()
        self.vectorizer = TfidfVectorizer(
            max_features=max_features,
            ngram_range=ngram_range,
            sublinear_tf=sublinear_tf,
            stop_words='english'
        )
        self.is_fitted = False

    def rank_candidates(
        self,
        resumes_df: pd.DataFrame,
        job_description: str,
        text_column: str = "Resume_str",
        id_column: str = "ID",
        category_column: str = "Category",
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Thực hiện tính toán điểm TF-IDF Cosine Similarity và xếp hạng Top-K ứng viên phù hợp nhất.
        
        Args:
            resumes_df: DataFrame chứa danh sách hồ sơ ứng viên (Resumes)
            job_description: Chuỗi văn bản tả công việc (JD) hoặc kết hợp JD + Job Skills
            text_column: Tên cột chứa nội dung văn bản resume
            id_column: Tên cột ID của resume
            category_column: Tên cột ngành nghề của resume
            top_k: Số lượng Top ứng viên xuất ra
            
        Returns:
            Danh sách dict chứa Rank, Score, ID, Category, và Snippet của Top-K ứng viên.
        """
        if resumes_df.empty or not job_description:
            return []

        # 1. Làm sạch văn bản JD & Resumes
        cleaned_jd = self.cleaner.clean_text(job_description)
        raw_resumes = resumes_df[text_column].astype(str).tolist()
        cleaned_resumes = [self.cleaner.clean_text(r) for r in raw_resumes]

        # 2. Xây dựng ma trận TF-IDF
        all_texts = [cleaned_jd] + cleaned_resumes
        tfidf_matrix = self.vectorizer.fit_transform(all_texts)

        # 3. Tính toán Ma trận Cosine Similarity
        jd_vector = tfidf_matrix[0:1]
        resume_vectors = tfidf_matrix[1:]

        similarity_scores = cosine_similarity(jd_vector, resume_vectors)[0]

        # 4. Trích xuất chỉ số sắp xếp giảm dần theo điểm tương đồng
        ranked_indices = np.argsort(similarity_scores)[::-1][:top_k]

        results = []
        for rank, idx in enumerate(ranked_indices, start=1):
            score = float(similarity_scores[idx])
            row = resumes_df.iloc[idx]
            
            res_id = str(row[id_column]) if id_column in row else f"RESUME_{idx}"
            cat = str(row[category_column]) if category_column in row else "N/A"
            snippet = str(row[text_column])[:200].strip() + "..."

            results.append({
                "rank": rank,
                "resume_id": res_id,
                "category": cat,
                "tfidf_score": round(score, 4),
                "snippet": snippet
            })

        return results


if __name__ == "__main__":
    print("================================================================================")
    print("TEST MODULE BASELINE TF-IDF + COSINE SIMILARITY MATCHING")
    print("================================================================================")

    # 1. Nạp Resume Dataset
    cv_path = os.path.join("kaggel datasets", "resume dataset", "Resume", "Resume.csv")
    df_cv = pd.read_csv(cv_path)
    print(f"[1] Đã nạp {len(df_cv)} hồ sơ từ dataset Resume.csv")

    # 2. Nạp Data Science Job Postings (2024)
    jd_post_path = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)", "job_postings.csv")
    jd_skills_path = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)", "job_skills.csv")
    jd_sum_path = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)", "job_summary.csv")

    df_jd = pd.read_csv(jd_post_path)
    df_skills = pd.read_csv(jd_skills_path)
    df_sum = pd.read_csv(jd_sum_path)

    merged_jd = df_jd.merge(df_skills, on="job_link").merge(df_sum, on="job_link")
    print(f"[2] Đã nạp {len(merged_jd)} tin tuyển dụng Data Science 2024")

    # Chọn 1 JD mẫu: Senior Data Scientist / Data Analyst
    sample_jd_row = merged_jd[merged_jd["job_title"].str.contains("Data Scientist", case=False, na=False)].iloc[0]
    jd_title = sample_jd_row["job_title"]
    jd_text = f"Job Title: {jd_title}\nSkills Required: {sample_jd_row['job_skills']}\nSummary: {sample_jd_row['job_summary']}"

    print(f"\n🔹 JD Thử nghiệm: {jd_title}")
    print(f"🔹 Kỹ năng yêu cầu: {sample_jd_row['job_skills'][:150]}...")

    # 3. Chạy TF-IDF Matcher
    matcher = TFIDFBaselineMatcher()
    top_matches = matcher.rank_candidates(df_cv, jd_text, top_k=5)

    print("\n--- KẾT QUẢ TOP 5 ỨNG VIÊN PHÙ HỢP NHẤT (TF-IDF BASELINE) ---")
    for res in top_matches:
        print(f"Rank #{res['rank']} | ID: {res['resume_id']} | Category: {res['category']} | Score TF-IDF: {res['tfidf_score']}")
        print(f"   Snippet: {res['snippet'][:120]}...\n")
