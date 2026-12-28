"""Evaluate FSEGNN-PJF on explicitly labelled candidates per job.

The report distinguishes end-to-end ranking metrics from MiniLM Recall@30.
Recall@30 is only reported when a job has more than 30 candidates and contains
both relevant and non-relevant labels; otherwise that metric is not identifiable.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).resolve().parents[1]))

from backend.app.rag.fsegnn_pjf_ranker import FSEGNNPJFRanker
from eval.metrics import mean_reciprocal_rank, recall_at_k


def ndcg_at_k_full_pool(predicted_ids: list[str], relevance: dict[str, int], k: int = 10) -> float:
    """Compute DCG from returned ranks and IDCG from every labelled candidate."""
    gains = np.asarray([relevance[resume_id] for resume_id in predicted_ids[:k]], dtype=float)
    dcg = np.sum((np.power(2, gains) - 1.0) / np.log2(np.arange(2, len(gains) + 2)))
    ideal = np.sort(np.asarray(list(relevance.values()), dtype=float))[::-1][:k]
    idcg = np.sum((np.power(2, ideal) - 1.0) / np.log2(np.arange(2, len(ideal) + 2)))
    return float(dcg / idcg) if idcg > 0 else 0.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--golden", default="eval/golden_dataset_merged_v2.csv")
    parser.add_argument("--limit", type=int, default=0, help="0 evaluates every eligible job")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()

    rows = pd.read_csv(Path(args.golden))
    required = {"job_id", "resume_id", "job_text", "resume_text", "resume_category", "relevance_label"}
    missing = required.difference(rows.columns)
    if missing:
        raise ValueError(f"Golden dataset is missing columns: {sorted(missing)}")

    rows["relevance_label"] = rows["relevance_label"].astype(int)
    groups = list(rows.groupby("job_id", sort=True))
    labelled = [(job_id, group) for job_id, group in groups
                if (group["relevance_label"] > 0).any() and (group["relevance_label"] == 0).any()]
    stage1_eligible = [(job_id, group) for job_id, group in labelled if len(group) > 30]

    random.Random(args.seed).shuffle(labelled)
    selected = labelled[:args.limit] if args.limit > 0 else labelled
    if args.audit_only:
        selected = []
    ranker = None if args.audit_only else FSEGNNPJFRanker(device="cpu")
    ndcg, mrr, minilm_recall30, top1 = [], [], [], []
    started = time.perf_counter()

    for index, (_, group) in enumerate(selected, 1):
        candidates = pd.DataFrame({
            "ID": group["resume_id"].astype(str),
            "Category": group["resume_category"],
            "Resume_str": group["resume_text"].fillna("").astype(str),
        })
        ranked = ranker.rank_candidates(
            candidates, str(group.iloc[0]["job_text"]), top_k=min(len(candidates), 30)
        )
        predicted = [item["resume_id"] for item in ranked]
        relevance = dict(zip(group["resume_id"].astype(str), group["relevance_label"]))
        relevant = {resume_id for resume_id, label in relevance.items() if label > 0}
        ndcg.append(ndcg_at_k_full_pool(predicted, relevance, 10))
        mrr.append(mean_reciprocal_rank(relevant, predicted))
        if len(group) > 30:
            minilm_recall30.append(recall_at_k(relevant, predicted, 30))
        top1.append(float(bool(predicted) and predicted[0] in relevant))
        if index % 25 == 0:
            print(f"evaluated={index}/{len(selected)}", flush=True)

    elapsed = time.perf_counter() - started
    report = {
        "golden_file": args.golden,
        "rows": int(len(rows)),
        "jobs": int(len(groups)),
        "label_counts": {str(key): int(value) for key, value in rows["relevance_label"].value_counts().sort_index().items()},
        "jobs_with_both_labels": int(len(labelled)),
        "jobs_eligible_for_minilm_recall_at_30": int(len(stage1_eligible)),
        "jobs_evaluated_for_minilm_recall_at_30": int(len(minilm_recall30)),
        "jobs_evaluated": int(len(selected)),
        "selection_seed": args.seed,
        "candidate_pool_min": int(min((len(group) for _, group in selected), default=0)),
        "candidate_pool_max": int(max((len(group) for _, group in selected), default=0)),
        "top1_accuracy": float(np.mean(top1)) if top1 else None,
        "mrr": float(np.mean(mrr)) if mrr else None,
        "ndcg_at_10": float(np.mean(ndcg)) if ndcg else None,
        "minilm_recall_at_30": float(np.mean(minilm_recall30)) if minilm_recall30 else None,
        "minilm_recall_at_30_is_informative": bool(minilm_recall30),
        "elapsed_seconds": round(elapsed, 4),
        "model_version": None if ranker is None else ranker._model_version,
    }
    assert all(value is None or 0 <= value <= 1 for value in
               (report["top1_accuracy"], report["mrr"], report["ndcg_at_10"], report["minilm_recall_at_30"]))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
