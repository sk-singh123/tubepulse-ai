install:
	python -m pip install -r requirements-dev.lock
test:
	python -m pytest -q --cov=src --cov=apps
check:
	python -m ruff check .
	python -m ruff format --check .
	python -m mypy src apps/api
api:
	python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
dashboard:
	python -m streamlit run apps/dashboard/app.py
measure:
	python scripts/measure_pipeline.py
smoke:
	python scripts/smoke_api.py
report:
	python scripts/weekly_report.py --config configs/channels/demo.yaml
