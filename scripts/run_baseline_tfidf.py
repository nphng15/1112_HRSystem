import sys
import os
import json
import pandas as pd
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.app.rag.baseline_matching import TFIDFBaselineMatcher


def run_baseline_pipeline():
    print("=" * 85)
    print("PIPELINE ĐÁNH GIÁ BASELINE: TF-IDF + COSINE SIMILARITY MATCHING")
    print("=" * 85)

    cv_path = os.path.join("kaggel datasets", "resume dataset", "Resume", "Resume.csv")
    jd_post_path = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)", "job_postings.csv")
    jd_skills_path = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)", "job_skills.csv")
    jd_sum_path = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)", "job_summary.csv")
    print("[1] Đang nạp dữ liệu Resume.csv & Data Science Job Postings 2024...")
    df_cv = pd.read_csv(cv_path)
    df_jd = pd.read_csv(jd_post_path)
    df_skills = pd.read_csv(jd_skills_path)
    df_sum = pd.read_csv(jd_sum_path)

    merged_jd = df_jd.merge(df_skills, on="job_link").merge(df_sum, on="job_link")
    print(f"    -> Đã nạp thành công {len(df_cv)} Hồ sơ ứng viên.")
    print(f"    -> Đã nạp thành công {len(merged_jd)} Tin tuyển dụng Data Science.")

    target_roles = [
        "Data Scientist",
        "Data Analyst",
        "Data Engineer",
        "MLOps Engineer"
    ]

    matcher = TFIDFBaselineMatcher(max_features=10000, ngram_range=(1, 2))
    
    evaluation_results = []
    all_top_rankings = []

    for role in target_roles:
        print(f"\n[2] Đang xử lý ghép nối cho vị trí: '{role}'...")
        matched_jds = merged_jd[merged_jd["job_title"].str.contains(role, case=False, na=False)]
        
        if matched_jds.empty:
            sample_jd_row = merged_jd.iloc[0]
        else:
            sample_jd_row = matched_jds.iloc[0]

        jd_title = sample_jd_row["job_title"]
        jd_text = f"Job Title: {jd_title}\nSkills Required: {sample_jd_row['job_skills']}\nSummary: {sample_jd_row['job_summary']}"
        top_matches = matcher.rank_candidates(df_cv, jd_text, top_k=10)

        role_eval_record = {
            "target_role": role,
            "selected_jd_title": jd_title,
            "required_skills": str(sample_jd_row["job_skills"])[:200],
            "top_candidates_count": len(top_matches),
            "top_1_score": top_matches[0]["tfidf_score"] if top_matches else 0.0,
            "top_10_avg_score": round(sum(m["tfidf_score"] for m in top_matches) / len(top_matches), 4) if top_matches else 0.0,
            "top_matches": top_matches
        }
        
        evaluation_results.append(role_eval_record)

        for match in top_matches:
            all_top_rankings.append({
                "target_role": role,
                "jd_title": jd_title,
                "rank": match["rank"],
                "resume_id": match["resume_id"],
                "category": match["category"],
                "tfidf_score": match["tfidf_score"],
                "snippet": match["snippet"]
            })
    os.makedirs("data/processed", exist_ok=True)
    
    json_out_path = os.path.join("data", "processed", "baseline_tfidf_evaluation.json")
    with open(json_out_path, "w", encoding="utf-8") as f:
        json.dump(evaluation_results, f, ensure_ascii=False, indent=2)

    csv_out_path = os.path.join("data", "processed", "baseline_tfidf_rankings.csv")
    rankings_df = pd.DataFrame(all_top_rankings)
    rankings_df.to_csv(csv_out_path, index=False, encoding="utf-8")

    print("\n" + "=" * 85)
    print("ok")
    print(f"eval: {json_out_path}")
    print(f"res: {csv_out_path}")
    print("=" * 85)


if __name__ == "__main__":
    run_baseline_pipeline()
