from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.services import (
    AuditService,
    AuthService,
    ClinicalService,
    InventoryService,
    NamalSyncService,
)
from app.storage import FileStore, IndexManager

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

store = FileStore(base_dir=PROJECT_ROOT)
idx = IndexManager(store)
audit_svc = AuditService(store, idx)
auth_svc = AuthService(store, idx, audit_svc)
inventory_svc = InventoryService(store, idx, audit_svc)
clinical_svc = ClinicalService(store, idx, audit_svc, inventory_svc)
sync_svc = NamalSyncService(store, idx, audit_svc)

app = FastAPI(title="Namal-MedCare", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

SESSION_COOKIE = "nmc_session"


def get_current_user(request: Request) -> Dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE)
    sess = auth_svc.get_session(token)
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or not authenticated.",
        )
    return sess


def require_roles(*roles: str):
    def _checker(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user["role"] not in roles:
            audit_svc.log(
                actor_id=user["user_id"],
                actor_username=user["username"],
                actor_role=user["role"],
                action="ACCESS_DENIED",
                entity_type="security",
                entity_id=user["role"],
                details=f"Denied access to {','.join(roles)} resource.",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return user

    return _checker


# ---------- Pydantic Request Models ----------

class LoginPayload(BaseModel):
    username: str
    password: str


class PatientPayload(BaseModel):
    full_name: str
    age: int
    reg_no: str
    category: str
    department: Optional[str] = ""
    blood_group: str
    chronic_diseases: List[str] = []
    allergies: List[str] = []
    phone: Optional[str] = ""
    hostel_resident: bool = False
    hostel_name: Optional[str] = ""
    sensitive_status: Optional[Dict[str, str]] = None


class PatientUpdatePayload(BaseModel):
    full_name: Optional[str] = None
    age: Optional[int] = None
    category: Optional[str] = None
    department: Optional[str] = None
    blood_group: Optional[str] = None
    chronic_diseases: Optional[List[str]] = None
    allergies: Optional[List[str]] = None
    phone: Optional[str] = None
    hostel_resident: Optional[bool] = None
    hostel_name: Optional[str] = None
    sensitive_status: Optional[Dict[str, str]] = None


class PrescriptionItem(BaseModel):
    medicine_id: Optional[str] = None
    medicine_name: Optional[str] = ""
    quantity: int
    dose: str
    form: str = "Tablet"


class VisitPayload(BaseModel):
    patient_id: str
    visit_date: Optional[str] = None
    present_complaint: str
    diagnosis: Optional[str] = ""
    health_status: Optional[str] = "Stable"
    prescriptions: List[PrescriptionItem] = []
    follow_up_date: Optional[str] = ""
    follow_up_instructions: Optional[str] = ""
    is_referral: bool = False
    referral_destination: Optional[str] = ""
    referral_reason: Optional[str] = ""
    sensitive_status: Optional[Dict[str, str]] = None


class MedicinePayload(BaseModel):
    name: str
    form: str = "Tablet"
    batch_number: str
    quantity: int
    expiry_date: str
    minimum_stock_level: int


class MedicineUpdatePayload(BaseModel):
    name: Optional[str] = None
    form: Optional[str] = None
    batch_number: Optional[str] = None
    quantity: Optional[int] = None
    expiry_date: Optional[str] = None
    minimum_stock_level: Optional[int] = None


class UserCreatePayload(BaseModel):
    username: str
    full_name: str
    role: str
    password: str


class UserUpdatePayload(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None
    new_password: Optional[str] = None
    unlock: bool = False


class SyncRunPayload(BaseModel):
    source_system: str


class ConfigPayload(BaseModel):
    medicine_forms: Optional[List[str]] = None
    patient_categories: Optional[List[str]] = None
    referral_destinations: Optional[List[str]] = None
    expiry_warning_days: Optional[int] = None
    assistant_can_record_visit: Optional[bool] = None


# ---------- Page Routes ----------

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(str(BASE_DIR / "static" / "img" / "namal_logo.png"), media_type="image/png")


@app.get("/", response_class=HTMLResponse)
def root_page(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if auth_svc.get_session(token):
        return RedirectResponse(url="/dashboard", status_code=302)
    return RedirectResponse(url="/login", status_code=302)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if auth_svc.get_session(token):
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse(request, "login.html")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    sess = auth_svc.get_session(token)
    if not sess:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse(request, "dashboard.html", {"user": sess})


# ---------- Auth API ----------

@app.post("/api/auth/login")
def api_login(payload: LoginPayload, response: Response):
    try:
        sess = auth_svc.login(payload.username, payload.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    response.set_cookie(
        key=SESSION_COOKIE,
        value=sess["token"],
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 8,
    )
    return {
        "username": sess["username"],
        "full_name": sess["full_name"],
        "role": sess["role"],
    }


@app.post("/api/auth/logout")
def api_logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    auth_svc.logout(token)
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@app.get("/api/auth/me")
def api_me(user: Dict[str, Any] = Depends(get_current_user)):
    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "full_name": user["full_name"],
        "role": user["role"],
    }


# ---------- Dashboard & University Info ----------

@app.get("/api/dashboard/summary")
def api_dashboard_summary(user: Dict[str, Any] = Depends(get_current_user)):
    role = user["role"]
    cfg = store.read_config()
    if role in {"doctor", "assistant"}:
        alerts = inventory_svc.get_alerts()
        recent_visits = clinical_svc.list_visits(limit=5)
        return {
            "role": role,
            "total_patients": len(idx.patients_by_id),
            "total_visits": len(idx.visits_by_id),
            "total_medicines": len(idx.inventory_by_id),
            "low_stock_count": len(alerts["low_stock"]),
            "expiring_count": len(alerts["expiring_or_expired"]),
            "recent_visits": recent_visits,
            "alerts": alerts,
        }
    # Admin summary (no clinical details)
    users = auth_svc.list_users()
    return {
        "role": role,
        "total_users": len(users),
        "active_users": sum(1 for u in users if u["active"]),
        "locked_users": sum(1 for u in users if u.get("locked_until")),
        "audit_events": len(store.read_collection("audit_log")),
        "sync_runs": len(store.read_collection("sync_log")),
        "backups_count": len(store.list_backups()),
        "last_backup_at": cfg.get("last_backup_at"),
        "recent_audit": audit_svc.query(limit=6),
    }


@app.get("/api/university/info")
def api_university_info(user: Dict[str, Any] = Depends(get_current_user)):
    return sync_svc.fetch_namal_website_info()


@app.get("/api/config")
def api_get_config(user: Dict[str, Any] = Depends(get_current_user)):
    return store.read_config()


@app.put("/api/config")
def api_update_config(
    payload: ConfigPayload, user: Dict[str, Any] = Depends(require_roles("admin"))
):
    cfg = store.read_config()
    before = dict(cfg)
    if payload.medicine_forms is not None:
        cfg["medicine_forms"] = [x.strip() for x in payload.medicine_forms if x.strip()]
    if payload.patient_categories is not None:
        cfg["patient_categories"] = [x.strip() for x in payload.patient_categories if x.strip()]
    if payload.referral_destinations is not None:
        cfg["referral_destinations"] = [x.strip() for x in payload.referral_destinations if x.strip()]
    if payload.expiry_warning_days is not None:
        cfg["expiry_warning_days"] = max(1, int(payload.expiry_warning_days))
    if payload.assistant_can_record_visit is not None:
        cfg["assistant_can_record_visit"] = bool(payload.assistant_can_record_visit)
    store.write_config(cfg)
    audit_svc.log(
        actor_id=user["user_id"],
        actor_username=user["username"],
        actor_role=user["role"],
        action="CONFIG_UPDATED",
        entity_type="config",
        entity_id="system",
        details="Updated system configuration.",
        before=before,
        after=cfg,
    )
    return cfg


# ---------- Patient Routes (Doctor & Assistant) ----------

@app.get("/api/patients")
def api_search_patients(
    q: str = "",
    blood_group: str = "",
    category: str = "",
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    return clinical_svc.search_patients(user["role"], query=q, blood_group=blood_group, category=category)


@app.post("/api/patients")
def api_create_patient(
    payload: PatientPayload,
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    try:
        return clinical_svc.create_patient(user, payload.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.get("/api/patients/{patient_id}")
def api_get_patient(
    patient_id: str,
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    try:
        return clinical_svc.get_patient_detail(user, patient_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@app.put("/api/patients/{patient_id}")
def api_update_patient(
    patient_id: str,
    payload: PatientUpdatePayload,
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    try:
        return clinical_svc.update_patient(user, patient_id, payload.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Visit & Prescription Routes ----------

@app.get("/api/visits")
def api_list_visits(
    start_date: str = "",
    end_date: str = "",
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    return clinical_svc.list_visits(start_date=start_date, end_date=end_date)


@app.post("/api/visits")
def api_record_visit(
    payload: VisitPayload,
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    try:
        return clinical_svc.record_visit(user, payload.model_dump())
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.get("/api/visits/{visit_id}/pdf")
def api_export_visit_pdf(
    visit_id: str,
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    try:
        pdf_bytes = clinical_svc.export_visit_pdf(visit_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="visit_summary_{visit_id}.pdf"'},
    )


# ---------- Medicine Inventory Routes ----------

@app.get("/api/inventory")
def api_list_inventory(
    q: str = "",
    status_filter: str = "",
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    return inventory_svc.list_medicines(query=q, status_filter=status_filter)


@app.get("/api/inventory/alerts")
def api_inventory_alerts(
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    return inventory_svc.get_alerts()


@app.get("/api/inventory/movements")
def api_inventory_movements(
    user: Dict[str, Any] = Depends(require_roles("doctor", "assistant")),
):
    return inventory_svc.get_movements()


@app.post("/api/inventory")
def api_add_medicine(
    payload: MedicinePayload,
    user: Dict[str, Any] = Depends(require_roles("assistant")),
):
    try:
        return inventory_svc.add_medicine(
            actor=user,
            name=payload.name,
            form=payload.form,
            batch_number=payload.batch_number,
            quantity=payload.quantity,
            expiry_date=payload.expiry_date,
            minimum_stock_level=payload.minimum_stock_level,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.put("/api/inventory/{med_id}")
def api_update_medicine(
    med_id: str,
    payload: MedicineUpdatePayload,
    user: Dict[str, Any] = Depends(require_roles("assistant")),
):
    try:
        return inventory_svc.update_medicine(
            actor=user,
            med_id=med_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Administrator Routes ----------

@app.get("/api/admin/users")
def api_list_users(user: Dict[str, Any] = Depends(require_roles("admin"))):
    return auth_svc.list_users()


@app.post("/api/admin/users")
def api_create_user(
    payload: UserCreatePayload,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    try:
        return auth_svc.create_user(
            actor=user,
            username=payload.username,
            full_name=payload.full_name,
            role=payload.role,
            password=payload.password,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.put("/api/admin/users/{user_id}")
def api_update_user(
    user_id: str,
    payload: UserUpdatePayload,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    try:
        return auth_svc.update_user(
            actor=user,
            user_id=user_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.get("/api/admin/audit")
def api_query_audit(
    username: str = "",
    entity_type: str = "",
    action: str = "",
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    return audit_svc.query(username=username, entity_type=entity_type, action=action)


@app.get("/api/admin/sync")
def api_list_sync(user: Dict[str, Any] = Depends(require_roles("admin"))):
    return {
        "university": sync_svc.fetch_namal_website_info(),
        "logs": sync_svc.list_sync_logs(),
    }


@app.post("/api/admin/sync")
def api_run_sync(
    payload: SyncRunPayload,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    try:
        return sync_svc.run_sync(user, payload.source_system)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.get("/api/admin/backups")
def api_list_backups(user: Dict[str, Any] = Depends(require_roles("admin"))):
    return store.list_backups()


@app.post("/api/admin/backups")
def api_create_backup(user: Dict[str, Any] = Depends(require_roles("admin"))):
    b = store.create_backup("manual")
    audit_svc.log(
        actor_id=user["user_id"],
        actor_username=user["username"],
        actor_role=user["role"],
        action="BACKUP_CREATED",
        entity_type="backup",
        entity_id=b["filename"],
        details=f"Created backup archive {b['filename']}.",
    )
    return b


@app.post("/api/admin/backups/{filename}/restore")
def api_restore_backup(
    filename: str,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    try:
        store.restore_backup(filename)
        idx.rebuild_all()
        audit_svc.log(
            actor_id=user["user_id"],
            actor_username=user["username"],
            actor_role=user["role"],
            action="BACKUP_RESTORED",
            entity_type="backup",
            entity_id=filename,
            details=f"Restored system data from {filename}.",
        )
        return {"ok": True, "restored": filename}
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@app.get("/api/admin/backups/{filename}/download")
def api_download_backup(
    filename: str,
    user: Dict[str, Any] = Depends(require_roles("admin")),
):
    safe = Path(filename).name
    p = store.backup_dir / safe
    if not p.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backup not found.")
    return FileResponse(path=str(p), filename=safe, media_type="application/zip")
