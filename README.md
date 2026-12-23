<div align="center">

<h1>NAMAL-MEDCARE (NMC)</h1>

<p><strong>A Locally Hosted Campus Medical Unit Management System Built on Data Structures &amp; Algorithms</strong></p>

<p><code>Python 3.12+</code> &nbsp; |&nbsp; <code>Flask / FastAPI</code> &nbsp; |&nbsp; <code>SQLite</code> &nbsp; |&nbsp; <code>Custom Data Structures</code> &nbsp; |&nbsp; <code>Role-Based Access Control</code> &nbsp; |&nbsp; <code>Namal University, Mianwali</code></p>

</div>

---

**Namal-MedCare (NMC)** is a locally hosted desktop web application for the **Namal University, Mianwali** medical unit that streamlines patient registration, medical record lookups, appointment triage, medicine inventory management, and clinic administration.

Instead of relying purely on unindexed linear scans, Namal-MedCare integrates **custom Python data structures** with a lightweight **SQLite** database and role-based access control to deliver fast record retrieval, priority-based patient handling, and reliable session workflows.

---

## Key Features

- **Role-Based Access Control (RBAC):** Separate portals and permissions for administrators/medical staff and general users, keeping clinic operations organized and secure.
- **Fast Patient & Record Lookup:** Instant search and retrieval of patient profiles, visit logs, and medicine stock powered by custom data structures.
- **Priority Triage & Queue Management:** Manages incoming patient visits in arrival order while elevating urgent cases using priority-based scheduling.
- **Admin Dashboard & Inventory Control:** Add, update, view, and manage patient records, prescriptions, and medical supplies through a clean web interface.
- **Local SQLite Persistence:** Lightweight, self-contained local database that requires no external server setup.

---

## System Architecture

```mermaid
flowchart TD
    UI["Web Interface (HTML, CSS, JS)"] --> API["Backend Routes (app.py / run.py)"]
    API --> AUTH["Auth & RBAC Layer (Session Management)"]
    AUTH --> SVC["Service Layer (Clinic & Triage Logic)"]
    SVC --> DS["Custom Data Structures\nHash Table | Queue | Priority Queue | Stack"]
    DS & SVC --> DB["SQLite Database & Local Storage"]
