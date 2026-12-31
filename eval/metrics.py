
import warnings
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

# ---------------------------------------------------------------- so điểm máy với điểm người
def mean_absolute_error(human, machine) -> float:
    return float(np.mean(np.abs(np.asarray(machine, float) - np.asarray(human, float))))


def mean_bias(human, machine) -> float:
    """Trung bình (máy - người). Âm: máy chấm chặt hơn người."""
    return float(np.mean(np.asarray(machine, float) - np.asarray(human, float)))


def to_levels(scores, n_levels: int = 5) -> np.ndarray:
    """Điểm 0-1 -> mức nguyên 0..n_levels, .5 làm tròn lên. round() khử sai số float trước khi làm tròn."""
    x = np.round(np.asarray(scores, float) * n_levels, 9)
    return np.floor(x + 0.5).astype(int)


def quadratic_weighted_kappa(human_levels, machine_levels, labels=range(6)) -> float:
    """Cohen's kappa trọng số bậc hai trên tập nhãn cố định; NaN khi mọi điểm của hai bên cùng một mức."""
    labels = list(labels)
    pos = {v: i for i, v in enumerate(labels)}
    k = len(labels)
    observed = np.zeros((k, k))
    np.add.at(observed, ([pos[int(v)] for v in human_levels], [pos[int(v)] for v in machine_levels]), 1)
    expected = np.outer(observed.sum(1), observed.sum(0)) / observed.sum()
    weights = np.subtract.outer(np.arange(k), np.arange(k)) ** 2
    disagreement = (weights * expected).sum()
    return float(1 - (weights * observed).sum() / disagreement) if disagreement else float("nan")


def cluster_bootstrap_ci(groups, statistic, n_boot: int = 2000, seed: int = 42, level: float = 0.95):
    """Khoảng tin cậy percentile, lấy mẫu lại cả nhóm vì các dòng cùng nhóm không độc lập.

    `statistic(idx)` nhận chỉ số dòng, trả một số hoặc một vector; kết quả là [cận dưới, cận trên].
    """
    members = [np.flatnonzero(np.asarray(groups) == g) for g in dict.fromkeys(groups)]
    rng = np.random.default_rng(seed)
    values = [statistic(np.concatenate([members[i] for i in rng.integers(0, len(members), len(members))]))
              for _ in range(n_boot)]
    tail = (1 - level) / 2 * 100
    with warnings.catch_warnings():   # độ đo không áp dụng được là NaN ở mọi lần lấy mẫu
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanpercentile(np.asarray(values, float), [tail, 100 - tail], axis=0)
