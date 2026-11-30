# Deploy the Databricks-primary API on Render

The Render service is stateless. Databricks Delta tables hold expenses, pending drafts, paired-device credentials, and replay-protection nonces.

```text
Android phone -> Render FastAPI -> Databricks SQL Warehouse -> Delta tables
```

## Before deployment

1. Create a Serverless SQL Warehouse and copy its ID.
2. Create a PAT or service-principal credential with `CAN USE` on that warehouse and `USE CATALOG`, `USE SCHEMA`, `CREATE TABLE`, `SELECT`, and `MODIFY` privileges in the target catalog.
3. Copy `databricks/.env.example` to `databricks/.env`, fill in the credentials, then run:

   ```powershell
   python databricks/setup_remote_sync.py --setup
   ```

   This creates the reporting tables and the `app_expenses`, `app_device_credentials`, and `app_device_nonces` operational tables.

## Render setup

Create a Blueprint using `backend/render.yaml`. It creates only a web service—there is no Render database.

Set these secrets in Render: `DATABRICKS_HOST`, `DATABRICKS_TOKEN`, `DATABRICKS_WAREHOUSE_ID`, `DATABRICKS_CATALOG`, `DEVICE_PAIRING_CODE`, and `DEVICE_AUTH_ENABLED` (`false` for the first deploy).

After deployment, call `/health`; a successful response proves both Render and the Databricks SQL Warehouse can serve requests. Pair the phone while device authentication is disabled, then set `DEVICE_AUTH_ENABLED=true` and redeploy.

If the phone is reinstalled, delete the single row in `app_device_credentials` and that device's rows in `app_device_nonces` from Databricks SQL, temporarily disable device authentication, then pair the replacement phone.

## Operational notes

- A stopped warehouse starts automatically for the next API request. The first request can be slower.
- All data is durable in Databricks; Render contains no database, queue, or local state.
- Keep the Databricks credential only in Render and local untracked `.env` files, never in Android or Git.
