import io
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.audit_service import AuditService
from app.services.inventory_service import InventoryService
from app.storage.file_store import FileStore
from app.storage.index_manager import IndexManager

VALID_BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}


class ClinicalService:
    """Patient profiles, visits, prescriptions, follow-ups, referrals, and PDF visit summaries."""

    def __init__(
        self,
        store: FileStore,
        idx: IndexManager,
        audit: AuditService,
        inventory: InventoryService,
    ):
        self.store = store
        self.idx = idx
        self.audit = audit
        self.inventory = inventory

    def _present_patient(self, p: Dict[str, Any], role: str) -> Dict[str, Any]:
        out = {
            "id": p["id"],
            "full_name": p["full_name"],
            "age": p["age"],
            "reg_no": p["reg_no"],
            "category": p["category"],
            "department": p.get("department", ""),
            "blood_group": p["blood_group"],
            "chronic_diseases": p.get("chronic_diseases", []),
            "allergies": p.get("allergies", []),
            "phone": p.get("phone", ""),
            "hostel_resident": p.get("hostel_resident", False),
            "hostel_name": p.get("hostel_name", ""),
            "created_at": p.get("created_at"),
            "updated_at": p.get("updated_at"),
        }
        # Sensitive Hepatitis B/C and HIV status strictly restricted to Doctor role
        if role == "doctor":
            out["sensitive_status"] = {
                "hep_b": self.store.decrypt_value(p.get("hep_b_enc", "")) or "Not Recorded",
                "hep_c": self.store.decrypt_value(p.get("hep_c_enc", "")) or "Not Recorded",
                "hiv": self.store.decrypt_value(p.get("hiv_enc", "")) or "Not Recorded",
            }
        return out

    def search_patients(
        self,
        role: str,
        query: str = "",
        blood_group: str = "",
        category: str = "",
    ) -> List[Dict[str, Any]]:
        q = (query or "").strip()
        bg = (blood_group or "").strip().upper()
        cat = (category or "").strip()

        candidate_ids: Optional[set] = None

        if bg and bg != "ALL":
            bucket = self.idx.patients_by_blood_group.get(bg) or []
            candidate_ids = set(bucket)

        if q:
            exact_id = self.idx.patients_by_reg.get(q.lower())
            trie_ids = set(self.idx.patient_trie.search_prefix(q, limit=200))
            if exact_id:
                trie_ids.add(exact_id)
            if not trie_ids:
                ql = q.lower()
                for p in self.idx.patients_by_id.values():
                    if ql in p["full_name"].lower() or ql in p["reg_no"].lower():
                        trie_ids.add(p["id"])
            if candidate_ids is None:
                candidate_ids = trie_ids
            else:
                candidate_ids = candidate_ids.intersection(trie_ids)

        if candidate_ids is None:
            patients = self.idx.patients_by_id.values()
        else:
            patients = [
                self.idx.patients_by_id.get(pid)
                for pid in candidate_ids
                if self.idx.patients_by_id.get(pid) is not None
            ]

        if cat and cat != "All":
            patients = [p for p in patients if p.get("category", "").lower() == cat.lower()]

        patients.sort(key=lambda x: x.get("full_name", "").lower())
        return [self._present_patient(p, role) for p in patients]

    def get_patient_detail(self, actor: Dict[str, Any], patient_id: str) -> Dict[str, Any]:
        p = self.idx.patients_by_id.get(patient_id)
        if p is None:
            raise ValueError("Patient profile not found.")
        if actor["role"] == "doctor":
            self.audit.log(
                actor_id=actor["user_id"],
                actor_username=actor["username"],
                actor_role=actor["role"],
                action="SENSITIVE_PROFILE_VIEWED",
                entity_type="patient",
                entity_id=patient_id,
                details=f"Viewed full patient profile for {p['full_name']} ({p['reg_no']}).",
            )
        profile = self._present_patient(p, actor["role"])
        dll = self.idx.patient_visit_lists.get(patient_id)
        visits = dll.to_list(reverse=True) if dll is not None else []
        return {"patient": profile, "visits": visits}

    def create_patient(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        full_name = (payload.get("full_name") or "").strip()
        reg_no = (payload.get("reg_no") or "").strip()
        category = (payload.get("category") or "").strip()
        blood_group = (payload.get("blood_group") or "").strip().upper()
        age_raw = payload.get("age")

        if not full_name:
            raise ValueError("Patient full name is required.")
        if not reg_no:
            raise ValueError("Registration Number or Employee ID is required.")
        if age_raw is None or str(age_raw).strip() == "":
            raise ValueError("Age is required.")
        try:
            age = int(age_raw)
        except (TypeError, ValueError):
            raise ValueError("Age must be a whole number from 0 to 120.")
        if age < 0 or age > 120:
            raise ValueError("Age must be a whole number from 0 to 120.")

        if blood_group not in VALID_BLOOD_GROUPS:
            raise ValueError("Blood group is mandatory and must be one of A+, A-, B+, B-, AB+, AB-, O+, O-.")

        cfg = self.store.read_config()
        valid_cats = cfg.get("patient_categories", ["Student", "Faculty", "Staff"])
        if category not in valid_cats:
            raise ValueError(f"Patient category must be one of: {', '.join(valid_cats)}.")

        if self.idx.patients_by_reg.contains(reg_no.lower()):
            raise ValueError(f"A patient with Registration/Employee ID '{reg_no}' already exists.")

        chronic = [c.strip() for c in (payload.get("chronic_diseases") or []) if c and c.strip()]
        allergies = [a.strip() for a in (payload.get("allergies") or []) if a and a.strip()]

        now = datetime.now(timezone.utc).isoformat()
        patient = {
            "id": f"pat_{secrets.token_hex(5)}",
            "full_name": full_name,
            "age": age,
            "reg_no": reg_no,
            "category": category,
            "department": (payload.get("department") or "").strip(),
            "blood_group": blood_group,
            "chronic_diseases": chronic,
            "allergies": allergies,
            "phone": (payload.get("phone") or "").strip(),
            "hostel_resident": bool(payload.get("hostel_resident", False)),
            "hostel_name": (payload.get("hostel_name") or "").strip(),
            "hep_b_enc": "",
            "hep_c_enc": "",
            "hiv_enc": "",
            "created_at": now,
            "updated_at": now,
        }

        if actor["role"] == "doctor":
            sens = payload.get("sensitive_status") or {}
            if sens.get("hep_b"):
                patient["hep_b_enc"] = self.store.encrypt_value(str(sens["hep_b"]).strip())
            if sens.get("hep_c"):
                patient["hep_c_enc"] = self.store.encrypt_value(str(sens["hep_c"]).strip())
            if sens.get("hiv"):
                patient["hiv_enc"] = self.store.encrypt_value(str(sens["hiv"]).strip())

        patients = self.store.read_collection("patients")
        patients.append(patient)
        self.store.write_collection("patients", patients)
        self.idx._index_patient(patient)

        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="PATIENT_CREATED",
            entity_type="patient",
            entity_id=patient["id"],
            details=f"Created patient profile for {full_name} ({reg_no}, Blood Group {blood_group}).",
            after={"full_name": full_name, "reg_no": reg_no, "blood_group": blood_group},
        )
        return self._present_patient(patient, actor["role"])

    def update_patient(
        self, actor: Dict[str, Any], patient_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        patients = self.store.read_collection("patients")
        target = next((p for p in patients if p["id"] == patient_id), None)
        if target is None:
            raise ValueError("Patient profile not found.")

        before = {
            "full_name": target["full_name"],
            "age": target["age"],
            "blood_group": target["blood_group"],
            "chronic_diseases": target.get("chronic_diseases", []),
            "allergies": target.get("allergies", []),
        }

        if "full_name" in payload and payload["full_name"] is not None:
            if not payload["full_name"].strip():
                raise ValueError("Patient full name cannot be empty.")
            target["full_name"] = payload["full_name"].strip()

        if "age" in payload and payload["age"] is not None:
            try:
                age = int(payload["age"])
            except (TypeError, ValueError):
                raise ValueError("Age must be a whole number from 0 to 120.")
            if age < 0 or age > 120:
                raise ValueError("Age must be a whole number from 0 to 120.")
            target["age"] = age

        if "blood_group" in payload and payload["blood_group"] is not None:
            bg = payload["blood_group"].strip().upper()
            if bg not in VALID_BLOOD_GROUPS:
                raise ValueError("Blood group must be one of A+, A-, B+, B-, AB+, AB-, O+, O-.")
            target["blood_group"] = bg

        if "category" in payload and payload["category"]:
            target["category"] = payload["category"].strip()
        if "department" in payload and payload["department"] is not None:
            target["department"] = payload["department"].strip()
        if "phone" in payload and payload["phone"] is not None:
            target["phone"] = payload["phone"].strip()
        if "hostel_resident" in payload:
            target["hostel_resident"] = bool(payload["hostel_resident"])
        if "hostel_name" in payload and payload["hostel_name"] is not None:
            target["hostel_name"] = payload["hostel_name"].strip()
        if "chronic_diseases" in payload and payload["chronic_diseases"] is not None:
            target["chronic_diseases"] = [c.strip() for c in payload["chronic_diseases"] if c and c.strip()]
        if "allergies" in payload and payload["allergies"] is not None:
            target["allergies"] = [a.strip() for a in payload["allergies"] if a and a.strip()]

        if actor["role"] == "doctor" and "sensitive_status" in payload:
            sens = payload["sensitive_status"] or {}
            if "hep_b" in sens:
                target["hep_b_enc"] = self.store.encrypt_value(str(sens["hep_b"]).strip())
            if "hep_c" in sens:
                target["hep_c_enc"] = self.store.encrypt_value(str(sens["hep_c"]).strip())
            if "hiv" in sens:
                target["hiv_enc"] = self.store.encrypt_value(str(sens["hiv"]).strip())

        target["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.write_collection("patients", patients)
        self.idx.rebuild_all()

        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="PATIENT_UPDATED",
            entity_type="patient",
            entity_id=target["id"],
            details=f"Updated patient profile {target['full_name']} ({target['reg_no']}).",
            before=before,
            after={
                "full_name": target["full_name"],
                "age": target["age"],
                "blood_group": target["blood_group"],
                "chronic_diseases": target["chronic_diseases"],
                "allergies": target["allergies"],
            },
        )
        return self._present_patient(target, actor["role"])

    def record_visit(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        patient_id = (payload.get("patient_id") or "").strip()
        patient = self.idx.patients_by_id.get(patient_id)
        if patient is None:
            raise ValueError("Selected patient profile does not exist.")

        cfg = self.store.read_config()
        if actor["role"] == "assistant" and not cfg.get("assistant_can_record_visit", True):
            raise PermissionError("Assistants are currently not permitted to record visits.")

        complaint = (payload.get("present_complaint") or "").strip()
        if not complaint:
            raise ValueError("Present complaint is required.")

        diagnosis = (payload.get("diagnosis") or "").strip()
        health_status = (payload.get("health_status") or "").strip()
        if actor["role"] == "doctor" and not diagnosis:
            raise ValueError("Diagnosis is required when recording a clinical visit.")

        prescriptions_in = payload.get("prescriptions") or []
        if prescriptions_in and actor["role"] != "doctor":
            raise PermissionError("Only an authorized Doctor can record prescriptions.")

        visit_id = f"vis_{secrets.token_hex(5)}"
        visit_date = (payload.get("visit_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")).strip()[:10]

        # Validate & issue prescriptions atomically
        saved_prescriptions: List[Dict[str, Any]] = []
        for rx in prescriptions_in:
            med_id = (rx.get("medicine_id") or "").strip()
            med_name = (rx.get("medicine_name") or "").strip()
            dose = (rx.get("dose") or "").strip()
            form = (rx.get("form") or "Tablet").strip()
            try:
                qty = int(rx.get("quantity", 0))
            except (TypeError, ValueError):
                raise ValueError("Prescription quantity must be a whole number.")
            if qty <= 0:
                raise ValueError("Prescription quantity must be greater than zero.")
            if not dose:
                raise ValueError("Dose instructions are required for each prescribed medicine.")

            if med_id:
                med_record = self.inventory.issue_stock(actor, med_id, qty, visit_id)
                med_name = med_record["name"]
                form = rx.get("form") or med_record.get("form", "Tablet")
            elif not med_name:
                raise ValueError("Medicine name is required for each prescription item.")

            saved_prescriptions.append(
                {
                    "medicine_id": med_id or None,
                    "medicine_name": med_name,
                    "quantity": qty,
                    "dose": dose,
                    "form": form,
                }
            )

        # Sensitive Hepatitis B/C & HIV status updates during visit (Doctor only)
        if actor["role"] == "doctor" and payload.get("sensitive_status"):
            sens = payload["sensitive_status"]
            patients = self.store.read_collection("patients")
            pt_obj = next((p for p in patients if p["id"] == patient_id), None)
            if pt_obj is not None:
                if sens.get("hep_b"):
                    pt_obj["hep_b_enc"] = self.store.encrypt_value(str(sens["hep_b"]).strip())
                if sens.get("hep_c"):
                    pt_obj["hep_c_enc"] = self.store.encrypt_value(str(sens["hep_c"]).strip())
                if sens.get("hiv"):
                    pt_obj["hiv_enc"] = self.store.encrypt_value(str(sens["hiv"]).strip())
                pt_obj["updated_at"] = datetime.now(timezone.utc).isoformat()
                self.store.write_collection("patients", patients)

        visit = {
            "id": visit_id,
            "patient_id": patient_id,
            "patient_name": patient["full_name"],
            "patient_reg_no": patient["reg_no"],
            "patient_blood_group": patient["blood_group"],
            "visit_date": visit_date,
            "present_complaint": complaint,
            "diagnosis": diagnosis,
            "health_status": health_status or "Stable",
            "prescriptions": saved_prescriptions,
            "follow_up_date": (payload.get("follow_up_date") or "").strip(),
            "follow_up_instructions": (payload.get("follow_up_instructions") or "").strip(),
            "is_referral": bool(payload.get("is_referral", False)),
            "referral_destination": (payload.get("referral_destination") or "").strip(),
            "referral_reason": (payload.get("referral_reason") or "").strip(),
            "recorded_by": actor["username"],
            "recorded_by_role": actor["role"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        visits = self.store.read_collection("visits")
        visits.append(visit)
        self.store.write_collection("visits", visits)
        self.idx.rebuild_all()

        self.audit.log(
            actor_id=actor["user_id"],
            actor_username=actor["username"],
            actor_role=actor["role"],
            action="VISIT_RECORDED",
            entity_type="visit",
            entity_id=visit_id,
            details=f"Recorded visit for {patient['full_name']} ({patient['reg_no']}) with {len(saved_prescriptions)} prescribed item(s).",
            after={"visit_date": visit_date, "diagnosis": diagnosis, "prescriptions_count": len(saved_prescriptions)},
        )
        return visit

    def list_visits(
        self, start_date: str = "", end_date: str = "", limit: int = 200
    ) -> List[Dict[str, Any]]:
        if start_date and end_date:
            vids = self.idx.visits_by_date.range_query(start_date[:10], end_date[:10])
            visits = [self.idx.visits_by_id.get(vid) for vid in vids if self.idx.visits_by_id.get(vid)]
        else:
            visits = self.idx.visits_by_id.values()
        visits.sort(key=lambda v: (v.get("visit_date", ""), v.get("created_at", "")), reverse=True)
        return visits[:limit]

    def export_visit_pdf(self, visit_id: str) -> bytes:
        visit = self.idx.visits_by_id.get(visit_id)
        if visit is None:
            raise ValueError("Visit record not found.")
        patient = self.idx.patients_by_id.get(visit["patient_id"])
        if patient is None:
            raise ValueError("Patient profile not found.")

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("NmcTitle", parent=styles["Heading1"], textColor=colors.HexColor("#0E5A36"), fontSize=16, spaceAfter=2)
        sub_style = ParagraphStyle("NmcSub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=9.5, spaceAfter=10)
        sec_style = ParagraphStyle("NmcSec", parent=styles["Heading2"], textColor=colors.HexColor("#0E5A36"), fontSize=11.5, spaceBefore=10, spaceAfter=5)

        story = []
        logo_path = Path(__file__).resolve().parents[1] / "static" / "img" / "namal_logo.png"
        if logo_path.exists():
            img = RLImage(str(logo_path), width=18 * mm, height=18 * mm)
            header_tbl = Table(
                [[img, [Paragraph("NAMAL UNIVERSITY, MIANWALI — MEDICAL UNIT", title_style), Paragraph("Patient Visit & Prescription Summary | 30 km Talagang Road, Mianwali", sub_style)]]],
                colWidths=[22 * mm, 148 * mm],
            )
            header_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            story.append(header_tbl)
        else:
            story.append(Paragraph("NAMAL UNIVERSITY, MIANWALI — MEDICAL UNIT", title_style))
            story.append(Paragraph("Patient Visit & Prescription Summary", sub_style))

        story.append(Spacer(1, 4 * mm))

        info_data = [
            ["Patient Name", patient["full_name"], "Registration / ID", patient["reg_no"]],
            ["Category", patient["category"], "Blood Group", patient["blood_group"]],
            ["Age", str(patient["age"]), "Visit Date", visit["visit_date"]],
            ["Allergies", ", ".join(patient.get("allergies", [])) or "None reported", "Chronic Conditions", ", ".join(patient.get("chronic_diseases", [])) or "None reported"],
        ]
        info_tbl = Table(info_data, colWidths=[32 * mm, 53 * mm, 35 * mm, 50 * mm])
        info_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                    ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(info_tbl)

        story.append(Paragraph("Clinical Assessment", sec_style))
        clin_data = [
            ["Present Complaint", visit.get("present_complaint", "-")],
            ["Diagnosis", visit.get("diagnosis", "-") or "Pending clinical review"],
            ["Health Status", visit.get("health_status", "Stable")],
        ]
        clin_tbl = Table(clin_data, colWidths=[40 * mm, 130 * mm])
        clin_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F8FAFC")),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(clin_tbl)

        story.append(Paragraph("Prescribed & Issued Medicines", sec_style))
        rx_list = visit.get("prescriptions") or []
        if rx_list:
            rx_rows = [["Medicine Name", "Form", "Quantity", "Dose Instructions"]]
            for rx in rx_list:
                rx_rows.append([rx["medicine_name"], rx["form"], str(rx["quantity"]), rx["dose"]])
            rx_tbl = Table(rx_rows, colWidths=[58 * mm, 26 * mm, 22 * mm, 64 * mm])
            rx_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0E5A36")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(rx_tbl)
        else:
            story.append(Paragraph("No medicines prescribed during this visit.", styles["Normal"]))

        if visit.get("follow_up_date") or visit.get("follow_up_instructions") or visit.get("is_referral"):
            story.append(Paragraph("Follow-Up & Referral", sec_style))
            fu_rows = []
            if visit.get("follow_up_date") or visit.get("follow_up_instructions"):
                fu_rows.append(["Follow-Up Date", visit.get("follow_up_date") or "As needed"])
                fu_rows.append(["Instructions", visit.get("follow_up_instructions") or "-"])
            if visit.get("is_referral"):
                fu_rows.append(["Referred To", visit.get("referral_destination") or "-"])
                fu_rows.append(["Referral Reason", visit.get("referral_reason") or "-"])
            fu_tbl = Table(fu_rows, colWidths=[40 * mm, 130 * mm])
            fu_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F8FAFC")),
                        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 9),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(fu_tbl)

        story.append(Spacer(1, 10 * mm))
        story.append(
            Paragraph(
                f"Recorded by: {visit.get('recorded_by', '')} ({visit.get('recorded_by_role', '').title()}) | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                sub_style,
            )
        )
        doc.build(story)
        return buf.getvalue()
