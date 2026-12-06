# One container for the Hugging Face Space: Streamlit on 7860 (public),
# FastAPI on 127.0.0.1:8000 (internal, the dashboard calls it).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Spaces run the container as uid 1000, so the app files must belong to that user.
RUN useradd --create-home --uid 1000 user
WORKDIR /app

COPY requirements.lock .
RUN pip install -r requirements.lock

COPY --chown=user:user . .
RUN mkdir -p data && chown -R user:user /app

USER user
ENV HOME=/home/user \
    DATABASE_URL=sqlite:////app/data/tubepulse.db \
    API_BASE=http://127.0.0.1:8000 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python docker/healthcheck.py

CMD ["bash", "docker/start.sh"]
