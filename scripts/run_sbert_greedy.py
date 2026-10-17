import sys
import os
import json

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd

from backend.app.rag.embedder import Embedder
from backend.app.rag.greedy_matching import GreedyMatcher
from backend.app.rag.keyword_baseline import KeywordBaselineMatcher
from backend.app.rag.baseline_matching import TFIDFBaselineMatcher


def build_skill_vocab(df_skills: pd.DataFrame, top_n: int = 300) -> list:
    from collections import Counter
    cnt = Counter()
    for s in df_skills["job_skills"].dropna().astype(str):
        for x in s.split(","):
            x = x.strip()
            if x:
                cnt[x] += 1
    return [s for s, _ in cnt.most_common(top_n)]


def run(top_k: int = 10, n_roles: int = 4):
    base = "kaggel datasets"
    df_cv = pd.read_csv(os.path.join(base, "resume dataset", "Resume", "Resume.csv"))
    df_post = pd.read_csv(os.path.join(base, "Data Science Job Postings & Skills (2024)", "job_postings.csv"))
    df_skills = pd.read_csv(os.path.join(base, "Data Science Job Postings & Skills (2024)", "job_skills.csv"))
    df_sum = pd.read_csv(os.path.join(base, "Data Science Job Postings & Skills (2024)", "job_summary.csv"))
    merged_jd = df_post.merge(df_skills, on="job_link").merge(df_sum, on="job_link")
    print(f"CV={len(df_cv)}  JD={len(merged_jd)}")

    embedder = Embedder()
    # chạy encode thử để xác định backend
    _ = embedder.encode("warmup")
    print(f"Embedding backend: {embedder.backend}  (model={embedder.model_name})")

    vocab = build_skill_vocab(df_skills)
    greedy = GreedyMatcher(embedder=embedder)
    keyword = KeywordBaselineMatcher()
    tfidf = TFIDFBaselineMatcher()

    roles = ["Data Scientist", "Data Analyst", "Data Engineer", "Machine Learning Engineer"][:n_roles]
    out = {"embedding_backend": embedder.backend, "top_k": top_k, "roles": []}

    for role in roles:
        m = merged_jd[merged_jd["job_title"].str.contains(role, case=False, na=False)]
        jd_row = (m if not m.empty else merged_jd).iloc[0]
        jd_text = f"{jd_row['job_title']} {jd_row['job_skills']} {jd_row['job_summary']}"
        jd_sk = str(jd_row["job_skills"])

        g = greedy.rank_candidates(df_cv, jd_text, job_skills=jd_sk, skill_vocab=vocab, top_k=top_k)
        k = keyword.rank_candidates(df_cv, job_skills=jd_sk, job_text=jd_text, top_k=top_k)
        t = tfidf.rank_candidates(df_cv, jd_text, top_k=top_k)

        out["roles"].append({
            "role": role, "jd_title": jd_row["job_title"],
            "jd_skills": jd_sk[:200],
            "greedy_top": g, "keyword_top": k, "tfidf_top": t,
        })

        print(f"\n### {role}  (JD: {jd_row['job_title']})")
        print(f"  Greedy top3 : {[(r['resume_id'], r['s_cv']) for r in g[:3]]}")
        print(f"  Keyword top3: {[(r['resume_id'], r['keyword_score']) for r in k[:3]]}")
        print(f"  TF-IDF top3 : {[(r['resume_id'], r['tfidf_score']) for r in t[:3]]}")
        if g and g[0]["matched_skills"]:
            print(f"  VD matched skills #1: {g[0]['matched_skills'][:5]}")

    os.makedirs("data/processed", exist_ok=True)
    path = os.path.join("data", "processed", "module1_sbert_greedy_results.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\n" + "=" * 85)
    print(f"Xuat ket qua: {path}")
    print("=" * 85)


if __name__ == "__main__":
    run()
