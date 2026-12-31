"""So điểm của EvaluatorAgent (chấm câu trả lời phỏng vấn) với điểm người trên dataset Mohler.

    python eval/run_eval_interview.py --data data/mohler/raw-oe-00001.parquet --n 200
    python eval/run_eval_interview.py --data data/mohler/raw-oe-00001.parquet --n 0      # đủ 2.273 câu

Gọi đúng EvaluatorAgent.score() của backend, LLM lấy từ HR_LLM_PROVIDER, HR_LLM_MODEL, OLLAMA_HOST. Hai cấu hình:
  - "main": như lúc phỏng vấn thật, không có đáp án mẫu.
  - "reference": truyền đáp án của giảng viên vào reference_answer.
Từng câu ghi ngay vào --work (JSONL), chạy lại thì tiếp tục từ chỗ dừng. Tên file chứa mã băm của model, prompt,
code chấm, cấu hình và dataset, nên đổi một trong các thứ đó thì kết quả cũ không được dùng lại.
Cần pyarrow để đọc parquet (không nằm trong requirements.txt).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from backend.app.agents import evaluator as evaluator_module
from backend.app.agents import llm as llm_module
from backend.app.agents.evaluator import EvaluatorAgent, EvaluatorUnavailable
from backend.app.agents.llm import LLM
from eval.rule_baseline import rule_score
from eval.metrics import cluster_bootstrap_ci, mean_absolute_error, mean_bias, quadratic_weighted_kappa, to_levels

SEED, N_BOOT = 42, 2000
JD_SKILLS, SENIORITY = [], "mid"
CONFIGS = {"main": False, "reference": True}   # tên -> có đưa đáp án mẫu không
TEN_POINT_EXAMS = ("E11", "E12")               # hai đề này người chấm dùng thang 10, các đề khác thang 5
CRITERIA = ("relevance", "completeness", "coherence", "accuracy")
NOTES_MARK = "<!-- NHẬN XÉT: phần dưới viết tay, script giữ nguyên khi chạy lại -->"


# ---------------------------------------------------------------- dữ liệu
def load_data(path):
    df = pd.read_parquet(path)
    ten = df["id"].str[:3].isin(TEN_POINT_EXAMS)
    out = df[["id", "question", "instructor_answer", "student_answer"]].copy()
    out["human"] = df["score_avg"].astype(float) / 5
    for g in (1, 2):
        out[f"grader_{g}"] = df[f"score_grader_{g}"].astype(float) / np.where(ten, 10, 5)
    scores = out[["human", "grader_1", "grader_2"]]
    if scores.isna().any().any() or scores.min().min() < 0 or scores.max().max() > 1:
        raise ValueError("Điểm người nằm ngoài thang đã biết (0-5, riêng E11/E12 của từng người chấm là 0-10).")
    # score_avg được làm tròn tới 0,5 điểm nên cho lệch tối đa 0,1 trên thang 0-1
    if ((out["grader_1"] + out["grader_2"]) / 2 - out["human"]).abs().max() > 0.1 + 1e-6:
        raise ValueError("score_avg không khớp trung bình hai người chấm.")
    if out["id"].duplicated().any():
        raise ValueError("id bị trùng.")
    return out


def sample(df, n, seed=SEED):
    return df if not n or n >= len(df) else df.sample(n=n, random_state=seed)


# ---------------------------------------------------------------- chấm bằng LLM
def sha(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def model_info(llm):
    info = {"provider": llm.provider, "model": llm.model, "digest": None, "quantization": None}
    if llm.provider == "ollama":
        for m in llm._get_client().list().models:
            if m.model == llm.model:
                info.update(digest=m.digest, quantization=getattr(m.details, "quantization_level", None))
    return info


def run_key(info, config, data_hash):
    """Mọi thứ có thể làm đổi điểm: model, prompt, code chấm và gọi LLM, cấu hình, dataset."""
    return sha(json.dumps(info, sort_keys=True), evaluator_module.EVALUATOR_PROMPT, read_bytes(evaluator_module.__file__),
               read_bytes(llm_module.__file__), json.dumps([JD_SKILLS, SENIORITY, CONFIGS[config]]), data_hash)


def load_rows(path, key):
    rows = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:   # dòng ghi dở khi bị ngắt: chấm lại câu đó
                    continue
                if r.get("key") == key:
                    rows[r["id"]] = r
    return rows


def llm_alive(llm):
    return bool(llm.chat("Reply with OK.", "ping", temperature=0.0, max_tokens=5))


def grade(agent, *args, **kwargs):
    """Như agent.score(), nhưng câu LLM trả lời sai định dạng thì điểm là None. Dừng hẳn nếu mất LLM."""
    try:
        return agent.score(*args, **kwargs)
    except EvaluatorUnavailable as exc:
        if not agent.llm.available() or not llm_alive(agent.llm):
            raise SystemExit("Mất kết nối LLM. Dừng; chạy lại lệnh này để tiếp tục.")
        return {**dict.fromkeys(CRITERIA), "s_interview": None, "answer_status": "uncertain",
                "rationale": str(exc), "source": "unavailable"}


def run_config(agent, df, config, key, path):
    done = load_rows(path, key)
    todo = [r for r in df.itertuples() if r.id not in done]
    print(f"[{config}] đã có {len(df) - len(todo)}/{len(df)} câu, còn {len(todo)}", flush=True)
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as f:
        if f.tell():
            f.write("\n")   # tách khỏi dòng có thể đang ghi dở; dòng trống được bỏ qua khi đọc
        for n, r in enumerate(todo, 1):
            t = time.time()
            res = grade(agent, r.question, r.student_answer, jd_skills=list(JD_SKILLS), seniority=SENIORITY,
                        reference_answer=r.instructor_answer if CONFIGS[config] else None)
            sec = time.time() - t
            f.write(json.dumps({"id": r.id, "key": key, "score": res["s_interview"], "source": res["source"],
                                "status": res["answer_status"], "rationale": res["rationale"], "sec": round(sec, 2),
                                **{c: res[c] for c in CRITERIA}}, ensure_ascii=False) + "\n")
            f.flush()
            if n % 50 == 0 or n == len(todo):
                each = (time.time() - t0) / n
                print(f"[{config}] {n}/{len(todo)}, {each:.2f} giây/câu, còn khoảng {each * (len(todo) - n) / 60:.0f} phút", flush=True)
    return load_rows(path, key)


# ---------------------------------------------------------------- độ đo
def spearman(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return float(spearmanr(a, b).statistic) if np.ptp(a) and np.ptp(b) else float("nan")


def agreement(human, machine):
    return [spearman(human, machine), mean_absolute_error(human, machine),
            quadratic_weighted_kappa(to_levels(human), to_levels(machine)), mean_bias(human, machine)]


NAMES = ("spearman", "mae", "qwk", "bias")


def old_score(scores, status):
    """Công thức trước đây của s_interview (35/30/20/15 và luật chặn điểm), giữ lại để so sánh."""
    if scores["accuracy"] is None:
        return None
    if status in ("dont_know", "empty"):
        return 0.0
    raw = 0.35 * scores["accuracy"] + 0.30 * scores["completeness"] + 0.20 * scores["relevance"] + 0.15 * scores["coherence"]
    if status == "off_topic":
        raw = min(raw, 0.20)
    elif scores["accuracy"] <= 0.25:
        raw = min(raw, 0.35)
    return round(raw, 4)


def summarize(df, systems):
    """df: các câu mà mọi cấu hình LLM đều chấm được. systems: tên -> điểm máy 0-1 theo thứ tự của df."""
    human = df["human"].to_numpy()
    pairs = {name: (human, np.asarray(s, float)) for name, s in systems.items()}
    pairs["human_human"] = (df["grader_1"].to_numpy(), df["grader_2"].to_numpy())
    for g in (1, 2):   # so công bằng hơn với mốc người-người: máy cũng chỉ gặp một người chấm
        pairs[f"main_vs_grader_{g}"] = (df[f"grader_{g}"].to_numpy(), np.asarray(systems["main"], float))
    pairs["median"] = (human, np.full(len(df), np.median(human)))
    words = df["student_answer"].str.split().str.len().to_numpy()
    keys = list(pairs)

    def stats(idx):
        rows = [agreement(a[idx], b[idx]) for a, b in pairs.values()]
        rows.append([spearman(human[idx], words[idx]), np.nan, np.nan, np.nan])
        main = rows[keys.index("main")]
        rows += [np.subtract(main, rows[keys.index(k)]).tolist() for k in systems if k != "main"]
        return np.asarray(rows, float)

    everything = np.arange(len(df))
    point = stats(everything)
    with np.errstate(all="ignore"):
        lo, hi = cluster_bootstrap_ci(df["question"].tolist(), stats, N_BOOT, SEED)
    labels = keys + ["length"] + [f"main - {k}" for k in systems if k != "main"]
    clean = lambda v: None if np.isnan(v) else round(float(v), 4)
    return {name: {m: {"point": clean(point[i, j]), "ci95": [clean(lo[i, j]), clean(hi[i, j])]}
                   for j, m in enumerate(NAMES) if not np.isnan(point[i, j])} for i, name in enumerate(labels)}


# ---------------------------------------------------------------- báo cáo
def git_commit():
    try:
        return subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):   # container không có git: đọc thẳng thư mục .git
        with open(os.path.join(ROOT, ".git", "HEAD"), encoding="utf-8") as f:
            head = f.read().strip()
        if not head.startswith("ref: "):
            return head
        ref = os.path.join(ROOT, ".git", *head[5:].split("/"))
        if os.path.isfile(ref):
            with open(ref, encoding="utf-8") as f:
                return f.read().strip()
        with open(os.path.join(ROOT, ".git", "packed-refs"), encoding="utf-8") as f:
            return next(line.split()[0] for line in f if line.strip().endswith(head[5:]))


def num(x, sign=False):
    return "–" if x is None else f"{x:{'+' if sign else ''}.3f}".replace(".", ",")


def cell(row, m):
    if m not in row:
        return "–"
    v, sign = row[m], m == "bias"
    return f"{num(v['point'], sign)} [{num(v['ci95'][0], sign)}; {num(v['ci95'][1], sign)}]"


def table(res, rows):
    out = ["| | Spearman ↑ | MAE ↓ | QWK ↑ | Độ lệch TB (máy − người) |", "|---|---|---|---|---|"]
    return out + [f"| {label} | " + " | ".join(cell(res[k], m) for m in NAMES) + " |" for k, label in rows]


def clip(text, n=350):
    text = " ".join(str(text).replace("<br>", " ").split()).replace("|", "\\|")
    return text if len(text) <= n else text[:n].rstrip() + "…"


def report(df, rows, systems, res, meta):
    human, main = df["human"].to_numpy(), np.asarray(systems["main"], float)
    lines = [
        "# Đánh giá chấm điểm phỏng vấn trên Mohler", "",
        "Số trong ngoặc vuông là khoảng tin cậy 95%, bootstrap 2.000 lần theo câu hỏi. Điểm đã đưa về thang 0–1.", "",
        "## Thông tin lần chạy", "",
        f"- Model: `{meta['model']['model']}` ({meta['model']['provider']}, {meta['model']['quantization']}, digest `{str(meta['model']['digest'])[:12]}`), temperature 0",
        f"- Commit của Evaluator: `{meta['commit'][:12]}`; mã băm prompt: `{meta['prompt_sha'][:12]}`",
        "- Dataset: [nkazi/MohlerASAG](https://huggingface.co/datasets/nkazi/MohlerASAG), `raw`, `open_ended`, CC BY 4.0",
        f"- Số câu: lấy {meta['n_sample']}/{meta['n_total']} (seed {SEED}), so sánh trên {len(df)} câu mà cả hai cấu hình đều chấm được, thuộc {df['question'].nunique()} câu hỏi",
        "- Câu LLM không chấm được: " + ", ".join(f"{k} {v}" for k, v in meta["errors"].items()) + " (không gán 0 điểm, đã loại khỏi phép so sánh)",
        f"- Cấu hình: `jd_skills=[]`, `seniority=\"{SENIORITY}\"`",
        "- Tốc độ trung vị: " + ", ".join(f"{k} {num(v)} giây/câu" for k, v in meta["sec"].items()),
        f"- Ngày: {datetime.now():%Y-%m-%d}", "",
        "## Kết quả chính: như lúc phỏng vấn thật, không có đáp án mẫu", "",
        *table(res, [("main", f"**Evaluator ({meta['model']['model']})**"), ("rule", "Chấm theo luật (đếm từ, khớp từ khóa)"),
                     ("length", "Độ dài câu trả lời"), ("median", f"Luôn đoán trung vị ({num(float(np.median(human)))})"),
                     ("human_human", "Người chấm 1 và người chấm 2 (mốc tham chiếu)")]), "",
        "\"Luôn đoán trung vị\" chỉ có nghĩa với MAE. Độ lệch ở hàng cuối là người 2 trừ người 1.", "",
        "Máy so với từng người chấm riêng, để cùng điều kiện với mốc người-người:", "",
        *table(res, [("main_vs_grader_1", "Evaluator và người chấm 1"), ("main_vs_grader_2", "Evaluator và người chấm 2")]), "",
        "## Kết quả phụ: có đưa đáp án mẫu", "",
        *table(res, [("reference", "Evaluator + đáp án mẫu"), ("main", "Evaluator, không đáp án (nhắc lại)")]), "",
        "## Chênh lệch theo cặp, trên cùng các câu", "",
        "Khoảng tin cậy không chứa 0 nghĩa là khác biệt rõ. Với MAE, số âm là Evaluator tốt hơn.", "",
        *table(res, [("main - rule", "Evaluator − chấm theo luật"), ("main - reference", "Không đáp án − có đáp án")]), "",
        "## Phân bố điểm (mức 0–5)", "",
        "| Mức | " + " | ".join(str(i) for i in range(6)) + " | Trung bình | Trung vị |", "|---" * 9 + "|",
    ]
    for label, s in (("Người", human), ("Evaluator", main), ("Evaluator + đáp án", systems["reference"]), ("Theo luật", systems["rule"])):
        share = np.bincount(to_levels(s), minlength=6) / len(df)
        lines.append(f"| {label} | " + " | ".join(f"{x * 100:.1f}%".replace(".", ",") for x in share)
                     + f" | {num(float(np.mean(s)))} | {num(float(np.median(s)))} |")
    lines += ["", "Nhãn Evaluator gán (không có đáp án mẫu):", "", "| Nhãn | Số câu | Điểm người TB | Điểm máy TB |", "|---|---|---|---|"]
    status = np.array([rows["main"][i]["status"] for i in df["id"]])
    for s in dict.fromkeys(["answered", *sorted(set(status))]):
        if (status == s).any():
            lines.append(f"| `{s}` | {(status == s).sum()} | {num(float(human[status == s].mean()))} | {num(float(main[status == s].mean()))} |")
    lines += ["", "## 10 câu lệch nhiều nhất (không có đáp án mẫu)", ""]
    order = np.argsort(-np.abs(main - human), kind="stable")[:10]
    for n, i in enumerate(order, 1):
        r, m = df.iloc[i], rows["main"][df.iloc[i]["id"]]
        lines += [f"{n}. **{r['id']}**: người {num(human[i])}, máy {num(main[i])} (`{m['status']}`; "
                  + ", ".join(f"{c} {m[c]:g}" for c in CRITERIA) + ")",
                  f"   - Câu hỏi: {clip(r['question'])}", f"   - Trả lời: {clip(r['student_answer'])}",
                  f"   - Đáp án mẫu: {clip(r['instructor_answer'])}", f"   - Lý do của máy: {clip(m['rationale'])}"]
    lines += ["", "## Chạy lại", "", "```bash", meta["command"], "```", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--work", default=os.path.join(ROOT, "data", "mohler", "runs"))
    ap.add_argument("--n", type=int, default=200, help="số câu lấy ngẫu nhiên, 0 = tất cả")
    ap.add_argument("--limit", type=int, default=0, help="chỉ chấm thử vài câu đầu của mẫu, không ra báo cáo")
    ap.add_argument("--configs", nargs="+", choices=list(CONFIGS), default=list(CONFIGS))
    ap.add_argument("--out", default=os.path.join(ROOT, "eval", "results", "interview_scoring_mohler.md"))
    a = ap.parse_args()

    print("Evaluator nạp từ:", evaluator_module.__file__)
    if not os.path.abspath(evaluator_module.__file__).startswith(ROOT + os.sep):
        raise SystemExit("Đang nạp Evaluator ngoài repo này. Đặt PYTHONPATH trỏ tới repo.")
    data = load_data(a.data)
    df = sample(data, a.n)
    llm = LLM()
    if not llm.available() or not llm_alive(llm):
        raise SystemExit(f"Không gọi được LLM {llm.provider}/{llm.model}. Dừng.")
    info, agent = model_info(llm), EvaluatorAgent(llm=llm)
    print("LLM:", info)
    data_hash = sha(open(a.data, "rb").read())
    os.makedirs(a.work, exist_ok=True)
    rows = {}
    for c in a.configs:
        key = run_key(info, c, data_hash)
        rows[c] = run_config(agent, df.head(a.limit) if a.limit else df, c, key, os.path.join(a.work, f"{c}-{key[:12]}.jsonl"))
    if a.limit or set(a.configs) != set(CONFIGS):
        return

    ok = {c: {i for i in df["id"] if rows[c][i]["score"] is not None} for c in CONFIGS}
    both = df[df["id"].isin(ok["main"] & ok["reference"])].reset_index(drop=True)
    systems = {c: [rows[c][i]["score"] for i in both["id"]] for c in CONFIGS}
    systems["rule"] = [rule_score(q, s, JD_SKILLS)["s_interview"]
                       for q, s in zip(both["question"], both["student_answer"])]
    res = summarize(both, systems)
    meta = {"model": info, "commit": git_commit(), "prompt_sha": sha(evaluator_module.EVALUATOR_PROMPT),
            "n_sample": len(df), "n_total": len(data), "errors": {c: len(df) - len(ok[c]) for c in CONFIGS},
            "sec": {c: float(np.median([rows[c][i]["sec"] for i in df["id"]])) for c in CONFIGS},
            "command": f"python eval/run_eval_interview.py --data data/mohler/raw-oe-00001.parquet --n {a.n}"}
    text = report(both, rows, systems, res, meta)
    if os.path.isfile(a.out):
        with open(a.out, encoding="utf-8") as f:
            old = f.read()
        if NOTES_MARK in old:
            text += "\n" + old[old.index(NOTES_MARK):]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    with open(os.path.join(a.work, f"summary-n{len(df)}.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "results": res}, f, ensure_ascii=False, indent=2)
    for name in ("main", "reference", "rule", "length", "median", "human_human", "main - rule", "main - reference"):
        print(f"{name:18}", {m: v["point"] for m, v in res[name].items()})
    print("Đã ghi", a.out)


if __name__ == "__main__":
    main()
