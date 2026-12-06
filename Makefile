install:
	python -m pip install -e '.[dev]'
test:
	python -m pytest -q
check:
	python -m ruff check .
	python -m ruff format --check .
	python -m mypy src apps/api
api:
	python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
dashboard:
	python -m streamlit run apps/dashboard/app.py
