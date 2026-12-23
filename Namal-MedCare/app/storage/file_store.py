import base64
import hashlib
import json
import os
import secrets
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from cryptography.fernet import Fernet


def hash_password(password: str, salt: Optional[str] = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"{salt}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, b64_dk = stored_hash.split("$", 1)
        expected = hash_password(password, salt)
        return secrets.compare_digest(expected, stored_hash)
    except Exception:
        return False


DEFAULT_CONFIG: Dict[str, Any] = {
    "medicine_forms": ["Tablet", "Capsule", "Syrup", "Injection", "Ointment", "Drops", "Inhaler"],
    "patient_categories": ["Student", "Faculty", "Staff"],
    "referral_destinations": [
        "DHQ Hospital Mianwali",
        "Namal Wellness Centre",
        "District Emergency Rescue 1122",
        "External Specialist Clinic",
    ],
    "expiry_warning_days": 30,
    "reg_no_pattern": r"^[A-Za-z0-9\-/]{3,32}$",
    "emp_id_pattern": r"^[A-Za-z0-9\-/]{3,32}$",
    "assistant_can_record_visit": True,
    "last_backup_at": None,
}


def _default_users() -> List[Dict[str, Any]]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        {
            "id": "usr_admin_01",
            "username": "admin",
            "full_name": "System Administrator",
            "role": "admin",
            "password_hash": hash_password("Admin@2026"),
            "active": True,
            "failed_attempts": 0,
            "locked_until": None,
            "created_at": now,
            "updated_at": now,
        },
        {
            "id": "usr_doc_01",
            "username": "doctor",
            "full_name": "Dr. Rabia Zafar",
            "role": "doctor",
            "password_hash": hash_password("Doctor@2026"),
            "active": True,
            "failed_attempts": 0,
            "locked_until": None,
            "created_at": now,
            "updated_at": now,
        },
        {
            "id": "usr_asst_01",
            "username": "assistant",
            "full_name": "Medical Unit Assistant",
            "role": "assistant",
            "password_hash": hash_password("Assist@2026"),
            "active": True,
            "failed_attempts": 0,
            "locked_until": None,
            "created_at": now,
            "updated_at": now,
        },
    ]


class FileStore:
    """Thread-safe, atomic JSON file persistence with encrypted sensitive fields and backups."""

    COLLECTION_FILES = {
        "patients": "patients.json",
        "visits": "visits.json",
        "inventory": "inventory.json",
        "stock_movements": "stock_movements.json",
        "audit_log": "audit_log.json",
        "sync_log": "sync_log.json",
        "users": "users.json",
    }

    def __init__(self, base_dir: Optional[Path] = None):
        if base_dir is None:
            base_dir = Path(__file__).resolve().parents[2]
        self.base_dir = Path(base_dir)
        self.data_dir = self.base_dir / "data"
        self.backup_dir = self.base_dir / "backups"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._fernet = self._load_or_create_key()
        self._ensure_initialized()

    def _load_or_create_key(self) -> Fernet:
        key_path = self.data_dir / ".nmc.key"
        if key_path.exists():
            key = key_path.read_bytes().strip()
        else:
            key = Fernet.generate_key()
            key_path.write_bytes(key)
        return Fernet(key)

    def encrypt_value(self, plaintext: str) -> str:
        if not plaintext:
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt_value(self, token: str) -> str:
        if not token:
            return ""
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except Exception:
            return token

    def _atomic_write_json(self, path: Path, payload: Any) -> None:
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)

    def _ensure_initialized(self) -> None:
        with self._lock:
            for name, filename in self.COLLECTION_FILES.items():
                p = self.data_dir / filename
                if not p.exists():
                    if name == "users":
                        self._atomic_write_json(p, _default_users())
                    else:
                        self._atomic_write_json(p, [])
            cfg_path = self.data_dir / "config.json"
            if not cfg_path.exists():
                self._atomic_write_json(cfg_path, DEFAULT_CONFIG)

    def read_collection(self, name: str) -> List[Dict[str, Any]]:
        with self._lock:
            path = self.data_dir / self.COLLECTION_FILES[name]
            if not path.exists():
                return []
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)

    def write_collection(self, name: str, records: List[Dict[str, Any]]) -> None:
        with self._lock:
            path = self.data_dir / self.COLLECTION_FILES[name]
            self._atomic_write_json(path, records)

    def read_config(self) -> Dict[str, Any]:
        with self._lock:
            path = self.data_dir / "config.json"
            if not path.exists():
                return dict(DEFAULT_CONFIG)
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = dict(DEFAULT_CONFIG)
            merged.update(data)
            return merged

    def write_config(self, cfg: Dict[str, Any]) -> None:
        with self._lock:
            path = self.data_dir / "config.json"
            self._atomic_write_json(path, cfg)

    def create_backup(self, label: str = "manual") -> Dict[str, Any]:
        with self._lock:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            filename = f"nmc_backup_{ts}_{label}.zip"
            backup_path = self.backup_dir / filename
            with zipfile.ZipFile(backup_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for p in sorted(self.data_dir.iterdir()):
                    if p.is_file() and not p.name.endswith(".tmp"):
                        zf.write(p, arcname=p.name)
            cfg = self.read_config()
            cfg["last_backup_at"] = datetime.now(timezone.utc).isoformat()
            self.write_config(cfg)
            return {
                "filename": filename,
                "size_bytes": backup_path.stat().st_size,
                "created_at": cfg["last_backup_at"],
            }

    def list_backups(self) -> List[Dict[str, Any]]:
        with self._lock:
            items = []
            for p in sorted(self.backup_dir.glob("*.zip"), reverse=True):
                st = p.stat()
                items.append(
                    {
                        "filename": p.name,
                        "size_bytes": st.st_size,
                        "created_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                    }
                )
            return items

    def restore_backup(self, filename: str) -> None:
        with self._lock:
            safe_name = os.path.basename(filename)
            backup_path = self.backup_dir / safe_name
            if not backup_path.exists():
                raise FileNotFoundError("Backup archive not found.")
            with zipfile.ZipFile(backup_path, "r") as zf:
                for member in zf.namelist():
                    if "/" in member or "\\" in member or member.startswith(".") and member != ".nmc.key":
                        continue
                    target = self.data_dir / member
                    data = zf.read(member)
                    tmp = target.with_suffix(target.suffix + ".tmp")
                    tmp.write_bytes(data)
                    os.replace(tmp, target)
            self._fernet = self._load_or_create_key()
