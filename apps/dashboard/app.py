import os
from pathlib import Path
import httpx
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
API = os.getenv("API_BASE", "http://127.0.0.1:8000").strip().rstrip("/")
HEADERS = {"X-API-Key": os.getenv("API_KEY", "")} if os.getenv("API_KEY") else {}
LABELS = {
    "next_video_request": "Next-video requests",
    "question": "Questions",
    "problem_or_confusion": "Points of confusion",
    "suggestion": "Suggestions",
    "praise": "Praise",
    "criticism": "Complaints",
    "general_discussion": "General discussion",
    "spam": "Possible spam",
}
st.set_page_config(page_title="TubePulse AI", page_icon="▶", layout="wide")
st.markdown(
    """<style>.stApp{background:#0c1220;color:#e9eff8}h1{letter-spacing:-1.8px}div[data-testid=stMetric]{background:#172238;padding:16px;border-radius:14px;border:1px solid #283650}.block-container{max-width:1280px;padding-top:4rem}div.stButton>button{border-radius:9px}div[data-testid=stMetricLabel] p{white-space:normal!important;overflow:visible!important}</style>""",
    unsafe_allow_html=True,
)
st.caption("TUBEPULSE AI / AUDIENCE INTELLIGENCE")
st.title("Your comments. Your next idea.")
st.write(
    "Explore what commenters appreciate, where they get stuck, and what they want to learn next."
)


def call(method, path, **kwargs):
    try:
        r = httpx.request(method, API + path, timeout=20, headers=HEADERS, **kwargs)
        if r.is_error:
            detail = r.json().get("detail", "The backend could not complete this request.")
            st.error(
                detail.get("message", str(detail)) if isinstance(detail, dict) else str(detail)
            )
            return None
        return r.json()
    except httpx.HTTPError:
        st.error(f"TubePulse cannot reach the backend at {API}. Start the API, then try again.")
        st.caption(
            "From the project folder, run `.\\.venv\\Scripts\\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000`. For a hosted dashboard, set API_BASE to your deployed backend URL."
        )
        return None
    except ValueError:
        st.error(
            f"The backend at {API} returned an unexpected response. Check that API_BASE points to the API, not the Streamlit dashboard."
        )
        return None


def export_bytes(job_id: str, fmt: str) -> bytes | None:
    cache_key = f"export-{job_id}-{fmt}"
    if cache_key not in st.session_state:
        try:
            r = httpx.get(f"{API}/v1/export/{job_id}?format={fmt}", headers=HEADERS, timeout=60)
            st.session_state[cache_key] = r.content if r.is_success else None
        except httpx.HTTPError:
            st.session_state[cache_key] = None
    return st.session_state[cache_key]


with st.sidebar:
    st.subheader("Analysis setup")
    health = call("GET", "/health") or {}
    live = bool(health.get("live_configured"))
    demo = st.toggle("Use synthetic demo comments", value=not live, disabled=not live)
    if not live:
        st.caption("No YouTube key is set on this server, so it runs on demo comments only.")
    st.caption("Demo comments are invented test fixtures, not actual YouTube audience data.")
    kind = st.selectbox("Analyse", ["Video", "Channel"])
    count = st.slider("Maximum comments", 50, 50000, 500, 50)
    videos = st.slider("Maximum videos for a channel", 1, 200, 10)
    st.divider()
    st.caption("Local first · No paid model API")
    if st.button("Check backend and GPU"):
        st.json(call("GET", "/gpu"))

with st.form("start"):
    url = st.text_input(
        "YouTube video or channel URL", placeholder="https://www.youtube.com/watch?v=…"
    )
    submitted = st.form_submit_button("Explore audience signals", type="primary")
if submitted:
    body = {"demo": demo, "max_comments": count, "max_videos": videos}
    if url.strip():
        body["url"] = url.strip()
    job = call("POST", "/v1/analyze/" + kind.lower(), json=body)
    if job:
        st.session_state.job_id = job["id"]


@st.fragment(run_every="2s")
def results():
    if "job_id" not in st.session_state:
        st.info("Start with the demo to explore the workflow without an API key.")
        return
    job = call("GET", "/v1/jobs/" + st.session_state.job_id)
    if not job:
        return
    st.progress(
        job["progress"] / 100,
        text="Complete for your selected limit"
        if job["status"] == "complete"
        else "Collecting and analysing comments…",
    )
    if job["error"]:
        st.error(job["error"])
    data = job.get("result")
    if not data:
        return
    st.caption(
        ("SYNTHETIC DEMO · " if data["demo"] else "PUBLIC COMMENTS · ")
        + ("PARTIAL ANALYSIS — results may change" if data["partial"] else "COMPLETED ANALYSIS")
    )
    st.subheader(data["metadata"].get("title", "Audience overview"))
    a, b = st.columns(2)
    a.metric("Comments analysed", data["analysed_count"])
    b.metric("Requests for more", data["intents"].get("next_video_request", 0))
    c, d = st.columns(2)
    c.metric("Topics to explore", len(data["recommendations"]))
    d.metric("Possible spam", data["intents"].get("spam", 0))
    st.caption(
        f"Model: {data['model']}. Topic grouping: {data['topic_method']}. Duplicate comments removed: {data['duplicates_removed']}."
    )
    st.warning(data["notice"])
    if not data["analysed_count"]:
        st.info("No comments were available in this collection. Try another video.")
        return
    overview, ideas, comments, models = st.tabs(
        ["Audience overview", "Next-video ideas", "Comment explorer", "Model evidence"]
    )
    with overview:
        left, right = st.columns(2)
        with left:
            st.subheader("How comments feel")
            st.bar_chart(pd.Series(data["sentiment"], name="Comments"), color="#52d3b1")
            st.caption(
                "These sentiment counts describe the analysed comments; mixed means positive and negative signals occurred together."
            )
        with right:
            st.subheader("What people are doing")
            st.bar_chart(
                pd.Series(
                    {LABELS.get(k, k): v for k, v in data["intents"].items()}, name="Comments"
                ),
                color="#8b9dff",
            )
            st.caption(
                "A comment can ask a question and offer praise, so intent counts can overlap."
            )
        st.subheader("Languages in this sample")
        st.bar_chart(pd.Series(data["languages"], name="Comments"))
        st.caption(
            "Language identification is heuristic; Hindi and Hinglish spelling can be ambiguous."
        )
        rows = pd.DataFrame(data["comments"])
        if not rows.empty:
            timeline = (
                rows.assign(day=rows.published_at.str[:10])
                .groupby(["day", "sentiment"])
                .size()
                .unstack(fill_value=0)
            )
            st.line_chart(timeline)
            st.caption(
                "Sentiment over time for the displayed comment page (up to 100 comments), not the entire collection."
            )
        for label, title in [
            ("question", "Questions people asked"),
            ("problem_or_confusion", "Where people got stuck"),
            ("criticism", "Main complaints"),
        ]:
            with st.expander(title):
                examples = [
                    r["comment_text"] for r in data["comments"] if label in r["intent_labels"]
                ][:5]
                for text in examples:
                    st.write(text)
                if not examples:
                    st.caption("No matching comments on this page.")
    with ideas:
        for topic in data["recommendations"][:20]:
            with st.container(border=True):
                st.subheader(topic["name"])
                st.caption(
                    f"Relative demand score: {topic['score']:.1f}/100 · Confidence: "
                    + (
                        "not calibrated"
                        if topic["confidence"] is None
                        else f"{topic['confidence']:.0%} (uncalibrated)"
                    )
                )
                st.write(topic["explanation"])
                st.caption(topic["caution"])
                st.write(
                    "Recent growth: "
                    + (
                        "not enough prior-period evidence"
                        if topic["growth"] is None
                        else f"{topic['growth']:+.0%} versus the previous 30 days in this sample"
                    )
                )
                st.bar_chart(pd.Series(topic["timeline"], name="Supporting comments"))
                st.caption("Supporting comments by month within this collection.")
                for example in topic["examples"]:
                    st.write("“" + example["text"] + "”")
        if not data["recommendations"]:
            st.info("No clear requests or questions were found. More comments may help.")
    with comments:
        page = st.number_input(
            "Comment page", min_value=1, max_value=max(1, (data["analysed_count"] + 99) // 100)
        )
        paged = (
            call("GET", f"/v1/jobs/{job['id']}?offset={(page - 1) * 100}&limit=100")
            if page > 1
            else job
        )
        if paged:
            frame = pd.DataFrame(paged["result"]["comments"])
            frame["intent_labels"] = frame.intent_labels.map(
                lambda xs: ", ".join(LABELS.get(x, x) for x in xs)
            )
            st.dataframe(
                frame[
                    [
                        "comment_text",
                        "detected_language",
                        "sentiment",
                        "intent_labels",
                        "requested_topic",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )
        if job["status"] == "complete":
            # Fetched server-side: on the Space the API listens on an internal port that
            # the visitor's browser cannot reach, so plain links would not work.
            for fmt, mime in [("csv", "text/csv"), ("json", "application/json")]:
                data_bytes = export_bytes(job["id"], fmt)
                if data_bytes:
                    st.download_button(
                        f"Download {fmt.upper()}",
                        data_bytes,
                        file_name=f"tubepulse-{job['id'][:8]}.{fmt}",
                        mime=mime,
                        key=f"download-{fmt}",
                    )
        else:
            st.caption("Downloads appear when the analysis is complete.")
    with models:
        st.info(
            "No human-labelled comparison is bundled. Train and evaluate on video-separated human labels before choosing a deployment model."
        )
        st.write(
            "Available training paths: TF-IDF logistic regression, linear SVM, naive Bayes, and shared-encoder multilingual transformers. Synthetic smoke tests do not establish accuracy on real comments."
        )


results()
