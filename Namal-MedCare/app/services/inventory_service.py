import secrets
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.audit_service import AuditService
from app.storage.file_store import FileStore
from app.storage.index_manager import IndexManager


class InventoryService:
    """Dispensary medicine inventory, stock movements, and low-stock/expiry alerts."""

    def __init__(self, store: FileStore, idx: IndexManager, audit: AuditService):
        self.store = store
        self.idx = idx
        self.audit = audit

    def _compute_status(self, item: Dict[str, Any], warning_days: int) -> Dict[str, Any]:
        qty = item.get("quantity", 0)
        min_lvl = item.get("minimum_stock_level", 0)
        exp_str = item.get("expiry_date", "")[:10]
        today = date.today()
        expiry_status = "Normal"
        days_left: Optional[int] = None
        try:
            exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
            days_left = (exp_date - today).days
            if days_left < 0:
                expiry_status = "Expired"
            elif days_left <= warning_days:
                expiry_status = "Near Expiry"
        except ValueError:
            pass

        low_stock = qty <= min_lvl
        if expiry_status == "Expired":
            overall = "Expired"
        elif low_stock and expiry_status == "Near Expiry":
            overall = "Low & Near Expiry"
        elif low_stock:
            overall = "Low Stock"
        elif expiry_status == "Near Expiry":
            overall = "Near Expiry"
        else:
            overall = "Normal"

        return {
            **item,
            "days_left": days_left,
            "low_stock": low_stock,
            "expiry_status": expiry_status,
            "stock_status": overall,
        }

    def list_medicines(
        self, query: str = "", status_filter: str = ""
    ) -> List[Dict[str, Any]]:
        cfg = self.store.read_config()
        warning_days = int(cfg.get("expiry_warning_days", 30))

        q = (query or "").strip()
        if q:
            matched_ids = set(self.idx.medicine_trie.search_prefix(q, limit=250))
            items = [
                self.idx.inventory_by_id.get(mid)
                for mid in matched_ids
                if self.idx.inventory_by_id.get(mid) is not None
            ]
            # Fallback substring match if prefix didn't catch middle-of-word
            if not items:
                ql = q.lower()
                items = [
                    m
                    for m in self.idx.inventory_by_id.values()
                    if ql in m.get("name", "").lower()
                    or ql in m.get("batch_number", "").lower()
                ]
        else:
            items = self.idx.inventory_by_id.values()

        enriched = [self._compute_status(m, warning_days) for m in items]
        if status_filter and status_filter != "All":
            enriched = [e for e in enriched if e["stock_status"] == status_filter]
        enriched.sort(key=lambda x: (x["name"].lower(), x.get("expiry_date", "")))
        return enriched

    def add_medicine(
        self,
        actor: Dict[str, Any],
        name: str,
        batch_number: str,
        quantity: int,
        expiry_date: str,
        minimum_stock_level: int,
        form: str = "Tablet",
    ) -> Dict[str, Any]:
        med_name = (name or "").strip()
        batch = (batch_number or "").strip()
        if not med_name:
            raise ValueError("Medicine name is required.")
        if not batch:
            raise ValueError("Batch number is required.")
        if quantity is None or int(quantity) < 0:
            raise ValueError("Available quantity must be 0 or greater.")
        if minimum_stock_level is None or int(minimum_stock_level) < 0:
            raise ValueError("Minimum stock level must be 0 or greater.")
        try:
            datetime.strptime((expiry_date or "").strip()[:10], "%Y-%m-%d")
        except ValueError:
            raise ValueError("Expiry date must be in YYYY-MM-DD format.")

        now = datetime.now(timezone.utc).isoformat()
        med = {
            "id": f"med_{secrets.token_hex(5)}",
            "name": med_name,
            "form": (form or "Tablet").strip(),
            "batch_number": batch,
            "quantity": int(quantity),
            "expiry_date": expiry_date.strip()[:10],
            "minimum_stock_level": int(minimum_stock_level),
            "created_at": now,
            "updated_at": now,
        }
        items = self.store.read_collection("inventory")
        items.append(med)
        self.store.write_collection("inventory", items)
        self.idx._index_medicine(med)

        self._record_movement(
            med_id=med["id"],
            med_name=med["name"],
            batch_number=med["batch_number"],
            movement_type="Received",
            quantity_delta=med["quantity"],
            actor_username=actor["username"],
            note="Initial stock added.",
        )

        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="MEDICINE_ADDED",
            entity_type="inventory",
            entity_id=med["id"],
            details=f"Added {med_name} (Batch {batch}, Qty {med['quantity']}).",
            after=med,
        )
        cfg = self.store.read_config()
        return self._compute_status(med, int(cfg.get("expiry_warning_days", 30)))

    def update_medicine(
        self,
        actor: Dict[str, Any],
        med_id: str,
        name: Optional[str] = None,
        batch_number: Optional[str] = None,
        quantity: Optional[int] = None,
        expiry_date: Optional[str] = None,
        minimum_stock_level: Optional[int] = None,
        form: Optional[str] = None,
    ) -> Dict[str, Any]:
        items = self.store.read_collection("inventory")
        target = next((m for m in items if m["id"] == med_id), None)
        if target is None:
            raise ValueError("Medicine record not found.")

        before = dict(target)
        if name is not None:
            if not name.strip():
                raise ValueError("Medicine name cannot be empty.")
            target["name"] = name.strip()
        if batch_number is not None:
            if not batch_number.strip():
                raise ValueError("Batch number cannot be empty.")
            target["batch_number"] = batch_number.strip()
        if form is not None and form.strip():
            target["form"] = form.strip()
        if expiry_date is not None:
            try:
                datetime.strptime(expiry_date.strip()[:10], "%Y-%m-%d")
            except ValueError:
                raise ValueError("Expiry date must be in YYYY-MM-DD format.")
            target["expiry_date"] = expiry_date.strip()[:10]
        if minimum_stock_level is not None:
            if int(minimum_stock_level) < 0:
                raise ValueError("Minimum stock level must be 0 or greater.")
            target["minimum_stock_level"] = int(minimum_stock_level)

        qty_delta = 0
        if quantity is not None:
            new_qty = int(quantity)
            if new_qty < 0:
                raise ValueError("Available quantity cannot be negative.")
            qty_delta = new_qty - target["quantity"]
            target["quantity"] = new_qty

        target["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.write_collection("inventory", items)
        self.idx.rebuild_all()

        if qty_delta != 0:
            self._record_movement(
                med_id=target["id"],
                med_name=target["name"],
                batch_number=target["batch_number"],
                movement_type="Adjusted",
                quantity_delta=qty_delta,
                actor_username=actor["username"],
                note="Manual stock adjustment.",
            )

        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="MEDICINE_UPDATED",
            entity_type="inventory",
            entity_id=target["id"],
            details=f"Updated {target['name']} (Batch {target['batch_number']}).",
            before=before,
            after=target,
        )
        cfg = self.store.read_config()
        return self._compute_status(target, int(cfg.get("expiry_warning_days", 30)))

    def issue_stock(
        self,
        actor: Dict[str, Any],
        med_id: str,
        qty_to_issue: int,
        visit_id: str,
    ) -> Dict[str, Any]:
        if qty_to_issue <= 0:
            raise ValueError("Issued quantity must be greater than zero.")
        items = self.store.read_collection("inventory")
        target = next((m for m in items if m["id"] == med_id), None)
        if target is None:
            raise ValueError("Selected medicine was not found in inventory.")

        exp_str = target.get("expiry_date", "")[:10]
        try:
            exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
            if exp_date < date.today():
                raise ValueError(
                    f"Cannot issue '{target['name']}' (Batch {target['batch_number']}): this batch expired on {exp_str}."
                )
        except ValueError as ve:
            if "Cannot issue" in str(ve):
                raise

        if qty_to_issue > target["quantity"]:
            raise ValueError(
                f"Insufficient stock for '{target['name']}': requested {qty_to_issue}, available {target['quantity']}."
            )

        before = dict(target)
        target["quantity"] -= qty_to_issue
        target["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.write_collection("inventory", items)
        self.idx.rebuild_all()

        self._record_movement(
            med_id=target["id"],
            med_name=target["name"],
            batch_number=target["batch_number"],
            movement_type="Issued",
            quantity_delta=-qty_to_issue,
            actor_username=actor["username"],
            note=f"Issued for visit {visit_id}.",
        )
        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="MEDICINE_ISSUED",
            entity_type="inventory",
            entity_id=target["id"],
            details=f"Issued {qty_to_issue} of {target['name']} for visit {visit_id}.",
            before={"quantity": before["quantity"]},
            after={"quantity": target["quantity"]},
        )
        return target

    def _record_movement(
        self,
        med_id: str,
        med_name: str,
        batch_number: str,
        movement_type: str,
        quantity_delta: int,
        actor_username: str,
        note: str = "",
    ) -> None:
        mv = {
            "id": f"mov_{secrets.token_hex(5)}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "medicine_id": med_id,
            "medicine_name": med_name,
            "batch_number": batch_number,
            "movement_type": movement_type,
            "quantity_delta": quantity_delta,
            "actor_username": actor_username,
            "note": note,
        }
        movements = self.store.read_collection("stock_movements")
        movements.append(mv)
        self.store.write_collection("stock_movements", movements)
        self.idx.stock_ledger.append(mv)

    def get_alerts(self) -> Dict[str, Any]:
        cfg = self.store.read_config()
        warning_days = int(cfg.get("expiry_warning_days", 30))

        low_heap = self.idx.build_low_stock_heap()
        low_stock = []
        while len(low_heap) > 0:
            _, item = low_heap.pop()
            low_stock.append(self._compute_status(item, warning_days))

        exp_heap = self.idx.build_expiry_heap(warning_days=warning_days)
        expiring = []
        while len(exp_heap) > 0:
            _, item = exp_heap.pop()
            expiring.append(self._compute_status(item, warning_days))

        return {
            "low_stock": low_stock,
            "expiring_or_expired": expiring,
            "warning_days": warning_days,
        }

    def get_movements(self, limit: int = 100) -> List[Dict[str, Any]]:
        all_moves = self.idx.stock_ledger.to_list(reverse=True)
        return all_moves[:limit]
