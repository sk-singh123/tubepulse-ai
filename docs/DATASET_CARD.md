# Dataset card

## Bundled (in the repo)

`data/fixtures/` holds invented comments: 24 for the demo video and 288 for the demo channel and the training smoke test (4 channels, 32 videos). They include English, Hindi, Hinglish, emoji and spam. They were written from templates, so models score perfectly on them; use them to check that code runs, never to measure accuracy.

## Collected (not in the repo)

1,549 public comments (261 replies) from 5 videos, collected 4–18 Oct 2026 through the YouTube Data API. They're stored locally in `data/` and git-ignored. Author names and profile links were dropped at collection; author IDs are salted SHA-256 hashes.

## Planned labelling set

About 500 comments from the 10 educational channels in `configs/labelling_channels.yaml`, one channel held out. Each row is reviewed by me in `data/labels/review.csv`, and only rows marked reviewed are used (`scripts/import_reviewed.py`). Splits are by video, so the same video never appears in training and testing. Every experiment report carries the dataset's SHA-256.

Comment text can contain personal details. Contact details are redacted before any LLM call. Don't publish the raw files; purge them after 30 days (`scripts/purge_data.py`).
