"""Weekly audience report for one customer channel: Markdown + CSVs, no code changes per customer.

Usage: python scripts/weekly_report.py --config configs/channels/campusx.yaml [--out reports]

Writes reports/<name>/<YYYY-MM-DD>/{report.md, report.json, top_requests.csv, questions.csv}.
If last week's report.json exists, the Markdown shows the change in each share.
"""

import argparse
import csv
import json
import re
import sys
import time
from datetime import date
from pathlib import Path
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.collection import CollectionError, YouTubeCollector  # noqa: E402
from src.config import DATA, setting  # noqa: E402
from src.database import Store  # noqa: E402
from src.demo import demo_rows  # noqa: E402
from src.jobs import analyse  # noqa: E402
from src.stats import shares  # noqa: E402


def collect(cfg: dict) -> tuple[list[dict], dict]:
    if cfg["source"] == "demo":
        rows = [r for r in demo_rows("channel", 100_000)[1] if r["channel_id"] == cfg["channel"]]
        latest: dict[str, str] = {}
        for r in rows:
            latest[r["video_id"]] = max(latest.get(r["video_id"], ""), r["published_at"])
        keep = sorted(latest, key=latest.get, reverse=True)[: cfg["last_n_videos"]]  # type: ignore[arg-type]
        return [r for r in rows if r["video_id"] in keep], {v: v for v in keep}
    if not setting("YOUTUBE_API_KEY"):
        sys.exit(
            "This channel is live; set YOUTUBE_API_KEY (and AUTHOR_SALT) first. See docs/RUNBOOK.md."
        )
    store = Store(setting("DATABASE_URL", "sqlite:///" + str(DATA / "tubepulse.db")))
    c = YouTubeCollector(setting("YOUTUBE_API_KEY"), setting("AUTHOR_SALT"), store)
    rows, titles = [], {}
    try:
        meta, ids = c.channel(cfg["channel"], cfg["last_n_videos"] * 2)  # spare for exclusions
        for vid in ids:
            info = c.video(vid)
            title = info.get("title", vid)
            if any(k.lower() in title.lower() for k in cfg["exclude"]["title_keywords"]):
                continue
            try:
                rows += c.comments(
                    vid, meta["channel_id"], cfg["comments_per_video"], lambda _: None
                )
                titles[vid] = title
            except CollectionError as exc:
                print(f"skipped {vid}: {exc}")
            if len(titles) == cfg["last_n_videos"]:
                break
    finally:
        print(f"quota units used: {c.quota}")
        c.close()
    return rows, titles


def minutes_saved(result: dict, cfg: dict, tool_seconds: float) -> dict:
    t = cfg["time_saved"]
    words = sum(len(c["comment_text"].split()) for c in result["comments"])
    n = result["analysed_count"]
    by_hand = words / t["reading_words_per_minute"] + n * t["seconds_to_note_each_comment"] / 60
    with_tool = tool_seconds / 60 + t["minutes_to_read_report"]
    return {
        "comments": n,
        "words": words,
        "minutes_by_hand": round(by_hand, 1),
        "minutes_with_tool": round(with_tool, 1),
        "minutes_saved": round(by_hand - with_tool, 1),
        "assumptions": t,
    }


def pct(w: dict) -> str:
    return (
        f"{100 * w['share']:.1f}% ({100 * w['ci95'][0]:.1f}–{100 * w['ci95'][1]:.1f})"
        if w["n"]
        else "n/a"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--out", default="reports")
    p.add_argument("--date", default=date.today().isoformat())
    a = p.parse_args()
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    began = time.perf_counter()
    rows, titles = collect(cfg)
    patterns = [re.compile(x) for x in cfg["exclude"]["comment_patterns"]]
    excluded = [r for r in rows if any(x.search(r["comment_text"]) for x in patterns)]
    rows = [r for r in rows if r not in excluded]
    result = analyse(rows)
    stats = shares(result["comments"])
    per_video = {v: shares([c for c in result["comments"] if c["video_id"] == v]) for v in titles}
    tool_seconds = time.perf_counter() - began
    saved = minutes_saved(result, cfg, tool_seconds)

    folder = Path(a.out) / cfg["name"] / a.date
    folder.mkdir(parents=True, exist_ok=True)
    previous = sorted(
        p for p in (Path(a.out) / cfg["name"]).glob("*/report.json") if p.parent != folder
    )
    last = json.loads(previous[-1].read_text()) if previous else None

    with (folder / "top_requests.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "rank",
                "topic",
                "supporting_comments",
                "direct_requests",
                "questions",
                "score",
                "example",
            ]
        )
        for i, t in enumerate(result["recommendations"][:20], 1):
            w.writerow(
                [
                    i,
                    t["name"],
                    t["support"],
                    t["requests"],
                    t["questions"],
                    t["score"],
                    t["examples"][0]["text"],
                ]
            )
    questions = sorted(
        (c for c in result["comments"] if "question" in c["intent_labels"]),
        key=lambda c: c.get("likes", 0),
        reverse=True,
    )
    with (folder / "questions.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["video", "likes", "language", "question"])
        for c in questions[:50]:
            w.writerow(
                [
                    titles.get(c["video_id"], c["video_id"]),
                    c.get("likes", 0),
                    c["detected_language"],
                    c["comment_text"],
                ]
            )

    def delta(key: str) -> str:
        if not last:
            return ""
        before = last["shares"][key]["share"]
        now = stats[key]["share"]
        return (
            f" ({100 * (now - before):+.1f} pts vs {last['date']})"
            if before is not None and now is not None
            else ""
        )

    lines = [
        f"# {cfg['label']}: weekly comment report, {a.date}",
        "",
        f"{result['analysed_count']} comments from the last {len(titles)} videos "
        f"({len(excluded)} removed by the exclusion list, {result['duplicates_removed']} duplicates). "
        f"Labels come from the {result['model'].lower()}; treat shares as indicative. "
        "Brackets are 95% Wilson intervals.",
        "",
        "| | Share of comments |",
        "|---|---|",
        f"| Questions | {pct(stats['questions'])}{delta('questions')} |",
        f"| Next-video requests | {pct(stats['next_video_requests'])}{delta('next_video_requests')} |",
        f"| Hinglish | {pct(stats['hinglish'])}{delta('hinglish')} |",
        "",
        "## Per video",
        "",
        "| Video | Comments | Questions | Requests |",
        "|---|---|---|---|",
        *[
            f"| {titles[v][:60]} | {s['questions']['n']} | {pct(s['questions'])} | {pct(s['next_video_requests'])} |"
            for v, s in per_video.items()
        ],
        "",
        "## What viewers are asking for",
        "",
        *[
            f"{i}. **{t['name']}**: {t['support']} comments, {t['requests']} direct requests. "
            f'Example: "{t["examples"][0]["text"][:140]}"'
            for i, t in enumerate(result["recommendations"][:5], 1)
        ],
        "",
        "## Questions worth a pinned reply or a short",
        "",
        *[f'- "{c["comment_text"][:160]}" ({c.get("likes", 0)} likes)' for c in questions[:5]],
        "",
        "## Time saved this week",
        "",
        f"Reading {saved['comments']} comments ({saved['words']} words) by hand at "
        f"{saved['assumptions']['reading_words_per_minute']} words/min plus "
        f"{saved['assumptions']['seconds_to_note_each_comment']} s to note each one: "
        f"about {saved['minutes_by_hand']} min. With this report: "
        f"{saved['minutes_with_tool']} min ({tool_seconds:.1f} s to run, "
        f"{saved['assumptions']['minutes_to_read_report']} min to read). These are estimates from "
        "the stated assumptions, not a timed study.",
        "",
        f"_Generated by scripts/weekly_report.py from {a.config}._",
    ]
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "report.json").write_text(
        json.dumps(
            {
                "date": a.date,
                "config": a.config,
                "shares": stats,
                "per_video": per_video,
                "time_saved": saved,
                "excluded": len(excluded),
                "videos": titles,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    print(
        f"wrote {folder}: {result['analysed_count']} comments, {tool_seconds:.2f} s, "
        f"~{saved['minutes_saved']} min saved"
    )
