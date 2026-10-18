import sys, os, json
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd

from backend.app.parser.text_cleaner import TextCleaner
from backend.app.parser.pii_remover import PIIRemover
from backend.app.rag.embedder import Embedder
from backend.app.rag.greedy_matching import GreedyMatcher
from backend.app.rag.baseline_matching import TFIDFBaselineMatcher
from backend.app.rag.keyword_baseline import KeywordBaselineMatcher
from backend.app.rag.skills_vocab import extract_skills, normalize_skill_list
from eval.metrics import precision_at_k, recall_at_k, ndcg_at_k, mean_reciprocal_rank

RES_DIR = os.path.join("kaggel datasets", "irl resume", "Resumes")
JD_DIR = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)")
OUT = os.path.join("data", "processed")
K = 10
N_QUERIES = 30
RELEVANT_LVL = 1  


def _spearman(a, b):
    from scipy.stats import spearmanr
    r, _ = spearmanr(a, b)
    return float(r) if np.isfinite(r) else 0.0


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a or b) else 0.0


def _relevance(cv_skills: set, jd_skills: set, cv_cat: str, jd_cat_guess: str) -> int:
    j = _jaccard(cv_skills, jd_skills)
    if j >= 0.50:
        return 3
    if j >= 0.20:
        return 2
    if j >= 0.05:
        return 1
    return 0


def _jd_domain(title: str, skills: str) -> str:
    t = (title + " " + skills).lower()
    for d, kws in {
        "data scientist": ["data scien", "machine learn", "ml"],
        "data analyst": ["analyst", "analytics", "bi ", "power bi", "tableau"],
        "data engineer": ["data engineer", "etl", "spark", "hadoop", "pipeline"],
        "business analyst": ["business analyst", "ba ", "requirements"],
        "java developer": ["java", "j2ee", "spring"],
        "project manager": ["project manager", "pmp", "scrum"],
    }.items():
        if any(k in t for k in kws):
            return d
    return "other"


def main():
    os.makedirs(OUT, exist_ok=True)
    pii, cleaner = PIIRemover(), TextCleaner()

    # load + parse resumes
    parsed_csv = os.path.join(OUT, "irl_parsed.csv")
    if os.path.exists(parsed_csv):
        df = pd.read_csv(parsed_csv)
        need_clean = "cleaned_text" not in df.columns
    else:
        need_clean = True
    if need_clean:
        rows = []
        for fn in sorted(os.listdir(RES_DIR)):
            if not fn.lower().endswith(".docx"):
                continue
            raw = open(os.path.join(RES_DIR, fn), errors="ignore") and \
                  __import__("backend.app.parser.file_parser",
                             fromlist=["extract_text"]).extract_text(
                      os.path.join(RES_DIR, fn))
            anon = pii.remove_pii(raw)
            clean = cleaner.clean_text(anon)
            rows.append({"resume_id": fn, "name_guess": os.path.splitext(fn)[0].split("_")[0],
                         "cleaned_text": clean})
        df = pd.DataFrame(rows)

    # trích canonical skills cho từng CV 
    df["cv_skills"] = [set(extract_skills(t)) for t in df["cleaned_text"].fillna("")]

    df_post = pd.read_csv(os.path.join(JD_DIR, "job_postings.csv"))
    df_skills = pd.read_csv(os.path.join(JD_DIR, "job_skills.csv"))
    df_sum = pd.read_csv(os.path.join(JD_DIR, "job_summary.csv"))
    merged = df_post.merge(df_skills, on="job_link").merge(df_sum, on="job_link")
    merged = merged[merged["job_skills"].notna()].head(N_QUERIES)

    emb = Embedder(); emb.encode("warm")
    greedy = GreedyMatcher(embedder=emb)
    tfidf = TFIDFBaselineMatcher(); kw = KeywordBaselineMatcher()

    records = []
    per_model = {"greedy": {"p": [], "r": [], "ndcg": [], "mrr": [], "rho": []},
                 "tfidf": {"p": [], "r": [], "ndcg": [], "mrr": [], "rho": []},
                 "keyword": {"p": [], "r": [], "ndcg": [], "mrr": [], "rho": []}}

    for _, jd in merged.iterrows():
        jd_text = f"{jd['job_title']} {jd['job_skills']} {jd['job_summary']}"
        jd_skills = set(normalize_skill_list(str(jd["job_skills"]).split(",")))
        jd_cat = _jd_domain(str(jd["job_title"]), str(jd["job_skills"]))

        rel = [_relevance(cv_s, jd_skills, c, jd_cat)
               for cv_s, c in zip(df["cv_skills"], df["name_guess"])]
        df["rel"] = rel
        relevant_ids = set(df.loc[df["rel"] >= RELEVANT_LVL, "resume_id"])
        rel_map = dict(zip(df["resume_id"], df["rel"]))

        g = greedy.rank_candidates(df, jd_text, job_skills=str(jd["job_skills"]),
                                   text_column="cleaned_text", id_column="resume_id",
                                   category_column="name_guess", top_k=len(df))
        t = tfidf.rank_candidates(df, jd_text, text_column="cleaned_text",
                                  id_column="resume_id", category_column="name_guess",
                                  top_k=len(df))
        k = kw.rank_candidates(df, str(jd["job_skills"]), job_text=jd_text,
                               text_column="cleaned_text", id_column="resume_id",
                               category_column="name_guess", top_k=len(df))

        for model, ranks in (("greedy", g), ("tfidf", t), ("keyword", k)):
            pred_ids = [r["resume_id"] for r in ranks]
            score_key = {"greedy": "s_cv", "tfidf": "tfidf_score",
                         "keyword": "keyword_score"}[model]
            scores = [r[score_key] for r in ranks]
            gains = [rel_map.get(rid, 0) for rid in pred_ids]

            per_model[model]["p"].append(precision_at_k(relevant_ids, pred_ids, K))
            per_model[model]["r"].append(recall_at_k(relevant_ids, pred_ids, K))
            per_model[model]["ndcg"].append(ndcg_at_k(gains, K))
            per_model[model]["mrr"].append(mean_reciprocal_rank(relevant_ids, pred_ids))
            per_model[model]["rho"].append(_spearman(scores, gains))

            for i, r in enumerate(ranks[:K], 1):
                records.append({
                    "jd": jd["job_title"], "model": model, "rank": i,
                    "resume_id": r["resume_id"], "score": r[score_key],
                    "rel": rel_map.get(r["resume_id"], 0),
                })

    out = pd.DataFrame(records)
    out.to_csv(os.path.join(OUT, "validation_scv.csv"), index=False)

    lines = ["# Validation: s_cv correlation với relevance\n",
             f"golden queries={len(merged)}, resumes={len(df)}, K={K}, relevant R>={RELEVANT_LVL}\n",
             "| model | P@10 | R@10 | NDCG@10 | MRR | Spearman ρ (score↔rel) |",
             "|---|---|---|---|---|---|"]
    summary = []
    for m, agg in per_model.items():
        row = {k: round(np.mean(v), 4) for k, v in agg.items()}
        summary.append({"model": m, **row})
        lines.append(f"| {m} | {row['p']} | {row['r']} | {row['ndcg']} | {row['mrr']} | {row['rho']} |")
    with open(os.path.join(OUT, "validation_scv.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))
    print(f"\nXuất: {OUT}/validation_scv.csv + .md")


if __name__ == "__main__":
    main()
