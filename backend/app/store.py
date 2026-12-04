"""Metadata store (Firestore). Falls back to memory if no credentials are set.
Failures here must never break calendar operations."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from .config import env

log = logging.getLogger("store")


class MetadataStore:
    def __init__(self) -> None:
        self.db = None
        self.memory: list[tuple[str, dict]] = []
        creds_json = env("FIREBASE_CREDENTIALS_JSON")
        if creds_json:
            try:
                import firebase_admin
                from firebase_admin import credentials, firestore

                if not firebase_admin._apps:
                    firebase_admin.initialize_app(credentials.Certificate(json.loads(creds_json)))
                self.db = firestore.client()
            except Exception:
                log.exception("Firestore init failed; using in-memory store")

    def _write(self, collection: str, doc_id: str | None, data: dict) -> None:
        data = {**data, "ts": datetime.now(timezone.utc).isoformat()}
        try:
            if self.db is None:
                self.memory.append((collection, data))
            elif doc_id:
                self.db.collection(collection).document(doc_id).set(data, merge=True)
            else:
                self.db.collection(collection).add(data)
        except Exception:
            log.exception("metadata write failed")

    def record_event(self, event_id: str, action: str, user: str, title: str = "", start: str = "", end: str = "") -> None:
        self._write("events", event_id, {"action": action, "user": user, "title": title, "start": start, "end": end})

    def record_conflict(self, user: str, attempted: dict, conflicting: list[dict]) -> None:
        self._write("conflict_logs", None, {"user": user, "attempted": attempted, "conflicting": conflicting})
