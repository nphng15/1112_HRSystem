"""
Module: Fusion — TASK-4.2 / TASK-4.3 / TASK-4.4
Dung hợp điểm tuyển dụng từ 2 nguồn:
    S_CV       — điểm Module 1 (semantic matching, 0..1)
    S_Interview— điểm Module 2 (multi-agent interview, 0..1)

Công thức trọng số:
    S_Final = α · S_CV + β · S_Interview     với α + β = 1, 0 ≤ α,β ≤ 1

Bẫy lệch pha (Discrepancy Trap):
    Δ = |S_CV − S_Interview| · 100   (đơn vị %)
    Δ ≥ 35  →  is_discrepancy_flag = True  →  Fallback UI cho HR can thiệp

Explainability (TASK-4.4): mọi kết quả fusion trả kèm `explain` — JSON minh bạch
gồm điểm thành phần, trọng số, delta, flag và căn cứ trích dẫn (matched_skills từ
CV + các turn transcript đã chấm). Mục tiêu: bỏ "hộp đen", HR đọc được lý do.
"""

from typing import Dict, Any, List, Optional

from backend.app.agents.state import SUSPECTED

DISCREPANCY_THRESHOLD_PCT = 35.0


def _clamp01(x: float) -> float:
    try:
        return max(0.0, min(1.0, float(x)))
    except Exception:
        return 0.0


def normalize_weights(alpha: float, beta: float) -> tuple:
    """
    Ép (α, β) về miền hợp lệ. Nếu α+β ≠ 1 thì chuẩn hóa tỷ lệ; nếu đầu vào âm/NaN
    thì trả mặc định 0.5/0.5. Trả (alpha, beta) đã chuẩn.
    """
    try:
        a = float(alpha)
        b = float(beta)
    except Exception:
        return 0.5, 0.5
    if a < 0 or b < 0:
        return 0.5, 0.5
    total = a + b
    if total <= 0:
        return 0.5, 0.5
    if abs(total - 1.0) > 1e-6:
        a, b = a / total, b / total
    return a, b


def fuse_scores(s_cv: float, s_interview: float,
                alpha: float, beta: float) -> Dict[str, Any]:
    """
    Tính S_Final và đánh giá bẫy lệch pha. Không ghi DB — caller lo persist.

    Returns:
        {
          s_cv, s_interview: float (đã clamp 0..1),
          alpha, beta: float (đã chuẩn hóa, α+β=1),
          s_final: float,
          delta_pct: float (0..100),
          is_discrepancy_flag: bool,
        }
    """
    a, b = normalize_weights(alpha, beta)
    cv = _clamp01(s_cv)
    iv = _clamp01(s_interview)
    s_final = round(a * cv + b * iv, 4)
    delta_pct = round(abs(cv - iv) * 100.0, 2)
    return {
        "s_cv": cv,
        "s_interview": iv,
        "alpha": round(a, 4),
        "beta": round(b, 4),
        "s_final": s_final,
        "delta_pct": delta_pct,
        "is_discrepancy_flag": delta_pct >= DISCREPANCY_THRESHOLD_PCT,
    }


def build_explainability(
    fusion: Dict[str, Any],
    matched_skills: Optional[List[Dict[str, Any]]] = None,
    transcript_turns: Optional[List[Dict[str, Any]]] = None,
    screening_row: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    TASK-4.4 — JSON Explainability Generator.

    Gộp mọi "bằng chứng" HR cần để hiểu điểm:
      - component_scores: s_cv / s_interview / s_final / delta / flag
      - weights: α, β đã áp dụng
      - screening_breakdown: các điểm tfidf/keyword/sbert/greedy (nếu có)
      - evidence.cv_skills: danh sách cặp (jd_skill ↔ cv_skill, similarity)
      - evidence.interview_turns: các turn transcript kèm điểm + cờ injection
      - rationale: text diễn giải ngắn (tiếng Việt, dễ đọc cho HR)

    Tất cả field optional — thiếu nguồn nào thì bỏ trống nguồn đó.
    """
    skills = matched_skills or []
    turns = transcript_turns or []

    # Bằng chứng CV: các cặp skill đã ghép (top theo similarity)
    cv_evidence = sorted(
        [
            {
                "jd_skill": p.get("jd_skill"),
                "cv_skill": p.get("cv_skill"),
                "similarity": round(float(p.get("similarity", 0.0)), 4),
            }
            for p in skills
        ],
        key=lambda x: x["similarity"],
        reverse=True,
    )

    # Bằng chứng phỏng vấn: turn của candidate kèm điểm/flag
    interview_evidence = []
    for t in turns:
        if t.get("speaker") != "candidate":
            continue
        entry = {
            "turn_index": t.get("turn_index"),
            "answer_excerpt": (t.get("content") or "")[:200],
            "injection_flag": bool(t.get("injection_flag")),
        }
        if t.get("injection_reason"):
            entry["injection_reason"] = t.get("injection_reason")
        sc = t.get("scores")
        if sc:
            entry["scores"] = {k: round(float(v), 4) for k, v in sc.items()
                               if isinstance(v, (int, float))}
            if sc.get("rationale"):
                entry["rationale"] = sc.get("rationale")
        interview_evidence.append(entry)

    screening_breakdown = None
    if screening_row:
        screening_breakdown = {
            "s_cv_tfidf": screening_row.get("s_cv_tfidf"),
            "s_cv_keyword": screening_row.get("s_cv_keyword"),
            "s_cv_sbert": screening_row.get("s_cv_sbert"),
            "s_cv_greedy": screening_row.get("s_cv_greedy"),
            "s_cv_final": screening_row.get("s_cv_final"),
            "rank": screening_row.get("rank"),
        }

    rationale = _rationale_text(fusion, len(cv_evidence), interview_evidence)

    return {
        "component_scores": {
            "s_cv": fusion.get("s_cv"),
            "s_interview": fusion.get("s_interview"),
            "s_final": fusion.get("s_final"),
            "delta_pct": fusion.get("delta_pct"),
            "is_discrepancy_flag": fusion.get("is_discrepancy_flag"),
        },
        "weights": {"alpha": fusion.get("alpha"), "beta": fusion.get("beta")},
        "screening_breakdown": screening_breakdown,
        "evidence": {
            "cv_skills": cv_evidence,
            "interview_turns": interview_evidence,
        },
        "rationale": rationale,
    }


def _rationale_text(fusion: Dict[str, Any], n_cv_ev: int,
                    interview: List[Dict[str, Any]]) -> str:
    """Sinh diễn giải tiếng Việt ngắn cho HR."""
    flag = fusion.get("is_discrepancy_flag")
    scored = [t for t in interview if "scores" in t]
    suspected = sum(str(t.get("injection_reason") or "").startswith(SUSPECTED) for t in interview)
    injected = sum(t["injection_flag"] for t in scored) - suspected
    skipped = sum(t["injection_flag"] for t in interview) - injected - suspected
    notes = [f"{injected} câu chèn lệnh cho AI tính 0 điểm"] if injected else []
    if suspected:
        notes.append(f"{suspected} câu nghi chèn lệnh vẫn được chấm, cần HR xem lại")
    if skipped:
        notes.append(f"{skipped} câu bị gắn cờ khác không tính điểm")
    parts = [
        f"Điểm tổng {fusion.get('s_final')} = {fusion.get('alpha')} × điểm CV {fusion.get('s_cv')}"
        f" + {fusion.get('beta')} × điểm phỏng vấn {fusion.get('s_interview')}.",
        f"CV có {n_cv_ev} kỹ năng khớp với vị trí.",
        f"Điểm phỏng vấn là trung bình của {len(scored)} câu trả lời"
        + (f" ({', '.join(notes)})." if notes else "."),
        f"Hai điểm lệch nhau {fusion.get('delta_pct')}%, "
        + (f"đạt ngưỡng cảnh báo {DISCREPANCY_THRESHOLD_PCT:.0f}%."
           if flag else f"dưới ngưỡng {DISCREPANCY_THRESHOLD_PCT:.0f}%."),
    ]
    return " ".join(parts)
