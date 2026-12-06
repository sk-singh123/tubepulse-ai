import pytest
from scipy import stats as st
from src.demo import demo_rows
from src.jobs import analyse
from src.stats import chi_square, holm, topic_stability, weekly_trend, wilson


@pytest.mark.parametrize("k,n", [(81, 263), (3, 40), (169, 1480), (0, 12)])
def test_wilson_matches_scipy(k, n):
    ref = st.binomtest(k, n).proportion_ci(confidence_level=0.95, method="wilson")
    assert wilson(k, n)["ci95"] == pytest.approx([ref.low, ref.high], abs=1e-4)


def test_wilson_never_leaves_zero_to_one_for_rare_events():
    assert wilson(0, 40)["ci95"][0] == 0.0 and wilson(40, 40)["ci95"][1] == 1.0
    assert wilson(1, 3)["ci95"][0] > 0


def test_chi_square_agrees_with_scipy_and_flags_small_expected_counts():
    groups = {
        "a": [{"q": True}] * 30 + [{"q": False}] * 70,
        "b": [{"q": True}] * 10 + [{"q": False}] * 90,
    }
    out = chi_square(groups, lambda r: r["q"])
    chi2, p, _, _ = st.chi2_contingency([[30, 70], [10, 90]])
    assert out["chi2"] == pytest.approx(chi2, abs=1e-3) and out["p_value"] == pytest.approx(p)
    assert out["min_expected_count"] == 20.0


def test_holm_adjustment_is_monotone_and_capped():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})
    assert holm({"x": 0.9, "y": 0.8})["x"] == 1.0


def test_trend_detects_a_rising_share():
    rows = []
    for week in range(10):
        for i in range(20):
            rows.append(
                {
                    "published_at": f"2026-0{1 + week // 4}-{1 + (week % 4) * 7:02d}T10:00:00Z",
                    "hit": i < 2 * week,
                }
            )
    out = weekly_trend(rows, lambda r: r["hit"])
    assert out["tau"] > 0.8 and out["p_value"] < 0.01


def test_topic_stability_is_reproducible():
    rows = analyse(demo_rows("channel", 1000)[1])["comments"]
    a = topic_stability(rows, n_boot=20, k=5)
    assert a == topic_stability(rows, n_boot=20, k=5)
    assert 0 <= a["mean_overlap_with_original_top_k"] <= 1 and len(a["stays_in_top_k"]) == 5
