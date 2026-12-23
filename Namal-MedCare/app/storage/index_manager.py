from datetime import date, datetime
from typing import Any, Dict, List, Optional

from app.dsa import (
    AVLTree,
    DoublyLinkedList,
    HashTable,
    MinHeap,
    Queue,
    Stack,
    Trie,
)
from app.storage.file_store import FileStore


class IndexManager:
    """In-memory data-structure index synchronized with file storage."""

    def __init__(self, store: FileStore):
        self.store = store

        # Hash tables for O(1) exact lookups
        self.users_by_username = HashTable()
        self.users_by_id = HashTable()
        self.patients_by_id = HashTable()
        self.patients_by_reg = HashTable()
        self.patients_by_blood_group = HashTable()
        self.visits_by_id = HashTable()
        self.inventory_by_id = HashTable()
        self.sessions = HashTable()

        # Tries for instant prefix search
        self.patient_trie = Trie()
        self.medicine_trie = Trie()

        # AVL trees for sorted date range queries
        self.visits_by_date = AVLTree()
        self.medicines_by_expiry = AVLTree()

        # Doubly linked lists for per-patient visit history and stock ledger
        self.patient_visit_lists = HashTable()
        self.stock_ledger = DoublyLinkedList()

        # Stack for recent audit entries & Queue for sync jobs
        self.recent_audit_stack = Stack(max_size=250)
        self.sync_queue = Queue()

        self.rebuild_all()

    def rebuild_all(self) -> None:
        self.users_by_username.clear()
        self.users_by_id.clear()
        self.patients_by_id.clear()
        self.patients_by_reg.clear()
        self.patients_by_blood_group.clear()
        self.visits_by_id.clear()
        self.inventory_by_id.clear()
        self.patient_trie.clear()
        self.medicine_trie.clear()
        self.visits_by_date.clear()
        self.medicines_by_expiry.clear()
        self.patient_visit_lists.clear()
        self.stock_ledger.clear()
        self.recent_audit_stack.clear()

        for u in self.store.read_collection("users"):
            self.users_by_id.put(u["id"], u)
            self.users_by_username.put(u["username"].lower(), u)

        for p in self.store.read_collection("patients"):
            self._index_patient(p)

        for v in self.store.read_collection("visits"):
            self._index_visit(v)

        for m in self.store.read_collection("inventory"):
            self._index_medicine(m)

        for mv in self.store.read_collection("stock_movements"):
            self.stock_ledger.append(mv)

        for a in self.store.read_collection("audit_log"):
            self.recent_audit_stack.push(a)

    def _index_patient(self, p: Dict[str, Any]) -> None:
        pid = p["id"]
        self.patients_by_id.put(pid, p)
        self.patients_by_reg.put(p["reg_no"].strip().lower(), pid)
        bg = p.get("blood_group", "")
        if bg:
            bucket = self.patients_by_blood_group.get(bg)
            if bucket is None:
                bucket = []
                self.patients_by_blood_group.put(bg, bucket)
            if pid not in bucket:
                bucket.append(pid)
        self.patient_trie.insert(p.get("full_name", ""), pid)
        self.patient_trie.insert(p.get("reg_no", ""), pid)

    def _index_visit(self, v: Dict[str, Any]) -> None:
        vid = v["id"]
        self.visits_by_id.put(vid, v)
        vdate = v.get("visit_date", "")[:10]
        if vdate:
            self.visits_by_date.insert(vdate, vid)
        pid = v["patient_id"]
        dll = self.patient_visit_lists.get(pid)
        if dll is None:
            dll = DoublyLinkedList()
            self.patient_visit_lists.put(pid, dll)
        dll.append(v)

    def _index_medicine(self, m: Dict[str, Any]) -> None:
        mid = m["id"]
        self.inventory_by_id.put(mid, m)
        self.medicine_trie.insert(m.get("name", ""), mid)
        self.medicine_trie.insert(m.get("batch_number", ""), mid)
        exp = m.get("expiry_date", "")[:10]
        if exp:
            self.medicines_by_expiry.insert(exp, mid)

    def build_low_stock_heap(self) -> MinHeap:
        heap = MinHeap()
        for m in self.inventory_by_id.values():
            qty = m.get("quantity", 0)
            min_lvl = max(1, m.get("minimum_stock_level", 1))
            if qty <= m.get("minimum_stock_level", 0):
                ratio = qty / min_lvl
                heap.push((ratio, qty, m["name"]), m)
        return heap

    def build_expiry_heap(self, warning_days: int = 30) -> MinHeap:
        heap = MinHeap()
        today = date.today()
        for m in self.inventory_by_id.values():
            exp_str = m.get("expiry_date", "")[:10]
            try:
                exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
            except ValueError:
                continue
            days_left = (exp_date - today).days
            if days_left <= warning_days:
                heap.push((days_left, m["name"]), {**m, "days_left": days_left})
        return heap
