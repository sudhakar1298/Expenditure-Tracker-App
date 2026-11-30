# Backend

FastAPI REST gateway for the Android expense tracker. It is stateless: Databricks Delta tables are the only server-side persistent store.

See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for deployment and recovery. Configure `DATABRICKS_HOST`, `DATABRICKS_TOKEN`, `DATABRICKS_WAREHOUSE_ID`, `DATABRICKS_CATALOG`, `DATABRICKS_SCHEMA`, `DEVICE_PAIRING_CODE`, and `DEVICE_AUTH_ENABLED` locally or in Render.

Run locally:

```powershell
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --app-dir backend --reload
```

Initialize Databricks tables first:

```powershell
python databricks/setup_remote_sync.py --setup
```
