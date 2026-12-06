"""Statistics for reported shares. This is descriptive statistics on comments, not trading.

- Wilson score intervals for every share (questions %, Hinglish %, requests %)
- chi-square test of independence across videos or channels, with Cramér's V
- Holm correction when several tests are run together
- bootstrap stability of the top-10 topic ranking
- Mann-Kendall-style trend test (Kendall's tau of a weekly share against time)
"""

from __future__ import annotations
import math
from collections import defaultdict
from datetime import datetime
import numpy as np
from scipy import stats as st
from src.topics import group_topics

Z95 = 1.959963984540054


def wilson(k: int, n: int, z: float = Z95) -> dict:
    """Share k/n with a Wilson score interval. Behaves well near 0% and with small n,
    unlike the normal approximation (which can give negative lower bounds)."""
    if n == 0:
        return {"k": 0, "n": 0, "share": None, "ci95": [None, None]}
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return {
        "k": k,
        "n": n,
        "share": round(p, 4),
        "ci95": [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)],
    }


def shares(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "questions": wilson(sum("question" in r["intent_labels"] for r in rows), n),
        "next_video_requests": wilson(
            sum("next_video_request" in r["intent_labels"] for r in rows), n
        ),
        "hinglish": wilson(sum(r.get("detected_language") == "Hinglish" for r in rows), n),
    }


def chi_square(groups: dict[str, list[dict]], has) -> dict:
    """Is the share of comments where has(row) is true the same in every group?"""
    names = sorted(groups)
    table = np.array(
        [[sum(map(has, groups[g])), len(groups[g]) - sum(map(has, groups[g]))] for g in names]
    )
    if (table.sum(axis=0) == 0).any():
        return {"groups": names, "chi2": None, "p_value": None, "note": "no variation"}
    chi2, p, dof, expected = st.chi2_contingency(table)
    n = table.sum()
    return {
        "groups": names,
        "table_yes_no": table.tolist(),
        "chi2": round(float(chi2), 3),
        "dof": int(dof),
        "p_value": float(p),
        "cramers_v": round(math.sqrt(chi2 / (n * (min(table.shape) - 1))), 3),
        # chi-square is unreliable when expected counts are small.
        "min_expected_count": round(float(expected.min()), 2),
    }


def holm(p_values: dict[str, float]) -> dict[str, float]:
    """Holm-Bonferroni adjusted p-values (controls family-wise error, no independence needed)."""
    ordered = sorted(p_values.items(), key=lambda kv: kv[1])
    m, running, out = len(ordered), 0.0, {}
    for i, (name, p) in enumerate(ordered):
        running = max(running, min(1.0, (m - i) * p))
        out[name] = running
    return out


def topic_stability(rows: list[dict], n_boot: int = 200, k: int = 10, seed: int = 7) -> dict:
    """Resample comments with replacement, re-rank topics, and see how often each of the
    original top-k topics stays in the top k. Rows must already carry predictions."""
    base = [t["name"] for t in group_topics(rows)[:k]]
    rng = np.random.default_rng(seed)
    kept: dict[str, int] = defaultdict(int)
    overlaps = []
    for _ in range(n_boot):
        sample = [rows[i] for i in rng.integers(0, len(rows), len(rows))]
        # Duplicated draws keep their ids distinct so clustering treats them as separate votes.
        sample = [{**r, "comment_id": f"{r['comment_id']}#{j}"} for j, r in enumerate(sample)]
        top = {t["name"] for t in group_topics(sample)[:k]}
        for name in base:
            kept[name] += name in top
        overlaps.append(len(top & set(base)) / max(1, len(base)))
    return {
        "top_k": k,
        "bootstrap_runs": n_boot,
        "mean_overlap_with_original_top_k": round(float(np.mean(overlaps)), 3),
        "overlap_ci95": [round(float(x), 3) for x in np.percentile(overlaps, [2.5, 97.5])],
        "stays_in_top_k": [{"topic": n, "share_of_runs": round(kept[n] / n_boot, 3)} for n in base],
    }


def weekly_trend(rows: list[dict], has, min_per_week: int = 5) -> dict:
    """Kendall's tau between week number and the weekly share where has(row) is true.
    Weeks with fewer than min_per_week comments are dropped as too noisy."""
    weeks: dict[int, list[bool]] = defaultdict(list)
    for r in rows:
        try:
            d = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        weeks[d.isocalendar().year * 100 + d.isocalendar().week].append(bool(has(r)))
    kept = sorted((w, v) for w, v in weeks.items() if len(v) >= min_per_week)
    if len(kept) < 4:
        return {
            "weeks_used": len(kept),
            "tau": None,
            "p_value": None,
            "note": "fewer than 4 usable weeks",
        }
    x = np.arange(len(kept))
    y = [sum(v) / len(v) for _, v in kept]
    tau, p = st.kendalltau(x, y)
    return {
        "weeks_used": len(kept),
        "first_week": kept[0][0],
        "last_week": kept[-1][0],
        "comments_in_used_weeks": sum(len(v) for _, v in kept),
        "tau": round(float(tau), 3) if not math.isnan(tau) else None,
        "p_value": float(p) if not math.isnan(p) else None,
    }
