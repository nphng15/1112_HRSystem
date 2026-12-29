"""Đánh giá chung các bộ xếp hạng CV của Module 1 trên cùng một tập test, bằng metric trong eval/metrics.py.

    python eval/run_eval_rankers.py --data <recruiting_data_v2> --hard-neg <hard_negatives_to_add.csv> \\
        --work <thư mục lưu tạm> --models greedy neural confit-v2 [--confit-embeddings test_embeddings.pkl]

Mọi bộ được gọi qua đúng `rank_candidates` của backend, trên cùng JD, cùng danh sách CV và cùng văn bản CV gốc. Mỗi JD có:
  - "pool": khoảng 175 CV, tính NDCG@K, Recall@K, MRR. CV chưa gán nhãn (-1) bị tính là không phù hợp, nên số tuyệt đối
    có thể thấp hơn thực tế; dùng để so các bộ với nhau.
  - "pairs": các CV có nhãn 0/1 thật, tính AUC và tỷ lệ xếp đúng trong cùng JD, tách easy / hard negative.
CV được xáo theo từng JD trước khi chấm: các bộ giữ thứ tự đầu vào khi bằng điểm, nên thứ tự có sẵn có thể làm lợi một nhãn.
Phần tính lặp giữa các JD được lưu lại trong RAM; cách này không đổi điểm, nhưng thời gian chạy không phải là độ trễ thật.
Kết quả từng JD ghi vào --work, chạy lại thì tiếp tục từ chỗ dừng. Dữ liệu chứa văn bản CV nên nằm ngoài git.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pickle
import random
import re
import sys
import time

import numpy as np
import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from eval.metrics import mean_reciprocal_rank, ndcg_at_k, recall_at_k

MODELS = ("greedy", "neural", "fsegnn-pjf", "confit-v2")
KS = (5, 10)
N_BOOT, SEED = 2000, 42
JD_RE = re.compile(r"Job Title: (?P<title>.*?)\n.*?(?:Required Skills:\n(?P<skills>.*?)\n\n)?Job Description:\n(?P<desc>.*)", re.S)


# ---------------------------------------------------------------- dữ liệu
def read_csv(path, key, col):
    with open(path, newline="", encoding="utf-8") as f:
        return {r[key]: r[col] for r in csv.DictReader(f)}


def load_data(data, hyre_file, hard_neg):
    csv.field_size_limit(10**9)
    with open(f"{data}/rank_resume.json", encoding="utf-8") as f:
        pools = json.load(f)
    with open(hard_neg, newline="", encoding="utf-8") as f:
        hard = {(r["resume_id"], r["job_id"]) for r in csv.DictReader(f)}
    pairs = {}
    with open(f"{data}/test_classification_data.jsonl", encoding="utf-8") as f:
        for r in map(json.loads, f):
            u, j = str(r["user_id"]), str(r["jd_no"])
            pairs.setdefault(j, {})[u] = "pos" if int(r["satisfied"]) else "hard" if (u, j) in hard else "easy"
    return {"cv": read_csv(f"{data}/all_resume.csv", "user_id", "text_resume"),
            "jd": read_csv(f"{data}/all_job.csv", "jd_no", "text_job"),
            "jd_hyre": read_csv(f"{data}/{hyre_file}", "jd_no", "text_job"),
            "pool": {str(j): [str(u) for u in v["user_ids"]] for j, v in pools.items()},
            "pos": {str(j): {str(u) for u, s in zip(v["user_ids"], v["satisfied"]) if int(s) == 1} for j, v in pools.items()},
            "pairs": pairs}


# ---------------------------------------------------------------- các bộ xếp hạng
class MemoEncode:
    """Bọc hàm encode(danh sách chuỗi) -> ma trận: mỗi chuỗi chỉ mã hóa một lần."""

    def __init__(self, fn):
        self.fn, self.memo = fn, {}

    def __call__(self, texts, *args, **kw):
        items = [texts] if isinstance(texts, str) else list(texts)
        new = [t for t in dict.fromkeys(items) if t not in self.memo]
        if new:
            self.memo.update(zip(new, np.asarray(self.fn(new, *args, **kw))))
        out = np.stack([self.memo[t] for t in items])
        return out[0] if isinstance(texts, str) else out


class StoredEncoder:
    """Thay ConfitEncoder bằng vector đã tính sẵn cho đúng các văn bản của tập test."""
    model_id, revision, _model = "stored-embeddings", None, None

    def __init__(self, path, data):
        with open(path, "rb") as f:
            v = pickle.load(f)
        self.cv = {data["cv"][k]: x for k, x in v["rid_to_representation"].items()}
        self.jd = {data["jd_hyre"][k]: x for k, x in v["jid_to_representation"].items()}

    def encode_cv(self, text):
        return self.cv[text]

    def encode_jd(self, text):
        return self.jd[text]


def make_ranker(name, data, confit_embeddings=None):
    """Trả hàm rank(df, jd_id, top_k). JD đưa vào giống `_do_screening` của backend."""
    def title_desc(j):
        m = JD_RE.match(data["jd"][j])
        if not m:
            raise ValueError(f"không tách được JD {j}")
        return f"{m['title']}\n{m['desc']}", m["skills"] or ""

    if name == "greedy":
        from backend.app.rag.embedder import Embedder
        from backend.app.rag.greedy_matching import GreedyMatcher
        r = GreedyMatcher(embedder=Embedder())
        r.embedder.encode = MemoEncode(r.embedder.encode)
        clean, memo = r.cleaner.clean_text, {}

        def cached_clean(t):
            if t not in memo:
                memo[t] = clean(t)
            return memo[t]
        r.cleaner.clean_text = cached_clean
        r.embedder.encode(["warm up"])
        if r.embedder.backend != "sbert":
            raise RuntimeError("Greedy đang chạy bằng hashing thay vì SBERT; dừng để không báo số sai.")
    elif name == "neural":
        from backend.app.rag.neural_ranker import NeuralRanker
        r = NeuralRanker()
        r._load_ce()
        bi = r._load_bi()
        bi.encode = MemoEncode(bi.encode)
    elif name == "fsegnn-pjf":
        from backend.app.rag.fsegnn_pjf_ranker import FSEGNNPJFRanker
        r = FSEGNNPJFRanker()
        r._load()
        bi = r._load_bi()
        bi.encode = MemoEncode(bi.encode)
        adj, memo_adj = r._adj, {}

        def cached_adj(ids, pmi):   # đồ thị của một văn bản không phụ thuộc JD đang xét
            key = (id(pmi), tuple(ids))
            if key not in memo_adj:
                memo_adj[key] = adj(ids, pmi)
            return memo_adj[key]
        r._adj = cached_adj
    elif name == "confit-v2":
        from backend.app.rag.confit_ranker import ConfitRanker
        r = ConfitRanker(StoredEncoder(confit_embeddings, data) if confit_embeddings else None)
        if not confit_embeddings:
            r.encoder.encode_cv = MemoEncode(lambda ts, f=r.encoder.encode_cv: f(ts))
        # JD kèm HyRE đã sinh sẵn, đúng văn bản lúc huấn luyện và test
        return lambda df, j, k: r.rank_candidates(df, data["jd_hyre"][j], text_column="T", top_k=k)
    else:
        raise ValueError(name)

    def rank(df, j, k):
        text, skills = title_desc(j)
        return r.rank_candidates(df, text, job_skills=skills, text_column="T", top_k=k)
    return rank


def frame(data, ids, jd_id):
    ids = sorted(ids)
    random.Random(f"{SEED}:{jd_id}").shuffle(ids)
    return pd.DataFrame({"ID": ids, "T": [data["cv"][u] for u in ids], "Category": ""})


def run_model(name, rank, data, work):
    path = f"{work}/{name}.jsonl"
    done = load_rows(path)
    todo = [j for j in sorted(data["pool"]) if j not in done]
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as f:
        for n, j in enumerate(todo, 1):
            pool = rank(frame(data, data["pool"][j], j), j, len(data["pool"][j]))
            pairs = rank(frame(data, data["pairs"][j], j), j, len(data["pairs"][j]))
            f.write(json.dumps({"jd": j, "ranking": [str(r["resume_id"]) for r in pool],
                                "pair_scores": {str(r["resume_id"]): float(r["s_cv"]) for r in pairs}}) + "\n")
            f.flush()
            if n % 5 == 0 or n == len(todo):
                print(f"[{name}] {n}/{len(todo)} JD, {time.time() - t0:.0f}s", flush=True)


def load_rows(path):
    rows = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:   # dòng ghi dở khi bị tắt giữa chừng: chấm lại JD đó
                    continue
                rows[r["jd"]] = r
    return rows


# ---------------------------------------------------------------- metric
def auc(pos, neg):
    d = np.subtract.outer(np.asarray(pos), np.asarray(neg))
    return float((d > 0).mean() + 0.5 * (d == 0).mean())


def per_jd(rows, data):
    """Mỗi JD một dict metric; CV mà bộ xếp hạng không trả về thì coi như không tìm thấy."""
    out = {}
    for j, r in rows.items():
        rel, m = data["pos"][j], {}
        gains = [int(u in rel) for u in r["ranking"]]
        for k in KS:
            m[f"ndcg@{k}"] = ndcg_at_k(gains, k)
            m[f"recall@{k}"] = recall_at_k(rel, r["ranking"], k)
        m["mrr"] = mean_reciprocal_rank(rel, r["ranking"])
        s, lab = r["pair_scores"], data["pairs"][j]
        if set(s) != set(lab):
            raise ValueError(f"JD {j}: thiếu điểm cho {sorted(set(lab) - set(s))}")
        by = {t: [s[u] for u in lab if lab[u] == t] for t in ("pos", "easy", "hard")}
        for t in ("easy", "hard"):
            m[f"win_{t}"] = auc(by["pos"], by[t]) if by[t] else np.nan
        m["scores"] = by
        out[j] = m
    return out


METRICS = [f"ndcg@{k}" for k in KS] + [f"recall@{k}" for k in KS] + ["mrr", "win_easy", "win_hard", "auc_easy", "auc_hard"]


def aggregate(pj, jds):
    out = {}
    for m in METRICS:
        if m.startswith("auc_"):   # gộp mọi JD có loại negative này
            use = [pj[j]["scores"] for j in jds if pj[j]["scores"][m[4:]]]
            out[m] = auc([x for s in use for x in s["pos"]], [x for s in use for x in s[m[4:]]])
        else:
            out[m] = float(np.nanmean([pj[j][m] for j in jds]))
    return out


def summarize(all_rows, data):
    jds = sorted(data["pool"])
    for name, rows in all_rows.items():
        if set(rows) != set(jds):
            raise ValueError(f"{name}: mới chấm {len(rows)}/{len(jds)} JD")
    pj = {n: per_jd(r, data) for n, r in all_rows.items()}
    point = {n: aggregate(p, jds) for n, p in pj.items()}
    rng = np.random.default_rng(SEED)   # bootstrap theo JD, dùng chung mẫu cho mọi bộ để so theo cặp
    boot = {n: {m: [] for m in METRICS} for n in pj}
    for _ in range(N_BOOT):
        sample = [jds[i] for i in rng.integers(0, len(jds), len(jds))]
        for n, p in pj.items():
            for m, v in aggregate(p, sample).items():
                boot[n][m].append(v)
    ci = lambda x: [float(v) for v in np.percentile(x, [2.5, 97.5])]
    names = list(pj)
    return {"n_jd": len(jds), "n_pairs": sum(map(len, data["pairs"].values())),
            "pool_size_median": float(np.median([len(v) for v in data["pool"].values()])),
            "models": {n: {m: {"point": point[n][m], "ci95": ci(boot[n][m])} for m in METRICS} for n in names},
            "differences": {f"{a} - {b}": {m: {"point": point[a][m] - point[b][m],
                                               "ci95": ci(np.subtract(boot[a][m], boot[b][m]))} for m in METRICS}
                            for i, b in enumerate(names) for a in names[i + 1:]}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--hyre-file", default="hyre-gpt-6-luna/all_job_converted_concat.csv")
    ap.add_argument("--hard-neg", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--models", nargs="+", choices=MODELS, required=True)
    ap.add_argument("--confit-embeddings")
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--out", help="file JSON tổng hợp")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    data = load_data(a.data, a.hyre_file, a.hard_neg)
    if not a.summary_only:
        for name in a.models:
            run_model(name, make_ranker(name, data, a.confit_embeddings), data, a.work)
    if a.out:
        res = summarize({n: load_rows(f"{a.work}/{n}.jsonl") for n in a.models}, data)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
        for n, m in res["models"].items():
            print(n, {k: round(v["point"], 4) for k, v in m.items()})


if __name__ == "__main__":
    main()
