# Discovery: CampusX as a practice customer

I picked a real channel to keep the FDE work honest: CampusX (`@campusx-official`), a data-science teaching channel whose audience comments in English, Hinglish and Hindi. **I have not spoken to anyone at CampusX.** Everything below is what I would check in a first call, written as my working assumptions. It isn't a record of a conversation.

## The problem, as I understand it

A teaching channel gets hundreds of comments a week across several videos. The useful ones are a small share: in my October sample, 11.4% were questions and 2.7% were requests for a next video ([RESULTS.md](../RESULTS.md#3-real-data-from-october-rule-based-analyser)). Finding them means scrolling through praise and "first" comments, and the Hinglish ones are easy to skim past.

What a creator would want each week:

1. which topics viewers keep asking for, with real comments as evidence
2. which questions are worth a pinned reply or a short
3. whether confusion is rising on a particular video

## Success metric

- **Primary:** the creator uses the Monday report to pick or reject at least one video idea a month, and can point to the comments behind it.
- **Secondary:** time spent reading comments for planning drops from about 3 hours to under 15 minutes a week, for a channel at my October volume (about 1,500 comments). That 3 hours is an estimate from stated assumptions, not something I timed ([time_saved_october.json](results/time_saved_october.json)).
- **Guardrail:** no viewer names or channel IDs leave the tool. Author IDs are salted hashes and never appear in reports or LLM prompts.

## Constraints

| Constraint | What it means here |
|---|---|
| YouTube API quota | 10,000 units a day by default. A weekly run of 5 videos × 300 comments costs roughly 100 units (each page of 100 comments is 1 unit, plus a few for channel and video lookups). |
| Privacy | Public comments still belong to people. Collected data is purged after 30 days (`scripts/purge_data.py`), and contact details are redacted before any LLM call. |
| Language | The rule analyser's Hindi and Hinglish handling is a word list. Shares for those comments are the least reliable. |
| Accuracy | There is no measured model accuracy yet (see R2 in RESULTS.md). Every share in the report carries a 95% interval, and the report says the labels are unvalidated. |
| Ranking | Past the first few ideas, the ranking is unstable: on the October Tableau video only 19% of the top-10 survived a bootstrap. The weekly report shows the top 5 with example comments, not a long list. |
| Hosting | The free Space sleeps and loses its disk. The weekly report runs in GitHub Actions instead, with reports kept as artifacts for 90 days. |

## Questions I would ask in a first call

1. Who reads the report? The creator, an editor, or a community manager?
2. Should livestreams and shorts be in or out? (The config excludes them by title for now.)
3. Is there a list of topics already planned, so the report can mark requests that are already covered?
4. Would they share YouTube Studio exports (retention, CTR)? That would let me check whether requested topics actually perform. Without it, the report can only say what commenters asked for.

## Configuration

Per-channel settings live in [`configs/channels/campusx.yaml`](../configs/channels/campusx.yaml): handle, number of videos, comment cap, title keywords to skip, spam patterns and the time-saved assumptions. Adding another channel is a new YAML file, not a code change.
