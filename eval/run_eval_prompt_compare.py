"""So prompt Evaluator cũ và mới trên cùng các câu Mohler, in bảng chênh lệch kèm khoảng tin cậy 95%.

    python eval/run_eval_prompt_compare.py --n 200      # --n 0 = đủ 2.273 câu

Prompt mới lấy từ code hiện tại, prompt cũ lấy từ commit --base. Mỗi lượt ghi ngay vào data/mohler/prompt_compare,
chạy lại thì tiếp tục từ chỗ dừng. Dataset tự tải nếu chưa có. Cần pyarrow và ollama.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
import numpy as np

import eval.run_eval_interview as ev
from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.llm import LLM

DATA_URL = "https://huggingface.co/datasets/nkazi/MohlerASAG/resolve/main/data/raw-oe-00001.parquet"


def old_prompt(base):
    src = subprocess.run(["git", "-C", ROOT, "show", f"{base}:backend/app/agents/prompts.py"],
                         capture_output=True, check=True).stdout.decode("utf-8")
    ns = {}
    exec(src, ns)
    return ns["EVALUATOR_PROMPT"]


def grade_all(llm, df, prompts, setup, config, block):
    agent = EvaluatorAgent(llm=llm)
    for s in range(0, len(df), block):   # xen kẽ theo khối để Ollama giữ được cache của system prompt
        for p, (key, path) in setup.items():
            ev.evaluator_module.EVALUATOR_PROMPT = prompts[p]
            done = ev.load_rows(path, key)
            with open(path, "a", encoding="utf-8") as f:
                f.write("\n")   # tách khỏi dòng có thể đang ghi dở
                for r in df.iloc[s:s + block].itertuples():
                    if r.id in done:
                        continue
                    t = time.time()
                    res = ev.grade(agent, r.question, r.student_answer, jd_skills=[], seniority=ev.SENIORITY,
                                   reference_answer=r.instructor_answer if ev.CONFIGS[config] else None)
                    f.write(json.dumps({"id": r.id, "key": key, "score": res["s_interview"],
                                        "status": res["answer_status"], "rationale": res["rationale"],
                                        "sec": round(time.time() - t, 2), **{c: res[c] for c in ev.CRITERIA}},
                                       ensure_ascii=False) + "\n")
                    f.flush()
        print("xong", min(s + block, len(df)), "/", len(df), time.strftime("%H:%M:%S"), flush=True)


def report(df, rows):
    both = df[[all(i in rows[p] for p in rows) for i in df["id"]]]
    print(f"\n{len(both)}/{len(df)} câu có đủ hai prompt; LLM trả sai định dạng:",
          {p: sum(rows[p][i]["score"] is None for i in both["id"]) for p in rows})
    both = both[[all(rows[p][i]["score"] is not None for p in rows) for i in both["id"]]].reset_index(drop=True)
    if len(both) < 10:
        print("Quá ít câu để thống kê (chạy thử thì bình thường).")
        return
    human = both["human"].to_numpy()
    score = {p: np.array([rows[p][i]["score"] for i in both["id"]]) for p in rows}

    def stats(ix):
        old, new = (np.array(ev.agreement(human[ix], score[p][ix])) for p in ("old", "new"))
        return np.array([old, new, new - old])

    point = stats(np.arange(len(both)))
    with np.errstate(all="ignore"):
        lo, hi = ev.cluster_bootstrap_ci(both["question"].tolist(), stats, ev.N_BOOT, ev.SEED)
    print("\n| | Spearman ↑ | MAE ↓ | QWK ↑ | Máy − người |\n|---|---|---|---|---|")
    for k, name in enumerate(("Prompt cũ", "Prompt mới", "Mới − cũ")):
        print(f"| {name} | " + " | ".join(f"{point[k, j]:+.3f} [{lo[k, j]:+.3f}; {hi[k, j]:+.3f}]" for j in range(4)) + " |")
    print(f"\nLuôn đoán trung vị: MAE {np.abs(human - np.median(human)).mean():.3f}")
    for p in rows:
        x = [rows[p][i] for i in both["id"]]
        print(f"[{p}] điểm TB {score[p].mean():.3f}, giây/câu (trung vị) {np.median([r['sec'] for r in x]):.2f}, TB tiêu chí",
              {c: round(float(np.mean([r[c] for r in x])), 3) for c in ev.CRITERIA})
        print(f"  câu yếu (người ≤0,5) bị chấm ≥0,6: {((human <= .5) & (score[p] >= .6)).sum()}/{(human <= .5).sum()};"
              f" câu tốt (người ≥0,9) bị chấm <0,6: {((human >= .9) & (score[p] < .6)).sum()}/{(human >= .9).sum()}")
    worse = np.abs(score["new"] - human) - np.abs(score["old"] - human)
    print(f"Prompt mới gần điểm người hơn ở {(worse < -1e-9).sum()} câu, xa hơn ở {(worse > 1e-9).sum()} câu")
    print("\n10 câu prompt mới tệ hơn nhiều nhất:")
    for i in np.argsort(-worse, kind="stable")[:10]:
        r = both.iloc[i]
        print(f"- {r['id']}: người {human[i]:.2f}, cũ {score['old'][i]:.2f}, mới {score['new'][i]:.2f}"
              f"\n  Hỏi: {ev.clip(r['question'], 200)}\n  Trả lời: {ev.clip(r['student_answer'], 250)}")
        for p in rows:
            m = rows[p][r["id"]]
            print(f"  [{p}] {[m[c] for c in ev.CRITERIA]} {m['rationale']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="2de7b7dcca52", help="commit chứa prompt cũ")
    ap.add_argument("--n", type=int, default=200, help="số câu lấy ngẫu nhiên, 0 = tất cả")
    ap.add_argument("--limit", type=int, default=0, help="chỉ chấm thử vài câu đầu của mẫu")
    ap.add_argument("--block", type=int, default=25)
    ap.add_argument("--config", choices=list(ev.CONFIGS), default="main")
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "mohler", "raw-oe-00001.parquet"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    prompts = {"old": old_prompt(a.base), "new": ev.evaluator_module.EVALUATOR_PROMPT}
    if prompts["old"] == prompts["new"]:
        raise SystemExit("Hai prompt giống nhau. Kiểm tra nhánh đang đứng và --base.")
    if not os.path.isfile(a.data):
        os.makedirs(os.path.dirname(a.data), exist_ok=True)
        urllib.request.urlretrieve(DATA_URL, a.data)
    df = ev.sample(ev.load_data(a.data), a.n)
    df = df.head(a.limit) if a.limit else df
    llm = LLM()
    if not llm.available() or not ev.llm_alive(llm):
        raise SystemExit(f"Không gọi được LLM {llm.provider}/{llm.model}. Dừng.")
    info = ev.model_info(llm)
    print("LLM:", info, flush=True)

    work = os.path.join(ROOT, "data", "mohler", "prompt_compare")
    os.makedirs(work, exist_ok=True)
    with open(a.data, "rb") as f:
        data_hash = ev.sha(f.read())
    setup = {}
    for p, text in prompts.items():
        ev.evaluator_module.EVALUATOR_PROMPT = text
        key = ev.run_key(info, a.config, data_hash)
        setup[p] = (key, os.path.join(work, f"{p}-{a.config}-{key[:12]}.jsonl"))
    grade_all(llm, df, prompts, setup, a.config, a.block)
    report(df, {p: ev.load_rows(path, key) for p, (key, path) in setup.items()})


if __name__ == "__main__":
    main()