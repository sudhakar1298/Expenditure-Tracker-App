"""Databricks-backed persistence for the stateless Render API."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.databricks_config import databricks_settings
from app.services.databricks_sync import DatabricksWriter


class DatabricksStore:
    def __init__(self, writer: DatabricksWriter | None = None):
        self._writer = writer

    @property
    def writer(self) -> DatabricksWriter:
        if self._writer is None:
            self._writer = DatabricksWriter()
        return self._writer

    @property
    def prefix(self) -> str:
        return self.writer.prefix

    def execute(self, sql: str, parameters: list[dict[str, str]] | None = None) -> dict:
        return self.writer.execute(sql, parameters)

    def rows(self, sql: str, parameters: list[dict[str, str]] | None = None) -> list[list[Any]]:
        return self.execute(sql, parameters).get("result", {}).get("data_array", [])

    @staticmethod
    def params(**values: Any) -> list[dict[str, Any]]:
        return [{"name": name, "value": json.dumps(value) if isinstance(value, (dict, list)) else (None if value is None else str(value)), "type": "STRING"}
                for name, value in values.items()]

    def setup(self) -> None:
        self.execute(f"CREATE SCHEMA IF NOT EXISTS {self.prefix}")
        tables = {
            "app_expenses": "id STRING, user_id STRING, transaction_id STRING, amount DOUBLE, currency STRING, merchant STRING, category STRING, reason STRING, bank STRING, source STRING, raw_message STRING, is_pending BOOLEAN, transaction_date TIMESTAMP, created_at TIMESTAMP, updated_at TIMESTAMP",
            "app_device_credentials": "device_id STRING, public_key_der STRING, label STRING, created_at TIMESTAMP, last_seen_at TIMESTAMP",
            "app_device_nonces": "id STRING, device_id STRING, nonce STRING, created_at TIMESTAMP",
        }
        for name, schema in tables.items():
            self.execute(f"CREATE TABLE IF NOT EXISTS {self.prefix}.`{name}` ({schema}) USING DELTA")

    def healthcheck(self) -> None:
        self.execute("SELECT 1")

    def _expense_from_row(self, row: list[Any]) -> dict[str, Any]:
        keys = ("id", "user_id", "transaction_id", "amount", "currency", "merchant", "category", "reason", "bank", "source", "raw_message", "is_pending", "transaction_date", "created_at", "updated_at")
        result = dict(zip(keys, row))
        for key in ("transaction_date", "created_at", "updated_at"):
            if result.get(key) and isinstance(result[key], str):
                result[key] = datetime.fromisoformat(result[key].replace("Z", "+00:00"))
        result["amount"] = float(result["amount"])
        result["is_pending"] = str(result["is_pending"]).lower() == "true"
        return result

    def get_expense(self, expense_id: str) -> dict[str, Any] | None:
        rows = self.rows(f"SELECT id,user_id,transaction_id,amount,currency,merchant,category,reason,bank,source,raw_message,is_pending,transaction_date,created_at,updated_at FROM {self.prefix}.`app_expenses` WHERE id = :id LIMIT 1", self.params(id=expense_id))
        return self._expense_from_row(rows[0]) if rows else None

    def get_by_transaction_id(self, transaction_id: str) -> dict[str, Any] | None:
        rows = self.rows(f"SELECT id,user_id,transaction_id,amount,currency,merchant,category,reason,bank,source,raw_message,is_pending,transaction_date,created_at,updated_at FROM {self.prefix}.`app_expenses` WHERE transaction_id = :transaction_id LIMIT 1", self.params(transaction_id=transaction_id))
        return self._expense_from_row(rows[0]) if rows else None

    def list_expenses(self, skip: int = 0, limit: int = 100, category: str | None = None, source: str | None = None) -> list[dict[str, Any]]:
        filters, values = [], {}
        if category: filters.append("category = :category"); values["category"] = category
        if source: filters.append("source = :source"); values["source"] = source
        where = " WHERE " + " AND ".join(filters) if filters else ""
        values.update(skip=skip, limit=limit)
        sql = f"SELECT id,user_id,transaction_id,amount,currency,merchant,category,reason,bank,source,raw_message,is_pending,transaction_date,created_at,updated_at FROM {self.prefix}.`app_expenses`{where} ORDER BY transaction_date DESC,id OFFSET CAST(:skip AS INT) LIMIT CAST(:limit AS INT)"
        return [self._expense_from_row(row) for row in self.rows(sql, self.params(**values))]

    def save_expense(self, data: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        data = {**data, "id": data.get("id") or str(uuid.uuid4()), "created_at": data.get("created_at") or now, "updated_at": now}
        columns = ("id", "user_id", "transaction_id", "amount", "currency", "merchant", "category", "reason", "bank", "source", "raw_message", "is_pending", "transaction_date", "created_at", "updated_at")
        params = self.params(**{key: data.get(key) for key in columns})
        select = ", ".join(f"CAST(:{key} AS {'DOUBLE' if key == 'amount' else 'BOOLEAN' if key == 'is_pending' else 'TIMESTAMP' if key.endswith('_at') or key == 'transaction_date' else 'STRING'}) AS {key}" for key in columns)
        updates = ", ".join(f"target.{key}=source.{key}" for key in columns if key not in ("id", "created_at"))
        self.execute(f"MERGE INTO {self.prefix}.`app_expenses` target USING (SELECT {select}) source ON target.id=source.id WHEN MATCHED THEN UPDATE SET {updates} WHEN NOT MATCHED THEN INSERT ({', '.join(columns)}) VALUES ({', '.join('source.' + key for key in columns)})", params)
        if not data["is_pending"]:
            reporting_row = {key: data.get(key) for key in ("id", "amount", "merchant", "category", "source", "reason", "transaction_date")}
            reporting_row["transaction_date"] = reporting_row["transaction_date"].isoformat() if isinstance(reporting_row["transaction_date"], datetime) else reporting_row["transaction_date"]
            self.writer.write_batch([reporting_row])
        return self.get_expense(data["id"]) or data

    def delete_expense(self, expense: dict[str, Any]) -> None:
        self.execute(f"DELETE FROM {self.prefix}.`app_expenses` WHERE id=:id", self.params(id=expense["id"]))
        if not expense["is_pending"]:
            reporting_row = {key: expense.get(key) for key in ("id", "amount", "merchant", "category", "source", "reason", "transaction_date")}
            reporting_row["transaction_date"] = reporting_row["transaction_date"].isoformat() if isinstance(reporting_row["transaction_date"], datetime) else reporting_row["transaction_date"]
            self.writer.write_batch([reporting_row], "delete")

    def clear_pending(self) -> None:
        self.execute(f"DELETE FROM {self.prefix}.`app_expenses` WHERE is_pending = true")

    def analytics(self, start_date: datetime) -> tuple[float, int, list[dict[str, Any]]]:
        rows = self.rows(f"SELECT COALESCE(SUM(amount),0),COUNT(*) FROM {self.prefix}.`app_expenses` WHERE is_pending=false AND transaction_date>=CAST(:start AS TIMESTAMP)", self.params(start=start_date.isoformat()))
        categories = self.rows(f"SELECT category,COALESCE(SUM(amount),0),COUNT(*) FROM {self.prefix}.`app_expenses` WHERE is_pending=false AND transaction_date>=CAST(:start AS TIMESTAMP) GROUP BY category", self.params(start=start_date.isoformat()))
        return float(rows[0][0]), int(rows[0][1]), [{"category": row[0] or "Others", "total_amount": float(row[1]), "count": int(row[2])} for row in categories]

    def pair_device(self, device_id: str, public_key_der: str, label: str) -> dict[str, Any] | None:
        rows = self.rows(f"SELECT device_id,public_key_der,label FROM {self.prefix}.`app_device_credentials` LIMIT 1")
        if rows:
            if rows[0][0] == device_id and rows[0][1] == public_key_der: return {"device_id": rows[0][0], "label": rows[0][2]}
            return None
        params = self.params(device_id=device_id, public_key_der=public_key_der, label=label, now=datetime.now(timezone.utc).isoformat())
        self.execute(f"INSERT INTO {self.prefix}.`app_device_credentials` VALUES (:device_id,:public_key_der,:label,CAST(:now AS TIMESTAMP),CAST(:now AS TIMESTAMP))", params)
        return {"device_id": device_id, "label": label}

    def get_device(self, device_id: str) -> dict[str, Any] | None:
        rows = self.rows(f"SELECT device_id,public_key_der,label FROM {self.prefix}.`app_device_credentials` WHERE device_id=:device_id LIMIT 1", self.params(device_id=device_id))
        return dict(zip(("device_id", "public_key_der", "label"), rows[0])) if rows else None

    def consume_nonce(self, device_id: str, nonce: str) -> bool:
        exists = self.rows(f"SELECT id FROM {self.prefix}.`app_device_nonces` WHERE device_id=:device_id AND nonce=:nonce LIMIT 1", self.params(device_id=device_id, nonce=nonce))
        if exists: return False
        now = datetime.now(timezone.utc).isoformat()
        self.execute(f"INSERT INTO {self.prefix}.`app_device_nonces` VALUES (:id,:device_id,:nonce,CAST(:now AS TIMESTAMP))", self.params(id=str(uuid.uuid4()), device_id=device_id, nonce=nonce, now=now))
        self.execute(f"DELETE FROM {self.prefix}.`app_device_nonces` WHERE created_at < current_timestamp() - INTERVAL 10 MINUTES")
        return True


databricks_store = DatabricksStore()


def get_store() -> DatabricksStore:
    return databricks_store
