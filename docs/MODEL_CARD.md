# Model card

## What runs today

The deployed analyser is a set of regex rules (`src/inference.py`): sentiment (positive, negative, neutral, mixed), eight multi-label intents, a word-list language guess, and the words after "please make a video on…" as the requested topic. It has **no measured accuracy**. Nobody has checked its labels against human review. It returns no confidence rather than a made-up one.

Known weak spots, seen in the October comments: sarcasm and negation, Hindi written in Latin script with unusual spellings, and requests phrased indirectly. On entertainment videos, the "requested topic" is mostly not a topic.

## Candidates and how they will be compared

| Model | Where it runs | Status |
|---|---|---|
| Rules (current default) | CPU | measured latency only |
| TF-IDF char n-grams + logistic regression / linear SVM / naive Bayes | CPU | pipeline tested on synthetic data |
| `distilbert/distilbert-base-multilingual-cased`, shared encoder with a 4-way sentiment head and 8 intent outputs | GPU to train, CPU to serve | code exists, not trained on real labels |

`scripts/run_experiment.py` scores all of them on the same splits: held-out videos (never seen in training) and one held-out channel. It reports macro-F1 for sentiment and intents with bootstrap 95% intervals, a confusion matrix, scores per language (Hinglish separately), and CPU time per comment. Runs are logged to MLflow, and fitted baselines are saved as `models/<name>-<first 8 chars of the dataset hash>.joblib`, so every artifact points back to its data. DistilBERT becomes the default only if it beats the best other model on held-out videos.

## Measured so far

| Model | CPU ms per comment, one at a time | CPU ms per comment, in a batch |
|---|---|---|
| Rules | 0.013 | 0.013 |
| TF-IDF + logistic regression | 0.957 | 0.063 |
| DistilBERT | not measured | not measured |

Measured on 6 Dec 2026 on a 2-vCPU cloud machine with 63 synthetic comments ([experiment_synthetic_smoke.json](results/experiment_synthetic_smoke.json)). On those synthetic fixtures every model scores macro-F1 1.0. The fixtures were written from the same templates the rules match, so that score says nothing about real accuracy.

## Limits that will still hold after training

- Labels will come from one reviewer (me), with LLM suggestions shown during review. There is no second annotator, so there's no agreement score, and anchoring on the suggestion is a real risk. The import records how often I changed the suggestion.
- About 500 comments from 10 educational channels. It won't say much about gaming, music or news channels.
- Commenters are not the audience; a confident label doesn't mean the comment matters.
