"""Đo cấu hình cuối trên 200 câu Mohler chưa từng dùng để chọn mô hình, công thức hay hiệu chỉnh.

    python eval/run_eval_final.py score  --data data/mohler/raw-oe-00001.parquet --llm ollama:gemma3:4b
    python eval/run_eval_final.py score  --data data/mohler/raw-oe-00001.parquet --llm ollama:qwen3:4b-instruct-2507-q4_K_M
    python eval/run_eval_final.py score  --data data/mohler/raw-oe-00001.parquet --llm gemini:gemini-3.5-flash-lite
    python eval/run_eval_final.py report --data data/mohler/raw-oe-00001.parquet

Chốt trước khi chấm: điểm là s_interview của hệ thống (chia đều bốn tiêu chí, hai luật chặn), không hiệu chỉnh.
So sánh chính: Gemini với công thức hệ thống và Gemma với 35/30/20/15 (phiên bản ban đầu). Độ đo chính: MAE và QWK.
Câu trả lời là mới, nhưng câu hỏi có thể trùng với các lần đo trước; không có tham số nào được học từ chúng.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from eval import run_eval_calibration as cal, run_eval_f1k as f1k, run_eval_interview as base
from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.llm import LLM

N, SEED = 200, 2028
QWEN = "ollama:qwen3:4b-instruct-2507-q4_K_M"


def final_set(data):
    used = set(base.sample(data, 200)["id"]) | set(cal.fit_set(data)[0]["id"]) | set(cal.confirm_set(data)["id"])
    return data[~data["id"].isin(used)].sample(n=N, random_state=SEED).reset_index(drop=True)


def rows_path(name):
    return os.path.join(cal.WORK, "final-" + name.replace(":", "-") + ".jsonl")


def score(data, name, data_file):
    provider, model = name.split(":", 1)
    llm = LLM(provider=provider, model=model)
    if provider == "gemini":
        llm._client = f1k.PatientGemini(llm.api_key, llm.model)
    if not llm.available() or not base.llm_alive(llm):
        raise SystemExit("Không gọi được LLM. Dừng.")
    with open(data_file, "rb") as f:
        key = base.run_key(base.model_info(llm), "main", base.sha(f.read()))
    base.run_config(EvaluatorAgent(llm=llm), final_set(data), "main", key, rows_path(name))


def report(data):
    df, systems = final_set(data), {}
    rows = {}
    models = (("Gemma", cal.GEMMA), ("Qwen3 4B Instruct", QWEN), ("Gemini", cal.GEMINI))
    for label, name in models:
        if not os.path.isfile(rows_path(name)):
            print(f"{label}: chưa chấm")
            continue
        with open(rows_path(name), encoding="utf-8") as f:
            rows[label] = {r["id"]: r for r in (json.loads(x) for x in f if x.strip())}
        missing = sum(i not in rows[label] for i in df["id"])
        if missing:
            raise SystemExit(f"{label}: còn {missing} câu chưa chấm.")
    df = df[[all(r[i]["score"] is not None for r in rows.values()) for i in df["id"]]].reset_index(drop=True)
    for label, r in rows.items():
        systems[f"{label}, 35/30/20/15"] = np.array([base.old_score(r[i], r[i]["status"]) for i in df["id"]])
        systems[f"{label}, hệ thống (4 tiêu chí)"] = np.array([r[i]["score"] for i in df["id"]])
    names = list(systems)
    main_table, diff_table = cal.measure(df, systems, [(b, a) for i, a in enumerate(names) for b in names[i + 1:]])
    print(f"## {len(df)} câu mới, {df['question'].nunique()} câu hỏi")
    print("\n".join(main_table + [""] + diff_table))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("score", "report"))
    ap.add_argument("--data", required=True)
    ap.add_argument("--llm", choices=(cal.GEMINI, cal.GEMMA, QWEN), default=cal.GEMINI)
    a = ap.parse_args()
    if a.step == "score":
        score(base.load_data(a.data), a.llm, a.data)
    else:
        report(base.load_data(a.data))
