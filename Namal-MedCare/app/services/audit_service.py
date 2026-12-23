import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.storage.file_store import FileStore
from app.storage.index_manager import IndexManager


class AuditService:
    """Immutable audit trail service."""

    def __init__(self, store: FileStore, idx: IndexManager):
        self.store = store
        self.idx = idx

    def log(
        self,
        *,
        actor_id: str,
        actor_username: str,
        actor_role: str,
        action: str,
        entity_type: str,
        entity_id: str,
        details: str = "",
        before: Optional[Dict[str, Any]] = None,
        after: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        entry = {
            "id": f"aud_{secrets.token_hex(6)}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor_id": actor_id,
            "actor_username": actor_username,
            "actor_role": actor_role,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "details": details,
            "before": before,
            "after": after,
        }
        records = self.store.read_collection("audit_log")
        records.append(entry)
        self.store.write_collection("audit_log", records)
        self.idx.recent_audit_stack.push(entry)
        return entry

    def query(
        self,
        username: Optional[str] = None,
        entity_type: Optional[str] = None,
        action: Optional[str] = None,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        records = self.store.read_collection("audit_log")
        filtered = []
        for r in reversed(records):
            if username and username.lower() not in r.get("actor_username", "").lower():
                continue
            if entity_type and r.get("entity_type") != entity_type:
                continue
            if action and action.lower() not in r.get("action", "").lower():
                continue
            filtered.append(r)
            if len(filtered) >= limit:
                break
        return filtered
