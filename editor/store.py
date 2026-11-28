"""In-memory job records. Each update replaces the record."""

from __future__ import annotations

import threading
import uuid
from typing import Any


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(self, fields: dict[str, Any]) -> dict[str, Any]:
        job = {"id": uuid.uuid4().hex[:12], "status": "queued", **fields}
        with self._lock:
            self._jobs = {**self._jobs, job["id"]: job}
        return job

    def update(self, job_id: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            current = self._jobs[job_id]
            replacement = {**current, **fields}
            self._jobs = {**self._jobs, job_id: replacement}
            return replacement

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def busy(self) -> bool:
        with self._lock:
            return any(job.get("status") in {"queued", "running"} for job in self._jobs.values())

    def recent(self, limit: int = 8) -> list[dict[str, Any]]:
        with self._lock:
            jobs = list(self._jobs.values())
        return [dict(job) for job in jobs[-limit:]]
