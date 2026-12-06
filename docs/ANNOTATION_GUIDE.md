# Annotation guide

Read the whole comment before choosing labels. Sentiment is one of positive, negative, neutral or mixed. Mixed requires meaningful positive and negative opinions, not simply praise plus a neutral request. Intent is multilabel: next_video_request, question, problem_or_confusion, suggestion, praise, criticism, general_discussion, spam.

“Great explanation, but please make a complete video on deploying RAG on AWS” is positive, praise + next_video_request, with topic span “deploying RAG on AWS”. Preserve the original spelling in spans.

Sarcasm and humour: use context only when available; otherwise mark unclear. Emojis can signal sentiment but do not invent a topic. Emoji-only comments can have sentiment; timestamp-only comments are neutral discussion unless there is other evidence. Hindi and Hinglish receive the same labels as English. Do not “correct” ambiguous romanized words into a meaning you guessed. Misspellings are acceptable when the intended meaning is clear. Label multiple intentions. Mark promotional or repeated solicitation as spam; ordinary repetition alone is not proof of a bot. Duplicate comments should not appear in separate data splits.

Assign each sampled comment independently to two annotators. Compare sentiment Cohen's kappa, per-intent agreement, and exact topic-span text agreement with `src.annotation.agreement`. Exact text agreement is implemented; token-overlap span scoring and adjudication UI remain manual. Record disagreement and have a third review or a documented consensus. Do not label unclear cases as confident training examples.

The training input is a JSON array, one record per comment:

```json
{"comment_id":"id","video_id":"video","channel_id":"channel","comment_text":"original text","detected_language":"Hinglish","sentiment":"neutral","intent_labels":["question"],"requested_topic":null,"annotator":"reviewer-a+reviewer-b","annotation_status":"human_reviewed","annotation_timestamp":"2026-09-29T00:00:00Z","published_at":"2026-09-01T00:00:00Z","provenance":"youtube_api"}
```

Label Studio exports its own annotation structure; convert approved choices/spans into this schema and preserve reviewer and timestamp fields. Run `python scripts/import_annotations.py label-studio-export.json` to import independently agreed labels from two different reviewers. Disagreements and incomplete tasks are written to a separate needs-review JSON file. Multiple topic spans still need manual adjudication into the single requested_topic field.

Active learning: label an initial diverse sample, train baselines, export low-confidence diverse examples with `prepare_annotation.py`, review, and retrain. Freeze video-level validation/test manifests before iterating. Pseudo-label only training examples after measured precision thresholds and human spot checks. The supplied script does not automatically inject pseudo-labels; human-reviewed validation/test is mandatory.
