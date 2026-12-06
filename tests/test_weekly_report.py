import csv
import json
import subprocess
import sys


def run(out, day):
    return subprocess.run(
        [
            sys.executable,
            "scripts/weekly_report.py",
            "--config",
            "configs/channels/demo.yaml",
            "--out",
            str(out),
            "--date",
            day,
        ],
        capture_output=True,
        text=True,
        check=True,
    )


def test_weekly_report_writes_files_and_compares_with_last_week(tmp_path):
    run(tmp_path, "2026-11-30")
    run(tmp_path, "2026-12-07")
    folder = tmp_path / "demo" / "2026-12-07"
    md = (folder / "report.md").read_text()
    assert "vs 2026-11-30" in md and "Wilson" in md
    report = json.loads((folder / "report.json").read_text())
    assert report["excluded"] > 0  # the spam patterns in the config did something
    with (folder / "top_requests.csv").open(encoding="utf-8-sig") as f:
        assert next(csv.DictReader(f))["rank"] == "1"


def test_live_channel_without_key_explains_what_to_set(tmp_path):
    out = subprocess.run(
        [
            sys.executable,
            "scripts/weekly_report.py",
            "--config",
            "configs/channels/campusx.yaml",
            "--out",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin"},
    )
    assert out.returncode != 0 and "YOUTUBE_API_KEY" in out.stderr
