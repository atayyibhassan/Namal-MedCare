import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.services.audit_service import AuditService
from app.storage.file_store import FileStore, hash_password, verify_password
from app.storage.index_manager import IndexManager

INACTIVITY_TIMEOUT_MINUTES = 10
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
VALID_ROLES = {"doctor", "assistant", "admin"}


def validate_password_policy(password: str) -> Optional[str]:
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password):
        return "Password must contain at least one letter."
    if not re.search(r"[0-9]", password):
        return "Password must contain at least one digit."
    return None


class AuthService:
    """Authentication, session management, lockout, and role-based user administration."""

    def __init__(self, store: FileStore, idx: IndexManager, audit: AuditService):
        self.store = store
        self.idx = idx
        self.audit = audit

    def login(self, username: str, password: str) -> Dict[str, Any]:
        uname = (username or "").strip().lower()
        users = self.store.read_collection("users")
        target = next((u for u in users if u["username"].lower() == uname), None)

        if target is None:
            self.audit.log(
                actor_id="anonymous",
                actor_username=uname or "unknown",
                actor_role="none",
                action="LOGIN_FAILED",
                entity_type="auth",
                entity_id=uname or "unknown",
                details="Invalid username or password.",
            )
            raise ValueError("Invalid username or password.")

        if not target.get("active", True):
            self.audit.log(
                actor_id=target["id"],
                actor_username=target["username"],
                actor_role=target["role"],
                action="LOGIN_DENIED",
                entity_type="auth",
                entity_id=target["id"],
                details="Account is deactivated.",
            )
            raise ValueError("This account has been deactivated. Contact the Administrator.")

        now = datetime.now(timezone.utc)
        locked_until = target.get("locked_until")
        if locked_until:
            lock_dt = datetime.fromisoformat(locked_until)
            if now < lock_dt:
                mins_left = max(1, int((lock_dt - now).total_seconds() // 60) + 1)
                raise ValueError(f"Account is temporarily locked. Try again in {mins_left} minute(s).")
            else:
                target["locked_until"] = None
                target["failed_attempts"] = 0

        if not verify_password(password or "", target["password_hash"]):
            attempts = target.get("failed_attempts", 0) + 1
            target["failed_attempts"] = attempts
            if attempts >= MAX_FAILED_ATTEMPTS:
                target["locked_until"] = (now + timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
            self.store.write_collection("users", users)
            self.idx.rebuild_all()
            self.audit.log(
                actor_id=target["id"],
                actor_username=target["username"],
                actor_role=target["role"],
                action="LOGIN_FAILED",
                entity_type="auth",
                entity_id=target["id"],
                details=f"Failed login attempt {attempts} of {MAX_FAILED_ATTEMPTS}.",
            )
            if attempts >= MAX_FAILED_ATTEMPTS:
                raise ValueError("Too many failed attempts. Account locked for 15 minutes.")
            raise ValueError("Invalid username or password.")

        # Successful login
        target["failed_attempts"] = 0
        target["locked_until"] = None
        target["last_login_at"] = now.isoformat()
        self.store.write_collection("users", users)
        self.idx.users_by_id.put(target["id"], target)
        self.idx.users_by_username.put(target["username"].lower(), target)

        token = secrets.token_urlsafe(32)
        session = {
            "token": token,
            "user_id": target["id"],
            "username": target["username"],
            "full_name": target["full_name"],
            "role": target["role"],
            "last_activity": now.isoformat(),
        }
        self.idx.sessions.put(token, session)

        self.audit.log(
            actor_id=target["id"],
            actor_username=target["username"],
            actor_role=target["role"],
            action="LOGIN_SUCCESS",
            entity_type="auth",
            entity_id=target["id"],
            details="User signed in.",
        )
        return session

    def get_session(self, token: Optional[str]) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        sess = self.idx.sessions.get(token)
        if not sess:
            return None
        now = datetime.now(timezone.utc)
        last_act = datetime.fromisoformat(sess["last_activity"])
        if now - last_act > timedelta(minutes=INACTIVITY_TIMEOUT_MINUTES):
            self.idx.sessions.remove(token)
            return None
        user = self.idx.users_by_id.get(sess["user_id"])
        if not user or not user.get("active", True):
            self.idx.sessions.remove(token)
            return None
        sess["last_activity"] = now.isoformat()
        return sess

    def logout(self, token: Optional[str]) -> None:
        if not token:
            return
        sess = self.idx.sessions.get(token)
        if sess:
            self.audit.log(
                actor_id=sess["user_id"],
                actor_username=sess["username"],
                actor_role=sess["role"],
                action="LOGOUT",
                entity_type="auth",
                entity_id=sess["user_id"],
                details="User signed out.",
            )
            self.idx.sessions.remove(token)

    def list_users(self) -> List[Dict[str, Any]]:
        users = self.store.read_collection("users")
        sanitized = []
        for u in users:
            sanitized.append(
                {
                    "id": u["id"],
                    "username": u["username"],
                    "full_name": u["full_name"],
                    "role": u["role"],
                    "active": u.get("active", True),
                    "failed_attempts": u.get("failed_attempts", 0),
                    "locked_until": u.get("locked_until"),
                    "last_login_at": u.get("last_login_at"),
                    "created_at": u.get("created_at"),
                }
            )
        return sanitized

    def create_user(
        self, actor: Dict[str, Any], username: str, full_name: str, role: str, password: str
    ) -> Dict[str, Any]:
        uname = (username or "").strip()
        fname = (full_name or "").strip()
        role_norm = (role or "").strip().lower()
        if not uname or len(uname) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if not fname:
            raise ValueError("Full name is required.")
        if role_norm not in VALID_ROLES:
            raise ValueError("Role must be Doctor, Assistant, or Admin.")
        err = validate_password_policy(password)
        if err:
            raise ValueError(err)

        users = self.store.read_collection("users")
        if any(u["username"].lower() == uname.lower() for u in users):
            raise ValueError(f"Username '{uname}' already exists.")

        now = datetime.now(timezone.utc).isoformat()
        new_user = {
            "id": f"usr_{secrets.token_hex(5)}",
            "username": uname,
            "full_name": fname,
            "role": role_norm,
            "password_hash": hash_password(password),
            "active": True,
            "failed_attempts": 0,
            "locked_until": None,
            "created_at": now,
            "updated_at": now,
        }
        users.append(new_user)
        self.store.write_collection("users", users)
        self.idx.users_by_id.put(new_user["id"], new_user)
        self.idx.users_by_username.put(new_user["username"].lower(), new_user)

        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="USER_CREATED",
            entity_type="user",
            entity_id=new_user["id"],
            details=f"Created account '{uname}' ({role_norm}).",
            after={"username": uname, "full_name": fname, "role": role_norm, "active": True},
        )
        return {k: v for k, v in new_user.items() if k != "password_hash"}

    def update_user(
        self,
        actor: Dict[str, Any],
        user_id: str,
        full_name: Optional[str] = None,
        role: Optional[str] = None,
        active: Optional[bool] = None,
        new_password: Optional[str] = None,
        unlock: bool = False,
    ) -> Dict[str, Any]:
        users = self.store.read_collection("users")
        target = next((u for u in users if u["id"] == user_id), None)
        if target is None:
            raise ValueError("User account not found.")

        before = {
            "full_name": target["full_name"],
            "role": target["role"],
            "active": target.get("active", True),
        }

        if full_name is not None and full_name.strip():
            target["full_name"] = full_name.strip()
        if role is not None:
            r = role.strip().lower()
            if r not in VALID_ROLES:
                raise ValueError("Invalid role.")
            target["role"] = r
        if active is not None:
            if target["id"] == actor["user_id"] and not active:
                raise ValueError("You cannot deactivate your own active account.")
            target["active"] = bool(active)
        if new_password:
            err = validate_password_policy(new_password)
            if err:
                raise ValueError(err)
            target["password_hash"] = hash_password(new_password)
        if unlock:
            target["failed_attempts"] = 0
            target["locked_until"] = None

        target["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.write_collection("users", users)
        self.idx.users_by_id.put(target["id"], target)
        self.idx.users_by_username.put(target["username"].lower(), target)

        after = {
            "full_name": target["full_name"],
            "role": target["role"],
            "active": target.get("active", True),
        }
        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="USER_UPDATED",
            entity_type="user",
            entity_id=target["id"],
            details=f"Updated account '{target['username']}'.",
            before=before,
            after=after,
        )
        return {k: v for k, v in target.items() if k != "password_hash"}
