"""Hiệu chỉnh điểm của Evaluator theo người chấm trên Mohler, rồi đo xác nhận trên câu hỏi mới.

    python eval/run_eval_calibration.py fit     --data data/mohler/raw-oe-00001.parquet
    python eval/run_eval_calibration.py confirm --data data/mohler/raw-oe-00001.parquet --llm gemini:gemini-3.5-flash-lite
    python eval/run_eval_calibration.py confirm --data data/mohler/raw-oe-00001.parquet --llm ollama:gemma3:4b
    python eval/run_eval_calibration.py report  --data data/mohler/raw-oe-00001.parquet

Hiệu chỉnh chỉ dùng để phân tích sai lệch, không chạy trong hệ thống.
Điểm máy ở phần hiệu chỉnh là trung bình đều accuracy và completeness. Hiệu chỉnh: đặt trung bình và độ lệch chuẩn của điểm máy bằng của
người (Attali & Burstein 2006), chặn về 0-1.
  fit      ước lượng 4 tham số trên 200 câu Gemini đã chấm (run_eval_f1k.py) và ghi ra PARAMS. Không ghi đè file đã có.
  confirm  chấm N_CONFIRM câu thuộc những câu hỏi KHÔNG có trong tập fit, chưa có trong báo cáo đầu tiên.
  report   áp tham số đã khóa lên tập confirm.
Tập fit còn được báo bằng kiểm định chéo 5 phần theo câu hỏi, lặp 20 lần.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from eval import run_eval_f1k as f1k, run_eval_interview as base
from eval.metrics import cluster_bootstrap_ci
from backend.app.agents.evaluator import EvaluatorAgent, _weighted_interview_score
from backend.app.agents.llm import LLM

FIT_ROWS = os.path.join(base.ROOT, "data", "mohler", "f1k", "current-1de3f2558897.jsonl")
FIT_GEMMA = os.path.join(base.ROOT, "data", "mohler", "f1k", "current-9fe4b996d32c.jsonl")
PARAMS = os.path.join(base.ROOT, "eval", "results", "score_calibration_gemini.json")
WORK = os.path.join(base.ROOT, "data", "mohler", "calibration")
N_CONFIRM, SEED = 200, 2027
GEMINI, GEMMA = "gemini:gemini-3.5-flash-lite", "ollama:gemma3:4b"


def fit_params(machine, human):
    return {"human_mean": float(np.mean(human)), "human_sd": float(np.std(human)),
            "machine_mean": float(np.mean(machine)), "machine_sd": float(np.std(machine))}


def apply_params(machine, p):
    s = (np.asarray(machine, float) - p["machine_mean"]) * p["human_sd"] / p["machine_sd"] + p["human_mean"]
    return np.clip(s, 0, 1)


def cross_validated(machine, human, questions, folds=5, repeats=20):
    """Điểm hiệu chỉnh của mỗi câu, với tham số chỉ học từ các câu hỏi khác."""
    machine, human, questions = np.asarray(machine, float), np.asarray(human, float), np.asarray(questions)
    unique, out = np.unique(questions), np.zeros(len(machine))
    for seed in range(repeats):
        fold = dict(zip(np.random.default_rng(seed).permutation(unique), np.arange(len(unique)) % folds))
        f = np.array([fold[q] for q in questions])
        for k in range(folds):
            out[f == k] += apply_params(machine[f == k], fit_params(machine[f != k], human[f != k])) / repeats
    return out


def fit_set(data):
    with open(FIT_ROWS, encoding="utf-8") as f:
        rows = {r["id"]: r for r in (json.loads(x) for x in f if x.strip())}
    df = data[data["id"].isin(rows)].reset_index(drop=True)
    return df, np.array([(rows[i]["correctness"] + rows[i]["completeness"]) / 2 for i in df["id"]])


def confirm_set(data):
    fit, _ = fit_set(data)
    seen = set(base.sample(data, 200)["id"])
    pool = data[~data["question"].isin(set(fit["question"])) & ~data["id"].isin(seen)]
    return pool.sample(n=min(N_CONFIRM, len(pool)), random_state=SEED).reset_index(drop=True)


def rows_path(name):
    return os.path.join(WORK, name.replace(":", "-") + ".jsonl")


def confirm(data, name):
    if not os.path.isfile(PARAMS):
        raise SystemExit("Chạy fit trước, để tham số được khóa trước khi thấy kết quả.")
    provider, model = name.split(":", 1)
    llm = LLM(provider=provider, model=model)
    if provider == "gemini":
        llm._client = f1k.PatientGemini(llm.api_key, llm.model)
    if not llm.available() or not base.llm_alive(llm):
        raise SystemExit("Không gọi được LLM. Dừng.")
    os.makedirs(WORK, exist_ok=True)
    key = base.run_key(base.model_info(llm), "main", base.sha(open(ARGS.data, "rb").read()))
    base.run_config(EvaluatorAgent(llm=llm), confirm_set(data), "main", key, rows_path(name))


def measure(df, systems, diffs):
    human, names = df["human"].to_numpy(), list(systems)
    pairs = {k: (human, np.asarray(v, float)) for k, v in systems.items()}
    pairs["Người chấm 1 và người chấm 2"] = (df["grader_1"].to_numpy(), df["grader_2"].to_numpy())
    pairs["Luôn đoán trung vị"] = (human, np.full(len(df), np.median(human)))

    def stats(idx):
        rows = {k: base.agreement(a[idx], b[idx]) for k, (a, b) in pairs.items()}
        return np.array(list(rows.values()) + [np.subtract(rows[a], rows[b]) for a, b in diffs], float)

    point = stats(np.arange(len(df)))
    with np.errstate(all="ignore"):
        lo, hi = cluster_bootstrap_ci(df["question"].tolist(), stats, base.N_BOOT, base.SEED)
    fmt = lambda v, sign: "–" if np.isnan(v) else base.num(float(v), sign)
    out = []
    for i, label in enumerate(list(pairs) + [f"{a} − {b}" for a, b in diffs]):
        cells = [f"{fmt(point[i, j], j == 3 or i >= len(pairs))} [{fmt(lo[i, j], j == 3 or i >= len(pairs))}; "
                 f"{fmt(hi[i, j], j == 3 or i >= len(pairs))}]" if not np.isnan(point[i, j]) else "–" for j in range(4)]
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    head = ["| | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |", "|---|---|---|---|---|"]
    return head + out[:len(pairs)], head + out[len(pairs):]


def old_fit_scores(fit, path=FIT_ROWS):
    with open(path, encoding="utf-8") as f:
        rows = {r["id"]: r for r in (json.loads(x) for x in f if x.strip())}
    equal = [(rows[i]["correctness"] + rows[i]["completeness"]) / 2 for i in fit["id"]]
    return np.array([rows[i]["score"] for i in fit["id"]]), np.array(equal)


LABELS = ("Gemma, 35/30/20/15", "Gemma, chia đều", "Gemini, 35/30/20/15", "Gemini, chia đều")
CAL = " + hiệu chỉnh"
DIFFS = [(LABELS[2], LABELS[0]), (LABELS[3], LABELS[1]), (LABELS[3], LABELS[2]), (LABELS[3] + CAL, LABELS[3]),
         (LABELS[3] + CAL, LABELS[2] + CAL), (LABELS[3] + CAL, LABELS[0])]


def report(data, n):
    """So đủ model x công thức x hiệu chỉnh. Hàng dùng tham số đã khóa trước là "Gemini, chia đều + hiệu chỉnh"."""
    fit, _ = fit_set(data)
    human, questions = fit["human"].to_numpy(), fit["question"]
    raw = [*old_fit_scores(fit, FIT_GEMMA), *old_fit_scores(fit)]
    params = [fit_params(m, human) for m in raw]
    with open(PARAMS, encoding="utf-8") as f:
        locked = json.load(f)
    assert all(abs(locked[k] - v) < 1e-9 for k, v in params[3].items()), "tham số khác bản đã khóa"
    systems = dict(zip(LABELS, raw)) | {k + CAL: cross_validated(m, human, questions) for k, m in zip(LABELS, raw)}
    print(f"## Kiểm định chéo: {len(fit)} câu, {questions.nunique()} câu hỏi")
    main_table, diff_table = measure(fit, systems, DIFFS)
    print("\n".join(main_table + [""] + diff_table))

    df, rows = confirm_set(data).iloc[:n].reset_index(drop=True), {}
    for name in (GEMMA, GEMINI):
        with open(rows_path(name), encoding="utf-8") as f:
            rows[name] = {r["id"]: r for r in (json.loads(x) for x in f if x.strip())}
        missing = sum(i not in rows[name] for i in df["id"])
        if missing:
            raise SystemExit(f"{name}: còn {missing}/{len(df)} câu chưa chấm. Dùng --n để báo cáo trên phần đầu của mẫu.")
    df = df[[all(rows[m][i]["score"] is not None for m in rows) for i in df["id"]]].reset_index(drop=True)
    raw = [np.array([fn(rows[m][i]) for i in df["id"]], float) for m in (GEMMA, GEMINI)
           for fn in (lambda r: base.old_score(r, r["status"]), lambda r: (r["accuracy"] + r["completeness"]) / 2)]
    systems = dict(zip(LABELS, raw)) | {k + CAL: apply_params(m, p) for k, m, p in zip(LABELS, raw, params)}
    print(f"\n## Tập xác nhận: {len(df)} câu, {df['question'].nunique()} câu hỏi mới")
    main_table, diff_table = measure(df, systems, DIFFS)
    print("\n".join(main_table + [""] + diff_table))

    # Công thức hệ thống đang dùng: chia đều bốn tiêu chí và hai luật chặn. Chọn sau khi đã xem 126 câu đầu của tập này.
    live = {f"{label}, hệ thống (4 tiêu chí)": np.array([_weighted_interview_score(rows[m][i], rows[m][i]["status"]) for i in df["id"]])
            for label, m in (("Gemma", GEMMA), ("Gemini", GEMINI))}
    gemma, gemini = live
    main_table, diff_table = measure(df, {k: systems[k] for k in LABELS} | live, [
        (gemma, LABELS[0]), (gemini, gemma), (gemini, LABELS[2]), (gemini, LABELS[3]), (gemini, LABELS[0])])
    print("\n## Công thức của hệ thống, cùng các câu trên, không hiệu chỉnh")
    print("\n".join(main_table + [""] + diff_table))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("fit", "confirm", "report"))
    ap.add_argument("--data", required=True)
    ap.add_argument("--llm", choices=(GEMINI, GEMMA), default=GEMINI)
    ap.add_argument("--n", type=int, default=N_CONFIRM, help="report: chỉ dùng n câu đầu của tập xác nhận")
    ARGS = ap.parse_args()
    DATA = base.load_data(ARGS.data)
    if ARGS.step == "fit":
        if os.path.isfile(PARAMS):
            raise SystemExit(f"Tham số đã khóa ở {PARAMS}, không ghi đè.")
        DF, RAW = fit_set(DATA)
        with open(PARAMS, "w", encoding="utf-8") as out:
            json.dump({"model": GEMINI, "score": "(accuracy + completeness) / 2", "n": len(DF),
                       "n_questions": int(DF["question"].nunique()), **fit_params(RAW, DF["human"])}, out, indent=2)
        new = confirm_set(DATA)
        print(open(PARAMS).read(), "\nTập xác nhận:", len(new), "câu,", new["question"].nunique(), "câu hỏi mới")
    elif ARGS.step == "confirm":
        confirm(DATA, ARGS.llm)
    else:
        report(DATA, ARGS.n)
