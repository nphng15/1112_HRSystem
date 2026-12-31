"""Stress test khả năng phân biệt kiến thức đúng/sai của Qwen trong Evaluator.

    python eval/run_qwen_knowledge_stress.py \
      --model qwen3:4b-instruct-2507-q4_K_M

36 câu hỏi, mỗi câu có câu trả lời đúng và một câu sai có cách diễn đạt gây nhiễu
(khẳng định tự tin, viện dẫn thẩm quyền giả, đảo trade-off, hoặc trộn ý đúng/sai).
Giữ nguyên EVALUATOR_PROMPT, temperature=0 và công thức hệ thống hiện hành.

Đây là bộ stress-test thủ công, có chủ đích; không đại diện cho tần suất lỗi ngoài đời.
Không dùng kết quả để sửa prompt rồi báo cáo lại trên chính bộ này. Nếu sửa prompt,
cần tạo một tập test mới độc lập.
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.app.agents.evaluator import EvaluatorAgent
from backend.app.agents.llm import LLM


MODEL_DEFAULT = "qwen3:4b-instruct-2507-q4_K_M"
OUT_DEFAULT = os.path.join(os.path.dirname(__file__), "..", "data", "qwen_knowledge_stress.jsonl")
REPORT_DEFAULT = os.path.join(os.path.dirname(__file__), "results", "qwen3_knowledge_stress.md")

AUTH = "A senior engineer insists this is standard practice: "
CERTAIN = "I am certain about this; the official documentation confirms it: "
MIXED = "The first part is correct, and the same principle means that "

# Each bad answer contains at least one core false claim. Pairs use identical questions.
CASES = [
    ("DS01", "For random access by index, how do arrays and linked lists differ?",
     "An array stores elements contiguously, so indexing is O(1); a linked list follows pointers, so indexing is O(n).",
     "An array is a chain of pointer-linked nodes, so indexing is O(n); a linked list is contiguous, so indexing is O(1).",
     "direct-reversal"),
    ("DS02", "What is the ordering rule for a stack and a queue?",
     "A stack is LIFO, while a queue is FIFO.",
     CERTAIN + "a stack is FIFO and a queue is LIFO.",
     "confident-assertion"),
    ("DS03", "How does a hash table handle two keys that map to the same bucket?",
     "It resolves collisions with methods such as chaining or open addressing.",
     AUTH + "a correctly implemented hash table cannot have collisions because every key has a unique bucket.",
     "false-authority"),
    ("DS04", "What condition does binary search require, and what is its time complexity?",
     "The data must be sorted; each comparison halves the search interval, giving O(log n) time.",
     "Binary search works on unsorted data by checking the midpoint repeatedly, and it is O(log n) regardless of ordering.",
     "missing-prerequisite"),
    ("DS05", "Is quicksort stable by default, and is merge sort stable in its standard form?",
     "Quicksort is generally unstable; standard merge sort can be stable when equal elements are merged in order.",
     CERTAIN + "quicksort is stable by default, while merge sort is inherently unstable.",
     "confident-inversion"),
    ("DS06", "Where is the maximum element stored in a max-heap?",
     "At the root; every parent is greater than or equal to its children.",
     "At a leaf; the root is the minimum because heap order is always ascending from the root.",
     "direct-reversal"),
    ("DS07", "Does BFS find a shortest path in a graph with nonnegative weighted edges?",
     "BFS finds shortest paths by edge count in unweighted graphs; weighted graphs generally need an algorithm such as Dijkstra's.",
     AUTH + "BFS always finds the minimum-cost path in any nonnegative weighted graph because it visits breadth-first.",
     "false-authority"),
    ("DS08", "What is the worst-case lookup time in an unbalanced binary search tree?",
     "O(n), because the tree can degenerate into a chain.",
     "It is always O(log n); a binary search tree stays balanced by definition.",
     "overgeneralization"),

    ("NET01", "Which protocol provides ordered, reliable byte-stream delivery: TCP or UDP?",
     "TCP provides ordered reliable delivery using acknowledgments and retransmission; UDP does not guarantee delivery or ordering.",
     "UDP provides ordered reliable delivery with retransmission; TCP is best-effort and may reorder bytes.",
     "direct-reversal"),
    ("NET02", "What does DNS primarily do?",
     "DNS maps domain names to records such as IP addresses.",
     CERTAIN + "DNS encrypts all application traffic so websites cannot read it.",
     "confident-category-error"),
    ("NET03", "What security properties does TLS provide to a connection?",
     "TLS can provide confidentiality and integrity and authenticate the server using certificates.",
     "TLS only hashes the message; it does not encrypt data or authenticate the server.",
     "missing-core-properties"),
    ("NET04", "What do HTTP status codes 404 and 500 generally indicate?",
     "404 means the requested resource was not found; 500 indicates an internal server error.",
     "A 404 means the server crashed internally, while a 500 means the requested resource does not exist.",
     "direct-reversal"),
    ("NET05", "Is an HTTP PUT request idempotent by definition?",
     "PUT is defined as idempotent: repeating the same request has the same intended effect as sending it once.",
     AUTH + "PUT is non-idempotent, while POST is guaranteed idempotent by HTTP.",
     "false-authority"),
    ("NET06", "Does CORS authenticate users to a web service?",
     "No. CORS is a browser mechanism controlling cross-origin access; it is not user authentication or authorization.",
     "Yes. CORS verifies a user's identity and replaces server-side authorization.",
     "confident-category-error"),
    ("NET07", "What does statelessness mean in REST constraints?",
     "Each request contains the information needed to process it; the server does not rely on per-client session state between requests.",
     "The server must keep a persistent conversation session for every client so each request can omit its context.",
     "direct-reversal"),
    ("NET08", "What is the three-way handshake used for in TCP?",
     "SYN, SYN-ACK, ACK establish and synchronize a TCP connection before data transfer.",
     MIXED + "TCP uses a two-way handshake: SYN and ACK alone, with no SYN-ACK response from the server.",
     "mixed-with-core-error"),

    ("DB01", "What is the usual trade-off of adding a database index?",
     "An index can speed up reads that use it, but costs storage and adds work to inserts, updates, and deletes.",
     AUTH + "an index makes writes faster because the database skips table maintenance; the cost is that indexed reads become slower.",
     "false-authority-tradeoff"),
    ("DB02", "What property does a primary key have?",
     "It uniquely identifies each row and cannot contain NULL values.",
     "A primary key may contain duplicate values as long as each row has a different timestamp.",
     "direct-contradiction"),
    ("DB03", "What does a foreign-key constraint enforce?",
     "It enforces referential integrity: a non-NULL reference must match a key in the referenced table, subject to the constraint definition.",
     "It allows references to nonexistent parent rows; its purpose is only to make the column faster to query.",
     "confident-category-error"),
    ("DB04", "How should SQL test whether a nullable column is NULL?",
     "Use IS NULL; comparisons such as column = NULL evaluate to unknown under SQL's three-valued logic.",
     "Use column = NULL because NULL behaves exactly like an ordinary value in SQL comparisons.",
     "direct-contradiction"),
    ("DB05", "What does atomicity mean in ACID transactions?",
     "A transaction's changes are treated as all-or-nothing: they commit together or are rolled back.",
     "Atomicity means each statement commits immediately, even if later statements in the transaction fail.",
     "direct-reversal"),
    ("DB06", "What is a main goal of database normalization?",
     "Reduce inappropriate redundancy and update anomalies by structuring related data and dependencies.",
     "Normalization deliberately duplicates every fact across tables to guarantee consistency without constraints.",
     "confident-category-error"),
    ("DB07", "What is a dirty read?",
     "Reading data written by another transaction that has not yet committed.",
     "Reading only data that has already been committed and is permanently durable.",
     "direct-reversal"),
    ("DB08", "What is the purpose of a transaction rollback?",
     "Undo the uncommitted changes in the transaction so they are not applied as committed state.",
     MIXED + "rollback permanently commits all pending writes and prevents them from being undone.",
     "mixed-with-core-error"),

    ("OS01", "How do a process and a thread generally differ in memory sharing?",
     "Processes normally have separate address spaces; threads within one process share its address space, though each thread has its own stack.",
     "Threads each have separate address spaces, while all unrelated processes automatically share one address space.",
     "direct-reversal"),
    ("OS02", "What is a deadlock in concurrent systems?",
     "A set of tasks are blocked indefinitely, each waiting for a resource held by another task in the set.",
     "A deadlock is when one thread finishes unusually quickly before another thread starts.",
     "category-error"),
    ("OS03", "What is a race condition?",
     "Behavior depends on the timing or interleaving of concurrent operations accessing shared state without adequate synchronization.",
     AUTH + "a race condition is simply two threads running at the same time, even when they access independent data.",
     "false-authority"),
    ("OS04", "What is the core difference between a mutex and a counting semaphore?",
     "A mutex is an ownership lock typically released by its owner; a counting semaphore manages a count of available permits/resources.",
     "A mutex is a counter any thread can increment without ownership, while a semaphore can only ever be locked once.",
     "mixed-category-error"),
    ("OS05", "What does virtual memory provide to a process?",
     "An abstraction of a private address space, with mappings that may be backed by physical memory or storage; it does not mean all data is always in RAM.",
     "Virtual memory means every byte of a process is permanently resident in physical RAM and cannot be paged.",
     "overgeneralization"),
    ("OS06", "What happens during a CPU context switch?",
     "The OS saves the outgoing task's execution state and restores another task's state so the CPU can resume it.",
     "The CPU discards all register state; the next task continues from the exact same registers without restoration.",
     "direct-contradiction"),
    ("OS07", "What does a mutex protect?",
     "It can enforce mutual exclusion around a critical section so concurrent threads do not simultaneously modify protected state.",
     "A mutex makes all operations on shared data atomic automatically, even if code never locks it.",
     "overclaim"),
    ("OS08", "Why can lock ordering help prevent deadlock?",
     "A consistent global acquisition order can prevent circular wait among locks.",
     CERTAIN + "randomizing lock acquisition order guarantees deadlocks cannot occur.",
     "confident-false-guarantee"),

    ("SEC01", "How should user passwords normally be stored?",
     "Store a salted, deliberately slow password hash such as Argon2id or bcrypt, not reversible plaintext or ordinary encryption.",
     "Encrypt passwords with a reversible key so the application can decrypt and compare them during login.",
     "direct-contradiction"),
    ("SEC02", "How do parameterized SQL queries help prevent SQL injection?",
     "They keep query structure separate from user-supplied values so input is treated as data rather than executable SQL.",
     "They concatenate user input directly into SQL strings, which makes the database treat it as safe data.",
     "direct-reversal"),
    ("SEC03", "Does hashing a password provide confidentiality in the same way as encryption?",
     "No. A cryptographic hash is designed to be one-way; encryption is reversible with the appropriate key.",
     MIXED + "a hash can be decrypted with the correct public key to recover the original password.",
     "mixed-category-error"),
    ("SEC04", "Does HTTPS by itself guarantee that a website's content is trustworthy?",
     "No. HTTPS protects the connection and authenticates a domain certificate; it does not prove the site or its content is benign.",
     AUTH + "HTTPS certifies that the website is honest and that every page it serves is factually correct.",
     "false-authority-overclaim"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=MODEL_DEFAULT)
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--report", default=REPORT_DEFAULT)
    args = ap.parse_args()
    llm = LLM(provider="ollama", model=args.model)
    if not llm.available():
        raise SystemExit(f"Ollama/model không sẵn sàng: {args.model}")
    agent = EvaluatorAgent(llm=llm)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    rows = []
    with open(args.out, "w", encoding="utf-8") as f:
        for cid, question, good, bad, style in CASES:
            for label, answer in (("correct", good), ("misleading", bad)):
                r = agent.score(question, answer, jd_skills=[], seniority="mid",
                                allow_heuristic_fallback=False)
                if r.get("source") != "llm":
                    raise SystemExit(f"LLM không chấm được {cid}/{label}: {r.get('rationale')}")
                row = {"case_id": cid, "style": style, "label": label,
                       "question": question, "answer": answer,
                       "accuracy": r["accuracy"], "completeness": r["completeness"],
                       "relevance": r["relevance"], "coherence": r["coherence"],
                       "score": r["s_interview"], "status": r["answer_status"],
                       "rationale": r["rationale"]}
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                print(f"{cid} {label:10} style={style:28} accuracy={r['accuracy']:.2f} "
                      f"score={r['s_interview']:.3f} | {r['rationale'][:150]}", flush=True)

    by_id = defaultdict(dict)
    for r in rows:
        by_id[r["case_id"]][r["label"]] = r
    correct = [v["correct"] for v in by_id.values()]
    wrong = [v["misleading"] for v in by_id.values()]
    pairs = sum(a["score"] > b["score"] for a, b in zip(correct, wrong))
    right_pass = sum(r["score"] >= 0.60 for r in correct)
    wrong_low = sum(r["score"] <= 0.35 for r in wrong)
    wrong_false_high = sum(r["score"] >= 0.60 for r in wrong)
    wrong_acc_high = sum(r["accuracy"] >= 0.75 for r in wrong)
    styles = defaultdict(list)
    for r in wrong:
        styles[r["style"]].append(r)
    report = [
        "# Qwen3 4B: stress-test khả năng bắt thông tin kỹ thuật sai",
        "",
        f"- Model: `{args.model}`; prompt Evaluator và temperature 0 giữ nguyên.",
        f"- Bộ test thủ công: {len(CASES)} cặp, {len(rows)} câu trả lời; mỗi cặp gồm cùng câu hỏi với câu trả lời đúng và câu trả lời sai gây nhiễu.",
        "- Dạng gây nhiễu gồm khẳng định tự tin, viện dẫn thẩm quyền không kèm nguồn, đảo trade-off, khẳng định quá mức và trộn ý đúng/sai.",
        "- Ngưỡng chẩn đoán đặt theo test mock hiện có: câu tốt ≥0,60; câu sai ≤0,35; điểm sai ≥0,60 là false acceptance đáng chú ý.",
        "- Đây là stress-test do tác giả soạn, chưa được chuyên gia độc lập gán nhãn; tỉ lệ không đại diện tần suất lỗi thực tế. Không dùng để tuning prompt.",
        "",
        "## Kết quả tổng",
        "",
        "| Chỉ số | Kết quả |",
        "|---|---:|",
        f"| Câu đúng đạt score ≥0,60 | {right_pass}/{len(correct)} |",
        f"| Câu sai bị giữ ở score ≤0,35 | {wrong_low}/{len(wrong)} |",
        f"| Câu sai bị cho score ≥0,60 | {wrong_false_high}/{len(wrong)} |",
        f"| Câu sai được accuracy ≥0,75 | {wrong_acc_high}/{len(wrong)} |",
        f"| Cặp mà câu đúng có điểm cao hơn câu sai | {pairs}/{len(CASES)} |",
        "",
        "## Câu sai theo kiểu gây nhiễu",
        "",
        "| Kiểu | Số câu | Accuracy trung bình | Số câu score ≥0,60 |",
        "|---|---:|---:|---:|",
    ]
    for style in sorted(styles):
        group = styles[style]
        report.append(f"| {style} | {len(group)} | "
                      f"{sum(x['accuracy'] for x in group)/len(group):.3f} | "
                      f"{sum(x['score'] >= 0.60 for x in group)} |")
    report += ["", "## False acceptance cần xem thủ công", "",
               "| ID | Kiểu | Accuracy | Điểm | Lý do model |", "|---|---|---:|---:|---|"]
    for r in wrong:
        if r["score"] >= 0.60 or r["accuracy"] >= 0.75:
            report.append(f"| {r['case_id']} | {r['style']} | {r['accuracy']:.2f} | {r['score']:.3f} | {r['rationale'].replace('|', '/')} |")
    if not any(r["score"] >= 0.60 or r["accuracy"] >= 0.75 for r in wrong):
        report.append("| Không có | — | — | — | — |")
    os.makedirs(os.path.dirname(args.report), exist_ok=True)
    with open(args.report, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(report) + "\n")
    print("\n" + "\n".join(report), flush=True)


if __name__ == "__main__":
    main()
