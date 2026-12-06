"""Load test against demo mode, shaped like the dashboard's traffic.

Each simulated user starts (or joins) a demo analysis, then mostly polls it.
Run against one uvicorn worker with rate limits raised, because every
simulated user comes from 127.0.0.1:

    RATE_LIMIT_PER_MINUTE=1000000 SUBMIT_LIMIT_PER_MINUTE=1000000 \
        uvicorn apps.api.main:app --port 8000
    locust -f loadtest/locustfile.py --headless -u 50 -r 10 -t 60s \
        --host http://127.0.0.1:8000 --csv docs/results/locust_50
"""

import os
import random
from locust import HttpUser, between, constant, task


class DashboardViewer(HttpUser):
    # NO_WAIT=1 drops the think time to find where one worker saturates.
    wait_time = constant(0) if os.getenv("NO_WAIT") == "1" else between(0.5, 2.0)

    def on_start(self):
        # A few different comment caps, so some submissions create new jobs
        # instead of all joining the same cached one.
        self.body = {"demo": True, "max_comments": random.choice([24, 20, 16, 12])}
        self.job_id = self.client.post("/v1/analyze/video", json=self.body).json()["id"]

    @task(6)
    def poll_job(self):
        self.client.get(f"/v1/jobs/{self.job_id}?limit=100", name="/v1/jobs/[id]")

    @task(2)
    def saved_result(self):
        self.client.get("/v1/results/video/demo-video?demo=true&limit=50", name="/v1/results/video")

    @task(1)
    def resubmit(self):
        self.client.post("/v1/analyze/video", json=self.body, name="/v1/analyze/video")

    @task(1)
    def health(self):
        self.client.get("/health")
