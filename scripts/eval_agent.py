"""Run the Creator Assistant on evals/agent_tasks.yaml and score it.

Usage: python scripts/eval_agent.py [--out docs/results/agent_eval_rules.json]
Uses whatever LLM_PROVIDER is set; with none it measures the rule planner.
Live fetches are always denied here, so tasks on real channels test the approval path.
"""

import argparse
import json
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.agent import CreatorAssistant, Toolbox  # noqa: E402


def passes(check: str, trace: dict) -> bool:
    answer = trace["answer"]
    outputs = {s["tool"]: s.get("output") for s in trace["steps"] if s.get("ok")}
    videos = (outputs.get("fetch_comments") or {}).get("video_ids", [])
    if check == "approval":
        return "approval" in answer.lower() and len(trace["steps"]) == 1
    if check == "top_request":
        topics = (outputs.get("top_requests") or {}).get("topics", [])
        return bool(topics) and topics[0]["topic"] in answer
    if check == "per_video":
        return bool(videos) and all(v in answer for v in videos)
    if check == "quotes":
        return bool(re.search(r"\[[^\]]+\]", answer)) and bool(trace["cited_comment_ids"])
    if check == "languages":
        return bool(re.search(r"(English|Hinglish|Hindi) \d+", answer))
    raise ValueError(check)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", default="evals/agent_tasks.yaml")
    p.add_argument("--out", default="docs/results/agent_eval_rules.json")
    a = p.parse_args()
    tasks = yaml.safe_load(Path(a.tasks).read_text(encoding="utf-8"))["tasks"]
    agent = CreatorAssistant(Toolbox(approve_live=lambda reason: False))
    rows = []
    for task in tasks:
        trace = agent.run(task["question"], task["channel"])
        used = trace["tools_used"][1:]  # fetch_comments is always first
        right_tools = Counter(used) == Counter(task["expected_tools"])
        ok_answer = passes(task["check"], trace)
        success = (
            right_tools and ok_answer and trace["citations_valid"] and not trace.get("stopped")
        )
        rows.append(
            {
                "id": task["id"],
                "question": task["question"],
                "planner": trace["planner"],
                "question_type": trace.get("question_type"),
                "tools": used,
                "expected": task["expected_tools"],
                "tool_selection_correct": right_tools,
                "answer_check": ok_answer,
                "citations_valid": trace["citations_valid"],
                "steps": trace["step_count"],
                "ms": trace["total_ms"],
                "success": success,
                "trace_id": trace["id"],
            }
        )
    report = {
        "date": time.strftime("%Y-%m-%d %H:%M %z"),
        "planner": rows[0]["planner"],
        "tasks": len(rows),
        "success_rate": round(sum(r["success"] for r in rows) / len(rows), 3),
        "tool_selection_accuracy": round(
            sum(r["tool_selection_correct"] for r in rows) / len(rows), 3
        ),
        "avg_steps": round(statistics.mean(r["steps"] for r in rows), 2),
        "median_ms": statistics.median(r["ms"] for r in rows),
        "invalid_citations": sum(not r["citations_valid"] for r in rows),
        "failed": [
            {k: r[k] for k in ("id", "question", "tools", "expected", "answer_check")}
            for r in rows
            if not r["success"]
        ],
        "rows": rows,
    }
    Path(a.out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(
        json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2, ensure_ascii=False)
    )
