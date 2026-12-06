# Verification results

Executed locally on 29 September 2026 (Asia/Kolkata).

| Check | Result |
|---|---|
| `python -m pytest -q` | 29 passed in 11.60 seconds |
| `node --test apps/chrome-extension/url.test.js` | 2 passed |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed |
| `python -m mypy src apps/api` | No issues in 15 source files |
| `python -m pip check` | No broken requirements |
| Baseline training smoke test | Logistic regression, linear SVM and naive Bayes executed on synthetic labels |
| GPU | PyTorch CUDA available; CUDA matrix operation and saved tiny transformer prediction passed |
| CPU fallback | Saved tiny transformer prediction passed with CUDA disabled |
| Collection | Mocked official API pagination, replies, retries, errors, privacy filtering and interrupted-page resume passed |
| Jobs | Partial snapshot, duplicate active job, cache separation and exports passed |
| Running HTTP API | Synthetic video submission, completed results and CSV export passed |
| Browser | Streamlit synthetic demo completed with charts, counts and uncertainty notice |

One dependency deprecation warning remains: Starlette's test client uses an older AnyIO BlockingPortal alias. It did not affect test execution. The earlier SciPy solver warning was resolved by pinning compatible NumPy/SciPy versions.

An initial test command was launched from the parent directory and could not find two fixture files. Rerunning from the documented project directory passed. Mypy errors in the first pass were corrected before the final run. Dashboard theme contrast was corrected and checked in the browser.

Not verified: real YouTube calls without a key, real pretrained-model fine-tuning without reviewed labels, installed Chrome popup lifecycle, BERTopic model downloads, Docker, PostgreSQL, Redis production queue, or 50,000-comment responsiveness. These results do not establish real-world model accuracy.
