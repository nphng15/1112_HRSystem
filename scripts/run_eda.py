import sys
import os
import re
import json
from collections import Counter

import pandas as pd
import numpy as np

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


DATASET_DIR = "kaggel datasets"
OUT_DIR = os.path.join("data", "processed")


def token_count(text: str) -> int:
    """Dem so token don gian theo khoang trang."""
    if not isinstance(text, str) or not text.strip():
        return 0
    return len(text.split())


def text_stats(series: pd.Series) -> dict:
    """Thong ke do dai van ban cua mot cot."""
    lengths = series.astype(str).map(token_count)
    return {
        "count": int(len(series)),
        "missing": int(series.isna().sum()),
        "mean_tokens": round(float(lengths.mean()), 2),
        "median_tokens": round(float(lengths.median()), 2),
        "min_tokens": int(lengths.min()),
        "max_tokens": int(lengths.max()),
        "p5_tokens": int(lengths.quantile(0.05)),
        "p95_tokens": int(lengths.quantile(0.95)),
        "std_tokens": round(float(lengths.std()), 2),
    }


def eda_resume_dataset() -> dict:
    """EDA cho Resume Dataset (2,484 ho so, 24 nhom nganh)."""
    path = os.path.join(DATASET_DIR, "resume dataset", "Resume", "Resume.csv")
    df = pd.read_csv(path)

    report = {
        "dataset": "Resume Dataset (Kaggle)",
        "path": path,
        "rows": int(len(df)),
        "columns": list(df.columns),
        "missing_per_column": {c: int(df[c].isna().sum()) for c in df.columns},
        "duplicated_ids": int(df["ID"].duplicated().sum()) if "ID" in df.columns else None,
        "n_categories": int(df["Category"].nunique()) if "Category" in df.columns else None,
        "category_distribution": (
            df["Category"].value_counts().to_dict() if "Category" in df.columns else {}
        ),
        "resume_str_stats": text_stats(df["Resume_str"]) if "Resume_str" in df.columns else None,
    }

    if "Resume_str" in df.columns:
        email_pat = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        phone_pat = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{2,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4}")
        report["pii_leakage"] = {
            "resumes_with_email_pct": round(
                100 * df["Resume_str"].astype(str).str.contains(email_pat).mean(), 2
            ),
            "resumes_with_phone_pct": round(
                100 * df["Resume_str"].astype(str).str.contains(phone_pat).mean(), 2
            ),
        }

    return report


def eda_job_postings() -> dict:
    """EDA cho Data Science Job Postings & Skills (2024)."""
    base = os.path.join(DATASET_DIR, "Data Science Job Postings & Skills (2024)")
    df_post = pd.read_csv(os.path.join(base, "job_postings.csv"))
    df_skills = pd.read_csv(os.path.join(base, "job_skills.csv"))
    df_sum = pd.read_csv(os.path.join(base, "job_summary.csv"))

    merged = df_post.merge(df_skills, on="job_link").merge(df_sum, on="job_link")

    skill_counter: Counter = Counter()
    for skills in df_skills["job_skills"].dropna().astype(str):
        for s in skills.split(","):
            s = s.strip()
            if s:
                skill_counter[s] += 1

    report = {
        "dataset": "Data Science Job Postings & Skills (2024) (Kaggle)",
        "path": base,
        "rows_postings": int(len(df_post)),
        "rows_skills": int(len(df_skills)),
        "rows_summary": int(len(df_sum)),
        "rows_merged": int(len(merged)),
        "missing_per_column_postings": {c: int(df_post[c].isna().sum()) for c in df_post.columns},
        "job_level_distribution": (
            df_post["job_level"].value_counts().to_dict() if "job_level" in df_post.columns else {}
        ),
        "job_type_distribution": (
            df_post["job_type"].value_counts().to_dict() if "job_type" in df_post.columns else {}
        ),
        "top_20_job_titles": (
            df_post["job_title"].value_counts().head(20).to_dict()
            if "job_title" in df_post.columns
            else {}
        ),
        "top_30_skills": dict(skill_counter.most_common(30)),
        "n_unique_skills": int(len(skill_counter)),
        "job_summary_stats": text_stats(df_sum["job_summary"]) if "job_summary" in df_sum.columns else None,
        "job_skills_count_stats": {
            "mean_skills_per_jd": round(
                float(df_skills["job_skills"].dropna().astype(str).map(lambda s: len(s.split(","))).mean()), 2
            )
        },
    }
    return report


def run_eda():
    print("=" * 85)
    print("EDA - EXPLORATORY DATA ANALYSIS (TASK-1.3)")
    print("=" * 85)

    report = {"resume_dataset": eda_resume_dataset(), "job_postings_dataset": eda_job_postings()}

    r = report["resume_dataset"]
    print(f"\n[1] RESUME DATASET: {r['rows']} ho so, {r['n_categories']} nhom nganh")
    print(f"    Missing values: {r['missing_per_column']}")
    print(f"    Trung lap ID: {r['duplicated_ids']}")
    print(f"    Do dai Resume_str (tokens): mean={r['resume_str_stats']['mean_tokens']}, "
          f"median={r['resume_str_stats']['median_tokens']}, "
          f"p95={r['resume_str_stats']['p95_tokens']}, max={r['resume_str_stats']['max_tokens']}")
    print(f"    PII con sot: email={r['pii_leakage']['resumes_with_email_pct']}%, "
          f"phone={r['pii_leakage']['resumes_with_phone_pct']}%")
    top_cats = list(r["category_distribution"].items())[:5]
    print(f"    Top 5 nganh: {top_cats}")

    j = report["job_postings_dataset"]
    print(f"\n[2] JOB POSTINGS 2024: {j['rows_postings']} tin (merged={j['rows_merged']})")
    print(f"    Missing (postings): {j['missing_per_column_postings']}")
    print(f"    Job levels: {j['job_level_distribution']}")
    print(f"    Job types: {j['job_type_distribution']}")
    print(f"    So ky nang unique: {j['n_unique_skills']}, "
          f"trung binh {j['job_skills_count_stats']['mean_skills_per_jd']} skill/JD")
    print(f"    Do dai job_summary (tokens): mean={j['job_summary_stats']['mean_tokens']}, "
          f"median={j['job_summary_stats']['median_tokens']}")
    print(f"    Top 10 ky nang: {list(j['top_30_skills'].items())[:10]}")

    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, "eda_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 85)
    print(f"Da xuat bao cao EDA day du tai: {out_path}")
    print("=" * 85)


if __name__ == "__main__":
    run_eda()
