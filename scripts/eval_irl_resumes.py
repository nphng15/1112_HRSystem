import sys, os, time, json
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd

from backend.app.parser.file_parser import extract_text
from backend.app.parser.pii_remover import PIIRemover
from backend.app.parser.text_cleaner import TextCleaner
from backend.app.rag.embedder import Embedder
from backend.app.rag.greedy_matching import GreedyMatcher
from backend.app.rag.baseline_matching import TFIDFBaselineMatcher
from backend.app.rag.keyword_baseline import KeywordBaselineMatcher

RES_DIR = os.path.join("kaggel datasets", "irl resume", "Resumes")
JD_DIR = os.path.join("kaggel datasets", "Data Science Job Postings & Skills (2024)")
OUT = os.path.join("data", "processed")
TOP_K = 10
ROLES = ["Data Scientist", "Data Analyst", "Data Engineer",
         "Business Analyst", "Java Developer"]


def load_jd(role: str, merged: pd.DataFrame):
    m = merged[merged["job_title"].str.contains(role, case=False, na=False)]
    row = (m if not m.empty else merged).iloc[0]
    text = f"{row['job_title']} {row['job_skills']} {row['job_summary']}"
    return row["job_title"], text, str(row["job_skills"])


def main():
    os.makedirs(OUT, exist_ok=True)
    pii, cleaner = PIIRemover(), TextCleaner()
    files = sorted(f for f in os.listdir(RES_DIR) if f.lower().endswith(".docx"))
    print(f"[1] Parse {len(files)} resumes (.docx) ...")
    rows = []
    t0 = time.time()
    for fn in files:
        path = os.path.join(RES_DIR, fn)
        raw = extract_text(path)
        anon = pii.remove_pii(raw)
        clean = cleaner.clean_text(anon)
        name_guess = os.path.splitext(fn)[0].split("_")[0].strip()[:40]
        rows.append({
            "resume_id": fn, "name_guess": name_guess,
            "raw_len": len(raw), "anon_len": len(anon), "clean_len": len(clean),
            "pii_reduced": len(raw) - len(anon),
            "preview": anon[:160].replace("\n", " "),
            "cleaned_text": clean, "anonymized_text": anon,
        })
    parse_ms = (time.time() - t0) * 1000
    df = pd.DataFrame(rows)
    df[["resume_id", "name_guess", "raw_len", "anon_len", "clean_len",
        "pii_reduced", "preview"]].to_csv(
        os.path.join(OUT, "irl_parsed.csv"), index=False)
    ok = (df.raw_len > 0).sum()
    print(f"    parsed ok: {ok}/{len(df)}  |  avg pii_removed={int(df.pii_reduced.mean())} chars"
          f"  |  {parse_ms/len(df):.0f} ms/file  (total {parse_ms/1000:.1f}s)")

    df_post = pd.read_csv(os.path.join(JD_DIR, "job_postings.csv"))
    df_skills = pd.read_csv(os.path.join(JD_DIR, "job_skills.csv"))
    df_sum = pd.read_csv(os.path.join(JD_DIR, "job_summary.csv"))
    merged_jd = df_post.merge(df_skills, on="job_link").merge(df_sum, on="job_link")

    from collections import Counter
    cnt = Counter()
    for s in df_skills["job_skills"].dropna().astype(str):
        for x in s.split(","):
            x = x.strip()
            if x:
                cnt[x] += 1
    vocab = [s for s, _ in cnt.most_common(300)]

    emb = Embedder()
    _ = emb.encode("warmup")
    print(f"[3] Embedder backend: {emb.backend} (model={emb.model_name})")

    greedy = GreedyMatcher(embedder=emb)
    tfidf = TFIDFBaselineMatcher()
    kw = KeywordBaselineMatcher()

    results = {"meta": {"n_resumes": len(df), "backend": emb.backend,
                        "top_k": TOP_K, "parse_ms_total": round(parse_ms, 1)},
               "roles": []}
    lat = {"greedy": [], "tfidf": [], "keyword": []}

    for role in ROLES:
        jd_title, jd_text, jd_skills = load_jd(role, merged_jd)
        print(f"\n### {role}  (JD: {jd_title})")

        t = time.time(); g = greedy.rank_candidates(
            df, jd_text, job_skills=jd_skills, skill_vocab=vocab, top_k=TOP_K,
            text_column="cleaned_text", id_column="resume_id",
            category_column="name_guess"); lat["greedy"].append(time.time() - t)

        t = time.time(); tt = tfidf.rank_candidates(
            df, jd_text, text_column="cleaned_text", id_column="resume_id",
            category_column="name_guess", top_k=TOP_K); lat["tfidf"].append(time.time() - t)

        t = time.time(); kk = kw.rank_candidates(
            df, jd_skills or jd_text, text_column="cleaned_text",
            id_column="resume_id", category_column="name_guess",
            top_k=TOP_K); lat["keyword"].append(time.time() - t)

        results["roles"].append({
            "role": role, "jd_title": jd_title, "jd_skills": jd_skills[:200],
            "greedy_top": g, "tfidf_top": tt, "keyword_top": kk})

        print(f"  greedy top3 : {[(r['name_guess'][:18] if 'name_guess' in r else r['resume_id'][:20], r['s_cv']) for r in g[:3]]}")
        print(f"  tfidf  top3 : {[(r['resume_id'][:20], r['tfidf_score']) for r in tt[:3]]}")
        print(f"  keyword top3: {[(r['resume_id'][:20], r['keyword_score']) for r in kk[:3]]}")

    # latency summary
    results["meta"]["latency_ms_per_query"] = {
        k: round(sum(v) / len(v) * 1000, 1) for k, v in lat.items()}

    with open(os.path.join(OUT, "irl_rankings.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    lines = ["# IRL Resume Eval — Module 1\n",
             f"Resumes: {len(df)} (.docx) | embedder: `{emb.backend}` | top_k={TOP_K}",
             f"| parsed_ok={ok} | avg_pii_removed={int(df.pii_reduced.mean())} chars\n",
             "## Latency (ms / query over 228 CV)\n",
             "| model | ms/query |", "|---|---|"]
    for k, v in lat.items():
        lines.append(f"| {k} | {sum(v)/len(v)*1000:.0f} |")
    lines += ["\n## Top-1 per role (greedy)\n", "| role | top1 | s_cv | n_skills |", "|---|---|---|---|"]
    for r in results["roles"]:
        top = r["greedy_top"][0] if r["greedy_top"] else {}
        lines.append(f"| {r['role']} | {top.get('resume_id','—')[:28]} | "
                     f"{top.get('s_cv','—')} | {top.get('n_matched','—')}/{top.get('n_jd_skills','—')} |")
    with open(os.path.join(OUT, "irl_summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("\n" + "=" * 78)
    print(f"Xuất: {OUT}/irl_parsed.csv, irl_rankings.json, irl_summary.md")
    print("=" * 78)


if __name__ == "__main__":
    main()
