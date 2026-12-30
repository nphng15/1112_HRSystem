"""So bộ chấm thử nghiệm F1@K (eval/f1k_grader.py) với EvaluatorAgent hiện tại trên phần giữ kín của Mohler.

    python eval/run_eval_f1k.py --data data/mohler/raw-oe-00001.parquet

Chia theo CÂU HỎI: 20 câu hỏi đã dùng khi viết prompt F1@K (DEV), 59 câu hỏi còn lại chỉ dùng để đo (TEST).
Câu trả lời đã chấm trong eval/results/interview_scoring_mohler.md cũng bị loại khỏi TEST.
Hai cách chấm, cùng model và cùng câu trả lời:
  current   EvaluatorAgent như lúc phỏng vấn thật
  f1k_ai    F1@K, ý chính do LLM viết trước, được biết chủ đề của vị trí tuyển dụng
Đổi model bằng HR_LLM_PROVIDER / HR_LLM_MODEL. Với gemini, đặt GEMINI_API_KEY; script chờ khi chạm hạn mức phút và
dừng khi hết hạn mức ngày, chạy lại thì tiếp tục. Chỉ gửi câu hỏi và câu trả lời Mohler, không gửi điểm người chấm.
Mốc chính là "equal": trung bình đều Correctness (accuracy) và Completeness của EvaluatorAgent. Công thức cũ
35/30/20/15 chỉ báo thêm, vì tỉ lệ đó không có cơ sở.
"""
import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from eval import f1k_grader, run_eval_interview as base
from eval.metrics import cluster_bootstrap_ci
from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.llm import LLM

TOPIC = "computer science: data structures, algorithms and C++ programming"
SHOWN = {"E02.Q05", "E10.Q03", "E11.Q06", "E07.Q04", "E04.Q02", "E10.Q04", "E12.Q02"}   # đã đọc chi tiết trong báo cáo trước
N_DEV, SPLIT_SEED = 20, 2026
ARMS = ("current", "f1k_ai")


class PatientGemini:
    """Gọi Gemini như backend/app/agents/llm.py nhưng không nuốt lỗi: câu bị chặn hạn mức không được tính là chấm hỏng."""

    def __init__(self, api_key, model):
        self.api_key, self.model = api_key, model
        self._rate_lock = threading.Lock()
        self._last_request = 0.0
        self._min_interval = 60.0 / 12.0  # stay below the verified 15 RPM free-tier limit

    def available(self):
        return bool(self.api_key)

    def chat(self, system, user, temperature, max_tokens, json_mode=False):
        config = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if json_mode:
            config["responseMimeType"] = "application/json"
        body = json.dumps({"systemInstruction": {"parts": [{"text": system}]},
                           "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": config}).encode()
        error = ""
        for attempt in range(8):
            # Multiple workers are useful for overlap, but requests leave at a
            # conservative, project-quota-safe rate instead of bursting to 429.
            with self._rate_lock:
                delay = self._min_interval - (time.monotonic() - self._last_request)
                if delay > 0:
                    time.sleep(delay)
                self._last_request = time.monotonic()
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent", data=body,
                headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    data = json.loads(r.read())
                parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
                return "".join(x.get("text", "") for x in parts).strip()
            except urllib.error.HTTPError as e:
                error = f"HTTP {e.code}: {e.read().decode(errors='replace')[:1500]}"
                if e.code == 429 and "PerDay" in error:
                    raise SystemExit("Hết hạn mức Gemini trong ngày. Chạy lại lệnh này sau khi hạn mức được làm mới.\n" + error)
                if e.code not in (429, 500, 502, 503, 504):
                    raise SystemExit(error)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                error = str(e)
            time.sleep(min(60, 5 * 2 ** attempt))
        raise SystemExit("Gemini không trả lời sau nhiều lần thử. Chạy lại để tiếp tục.\n" + error)


def split_questions(df):
    shown = set(df[df["id"].str[:7].isin(SHOWN)]["question"])
    rest = sorted(set(df["question"]) - shown)
    np.random.default_rng(SPLIT_SEED).shuffle(rest)
    n = N_DEV - len(shown)
    return shown | set(rest[:n]), set(rest[n:])


def test_sample(df, n):
    _, test = split_questions(df)
    seen = set(base.sample(df, 200)["id"])
    pool = df[df["question"].isin(test) & ~df["id"].isin(seen)]
    return pool.sample(n=min(n, len(pool)), random_state=SPLIT_SEED).reset_index(drop=True)


def make_arm(name, llm, done, questions, workers):
    """Trả hàm row -> dict có `score` (None nếu LLM không chấm được)."""
    if name == "current":
        agent = EvaluatorAgent(llm=llm)

        def current(r):
            res = agent.score(r.question, r.student_answer, [], seniority=base.SENIORITY, allow_heuristic_fallback=False)
            if res["source"] == "heuristic":
                raise SystemExit("Không gọi được LLM. Dừng.")
            return {"score": base.old_score(res, res["answer_status"]), "correctness": res["accuracy"],
                    "completeness": res["completeness"]}
        return current
    # Đáp án viết một lần cho mỗi câu hỏi; khi chạy tiếp thì dùng lại đáp án đã có.
    grader, keys = f1k_grader.F1KGrader(llm, TOPIC), {r["question"]: r["key_facts"] for r in done.values() if r.get("key_facts")}
    missing = [q for q in questions if q not in keys]
    with ThreadPoolExecutor(workers) as pool:
        keys.update(zip(missing, pool.map(grader.key_facts, missing)))

    def f1k(r):
        res = grader.score(r.question, r.student_answer, keys[r.question])
        if res is None:
            return {"score": None}
        return {**res["f1k"], "covered": res["f1_covered"]["score"], "question": r.question, "key_facts": keys[r.question],
                "facts": res["facts"]}
    return f1k


def run_arm(name, llm, df, key, work, workers):
    path = os.path.join(work, f"{name}-{key[:12]}.jsonl")
    done = base.load_rows(path, key)
    todo = [r for r in df.itertuples() if r.id not in done]
    print(f"[{name}] đã có {len(df) - len(todo)}/{len(df)} câu", flush=True)
    if not todo:
        return done
    t_prep = time.time()
    fn = make_arm(name, llm, done, list(dict.fromkeys(r.question for r in todo)), workers)
    print(f"[{name}] bắt đầu chấm sau {time.time() - t_prep:.0f} giây chuẩn bị", flush=True)
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as f:
        if f.tell():
            f.write("\n")
        with ThreadPoolExecutor(workers) as pool:
            jobs = {pool.submit(fn, r): r for r in todo}
            try:
                for n, job in enumerate(as_completed(jobs), 1):
                    res = job.result()
                    if res["score"] is None and not base.llm_alive(llm):
                        raise SystemExit("Mất kết nối LLM. Dừng; chạy lại để tiếp tục.")
                    f.write(json.dumps({"id": jobs[job].id, "key": key, **res}, ensure_ascii=False) + "\n")
                    f.flush()
                    if n % 50 == 0 or n == len(todo):
                        print(f"[{name}] {n}/{len(todo)}, {(time.time() - t0) / n:.2f} giây/câu", flush=True)
            except BaseException:
                pool.shutdown(cancel_futures=True)
                raise
    return base.load_rows(path, key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--work", default=os.path.join(base.ROOT, "data", "mohler", "f1k"))
    ap.add_argument("--workers", type=int, default=1, help="số câu chấm cùng lúc; chỉ nên tăng khi gọi API")
    a = ap.parse_args()
    data = base.load_data(a.data)
    df, llm = test_sample(data, a.n), LLM()
    if llm.provider == "gemini":
        llm._client = PatientGemini(llm.api_key, llm.model)
    if not llm.available() or not base.llm_alive(llm):
        raise SystemExit("Không gọi được LLM. Dừng.")
    os.makedirs(a.work, exist_ok=True)
    common = [json.dumps(base.model_info(llm), sort_keys=True), base.evaluator_module.EVALUATOR_PROMPT,
              base.read_bytes(base.evaluator_module.__file__), base.read_bytes(base.llm_module.__file__),
              base.read_bytes(f1k_grader.__file__), TOPIC, base.sha(open(a.data, "rb").read())]
    rows = {n: run_arm(n, llm, df, base.sha(n, *common), a.work, a.workers) for n in ARMS}
    ok = df[[all(rows[n][i]["score"] is not None for n in ARMS) for i in df["id"]]].reset_index(drop=True)
    human = ok["human"].to_numpy()
    get = lambda n, field="score": np.array([rows[n][i][field] for i in ok["id"]], float)
    pairs = {"equal": (human, (get("current", "correctness") + get("current", "completeness")) / 2),
             "f1k": (human, get("f1k_ai")),
             "f1k_covered": (human, get("f1k_ai", "covered")),
             "old_35_30_20_15": (human, get("current")),
             "median": (human, np.full(len(ok), np.median(human))),
             "human_human": (ok["grader_1"].to_numpy(), ok["grader_2"].to_numpy())}
    names = list(pairs)

    def stats(idx):
        m = [base.agreement(x[idx], y[idx]) for x, y in pairs.values()]
        return np.array(m + [np.subtract(m[names.index("f1k")], m[names.index("equal")])], float)

    point = stats(np.arange(len(ok)))
    lo, hi = cluster_bootstrap_ci(ok["question"].tolist(), stats, base.N_BOOT, base.SEED)
    out = {"model": llm.model, "n": len(ok), "n_questions": int(ok["question"].nunique()),
           "errors": {n: sum(rows[n][i]["score"] is None for i in df["id"]) for n in ARMS},
           "results": {k: {m: [round(float(v), 3) for v in (point[i, j], lo[i, j], hi[i, j])] for j, m in enumerate(base.NAMES)}
                       for i, k in enumerate(names + ["f1k - equal"])},
           "criteria_correlation": {n: round(base.spearman(get(n, "correctness"), get(n, "completeness")), 3) for n in ARMS},
           "vs_human": {n: {c: round(base.spearman(human, get(n, c)), 3) for c in ("correctness", "completeness")} for n in ARMS}}
    with open(os.path.join(a.work, f"summary-{llm.model.replace(':', '-')}.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print({k: v for k, v in out.items() if k != "results"})
    for k, v in out["results"].items():
        print(f"{k:18}", v)


if __name__ == "__main__":
    main()
