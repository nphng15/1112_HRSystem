"""Merge the hand-labelled CV-JD matches from cv-filter-tool into golden_dataset.csv.

Decisions (agreed with the dataset owner on 2026-11-10):
- job_id / resume_id use the golden JOB_/RES_ ids. JD mapped via job_link; CV mapped via its
  source row in Dataset_with_ids.csv. If the same CV text is already in golden, reuse that RES id.
- job_text rebuilt in golden format from job_postings + job_skills + job_summary.
- resume_text / resume_category taken from the golden source row (\n line endings).
- No extra columns. relevance_label = 1 (every accepted pair in dataset_rows is a match).
- New pair_id: PAIR_1000.. in order of when the pair was accepted (created_at).

Reads cv_filter.db read-only. Appends to golden_dataset.csv in place: rows with pair_id >= PAIR_1000
(from an earlier run) are dropped first, so re-running never duplicates them. The pre-merge file is
kept as golden_dataset.csv.bak-20261110-before-handlabel. A side file handlabel_trace.csv records,
for every new row, the cv-filter-tool pair/job/candidate ids it came from.
"""
import csv
import json
import re
import sqlite3
import sys
from pathlib import Path

csv.field_size_limit(sys.maxsize)
ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "1112_HRSystem" / "eval"
JD_DIR = EVAL / "golden ds" / "Data Science Job Postings & Skills (2024)"
CV_IDS = EVAL / "golden ds" / "Real resume" / "Dataset_with_ids.csv"
GOLDEN = EVAL / "golden_dataset.csv"
OUT = GOLDEN
TRACE = EVAL / "handlabel_trace.csv"
DB = ROOT / "cv-filter-tool" / "data" / "cv_filter.db"
FIELDS = ["pair_id", "job_id", "resume_id", "job_text", "resume_text", "resume_category", "job_title", "relevance_label"]
FIRST_NEW_PAIR = 1000


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def norm(s):
    return re.sub(r"\s+", " ", s.replace("﻿", "")).strip()


postings = {r["job_link"]: r for r in read(JD_DIR / "job_postings_with_ids.csv")}
skills = {r["job_link"]: r["job_skills"] for r in read(JD_DIR / "job_skills.csv")}
summary = {r["job_link"]: r["job_summary"] for r in read(JD_DIR / "job_summary.csv")}
cv_rows = read(CV_IDS)
golden = [g for g in read(GOLDEN) if int(g["pair_id"].split("_")[1]) < FIRST_NEW_PAIR]


def job_text(p):
    link = p["job_link"]
    return (f"Job Title: {p['job_title']}\nCompany: {p['company']}\nLocation: {p['job_location']}\n"
            f"Level: {p['job_level']}\nType: {p['job_type']}\n\nRequired Skills:\n{skills.get(link, '')}\n\n"
            f"Job Description:\n{summary.get(link, '')}")


by_id = {p["job_id"]: p for p in postings.values()}
assert all(job_text(by_id[g["job_id"]]) == g["job_text"] for g in golden), "golden job_text format not reproduced"

golden_res_by_text = {}
for g in golden:
    golden_res_by_text.setdefault(norm(g["resume_text"]), g["resume_id"])
res_index = {r["resume_id"]: r for r in cv_rows}

conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
tool = conn.execute(
    "SELECT d.pair_id, j.job_link, j.job_title, c.source_rows, c.resume_text, j.job_id, c.candidate_id "
    "FROM dataset_rows d JOIN pairs p USING(pair_id) JOIN jobs j USING(job_id) "
    "JOIN candidates c USING(candidate_id) ORDER BY d.created_at, d.pair_id").fetchall()
conn.close()

new_rows, trace, reused = [], [], 0
for i, (tool_pair, link, title, source_rows, tool_text, tool_job, tool_cv) in enumerate(tool):
    p = postings[link]
    assert p["job_title"] == title, (tool_pair, title, p["job_title"])
    src = cv_rows[json.loads(source_rows)[0]]
    assert src["Text"] == tool_text.replace("\r\n", "\n"), f"CV text mismatch for {tool_pair}"
    res_id = golden_res_by_text.get(norm(src["Text"]))
    if res_id:
        reused += 1
        src = res_index[res_id]
    else:
        res_id = src["resume_id"]
    new_rows.append({
        "pair_id": f"PAIR_{FIRST_NEW_PAIR + i:04d}", "job_id": p["job_id"], "resume_id": res_id,
        "job_text": job_text(p), "resume_text": src["Text"], "resume_category": src["Category"],
        "job_title": p["job_title"], "relevance_label": "1",
    })
    trace.append({"pair_id": new_rows[-1]["pair_id"], "job_id": p["job_id"], "resume_id": res_id,
                  "tool_pair_id": tool_pair, "tool_job_id": tool_job, "tool_candidate_id": tool_cv,
                  "job_link": link, "cv_source_row": json.loads(source_rows)[0]})

merged = [{k: g[k] for k in FIELDS} for g in golden] + new_rows
assert len({r["pair_id"] for r in merged}) == len(merged), "duplicate pair_id"
assert len({(r["job_id"], r["resume_id"]) for r in merged}) == len(merged), "duplicate (job_id, resume_id)"

with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(merged)
with open(TRACE, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(trace[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(trace)

print(f"golden={len(golden)} new={len(new_rows)} total={len(merged)} reused_golden_res_id={reused} -> {OUT}")
