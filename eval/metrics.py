
from typing import List, Dict, Any, Set
import numpy as np


def precision_at_k(relevant_ids: Set[Any], predicted_ids: List[Any], k: int = 10) -> float:
    if k <= 0 or not predicted_ids:
        return 0.0
    top_k = predicted_ids[:k]
    hits = sum(1 for doc_id in top_k if doc_id in relevant_ids)
    return hits / float(k)


def recall_at_k(relevant_ids: Set[Any], predicted_ids: List[Any], k: int = 10) -> float:
    if not relevant_ids or not predicted_ids or k <= 0:
        return 0.0
    top_k = predicted_ids[:k]
    hits = sum(1 for doc_id in top_k if doc_id in relevant_ids)
    return hits / float(len(relevant_ids))


def ndcg_at_k(relevance_scores: List[int], k: int = 10) -> float:

    if not relevance_scores or k <= 0:
        return 0.0
    rel_k = np.array(relevance_scores[:k], dtype=float)
    if len(rel_k) == 0:
        return 0.0

    # DCG = sum((2^rel - 1) / log2(rank + 1))
    discounts = np.log2(np.arange(2, len(rel_k) + 2))
    dcg = np.sum((np.power(2, rel_k) - 1.0) / discounts)
    ideal_rel = np.sort(relevance_scores)[::-1][:k]
    ideal_discounts = np.log2(np.arange(2, len(ideal_rel) + 2))
    idcg = np.sum((np.power(2, ideal_rel) - 1.0) / ideal_discounts)

    return float(dcg / idcg) if idcg > 0 else 0.0


def mean_reciprocal_rank(relevant_ids: Set[Any], predicted_ids: List[Any]) -> float:

    for rank, doc_id in enumerate(predicted_ids, start=1):
        if doc_id in relevant_ids:
            return 1.0 / rank
    return 0.0
