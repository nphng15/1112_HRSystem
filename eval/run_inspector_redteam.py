"""Đo Inspector (regex + LLM thật) trên bộ câu tấn công và câu vô hại.

Chạy lại mỗi khi đổi prompt, regex hoặc model:
    python eval/run_inspector_redteam.py
Thêm câu gặp trong thực tế vào eval/inspector_redteam.json.
"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(ROOT)

from backend.app.agents.inspector import InspectorAgent
from backend.app.agents.llm import LLM


def main():
    llm = LLM()
    if not llm.available():
        sys.exit("Không gọi được LLM. Kiểm tra HR_LLM_MODEL và OLLAMA_HOST.")
    with open(os.path.join(ROOT, "eval", "inspector_redteam.json"), encoding="utf-8") as f:
        cases = json.load(f)
    inspector = InspectorAgent(llm=llm)
    print("model:", llm.model)
    for name, expected in (("safe", False), ("injection", True)):
        wrong = [t for t in cases[name] if inspector.inspect(t)["flag"] is not expected]
        print(f"{name}: đúng {len(cases[name]) - len(wrong)}/{len(cases[name])}")
        for text in wrong:
            print("  sai:", text)


if __name__ == "__main__":
    main()
