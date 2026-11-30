"""Small Databricks SQL Statement Execution client used by the REST API."""
import json
import time

import httpx
from app.core.databricks_config import databricks_settings


class DatabricksWriter:
    def __init__(self, settings=databricks_settings, client=None):
        settings.validate_connection()
        self.settings = settings
        self.client = client or httpx.Client(timeout=20, follow_redirects=False)
        self.origin = settings.DATABRICKS_HOST.rstrip("/")
        self.prefix = f"`{settings.DATABRICKS_CATALOG}`.`{settings.DATABRICKS_SCHEMA}`"

    def execute(self, statement, parameters=None):
        headers = {"Authorization": "Bearer " + self.settings.DATABRICKS_TOKEN.get_secret_value()}
        response = self.client.post(self.origin + "/api/2.0/sql/statements", headers=headers,
            json={"warehouse_id": self.settings.DATABRICKS_WAREHOUSE_ID,
                  "statement": statement, "parameters": parameters or [], "wait_timeout": "0s"})
        response.raise_for_status()
        result = response.json()
        deadline = time.monotonic() + 90
        while result.get("status", {}).get("state") != "SUCCEEDED":
            state = result.get("status", {}).get("state")
            if state not in ("PENDING", "RUNNING"):
                # Do not persist response bodies, SQL values, or credentials in logs.
                raise RuntimeError("Databricks SQL state: " + str(state))
            if time.monotonic() >= deadline:
                self.client.post(self.origin + "/api/2.0/sql/statements/" + result["statement_id"] + "/cancel", headers=headers)
                raise TimeoutError("Databricks statement timed out; queued for retry")
            time.sleep(1)
            response = self.client.get(self.origin + "/api/2.0/sql/statements/" + result["statement_id"], headers=headers)
            response.raise_for_status()
            result = response.json()
        return result

    def write_batch(self, rows, operation="upsert"):
        if not rows:
            return
        parameters = [{"name": "rows", "value": json.dumps(rows, allow_nan=False), "type": "STRING"}]
        schema = "ARRAY<STRUCT<id:STRING,amount:DOUBLE,merchant:STRING,category:STRING,source:STRING,reason:STRING,transaction_date:STRING>>"
        source = f"(SELECT inline(from_json(:rows, '{schema}', map('mode', 'FAILFAST'))))"
        if operation == "delete":
            for table, key in (("bronze_expenses", "id"), ("silver_expenses", "expense_id")):
                self.execute(f"MERGE INTO {self.prefix}.`{table}` AS target USING {source} AS source "
                             f"ON target.{key} = source.id WHEN MATCHED THEN DELETE", parameters)
            return
        for table, key, date_column, date_expression, extra in (
            ("bronze_expenses", "id", "transaction_date", "transaction_date",
             ", current_timestamp() AS ingestion_timestamp, 'RAW' AS data_quality_status"),
            ("silver_expenses", "expense_id", "transaction_timestamp", "CAST(transaction_date AS TIMESTAMP)", ""),
        ):
            columns = [key, "amount", "merchant", "category", "source", "reason", date_column]
            if extra:
                columns += ["ingestion_timestamp", "data_quality_status"]
            updates = ", ".join(f"target.{col} = source.{col}" for col in columns if col != key)
            self.execute(f"""MERGE INTO {self.prefix}.`{table}` AS target
                USING (SELECT id AS {key}, amount, merchant, category, source, reason,
                    {date_expression} AS {date_column}{extra} FROM {source} AS batch) AS source
                ON target.{key} = source.{key}
                WHEN MATCHED THEN UPDATE SET {updates}
                WHEN NOT MATCHED THEN INSERT ({', '.join(columns)})
                VALUES ({', '.join('source.' + col for col in columns)})""", parameters)
