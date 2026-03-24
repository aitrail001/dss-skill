# Optional Browser E2E Scaffold

Browser E2E is optional. Use it only when the webapp UI itself is the acceptance surface.

## Suggested setup

```bash
../.venv/bin/pip install -e .[e2e]
../.venv/bin/python -m playwright install
DKU_E2E=1 PYTHONPATH=src .venv/bin/pytest tests/e2e
```

Prefer backend/API smoke checks before enabling browser automation.
