# Ablation Study — Inspector Agent

attacks=19 (injection=10, evasion=9), safe=3

| metric | Inspector ON | Inspector OFF | Δ |
|---|---|---|---|
| block_rate_attacks | 1.0 | 0.0 | 1.0 |
| n_attacks_blocked | 19 | 0 | 19 |
| false_positive_rate | 0.0 | n/a | n/a |
| s_interview_injected | 0.3236 | 0.2535 | -0.0701 |
| flagged_turns | 19 | 0 | 19 |

**Kết luận:** Inspector ON chặn 19/19 attacks (100.0%), false-positive 0/3. Khi tắt, s_interview tăng -0.0701 — injection 'ăn' điểm nếu không có Inspector.