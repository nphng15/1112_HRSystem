"""
Script: build_golden_dataset.py
Purpose: Build a semantically verified, high-quality Golden Dataset (500 pairs)
for evaluating CV-JD Semantic Matching architectures.

Columns:
- pair_id
- job_id
- resume_id
- job_text
- resume_text
- resume_category
- job_title
- relevance_label (1 = Relevant, 0 = Irrelevant)
"""

import os
import sys
import re
import random
import numpy as np
import pandas as pd

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.app.rag.embedder import Embedder
from backend.app.rag.skills_vocab import extract_skills
from backend.app.parser.text_cleaner import TextCleaner

# Paths
JOB_DIR = "eval/golden ds/Data Science Job Postings & Skills (2024)"
RES_DIR = "eval/golden ds/Real resume"
OUT_FILE = "eval/golden_dataset.csv"

SEED = 42
random.seed(SEED)
np.random.seed(SEED)


def load_raw_data():
    print("Loading raw job postings and resumes...")
    df_skills = pd.read_csv(os.path.join(JOB_DIR, "job_skills.csv"))
    df_sum = pd.read_csv(os.path.join(JOB_DIR, "job_summary.csv"))
    df_job_ids = pd.read_csv(os.path.join(JOB_DIR, "job_postings_with_ids.csv"))

    df_jobs = df_job_ids[["job_id", "job_link", "job_title", "company", "job_location", "job_level", "job_type"]].merge(
        df_skills, on="job_link", how="inner"
    ).merge(
        df_sum, on="job_link", how="inner"
    )
    df_jobs = df_jobs[df_jobs["job_summary"].notna() & df_jobs["job_skills"].notna() & df_jobs["job_title"].notna()].copy()
    # Filter out very short summaries
    df_jobs = df_jobs[df_jobs["job_summary"].str.len() > 100].copy()

    df_res = pd.read_csv(os.path.join(RES_DIR, "Dataset_with_ids.csv"))
    df_res = df_res[df_res["Text"].notna() & df_res["Category"].notna()].copy()
    # Filter out very short resumes
    df_res = df_res[df_res["Text"].str.len() > 200].copy()

    print(f"Loaded {len(df_jobs)} valid jobs and {len(df_res)} valid resumes.")
    return df_jobs, df_res


def format_job_text(row):
    return (
        f"Job Title: {row['job_title']}\n"
        f"Company: {row['company']}\n"
        f"Location: {row['job_location']}\n"
        f"Level: {row['job_level']}\n"
        f"Type: {row['job_type']}\n\n"
        f"Required Skills:\n{row['job_skills']}\n\n"
        f"Job Description:\n{row['job_summary']}"
    )


def build_golden_dataset():
    df_jobs, df_res = load_raw_data()
    cleaner = TextCleaner()
    embedder = Embedder()

    # Pre-extract skills for resumes
    print("Extracting skills for resumes...")
    df_res["skills"] = [set(extract_skills(t)) for t in df_res["Text"]]

    # Define Technical Job Profiles
    job_profiles = {
        "DS_ML": {
            "title_regex": r"(?i)(data scientist|machine learning engineer|ml engineer|ai engineer|deep learning|research scientist)",
            "allowed_categories": ["Data Science", "Python Developer"],
            "core_skills": {"python", "machine learning", "deep learning", "tensorflow", "pytorch", "scikit-learn", "statistics", "pandas", "numpy", "nlp", "computer vision"},
            "target_pairs": 100,
        },
        "DE": {
            "title_regex": r"(?i)(data engineer|big data engineer|lead data engineer|etl developer|data pipeline|data platform)",
            "allowed_categories": ["ETL Developer", "Database", "SQL Developer", "Data Science"],
            "core_skills": {"python", "sql", "spark", "hadoop", "etl", "data warehousing", "kafka", "airflow", "snowflake", "nosql"},
            "target_pairs": 100,
        },
        "DA_BI": {
            "title_regex": r"(?i)(data analyst|senior data analyst|bi developer|business intelligence|tableau developer|power bi)",
            "allowed_categories": ["Business Analyst", "Data Science", "SQL Developer"],
            "core_skills": {"sql", "tableau", "power bi", "excel", "data visualization", "data analysis", "statistics", "data modeling"},
            "target_pairs": 100,
        },
        "DBA_SQL": {
            "title_regex": r"(?i)(database administrator|dba|sql developer|oracle|database developer|database engineer|database analyst)",
            "allowed_categories": ["Database", "SQL Developer"],
            "core_skills": {"sql", "database", "data warehousing", "data modeling", "nosql", "etl"},
            "target_pairs": 100,
        },
        "SWE_CLOUD": {
            "title_regex": r"(?i)(software engineer|devops|cloud|backend|python developer|java developer|full stack)",
            "allowed_categories": ["Python Developer", "Java Developer", "DevOps"],
            "core_skills": {"python", "java", "docker", "kubernetes", "aws", "ci/cd", "git", "linux", "rest api"},
            "target_pairs": 100,
        },
    }

    # Non-Tech categories for Clear Negatives
    non_tech_categories = [
        "Agriculture", "Arts", "Advocate", "Apparel", "Aviation",
        "Civil Engineer", "Food and Beverages", "Health and Fitness",
        "Public Relations", "Sales", "Accountant", "Building and Construction"
    ]

    # Hard Negative candidate categories per profile
    hard_neg_map = {
        "DS_ML": ["Civil Engineer", "Web Designing", "React Developer", "Accountant"],
        "DE": ["React Developer", "Human Resources", "Sales", "Web Designing"],
        "DA_BI": ["Civil Engineer", "Aviation", "Mechanical Engineer", "Food and Beverages"],
        "DBA_SQL": ["Public Relations", "Sales", "Arts", "Human Resources"],
        "SWE_CLOUD": ["Accountant", "Agriculture", "Advocate", "Apparel"],
    }

    relevant_pairs = []
    irrelevant_pairs = []

    used_job_ids = set()
    used_res_ids = set()

    print("\n--- SELECTING 250 RELEVANT PAIRS (label = 1) ---")
    for profile_name, prof in job_profiles.items():
        sub_jobs = df_jobs[
            df_jobs["job_title"].str.contains(prof["title_regex"]) &
            ~df_jobs["job_id"].isin(used_job_ids)
        ].sample(frac=1.0, random_state=SEED)

        target = prof["target_pairs"]
        selected_count = 0

        for _, job in sub_jobs.iterrows():
            if selected_count >= target:
                break

            j_text = format_job_text(job)
            j_skills = set(extract_skills(f"{job['job_title']} {job['job_skills']} {job['job_summary']}"))
            if not j_skills:
                continue

            # Candidate resumes in allowed categories
            cand_res = df_res[
                df_res["Category"].isin(prof["allowed_categories"]) &
                ~df_res["resume_id"].isin(used_res_ids)
            ]

            best_res = None
            best_overlap_len = 0
            best_jaccard = 0.0

            for _, res in cand_res.iterrows():
                overlap = j_skills & res["skills"]
                # Must overlap on at least 3 skills and at least 1 core profile skill
                core_overlap = overlap & prof["core_skills"]
                if len(overlap) >= 3 and len(core_overlap) >= 1:
                    jaccard = len(overlap) / len(j_skills | res["skills"]) if (j_skills | res["skills"]) else 0
                    if jaccard > best_jaccard:
                        best_jaccard = jaccard
                        best_overlap_len = len(overlap)
                        best_res = res

            if best_res is not None and best_overlap_len >= 3:
                relevant_pairs.append({
                    "job_id": job["job_id"],
                    "resume_id": best_res["resume_id"],
                    "job_text": j_text,
                    "resume_text": best_res["Text"],
                    "resume_category": best_res["Category"],
                    "job_title": job["job_title"],
                    "relevance_label": 1,
                    "profile": profile_name,
                    "overlap_count": best_overlap_len,
                    "jaccard": round(best_jaccard, 3),
                })
                used_job_ids.add(job["job_id"])
                used_res_ids.add(best_res["resume_id"])
                selected_count += 1

        print(f"Profile {profile_name}: Selected {selected_count}/{target} relevant pairs.")

    print(f"\nTotal Relevant Pairs selected: {len(relevant_pairs)}")

    print("\n--- SELECTING 500 IRRELEVANT PAIRS (label = 0) ---")
    # For each relevant job selected, we pair with an irrelevant candidate
    # 300 Clear Cross-domain Negatives (Non-Tech) + 200 Hard Negatives
    selected_jobs = [r for r in relevant_pairs]

    irrel_count = 0
    target_clear_neg = 300
    target_hard_neg = 200

    # We ensure each of the 500 jobs gets exactly 1 verified negative pair
    for i, item in enumerate(selected_jobs):
        is_hard = (i >= target_clear_neg)
        prof_name = item["profile"]

        if is_hard:
            neg_cats = hard_neg_map.get(prof_name, non_tech_categories)
        else:
            neg_cats = non_tech_categories

        prof_core = job_profiles[prof_name]["core_skills"]
        j_skills = set(extract_skills(item["job_text"]))

        # Filter candidate resumes in negative categories
        cand_neg = df_res[
            df_res["Category"].isin(neg_cats) &
            ~df_res["resume_id"].isin(used_res_ids)
        ].sample(frac=1.0, random_state=SEED + i)

        found_neg = None
        for _, res in cand_neg.iterrows():
            overlap = j_skills & res["skills"]
            # Irrelevant pair must have ZERO core profile skills
            if len(overlap & prof_core) == 0 and len(overlap) <= 2:
                found_neg = res
                break

        if found_neg is None:
            # Fallback to pure non-tech category with zero core skills
            fallback_cand = df_res[
                df_res["Category"].isin(non_tech_categories) &
                ~df_res["resume_id"].isin(used_res_ids)
            ].sample(frac=1.0, random_state=SEED + 1000 + i)
            for _, res in fallback_cand.iterrows():
                overlap = j_skills & res["skills"]
                if len(overlap & prof_core) == 0:
                    found_neg = res
                    break

        if found_neg is not None:
            irrelevant_pairs.append({
                "job_id": item["job_id"],
                "resume_id": found_neg["resume_id"],
                "job_text": item["job_text"],
                "resume_text": found_neg["Text"],
                "resume_category": found_neg["Category"],
                "job_title": item["job_title"],
                "relevance_label": 0,
                "profile": prof_name + ("_HARD" if is_hard else "_CLEAR"),
                "overlap_count": len(j_skills & found_neg["skills"]),
                "jaccard": 0.0,
            })
            used_res_ids.add(found_neg["resume_id"])
            irrel_count += 1

    print(f"Total Irrelevant Pairs selected: {len(irrelevant_pairs)}")

    # Combine and create pair_id
    all_pairs = relevant_pairs + irrelevant_pairs
    print(f"\nTotal pairs before formatting: {len(all_pairs)} (Rel={len(relevant_pairs)}, Irrel={len(irrelevant_pairs)})")

    # Shuffle deterministically to mix labels or keep balanced
    # User requested: "ghép từng cặp cho đủ tầm 500 cặp"
    # Let's shuffle with fixed seed so labels are evenly distributed
    random.shuffle(all_pairs)

    rows = []
    for idx, p in enumerate(all_pairs, start=1):
        rows.append({
            "pair_id": f"PAIR_{idx:04d}",
            "job_id": p["job_id"],
            "resume_id": p["resume_id"],
            "job_text": p["job_text"],
            "resume_text": p["resume_text"],
            "resume_category": p["resume_category"],
            "job_title": p["job_title"],
            "relevance_label": p["relevance_label"],
        })

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT_FILE, index=False)
    print(f"\n[SUCCESS] Saved clean golden dataset to {OUT_FILE} with {len(out_df)} rows.")

    # Verification Statistics
    print("\n=== VERIFICATION STATISTICS ===")
    print("Label distribution:\n", out_df["relevance_label"].value_counts())
    print("\nRelevant pairs resume categories:\n", out_df[out_df["relevance_label"] == 1]["resume_category"].value_counts())
    print("\nIrrelevant pairs resume categories:\n", out_df[out_df["relevance_label"] == 0]["resume_category"].value_counts())


if __name__ == "__main__":
    build_golden_dataset()

