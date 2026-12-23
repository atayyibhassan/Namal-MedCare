import os
import shutil
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app, auth_svc, idx, store


def run_tests():
    # Verify empty initial state
    assert len(store.read_collection("patients")) == 0
    assert len(store.read_collection("visits")) == 0
    assert len(store.read_collection("inventory")) == 0
    assert len(store.read_collection("audit_log")) == 0
    assert len(store.read_collection("sync_log")) == 0

    # Verify UI files contain no UC/FR/NFR/DSA leakage
    ui_dir = Path(__file__).resolve().parents[1] / "app"
    forbidden = ["UC-0", "FR-0", "NFR-", "HashTable", "AVLTree", "MinHeap", "DoublyLinkedList", "Trie"]
    for p in list((ui_dir / "templates").glob("*.html")) + list((ui_dir / "static").rglob("*.js")):
        txt = p.read_text(encoding="utf-8")
        for term in forbidden:
            assert term not in txt, f"Forbidden term '{term}' found in {p}"

    client = TestClient(app)

    # 1. Login page check
    r = client.get("/login")
    assert r.status_code == 200
    assert "Doctor@2026" not in r.text
    assert "Username" in r.text and "Password" in r.text

    # 2. Assistant workflow: login, add medicine, create patient, blocked from admin/prescribing
    r = client.post("/api/auth/login", json={"username": "assistant", "password": "Assist@2026"})
    assert r.status_code == 200

    r = client.post(
        "/api/inventory",
        json={
            "name": "Paracetamol 500mg",
            "form": "Tablet",
            "batch_number": "PCM-2026-A",
            "quantity": 50,
            "expiry_date": "2027-12-31",
            "minimum_stock_level": 10,
        },
    )
    assert r.status_code == 200
    med_id = r.json()["id"]

    # Mandatory blood group validation
    r = client.post(
        "/api/patients",
        json={
            "full_name": "Ali Raza",
            "age": 20,
            "reg_no": "NUM-BSCS-2025-01",
            "category": "Student",
            "blood_group": "",
        },
    )
    assert r.status_code == 400

    # Valid patient creation
    r = client.post(
        "/api/patients",
        json={
            "full_name": "Ali Raza",
            "age": 20,
            "reg_no": "NUM-BSCS-2025-01",
            "category": "Student",
            "department": "Department of Computer Science",
            "blood_group": "O+",
            "allergies": ["Penicillin"],
            "chronic_diseases": ["Asthma"],
            "hostel_resident": True,
        },
    )
    assert r.status_code == 200
    pat_id = r.json()["id"]
    assert "sensitive_status" not in r.json()

    # Assistant cannot prescribe
    r = client.post(
        "/api/visits",
        json={
            "patient_id": pat_id,
            "present_complaint": "Fever",
            "prescriptions": [{"medicine_id": med_id, "quantity": 2, "dose": "1 tab BD", "form": "Tablet"}],
        },
    )
    assert r.status_code == 403

    # 3. Doctor workflow: login, view sensitive status, record visit + prescription, export PDF
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"username": "doctor", "password": "Doctor@2026"})
    assert r.status_code == 200

    r = client.get(f"/api/patients/{pat_id}")
    assert r.status_code == 200
    assert "sensitive_status" in r.json()["patient"]

    r = client.post(
        "/api/visits",
        json={
            "patient_id": pat_id,
            "present_complaint": "High fever and headache",
            "diagnosis": "Viral fever",
            "health_status": "Stable",
            "prescriptions": [{"medicine_id": med_id, "quantity": 6, "dose": "1 tab TDS", "form": "Tablet"}],
            "follow_up_date": "2026-12-16",
            "follow_up_instructions": "Hydrate and rest",
        },
    )
    assert r.status_code == 200
    visit_id = r.json()["id"]

    # Verify automatic stock deduction (50 - 6 = 44)
    meds = client.get("/api/inventory").json()
    assert meds[0]["quantity"] == 44

    # Verify PDF export
    pdf_res = client.get(f"/api/visits/{visit_id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"

    # Doctor cannot access Admin endpoints
    assert client.get("/api/admin/users").status_code == 403

    # 4. Admin workflow: login, sync, audit, backup
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@2026"})
    assert r.status_code == 200

    assert len(client.get("/api/admin/audit").json()) > 0
    sync_res = client.post("/api/admin/sync", json={"source_system": "Hostel System"})
    assert sync_res.status_code == 200
    assert sync_res.json()["records_matched"] == 1

    bk_res = client.post("/api/admin/backups")
    assert bk_res.status_code == 200

    print("ALL END-TO-END TESTS PASSED!")


if __name__ == "__main__":
    run_tests()
