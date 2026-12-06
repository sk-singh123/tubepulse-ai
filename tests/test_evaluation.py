import subprocess
import sys
import numpy as np
from src.evaluation import bootstrap, intent_f1, sentiment_f1


def test_bootstrap_interval_brackets_the_point_estimate():
    true = ["positive"] * 30 + ["neutral"] * 30 + ["negative"] * 10
    pred = ["positive"] * 25 + ["neutral"] * 35 + ["negative"] * 5 + ["neutral"] * 5
    point, low, high = bootstrap(sentiment_f1, true, pred, n=300)
    assert low <= point <= high and high - low > 0.02


def test_bootstrap_is_reproducible_with_a_seed():
    true, pred = ["positive", "neutral"] * 20, ["positive"] * 40
    assert bootstrap(sentiment_f1, true, pred, n=200) == bootstrap(sentiment_f1, true, pred, n=200)


def test_intent_f1_ignores_intents_absent_from_both_sides():
    true = np.array([[1, 0, 0], [0, 1, 0]])
    pred = np.array([[1, 0, 0], [0, 1, 0]])
    assert intent_f1(true, pred) == 1.0  # the empty third column must not drag this to 0.67


def test_experiment_refuses_unreviewed_or_unflagged_synthetic_data():
    out = subprocess.run(
        [sys.executable, "scripts/run_experiment.py", "--data", "data/fixtures/training.json"],
        capture_output=True,
        text=True,
    )
    assert out.returncode != 0 and "--allow-synthetic" in out.stderr
