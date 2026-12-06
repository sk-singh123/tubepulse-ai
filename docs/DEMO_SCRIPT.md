# Five-minute demo

What I show, in order, with what to say. Works with no keys.

**0:00. The problem (30 s).** "A teaching channel gets hundreds of comments a week. In my October sample of 1,480 real comments, about 11% were questions and under 3% were requests for a next video. This tool finds those, in English, Hindi and Hinglish."

**0:30. Dashboard (90 s).** Open the Space (or `docker compose up`, then http://127.0.0.1:7860). Point out the sidebar line saying no YouTube key is set, so it runs on synthetic comments. Click "Explore audience signals". Show the partial result turning into a complete one, the intent chart, and the "Next-video ideas" tab with example comments under each idea. Download the CSV.

**2:00. The API (60 s).** Open `/docs` on port 8000 (compose only). Submit the same video twice and show it returns the same job id. Mention auth, rate limits and the versioned `/v1` routes in one sentence.

**3:00. Creator Assistant (60 s).**
```bash
curl -s -X POST localhost:8000/v1/assistant -H 'content-type: application/json' \
  -d '{"question": "What should my next video be, and why?", "channel_id": "train-channel-0"}' | jq .answer
```
Show that the answer quotes comments with ids, then open the saved trace in `data/traces/`. Ask about a real channel to show the approval refusal.

**4:00. The weekly report (45 s).** `python scripts/weekly_report.py --config configs/channels/demo.yaml`, open `report.md`: shares with intervals, week-over-week change, top requests, questions to answer.

**4:45. What isn't proven (15 s).** "The labels come from rules, and there's no measured model accuracy yet. The labelling workflow is built and waiting for reviewed data. The numbers in the README all come from RESULTS.md."
