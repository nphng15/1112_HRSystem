"""Kiểm tra mô hình ConFit đã đóng gói có tạo ra đúng vector và AUC đã báo cáo hay không.

    HR_CONFIT_MODEL=<repo id hoặc thư mục> HR_CONFIT_REVISION=<commit> \\
        python scripts/check_confit_parity.py --kltn <thư mục KLTN>

Mã hóa lại mọi CV/JD có trong test_embeddings.pkl của lần chạy gốc bằng ConfitEncoder, rồi so vector, điểm 312 cặp test
và AUC với kết quả đã báo cáo. Thoát mã 1 nếu lệch. Dữ liệu chứa văn bản CV nên nằm ngoài git; script chỉ in số liệu.
`--shard i/n` chỉ mã hóa một phần (chạy song song); chạy lại không có --shard để gộp và so, dùng các phần đã lưu.
"""
import argparse, csv, json, os, pickle, sys, time

import numpy as np

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.app.rag.confit_encoder import ConfitEncoder

ap = argparse.ArgumentParser()
ap.add_argument("--kltn", required=True)
ap.add_argument("--work", required=True, help="thư mục lưu vector tính lại (ngoài git)")
ap.add_argument("--shard", default=None)
ap.add_argument("--tol", type=float, default=1e-4, help="ngưỡng max_abs_diff cho vector và điểm")
a = ap.parse_args()
DATA = f"{a.kltn}/ConFit-v2/dataset/hr_golden_hn/recruiting_data_v2"
RUN = f"{a.kltn}/kaggle/out-official-golden"
csv.field_size_limit(10**9)


def read_csv(path, key, col):
    with open(path, newline="", encoding="utf-8") as f:
        return {r[key]: r[col] for r in csv.DictReader(f)}


with open(f"{RUN}/minefinal/final/eval_best/test_embeddings.pkl", "rb") as f:
    ref = pickle.load(f)
ref = {("cv", k): v for k, v in ref["rid_to_representation"].items()} | \
      {("jd", k): v for k, v in ref["jid_to_representation"].items()}
keys = sorted(ref)
os.makedirs(a.work, exist_ok=True)

enc = ConfitEncoder()
tag = f"{os.path.abspath(enc.model_id) if os.path.isdir(enc.model_id or '') else enc.model_id}@{enc.revision}"
got = {}
for fn in sorted(os.listdir(a.work)):
    if fn.startswith("part_") and fn.endswith(".pkl"):
        with open(f"{a.work}/{fn}", "rb") as f:
            part = pickle.load(f)
        assert part["model"] == tag, f"{fn} thuộc mô hình khác ({part['model']}); dùng --work khác"
        got.update(part["vec"])

i, n = map(int, a.shard.split("/")) if a.shard else (0, 1)
text = {"cv": read_csv(f"{DATA}/all_resume.csv", "user_id", "text_resume"),
        "jd": read_csv(f"{DATA}/hyre-gpt-6-luna/all_job_converted_concat.csv", "jd_no", "text_job")}
by_len = sorted(keys, key=lambda k: (len(text[k[0]][k[1]]), k))  # chia đều văn bản dài cho các phần
todo = [k for k in by_len[i::n] if k not in got]
t0, new = time.time(), {}
for c, k in enumerate(todo, 1):
    new[k] = (enc.encode_cv if k[0] == "cv" else enc.encode_jd)(text[k[0]][k[1]])
    if c % 25 == 0 or c == len(todo):
        with open(f"{a.work}/part_{i}_{n}.pkl.tmp", "wb") as f:
            pickle.dump({"model": tag, "vec": {**{x: got[x] for x in by_len[i::n] if x in got}, **new}}, f)
        os.replace(f"{a.work}/part_{i}_{n}.pkl.tmp", f"{a.work}/part_{i}_{n}.pkl")
        print(f"[{i}/{n}] {c}/{len(todo)} {time.time() - t0:.0f}s", flush=True)
got.update(new)
if a.shard:
    sys.exit(0)

from sklearn.metrics import roc_auc_score

assert set(got) == set(keys), f"thiếu {len(set(keys) - set(got))} vector"
d = {k: float(np.abs(got[k] - ref[k]).max()) for k in keys}
with open(f"{a.work}/test_embeddings.pkl", "wb") as f:  # cùng định dạng với code gốc, cho script phân tích
    pickle.dump({"rid_to_representation": {k: got["cv", k] for t, k in keys if t == "cv"},
                 "jid_to_representation": {k: got["jd", k] for t, k in keys if t == "jd"}}, f)

rows = [json.loads(l) for l in open(f"{DATA}/test_classification_data.jsonl", encoding="utf-8")]
test = [(str(r["user_id"]), str(r["jd_no"]), int(r["satisfied"])) for r in rows]
with open(f"{a.kltn}/hardneg_out_full/hard_negatives_to_add.csv", newline="", encoding="utf-8") as f:
    hn = {(r["resume_id"], r["job_id"]) for r in csv.DictReader(f)}


def score(v, u, j):  # công thức của code test gốc: (cosine + 1) / 2
    r, q = v["cv", u], v["jd", j]
    return (float(r / np.linalg.norm(r) @ (q / np.linalg.norm(q))) + 1) / 2


def aucs(v):
    s = [(score(v, u, j), y, (u, j) in hn, j) for u, j, y in test]
    out = {}
    for name, hard in (("pos_vs_hard_neg", True), ("pos_vs_easy_neg", False)):
        neg = [x for x in s if x[1] == 0 and x[2] == hard]
        jds = {x[3] for x in neg}
        pos = [x for x in s if x[1] == 1 and x[3] in jds]
        out[name] = float(roc_auc_score([1] * len(pos) + [0] * len(neg), [x[0] for x in pos + neg]))
    return out


score_diff = max(abs(score(got, u, j) - score(ref, u, j)) for u, j, _ in test)
new_auc = aucs(got)
with open(f"{RUN}/analysis_official.json") as f:
    rep = json.load(f)["comparisons"]
rep = {c: rep[c]["auc"]["official final best"]["point"] for c in new_auc}
ok = max(d.values()) <= a.tol and score_diff <= a.tol and all(round(new_auc[c], 3) == round(rep[c], 3) for c in rep)
res = {"model": tag, "n_cv": sum(k[0] == "cv" for k in keys), "n_jd": sum(k[0] == "jd" for k in keys),
       "n_pairs": len(test), "max_abs_diff_embedding_cv": max(v for k, v in d.items() if k[0] == "cv"),
       "max_abs_diff_embedding_jd": max(v for k, v in d.items() if k[0] == "jd"),
       "max_abs_diff_pair_score": score_diff, "auc_recomputed": new_auc, "auc_reported": rep, "tol": a.tol, "ok": ok}
with open(f"{a.work}/parity.json", "w") as f:
    json.dump(res, f, indent=2)
print(json.dumps(res, indent=2))
sys.exit(0 if ok else 1)
