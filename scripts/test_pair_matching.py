import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pandas as pd
from backend.app.rag.skills_vocab import extract_skills

job_base = 'eval/golden ds/Data Science Job Postings & Skills (2024)'
df_skills = pd.read_csv(os.path.join(job_base, 'job_skills.csv'))
df_sum = pd.read_csv(os.path.join(job_base, 'job_summary.csv'))
df_job_ids = pd.read_csv(os.path.join(job_base, 'job_postings_with_ids.csv'))

df_jobs = df_job_ids[['job_id', 'job_link', 'job_title', 'company', 'job_location', 'job_level', 'job_type']].merge(
    df_skills, on='job_link', how='inner'
).merge(
    df_sum, on='job_link', how='inner'
)
df_jobs = df_jobs[df_jobs['job_summary'].notna() & df_jobs['job_skills'].notna() & df_jobs['job_title'].notna()]

res_base = 'eval/golden ds/Real resume'
df_res = pd.read_csv(os.path.join(res_base, 'Dataset_with_ids.csv'))
df_res = df_res[df_res['Text'].notna() & df_res['Category'].notna()]

job = df_jobs[df_jobs['job_title'] == 'Senior Machine Learning Engineer'].iloc[0]
j_text = f"{job['job_title']} {job['job_skills']} {job['job_summary']}"
j_skills = set(extract_skills(j_text))

print(f"JOB: {job['job_title']} | Skills ({len(j_skills)}): {list(j_skills)[:10]}")

print("\n--- POSITIVES (Data Science / Python Dev) ---")
for cat in ['Data Science', 'Python Developer']:
    for _, r in df_res[df_res['Category'] == cat].head(2).iterrows():
        c_skills = set(extract_skills(r['Text']))
        overlap = j_skills & c_skills
        jaccard = len(overlap) / len(j_skills | c_skills) if (j_skills | c_skills) else 0
        print(f"Positive [{cat}]: Overlap={len(overlap)} {list(overlap)[:4]} | Jaccard={jaccard:.3f}")

print("\n--- NEGATIVES (Non-Tech Categories) ---")
for cat in ['Agriculture', 'Food and Beverages', 'Arts', 'Aviation', 'Advocate', 'Public Relations']:
    r = df_res[df_res['Category'] == cat].iloc[0]
    c_skills = set(extract_skills(r['Text']))
    overlap = j_skills & c_skills
    jaccard = len(overlap) / len(j_skills | c_skills) if (j_skills | c_skills) else 0
    print(f"Negative [{cat}]: Overlap={len(overlap)} {list(overlap)} | Jaccard={jaccard:.3f}")
