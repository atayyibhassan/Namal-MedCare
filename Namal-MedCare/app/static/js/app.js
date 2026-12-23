(() => {
  const USER = window.NMC_USER;
  const ROLE = USER.role;

  const ROLE_TABS = {
    doctor: [
      { id: "overview", label: "Overview" },
      { id: "patients", label: "Patients" },
      { id: "visit", label: "New Visit" },
      { id: "inventory", label: "Dispensary Stock" },
      { id: "reports", label: "Reports" },
    ],
    assistant: [
      { id: "overview", label: "Overview" },
      { id: "patients", label: "Patients" },
      { id: "visit", label: "Record Visit" },
      { id: "inventory", label: "Medicine Inventory" },
      { id: "reports", label: "Reports" },
    ],
    admin: [
      { id: "overview", label: "Overview" },
      { id: "users", label: "User Accounts" },
      { id: "sync", label: "Institutional Sync" },
      { id: "audit", label: "Audit Trail" },
      { id: "backups", label: "Backup & Recovery" },
      { id: "settings", label: "System Settings" },
    ],
  };

  let activeTab = "overview";
  let appConfig = null;
  let universityInfo = null;
  let lastActivityMs = Date.now();

  const tabBar = document.getElementById("mainTabs");
  const tabContent = document.getElementById("tabContent");
  const modalBackdrop = document.getElementById("modalBackdrop");
  const modalTitle = document.getElementById("modalTitle");
  const modalBody = document.getElementById("modalBody");

  document.getElementById("modalClose").addEventListener("click", closeModal);
  modalBackdrop.addEventListener("click", (e) => {
    if (e.target === modalBackdrop) closeModal();
  });

  document.getElementById("logoutBtn").addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  });

  // Track user activity for 10-minute inactivity timeout
  ["click", "keydown", "mousemove"].forEach((evt) => {
    document.addEventListener(evt, () => {
      lastActivityMs = Date.now();
    });
  });

  setInterval(async () => {
    if (Date.now() - lastActivityMs > 10 * 60 * 1000) {
      await fetch("/api/auth/logout", { method: "POST" });
      window.location.href = "/login";
    }
  }, 30000);

  function esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function toast(msg, type = "success") {
    const el = document.createElement("div");
    el.className = `toast toast-${type}`;
    el.textContent = msg;
    document.getElementById("toastContainer").appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }

  function openModal(title, html) {
    modalTitle.textContent = title;
    modalBody.innerHTML = html;
    modalBackdrop.classList.remove("hidden");
  }

  function closeModal() {
    modalBackdrop.classList.add("hidden");
    modalBody.innerHTML = "";
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("Session expired.");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || "Request failed.");
    }
    return data;
  }

  function renderTabs() {
    const tabs = ROLE_TABS[ROLE] || [];
    tabBar.innerHTML = tabs
      .map(
        (t) =>
          `<button class="tab-btn ${t.id === activeTab ? "active" : ""}" data-tab="${t.id}" type="button">${esc(t.label)}</button>`
      )
      .join("");
    tabBar.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeTab = btn.dataset.tab;
        renderTabs();
        loadActiveTab();
      });
    });
  }

  async function loadActiveTab() {
    if (!appConfig) {
      appConfig = await api("/api/config");
    }
    if (activeTab === "overview") return renderOverview();
    if (activeTab === "patients") return renderPatients();
    if (activeTab === "visit") return renderVisitTab();
    if (activeTab === "inventory") return renderInventoryTab();
    if (activeTab === "reports") return renderReportsTab();
    if (activeTab === "users") return renderUsersTab();
    if (activeTab === "sync") return renderSyncTab();
    if (activeTab === "audit") return renderAuditTab();
    if (activeTab === "backups") return renderBackupsTab();
    if (activeTab === "settings") return renderSettingsTab();
  }

  // ---------- OVERVIEW ----------
  async function renderOverview() {
    const data = await api("/api/dashboard/summary");
    if (!universityInfo) {
      universityInfo = await api("/api/university/info").catch(() => null);
    }

    if (ROLE === "admin") {
      tabContent.innerHTML = `
        <div class="section-header">
          <div>
            <h1 class="section-title">Administration Overview</h1>
            <p class="section-desc">Account security, institutional synchronization, and data protection status.</p>
          </div>
          <button class="btn btn-primary" id="quickBackupBtn" type="button">Create Backup Now</button>
        </div>

        <div class="kpi-grid">
          <div class="kpi-card"><div class="kpi-label">Active Accounts</div><div class="kpi-value">${data.active_users} / ${data.total_users}</div></div>
          <div class="kpi-card ${data.locked_users > 0 ? "kpi-warn" : ""}"><div class="kpi-label">Locked Accounts</div><div class="kpi-value">${data.locked_users}</div></div>
          <div class="kpi-card"><div class="kpi-label">Audit Events</div><div class="kpi-value">${data.audit_events}</div></div>
          <div class="kpi-card"><div class="kpi-label">Saved Backups</div><div class="kpi-value">${data.backups_count}</div></div>
        </div>

        <div class="grid-2">
          <div class="card">
            <h3 class="card-title">Namal University Directory</h3>
            ${
              universityInfo
                ? `<p><strong>Institution:</strong> ${esc(universityInfo.institution)}</p>
                   <p><strong>Campus:</strong> ${esc(universityInfo.address)}</p>
                   <p><strong>Medical Unit:</strong> ${esc(universityInfo.medical_unit)}</p>
                   <p><strong>Website Gateway:</strong> <span class="badge badge-green">${esc(universityInfo.connection_status)}</span></p>`
                : `<p class="section-desc">University details unavailable.</p>`
            }
          </div>
          <div class="card">
            <h3 class="card-title">Recent Security & System Activity</h3>
            ${
              data.recent_audit.length === 0
                ? `<div class="empty-state"><h3>No Activity Recorded Yet</h3><p>System events will appear here as actions are performed.</p></div>`
                : `<div class="table-wrap"><table><thead><tr><th>User</th><th>Action</th><th>Details</th></tr></thead><tbody>
                    ${data.recent_audit.map((a) => `<tr><td>${esc(a.actor_username)}</td><td><span class="badge badge-slate">${esc(a.action)}</span></td><td>${esc(a.details)}</td></tr>`).join("")}
                   </tbody></table></div>`
            }
          </div>
        </div>
      `;
      document.getElementById("quickBackupBtn").addEventListener("click", async () => {
        try {
          const b = await api("/api/admin/backups", { method: "POST" });
          toast(`Backup created: ${b.filename}`);
          renderOverview();
        } catch (err) {
          toast(err.message, "error");
        }
      });
      return;
    }

    // Doctor & Assistant Overview
    const alerts = data.alerts || { low_stock: [], expiring_or_expired: [] };
    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">Medical Unit Overview</h1>
          <p class="section-desc">Live summary of patient records, visits, and dispensary inventory.</p>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;">
          <button class="btn btn-secondary" id="goAddPatient" type="button">+ Register Patient</button>
          <button class="btn btn-primary" id="goNewVisit" type="button">+ Record Visit</button>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Registered Patients</div><div class="kpi-value">${data.total_patients}</div></div>
        <div class="kpi-card"><div class="kpi-label">Total Visits</div><div class="kpi-value">${data.total_visits}</div></div>
        <div class="kpi-card"><div class="kpi-label">Medicines in Stock</div><div class="kpi-value">${data.total_medicines}</div></div>
        <div class="kpi-card ${data.low_stock_count > 0 ? "kpi-warn" : ""}"><div class="kpi-label">Low Stock Alerts</div><div class="kpi-value">${data.low_stock_count}</div></div>
        <div class="kpi-card ${data.expiring_count > 0 ? "kpi-danger" : ""}"><div class="kpi-label">Expiring / Expired</div><div class="kpi-value">${data.expiring_count}</div></div>
      </div>

      <div class="grid-2">
        <div class="card">
          <h3 class="card-title">Recent Patient Visits</h3>
          ${
            data.recent_visits.length === 0
              ? `<div class="empty-state"><h3>No Visits Recorded Yet</h3><p>Register a patient first, then record their medical visit.</p></div>`
              : `<div class="table-wrap"><table><thead><tr><th>Date</th><th>Patient</th><th>Complaint</th><th>Status</th></tr></thead><tbody>
                  ${data.recent_visits.map((v) => `<tr><td>${esc(v.visit_date)}</td><td><strong>${esc(v.patient_name)}</strong><br><small>${esc(v.patient_reg_no)}</small></td><td>${esc(v.present_complaint)}</td><td><span class="badge badge-green">${esc(v.health_status)}</span></td></tr>`).join("")}
                 </tbody></table></div>`
          }
        </div>

        <div class="card">
          <h3 class="card-title">Dispensary Alerts</h3>
          ${
            alerts.low_stock.length === 0 && alerts.expiring_or_expired.length === 0
              ? `<div class="empty-state"><h3>No Active Stock Alerts</h3><p>Medicines running low or nearing expiry will appear here automatically.</p></div>`
              : `<div class="table-wrap"><table><thead><tr><th>Medicine</th><th>Batch</th><th>Qty</th><th>Alert</th></tr></thead><tbody>
                  ${alerts.low_stock.map((m) => `<tr><td>${esc(m.name)}</td><td>${esc(m.batch_number)}</td><td>${m.quantity}</td><td><span class="badge badge-warn">${esc(m.stock_status)}</span></td></tr>`).join("")}
                  ${alerts.expiring_or_expired.map((m) => `<tr><td>${esc(m.name)}</td><td>${esc(m.batch_number)}</td><td>${m.quantity}</td><td><span class="badge badge-danger">${esc(m.expiry_status)} (${esc(m.expiry_date)})</span></td></tr>`).join("")}
                 </tbody></table></div>`
          }
        </div>
      </div>
    `;

    document.getElementById("goAddPatient").addEventListener("click", () => {
      activeTab = "patients";
      renderTabs();
      loadActiveTab().then(() => openPatientModal());
    });
    document.getElementById("goNewVisit").addEventListener("click", () => {
      activeTab = "visit";
      renderTabs();
      loadActiveTab();
    });
  }

  // ---------- PATIENTS TAB ----------
  async function renderPatients() {
    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">Patient Records</h1>
          <p class="section-desc">Search by name, registration number, employee ID, or blood group.</p>
        </div>
        <button class="btn btn-primary" id="addPatientBtn" type="button">+ New Patient Profile</button>
      </div>

      <div class="card">
        <div class="toolbar">
          <input id="patientSearchInput" type="text" class="form-input" placeholder="Search by name, registration no., or employee ID..." />
          <select id="patientBgFilter" class="form-select">
            <option value="">All Blood Groups</option>
            ${["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((bg) => `<option value="${bg}">${bg}</option>`).join("")}
          </select>
          <select id="patientCatFilter" class="form-select">
            <option value="">All Categories</option>
            ${(appConfig.patient_categories || ["Student", "Faculty", "Staff"]).map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}
          </select>
        </div>
        <div id="patientsTableContainer"></div>
      </div>
    `;

    document.getElementById("addPatientBtn").addEventListener("click", () => openPatientModal());
    const searchEl = document.getElementById("patientSearchInput");
    const bgEl = document.getElementById("patientBgFilter");
    const catEl = document.getElementById("patientCatFilter");

    const refresh = async () => {
      const params = new URLSearchParams({
        q: searchEl.value.trim(),
        blood_group: bgEl.value,
        category: catEl.value,
      });
      const rows = await api(`/api/patients?${params.toString()}`);
      const box = document.getElementById("patientsTableContainer");
      if (rows.length === 0) {
        box.innerHTML = `<div class="empty-state"><h3>No Patient Records Found</h3><p>Click <strong>+ New Patient Profile</strong> to register a student, faculty, or staff member.</p></div>`;
        return;
      }
      box.innerHTML = `
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Reg. / ID</th>
                <th>Full Name</th>
                <th>Category</th>
                <th>Age</th>
                <th>Blood Group</th>
                <th>Allergies & Chronic</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              ${rows
                .map(
                  (p) => `
                <tr>
                  <td><strong>${esc(p.reg_no)}</strong></td>
                  <td>${esc(p.full_name)}${p.department ? `<br><small style="color:#64748b">${esc(p.department)}</small>` : ""}</td>
                  <td><span class="badge badge-slate">${esc(p.category)}</span></td>
                  <td>${p.age}</td>
                  <td><span class="badge badge-danger">${esc(p.blood_group)}</span></td>
                  <td>
                    ${p.allergies.length ? `<span class="badge badge-warn">Allergy: ${esc(p.allergies.join(", "))}</span> ` : ""}
                    ${p.chronic_diseases.length ? `<span class="badge badge-gold">Chronic: ${esc(p.chronic_diseases.join(", "))}</span>` : ""}
                    ${!p.allergies.length && !p.chronic_diseases.length ? `<span style="color:#64748b">None recorded</span>` : ""}
                  </td>
                  <td>
                    <div style="display:flex;gap:6px;">
                      <button class="btn btn-outline btn-sm view-pt-btn" data-id="${p.id}" type="button">View</button>
                      <button class="btn btn-secondary btn-sm edit-pt-btn" data-id="${p.id}" type="button">Edit</button>
                    </div>
                  </td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
      box.querySelectorAll(".view-pt-btn").forEach((b) =>
        b.addEventListener("click", () => viewPatientDetail(b.dataset.id))
      );
      box.querySelectorAll(".edit-pt-btn").forEach((b) =>
        b.addEventListener("click", async () => {
          const detail = await api(`/api/patients/${b.dataset.id}`);
          openPatientModal(detail.patient);
        })
      );
    };

    searchEl.addEventListener("input", refresh);
    bgEl.addEventListener("change", refresh);
    catEl.addEventListener("change", refresh);
    refresh();
  }

  function openPatientModal(existing = null) {
    const isEdit = Boolean(existing);
    const cats = appConfig.patient_categories || ["Student", "Faculty", "Staff"];
    const bgs = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
    const sens = existing && existing.sensitive_status ? existing.sensitive_status : {};

    openModal(
      isEdit ? `Edit Patient — ${existing.full_name}` : "Register New Patient",
      `
      <form id="patientForm">
        <div class="form-grid">
          <div class="form-group">
            <label class="form-label">Full Name<span class="req-star">*</span></label>
            <input name="full_name" class="form-input" value="${esc(existing ? existing.full_name : "")}" required />
          </div>
          <div class="form-group">
            <label class="form-label">Registration No. / Employee ID<span class="req-star">*</span></label>
            <input name="reg_no" class="form-input" value="${esc(existing ? existing.reg_no : "")}" ${isEdit ? "readonly" : "required"} />
          </div>
          <div class="form-group">
            <label class="form-label">Category<span class="req-star">*</span></label>
            <select name="category" class="form-select" required>
              ${cats.map((c) => `<option value="${esc(c)}" ${existing && existing.category === c ? "selected" : ""}>${esc(c)}</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Age (0–120)<span class="req-star">*</span></label>
            <input name="age" type="number" min="0" max="120" class="form-input" value="${existing ? existing.age : ""}" required />
          </div>
          <div class="form-group">
            <label class="form-label">Blood Group<span class="req-star">*</span></label>
            <select name="blood_group" class="form-select" required>
              <option value="">Select Blood Group</option>
              ${bgs.map((bg) => `<option value="${bg}" ${existing && existing.blood_group === bg ? "selected" : ""}>${bg}</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Department / Unit</label>
            <input name="department" class="form-input" value="${esc(existing ? existing.department : "")}" placeholder="e.g., Department of Computer Science" />
          </div>
          <div class="form-group">
            <label class="form-label">Phone Number</label>
            <input name="phone" class="form-input" value="${esc(existing ? existing.phone : "")}" />
          </div>
          <div class="form-group">
            <label class="form-label">Hostel Resident</label>
            <select name="hostel_resident" class="form-select">
              <option value="false" ${existing && !existing.hostel_resident ? "selected" : ""}>No</option>
              <option value="true" ${existing && existing.hostel_resident ? "selected" : ""}>Yes (Chagda Hostel)</option>
            </select>
          </div>
          <div class="form-group full">
            <label class="form-label">Known Allergies (comma-separated)</label>
            <input name="allergies" class="form-input" value="${esc(existing ? existing.allergies.join(", ") : "")}" placeholder="e.g., Penicillin, Peanuts" />
          </div>
          <div class="form-group full">
            <label class="form-label">Past Illnesses / Chronic Diseases (comma-separated)</label>
            <input name="chronic_diseases" class="form-input" value="${esc(existing ? existing.chronic_diseases.join(", ") : "")}" placeholder="e.g., Asthma, Diabetes" />
          </div>
          ${
            ROLE === "doctor"
              ? `
              <div class="form-group">
                <label class="form-label">Hepatitis B Status</label>
                <select name="hep_b" class="form-select">
                  ${["Not Recorded", "Negative", "Positive"].map((v) => `<option value="${v}" ${sens.hep_b === v ? "selected" : ""}>${v}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">Hepatitis C Status</label>
                <select name="hep_c" class="form-select">
                  ${["Not Recorded", "Negative", "Positive"].map((v) => `<option value="${v}" ${sens.hep_c === v ? "selected" : ""}>${v}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">HIV Status</label>
                <select name="hiv" class="form-select">
                  ${["Not Recorded", "Negative", "Positive"].map((v) => `<option value="${v}" ${sens.hiv === v ? "selected" : ""}>${v}</option>`).join("")}
                </select>
              </div>`
              : ""
          }
        </div>
        <div id="patientFormErr" class="alert-error hidden" style="margin-top:12px;"></div>
        <div style="margin-top:16px;display:flex;justify-content:flex-end;gap:10px;">
          <button type="button" class="btn btn-outline" id="cancelPtModal">Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? "Save Changes" : "Create Profile"}</button>
        </div>
      </form>
      `
    );

    document.getElementById("cancelPtModal").addEventListener("click", closeModal);
    document.getElementById("patientForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const splitList = (s) => (s ? s.split(",").map((x) => x.trim()).filter(Boolean) : []);
      const payload = {
        full_name: fd.get("full_name"),
        reg_no: fd.get("reg_no"),
        category: fd.get("category"),
        age: Number(fd.get("age")),
        blood_group: fd.get("blood_group"),
        department: fd.get("department"),
        phone: fd.get("phone"),
        hostel_resident: fd.get("hostel_resident") === "true",
        allergies: splitList(fd.get("allergies")),
        chronic_diseases: splitList(fd.get("chronic_diseases")),
      };
      if (ROLE === "doctor") {
        payload.sensitive_status = {
          hep_b: fd.get("hep_b"),
          hep_c: fd.get("hep_c"),
          hiv: fd.get("hiv"),
        };
      }
      const errBox = document.getElementById("patientFormErr");
      errBox.classList.add("hidden");
      try {
        if (isEdit) {
          await api(`/api/patients/${existing.id}`, { method: "PUT", body: JSON.stringify(payload) });
          toast("Patient profile updated.");
        } else {
          await api("/api/patients", { method: "POST", body: JSON.stringify(payload) });
          toast("Patient profile created.");
        }
        closeModal();
        renderPatients();
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });
  }

  async function viewPatientDetail(patientId) {
    const data = await api(`/api/patients/${patientId}`);
    const p = data.patient;
    const visits = data.visits || [];
    const sens = p.sensitive_status;

    openModal(
      `${p.full_name} (${p.reg_no})`,
      `
      <div class="clinical-banner">
        <h4>Critical Patient Information</h4>
        <div><strong>Blood Group:</strong> ${esc(p.blood_group)} &nbsp;|&nbsp; <strong>Category:</strong> ${esc(p.category)} &nbsp;|&nbsp; <strong>Age:</strong> ${p.age}</div>
        <div><strong>Allergies:</strong> ${esc(p.allergies.join(", ") || "None recorded")}</div>
        <div><strong>Chronic / Past Illnesses:</strong> ${esc(p.chronic_diseases.join(", ") || "None recorded")}</div>
        ${
          sens
            ? `<div style="margin-top:6px;"><strong>Sensitive Status:</strong> Hep B: ${esc(sens.hep_b)} · Hep C: ${esc(sens.hep_c)} · HIV: ${esc(sens.hiv)}</div>`
            : ""
        }
      </div>

      <h4 style="margin:12px 0 8px;">Visit History (${visits.length})</h4>
      ${
        visits.length === 0
          ? `<p class="section-desc">No visits recorded for this patient yet.</p>`
          : `<div class="table-wrap"><table><thead><tr><th>Date</th><th>Complaint & Diagnosis</th><th>Prescriptions</th><th>PDF</th></tr></thead><tbody>
              ${visits
                .map(
                  (v) => `
                <tr>
                  <td>${esc(v.visit_date)}</td>
                  <td><strong>${esc(v.present_complaint)}</strong><br><small>${esc(v.diagnosis || "No diagnosis entered")}</small></td>
                  <td>${(v.prescriptions || []).map((rx) => `${esc(rx.medicine_name)} (${rx.quantity} ${esc(rx.form)}, ${esc(rx.dose)})`).join("<br>") || "-"}</td>
                  <td><a class="btn btn-outline btn-sm" href="/api/visits/${v.id}/pdf" target="_blank">PDF</a></td>
                </tr>`
                )
                .join("")}
             </tbody></table></div>`
      }
      `
    );
  }

  // ---------- VISIT TAB ----------
  async function renderVisitTab() {
    const patients = await api("/api/patients");
    const medicines = await api("/api/inventory");
    const today = new Date().toISOString().slice(0, 10);
    const forms = appConfig.medicine_forms || ["Tablet", "Capsule", "Syrup"];
    const refDests = appConfig.referral_destinations || ["DHQ Hospital Mianwali", "Namal Wellness Centre"];

    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">${ROLE === "doctor" ? "New Clinical Visit & Prescription" : "Record Patient Visit"}</h1>
          <p class="section-desc">Select a patient to view allergies and chronic conditions before recording the visit.</p>
        </div>
      </div>

      ${
        patients.length === 0
          ? `<div class="card"><div class="empty-state"><h3>No Patients Registered Yet</h3><p>Please register a patient in the <strong>Patients</strong> tab first before recording a visit.</p></div></div>`
          : `
      <div class="card">
        <form id="visitForm">
          <div class="form-grid">
            <div class="form-group">
              <label class="form-label">Select Patient<span class="req-star">*</span></label>
              <select id="visitPatientSelect" name="patient_id" class="form-select" required>
                <option value="">-- Choose Patient --</option>
                ${patients.map((p) => `<option value="${p.id}">${esc(p.full_name)} (${esc(p.reg_no)}) — ${esc(p.blood_group)}</option>`).join("")}
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">Visit Date<span class="req-star">*</span></label>
              <input name="visit_date" type="date" class="form-input" value="${today}" required />
            </div>
            <div class="form-group">
              <label class="form-label">Health Status</label>
              <select name="health_status" class="form-select">
                <option value="Stable">Stable</option>
                <option value="Under Observation">Under Observation</option>
                <option value="Urgent / Referred">Urgent / Referred</option>
              </select>
            </div>
          </div>

          <div id="patientSafetyBanner" class="clinical-banner hidden" style="margin-top:14px;"></div>

          <div class="form-grid" style="margin-top:14px;">
            <div class="form-group full">
              <label class="form-label">Present Complaint<span class="req-star">*</span></label>
              <textarea name="present_complaint" class="form-textarea" required placeholder="Describe symptoms and reason for visit..."></textarea>
            </div>
            <div class="form-group full">
              <label class="form-label">Diagnosis${ROLE === "doctor" ? '<span class="req-star">*</span>' : " (Optional for Assistant)"}</label>
              <textarea name="diagnosis" class="form-textarea" ${ROLE === "doctor" ? "required" : ""} placeholder="Clinical findings and diagnosis..."></textarea>
            </div>
          </div>

          ${
            ROLE === "doctor"
              ? `
            <div style="margin-top:18px;border-top:1px solid var(--border);padding-top:16px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                <h3 class="card-title" style="margin:0;">Prescribed Medicines</h3>
                <button type="button" class="btn btn-secondary btn-sm" id="addRxRowBtn">+ Add Medicine</button>
              </div>
              <div id="rxContainer"></div>
            </div>`
              : ""
          }

          <div style="margin-top:18px;border-top:1px solid var(--border);padding-top:16px;">
            <h3 class="card-title">Follow-Up & Referral</h3>
            <div class="form-grid">
              <div class="form-group">
                <label class="form-label">Follow-Up Date</label>
                <input name="follow_up_date" type="date" class="form-input" />
              </div>
              <div class="form-group">
                <label class="form-label">Follow-Up Instructions</label>
                <input name="follow_up_instructions" class="form-input" placeholder="e.g., Review after 3 days" />
              </div>
              <div class="form-group">
                <label class="form-label">Refer Patient?</label>
                <select id="isReferralSelect" name="is_referral" class="form-select">
                  <option value="false">No</option>
                  <option value="true">Yes</option>
                </select>
              </div>
              <div class="form-group referral-field hidden">
                <label class="form-label">Referral Destination</label>
                <select name="referral_destination" class="form-select">
                  ${refDests.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group full referral-field hidden">
                <label class="form-label">Referral Reason</label>
                <input name="referral_reason" class="form-input" placeholder="Reason for external or specialist referral" />
              </div>
            </div>
          </div>

          <div id="visitFormErr" class="alert-error hidden" style="margin-top:14px;"></div>
          <div style="margin-top:18px;display:flex;justify-content:flex-end;">
            <button type="submit" class="btn btn-primary">Save Visit Record</button>
          </div>
        </form>
      </div>`
      }
    `;

    if (patients.length === 0) return;

    const ptSelect = document.getElementById("visitPatientSelect");
    const banner = document.getElementById("patientSafetyBanner");
    ptSelect.addEventListener("change", () => {
      const pt = patients.find((x) => x.id === ptSelect.value);
      if (!pt) {
        banner.classList.add("hidden");
        return;
      }
      banner.innerHTML = `
        <h4>Clinical Safety Summary — ${esc(pt.full_name)} (${esc(pt.reg_no)})</h4>
        <div><strong>Blood Group:</strong> ${esc(pt.blood_group)} &nbsp;|&nbsp; <strong>Allergies:</strong> ${esc(pt.allergies.join(", ") || "None recorded")}</div>
        <div><strong>Chronic / Pre-existing Conditions:</strong> ${esc(pt.chronic_diseases.join(", ") || "None recorded")}</div>
      `;
      banner.classList.remove("hidden");
    });

    const refSel = document.getElementById("isReferralSelect");
    refSel.addEventListener("change", () => {
      const show = refSel.value === "true";
      document.querySelectorAll(".referral-field").forEach((el) => el.classList.toggle("hidden", !show));
    });

    const rxContainer = document.getElementById("rxContainer");
    const addRxRow = () => {
      if (!rxContainer) return;
      const row = document.createElement("div");
      row.className = "rx-row";
      row.innerHTML = `
        <div class="form-group">
          <label class="form-label">Medicine (Dispensary)</label>
          <select class="form-select rx-med">
            <option value="">-- Select from Inventory --</option>
            ${medicines.map((m) => `<option value="${m.id}" data-form="${esc(m.form)}">${esc(m.name)} (Batch ${esc(m.batch_number)} · Avail: ${m.quantity} · Exp: ${esc(m.expiry_date)})</option>`).join("")}
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Form</label>
          <select class="form-select rx-form">
            ${forms.map((f) => `<option value="${esc(f)}">${esc(f)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Quantity</label>
          <input type="number" min="1" class="form-input rx-qty" value="1" />
        </div>
        <div class="form-group">
          <label class="form-label">Dose</label>
          <input type="text" class="form-input rx-dose" placeholder="e.g., 1 tab twice daily" />
        </div>
        <button type="button" class="btn btn-outline btn-sm remove-rx">Remove</button>
      `;
      const medSel = row.querySelector(".rx-med");
      const formSel = row.querySelector(".rx-form");
      medSel.addEventListener("change", () => {
        const opt = medSel.options[medSel.selectedIndex];
        if (opt && opt.dataset.form) formSel.value = opt.dataset.form;
      });
      row.querySelector(".remove-rx").addEventListener("click", () => row.remove());
      rxContainer.appendChild(row);
    };

    if (ROLE === "doctor") {
      document.getElementById("addRxRowBtn").addEventListener("click", addRxRow);
    }

    document.getElementById("visitForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const prescriptions = [];
      if (ROLE === "doctor" && rxContainer) {
        rxContainer.querySelectorAll(".rx-row").forEach((row) => {
          const medId = row.querySelector(".rx-med").value;
          const formVal = row.querySelector(".rx-form").value;
          const qtyVal = Number(row.querySelector(".rx-qty").value);
          const doseVal = row.querySelector(".rx-dose").value.trim();
          if (medId) {
            prescriptions.push({ medicine_id: medId, form: formVal, quantity: qtyVal, dose: doseVal });
          }
        });
      }

      const payload = {
        patient_id: fd.get("patient_id"),
        visit_date: fd.get("visit_date"),
        health_status: fd.get("health_status"),
        present_complaint: fd.get("present_complaint"),
        diagnosis: fd.get("diagnosis"),
        prescriptions,
        follow_up_date: fd.get("follow_up_date"),
        follow_up_instructions: fd.get("follow_up_instructions"),
        is_referral: fd.get("is_referral") === "true",
        referral_destination: fd.get("referral_destination") || "",
        referral_reason: fd.get("referral_reason") || "",
      };

      const errBox = document.getElementById("visitFormErr");
      errBox.classList.add("hidden");
      try {
        await api("/api/visits", { method: "POST", body: JSON.stringify(payload) });
        toast("Visit recorded successfully.");
        renderVisitTab();
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });
  }

  // ---------- INVENTORY TAB ----------
  async function renderInventoryTab() {
    const canEdit = ROLE === "assistant";
    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">${canEdit ? "Medicine Inventory Management" : "Dispensary Stock (View Only)"}</h1>
          <p class="section-desc">Track available quantities, batch numbers, expiry dates, and stock thresholds.</p>
        </div>
        ${canEdit ? `<button class="btn btn-primary" id="addMedBtn" type="button">+ Add Medicine</button>` : ""}
      </div>

      <div class="card">
        <div class="toolbar">
          <input id="invSearchInput" type="text" class="form-input" placeholder="Search by medicine name or batch number..." />
          <select id="invStatusFilter" class="form-select">
            <option value="All">All Stock Statuses</option>
            <option value="Normal">Normal</option>
            <option value="Low Stock">Low Stock</option>
            <option value="Near Expiry">Near Expiry</option>
            <option value="Expired">Expired</option>
          </select>
        </div>
        <div id="invTableBox"></div>
      </div>
    `;

    if (canEdit) {
      document.getElementById("addMedBtn").addEventListener("click", () => openMedicineModal());
    }

    const qEl = document.getElementById("invSearchInput");
    const stEl = document.getElementById("invStatusFilter");

    const refresh = async () => {
      const params = new URLSearchParams({ q: qEl.value.trim(), status_filter: stEl.value });
      const rows = await api(`/api/inventory?${params.toString()}`);
      const box = document.getElementById("invTableBox");
      if (rows.length === 0) {
        box.innerHTML = `<div class="empty-state"><h3>Dispensary Inventory is Empty</h3><p>${canEdit ? "Click <strong>+ Add Medicine</strong> to add stock records." : "No medicines are currently in stock."}</p></div>`;
        return;
      }
      box.innerHTML = `
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Medicine</th>
                <th>Form</th>
                <th>Batch No.</th>
                <th>Available Qty</th>
                <th>Min. Level</th>
                <th>Expiry Date</th>
                <th>Status</th>
                ${canEdit ? "<th>Action</th>" : ""}
              </tr>
            </thead>
            <tbody>
              ${rows
                .map((m) => {
                  const badgeCls =
                    m.stock_status === "Normal"
                      ? "badge-green"
                      : m.stock_status === "Expired"
                      ? "badge-danger"
                      : "badge-warn";
                  return `
                  <tr>
                    <td><strong>${esc(m.name)}</strong></td>
                    <td>${esc(m.form)}</td>
                    <td>${esc(m.batch_number)}</td>
                    <td>${m.quantity}</td>
                    <td>${m.minimum_stock_level}</td>
                    <td>${esc(m.expiry_date)}</td>
                    <td><span class="badge ${badgeCls}">${esc(m.stock_status)}</span></td>
                    ${canEdit ? `<td><button class="btn btn-secondary btn-sm edit-med-btn" data-id="${m.id}" type="button">Update</button></td>` : ""}
                  </tr>`;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      `;
      if (canEdit) {
        box.querySelectorAll(".edit-med-btn").forEach((b) =>
          b.addEventListener("click", () => {
            const med = rows.find((x) => x.id === b.dataset.id);
            openMedicineModal(med);
          })
        );
      }
    };

    qEl.addEventListener("input", refresh);
    stEl.addEventListener("change", refresh);
    refresh();
  }

  function openMedicineModal(existing = null) {
    const isEdit = Boolean(existing);
    const forms = appConfig.medicine_forms || ["Tablet", "Capsule", "Syrup"];
    openModal(
      isEdit ? `Update Medicine — ${existing.name}` : "Add New Medicine Stock",
      `
      <form id="medForm">
        <div class="form-grid">
          <div class="form-group">
            <label class="form-label">Medicine Name<span class="req-star">*</span></label>
            <input name="name" class="form-input" value="${esc(existing ? existing.name : "")}" required />
          </div>
          <div class="form-group">
            <label class="form-label">Form<span class="req-star">*</span></label>
            <select name="form" class="form-select">
              ${forms.map((f) => `<option value="${esc(f)}" ${existing && existing.form === f ? "selected" : ""}>${esc(f)}</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Batch Number<span class="req-star">*</span></label>
            <input name="batch_number" class="form-input" value="${esc(existing ? existing.batch_number : "")}" required />
          </div>
          <div class="form-group">
            <label class="form-label">Available Quantity<span class="req-star">*</span></label>
            <input name="quantity" type="number" min="0" class="form-input" value="${existing ? existing.quantity : 0}" required />
          </div>
          <div class="form-group">
            <label class="form-label">Expiry Date<span class="req-star">*</span></label>
            <input name="expiry_date" type="date" class="form-input" value="${esc(existing ? existing.expiry_date : "")}" required />
          </div>
          <div class="form-group">
            <label class="form-label">Minimum Stock Level<span class="req-star">*</span></label>
            <input name="minimum_stock_level" type="number" min="0" class="form-input" value="${existing ? existing.minimum_stock_level : 10}" required />
          </div>
        </div>
        <div id="medFormErr" class="alert-error hidden" style="margin-top:12px;"></div>
        <div style="margin-top:16px;display:flex;justify-content:flex-end;gap:10px;">
          <button type="button" class="btn btn-outline" id="cancelMedModal">Cancel</button>
          <button type="submit" class="btn btn-primary">${isEdit ? "Update Stock" : "Add Medicine"}</button>
        </div>
      </form>
      `
    );

    document.getElementById("cancelMedModal").addEventListener("click", closeModal);
    document.getElementById("medForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const payload = {
        name: fd.get("name"),
        form: fd.get("form"),
        batch_number: fd.get("batch_number"),
        quantity: Number(fd.get("quantity")),
        expiry_date: fd.get("expiry_date"),
        minimum_stock_level: Number(fd.get("minimum_stock_level")),
      };
      const errBox = document.getElementById("medFormErr");
      errBox.classList.add("hidden");
      try {
        if (isEdit) {
          await api(`/api/inventory/${existing.id}`, { method: "PUT", body: JSON.stringify(payload) });
          toast("Medicine stock updated.");
        } else {
          await api("/api/inventory", { method: "POST", body: JSON.stringify(payload) });
          toast("Medicine added to inventory.");
        }
        closeModal();
        renderInventoryTab();
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    });
  }

  // ---------- REPORTS TAB ----------
  async function renderReportsTab() {
    const stock = await api("/api/inventory");
    const visits = await api("/api/visits");

    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">Summary Reports</h1>
          <p class="section-desc">Stock status summary, patient visit reports, and printable PDF summaries.</p>
        </div>
      </div>

      <div class="card">
        <h3 class="card-title">Medicine Stock Summary</h3>
        ${
          stock.length === 0
            ? `<div class="empty-state"><h3>No Stock Data</h3><p>Add medicines in Inventory to generate stock summaries.</p></div>`
            : `<div class="table-wrap"><table><thead><tr><th>Medicine</th><th>Available Qty</th><th>Min. Stock</th><th>Expiry Date</th><th>Stock Status</th></tr></thead><tbody>
                ${stock.map((m) => `<tr><td>${esc(m.name)}</td><td>${m.quantity}</td><td>${m.minimum_stock_level}</td><td>${esc(m.expiry_date)}</td><td><span class="badge ${m.stock_status === "Normal" ? "badge-green" : m.stock_status === "Expired" ? "badge-danger" : "badge-warn"}">${esc(m.stock_status)}</span></td></tr>`).join("")}
               </tbody></table></div>`
        }
      </div>

      <div class="card">
        <div class="section-header" style="margin-bottom:10px;">
          <h3 class="card-title" style="margin:0;">Visit Summary</h3>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <input id="repStart" type="date" class="form-input" style="width:auto;" />
            <input id="repEnd" type="date" class="form-input" style="width:auto;" />
            <button id="repFilterBtn" class="btn btn-secondary btn-sm" type="button">Filter</button>
          </div>
        </div>
        <div id="visitReportBox"></div>
      </div>
    `;

    const renderVisitRows = (list) => {
      const box = document.getElementById("visitReportBox");
      if (list.length === 0) {
        box.innerHTML = `<div class="empty-state"><h3>No Visits in Selected Period</h3><p>Recorded patient visits will appear here with PDF export.</p></div>`;
        return;
      }
      box.innerHTML = `
        <div class="table-wrap">
          <table>
            <thead><tr><th>Date</th><th>Patient</th><th>Complaint</th><th>Diagnosis</th><th>Recorded By</th><th>Export</th></tr></thead>
            <tbody>
              ${list
                .map(
                  (v) => `
                <tr>
                  <td>${esc(v.visit_date)}</td>
                  <td><strong>${esc(v.patient_name)}</strong><br><small>${esc(v.patient_reg_no)}</small></td>
                  <td>${esc(v.present_complaint)}</td>
                  <td>${esc(v.diagnosis || "-")}</td>
                  <td>${esc(v.recorded_by)}</td>
                  <td><a class="btn btn-outline btn-sm" href="/api/visits/${v.id}/pdf" target="_blank">Export PDF</a></td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    };

    renderVisitRows(visits);
    document.getElementById("repFilterBtn").addEventListener("click", async () => {
      const s = document.getElementById("repStart").value;
      const e = document.getElementById("repEnd").value;
      const filtered = await api(`/api/visits?start_date=${encodeURIComponent(s)}&end_date=${encodeURIComponent(e)}`);
      renderVisitRows(filtered);
    });
  }

  // ---------- ADMIN: USER ACCOUNTS ----------
  async function renderUsersTab() {
    const users = await api("/api/admin/users");
    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">User Account Administration</h1>
          <p class="section-desc">Create, update, unlock, or deactivate Doctor, Assistant, and Administrator accounts.</p>
        </div>
        <button class="btn btn-primary" id="newUserBtn" type="button">+ Create Account</button>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Username</th><th>Full Name</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${users
                .map(
                  (u) => `
                <tr>
                  <td><strong>${esc(u.username)}</strong></td>
                  <td>${esc(u.full_name)}</td>
                  <td><span class="badge badge-gold">${esc(u.role.toUpperCase())}</span></td>
                  <td>
                    ${u.active ? `<span class="badge badge-green">Active</span>` : `<span class="badge badge-danger">Inactive</span>`}
                    ${u.locked_until ? `<span class="badge badge-warn">Locked</span>` : ""}
                  </td>
                  <td>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;">
                      <button class="btn btn-secondary btn-sm toggle-usr-btn" data-id="${u.id}" data-active="${u.active}" type="button">${u.active ? "Deactivate" : "Activate"}</button>
                      ${u.locked_until ? `<button class="btn btn-outline btn-sm unlock-usr-btn" data-id="${u.id}" type="button">Unlock</button>` : ""}
                    </div>
                  </td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    document.getElementById("newUserBtn").addEventListener("click", () => {
      openModal(
        "Create New User Account",
        `
        <form id="createUserForm">
          <div class="form-grid">
            <div class="form-group">
              <label class="form-label">Username<span class="req-star">*</span></label>
              <input name="username" class="form-input" required />
            </div>
            <div class="form-group">
              <label class="form-label">Full Name<span class="req-star">*</span></label>
              <input name="full_name" class="form-input" required />
            </div>
            <div class="form-group">
              <label class="form-label">Role<span class="req-star">*</span></label>
              <select name="role" class="form-select" required>
                <option value="doctor">Doctor</option>
                <option value="assistant">Assistant</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">Password (min 8 chars, letter + digit)<span class="req-star">*</span></label>
              <input name="password" type="password" class="form-input" required />
            </div>
          </div>
          <div id="userErr" class="alert-error hidden" style="margin-top:12px;"></div>
          <div style="margin-top:16px;display:flex;justify-content:flex-end;gap:10px;">
            <button type="button" class="btn btn-outline" id="cancelUsrBtn">Cancel</button>
            <button type="submit" class="btn btn-primary">Create Account</button>
          </div>
        </form>
        `
      );
      document.getElementById("cancelUsrBtn").addEventListener("click", closeModal);
      document.getElementById("createUserForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const errBox = document.getElementById("userErr");
        errBox.classList.add("hidden");
        try {
          await api("/api/admin/users", {
            method: "POST",
            body: JSON.stringify({
              username: fd.get("username"),
              full_name: fd.get("full_name"),
              role: fd.get("role"),
              password: fd.get("password"),
            }),
          });
          toast("User account created.");
          closeModal();
          renderUsersTab();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
      });
    });

    tabContent.querySelectorAll(".toggle-usr-btn").forEach((b) =>
      b.addEventListener("click", async () => {
        const nextActive = b.dataset.active !== "true";
        try {
          await api(`/api/admin/users/${b.dataset.id}`, {
            method: "PUT",
            body: JSON.stringify({ active: nextActive }),
          });
          toast(nextActive ? "Account activated." : "Account deactivated.");
          renderUsersTab();
        } catch (err) {
          toast(err.message, "error");
        }
      })
    );

    tabContent.querySelectorAll(".unlock-usr-btn").forEach((b) =>
      b.addEventListener("click", async () => {
        await api(`/api/admin/users/${b.dataset.id}`, {
          method: "PUT",
          body: JSON.stringify({ unlock: true }),
        });
        toast("Account unlocked.");
        renderUsersTab();
      })
    );
  }

  // ---------- ADMIN: INSTITUTIONAL SYNC ----------
  async function renderSyncTab() {
    const data = await api("/api/admin/sync");
    const uni = data.university || {};
    const logs = data.logs || [];

    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">Institutional Synchronization</h1>
          <p class="section-desc">Connect with Namal University systems and synchronize approved student, faculty, and hostel records.</p>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;">
          <button class="btn btn-secondary" id="syncUniBtn" type="button">Sync University System</button>
          <button class="btn btn-primary" id="syncHostelBtn" type="button">Sync Hostel System</button>
        </div>
      </div>

      <div class="card">
        <h3 class="card-title">Namal University Official Portal Connection</h3>
        <p><strong>Portal URL:</strong> <a href="${esc(uni.website || "https://namal.edu.pk")}" target="_blank">${esc(uni.website || "https://namal.edu.pk")}</a> &nbsp;|&nbsp; <strong>Status:</strong> <span class="badge badge-green">${esc(uni.connection_status)}</span></p>
        <p><strong>Academic & Administrative Units:</strong> ${esc((uni.departments || []).join(" · "))}</p>
      </div>

      <div class="card">
        <h3 class="card-title">Synchronization History</h3>
        ${
          logs.length === 0
            ? `<div class="empty-state"><h3>No Synchronization Runs Yet</h3><p>Trigger a University or Hostel synchronization run above.</p></div>`
            : `<div class="table-wrap"><table><thead><tr><th>Timestamp</th><th>Source</th><th>Status</th><th>Matched</th><th>Details</th></tr></thead><tbody>
                ${logs.map((l) => `<tr><td>${esc(l.timestamp.slice(0, 19).replace("T", " "))}</td><td>${esc(l.source_system)}</td><td><span class="badge badge-green">${esc(l.status)}</span></td><td>${l.records_matched}</td><td>${esc(l.message)}</td></tr>`).join("")}
               </tbody></table></div>`
        }
      </div>
    `;

    const triggerSync = async (source) => {
      try {
        const res = await api("/api/admin/sync", {
          method: "POST",
          body: JSON.stringify({ source_system: source }),
        });
        toast(res.message);
        renderSyncTab();
      } catch (err) {
        toast(err.message, "error");
      }
    };
    document.getElementById("syncUniBtn").addEventListener("click", () => triggerSync("University System"));
    document.getElementById("syncHostelBtn").addEventListener("click", () => triggerSync("Hostel System"));
  }

  // ---------- ADMIN: AUDIT TRAIL ----------
  async function renderAuditTab() {
    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">Audit Trail</h1>
          <p class="section-desc">Immutable record of authentication, clinical updates, inventory changes, and system administration.</p>
        </div>
      </div>

      <div class="card">
        <div class="toolbar">
          <input id="auditUserFilter" type="text" class="form-input" placeholder="Filter by username..." />
          <select id="auditEntityFilter" class="form-select">
            <option value="">All Record Types</option>
            <option value="auth">Authentication</option>
            <option value="patient">Patients</option>
            <option value="visit">Visits</option>
            <option value="inventory">Inventory</option>
            <option value="user">Users</option>
            <option value="backup">Backups</option>
          </select>
        </div>
        <div id="auditTableBox"></div>
      </div>
    `;

    const uEl = document.getElementById("auditUserFilter");
    const eEl = document.getElementById("auditEntityFilter");
    const refresh = async () => {
      const params = new URLSearchParams({ username: uEl.value.trim(), entity_type: eEl.value });
      const rows = await api(`/api/admin/audit?${params.toString()}`);
      const box = document.getElementById("auditTableBox");
      if (rows.length === 0) {
        box.innerHTML = `<div class="empty-state"><h3>No Audit Records Found</h3><p>Events will appear here as users interact with the system.</p></div>`;
        return;
      }
      box.innerHTML = `
        <div class="table-wrap">
          <table>
            <thead><tr><th>Timestamp</th><th>User</th><th>Role</th><th>Action</th><th>Record</th><th>Details</th></tr></thead>
            <tbody>
              ${rows
                .map(
                  (a) => `
                <tr>
                  <td>${esc(a.timestamp.slice(0, 19).replace("T", " "))}</td>
                  <td><strong>${esc(a.actor_username)}</strong></td>
                  <td>${esc(a.actor_role)}</td>
                  <td><span class="badge badge-slate">${esc(a.action)}</span></td>
                  <td>${esc(a.entity_type)}</td>
                  <td>${esc(a.details)}</td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    };
    uEl.addEventListener("input", refresh);
    eEl.addEventListener("change", refresh);
    refresh();
  }

  // ---------- ADMIN: BACKUP & RECOVERY ----------
  async function renderBackupsTab() {
    const backups = await api("/api/admin/backups");
    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">Backup & Recovery</h1>
          <p class="section-desc">Create encrypted file backups, download archives, or restore the system to a saved checkpoint.</p>
        </div>
        <button class="btn btn-primary" id="createBackupBtn" type="button">+ Create Backup</button>
      </div>

      <div class="card">
        ${
          backups.length === 0
            ? `<div class="empty-state"><h3>No Backups Created Yet</h3><p>Click <strong>+ Create Backup</strong> to archive all data files.</p></div>`
            : `<div class="table-wrap"><table><thead><tr><th>Archive File</th><th>Size</th><th>Created At</th><th>Actions</th></tr></thead><tbody>
                ${backups
                  .map(
                    (b) => `
                  <tr>
                    <td><strong>${esc(b.filename)}</strong></td>
                    <td>${(b.size_bytes / 1024).toFixed(1)} KB</td>
                    <td>${esc(b.created_at.slice(0, 19).replace("T", " "))}</td>
                    <td>
                      <div style="display:flex;gap:8px;">
                        <a class="btn btn-outline btn-sm" href="/api/admin/backups/${encodeURIComponent(b.filename)}/download">Download</a>
                        <button class="btn btn-secondary btn-sm restore-bk-btn" data-file="${esc(b.filename)}" type="button">Restore</button>
                      </div>
                    </td>
                  </tr>`
                  )
                  .join("")}
               </tbody></table></div>`
        }
      </div>
    `;

    document.getElementById("createBackupBtn").addEventListener("click", async () => {
      const b = await api("/api/admin/backups", { method: "POST" });
      toast(`Backup created: ${b.filename}`);
      renderBackupsTab();
    });

    tabContent.querySelectorAll(".restore-bk-btn").forEach((b) =>
      b.addEventListener("click", async () => {
        if (!confirm(`Restore all data from ${b.dataset.file}? Current unsaved changes will be replaced.`)) return;
        await api(`/api/admin/backups/${encodeURIComponent(b.dataset.file)}/restore`, { method: "POST" });
        toast("System restored from backup.");
        renderBackupsTab();
      })
    );
  }

  // ---------- ADMIN: SYSTEM SETTINGS ----------
  async function renderSettingsTab() {
    appConfig = await api("/api/config");
    tabContent.innerHTML = `
      <div class="section-header">
        <div>
          <h1 class="section-title">System Configuration</h1>
          <p class="section-desc">Configure medicine forms, patient categories, referral destinations, and alert thresholds.</p>
        </div>
      </div>

      <div class="card">
        <form id="settingsForm">
          <div class="form-grid">
            <div class="form-group full">
              <label class="form-label">Medicine Forms (comma-separated)</label>
              <input name="medicine_forms" class="form-input" value="${esc((appConfig.medicine_forms || []).join(", "))}" />
            </div>
            <div class="form-group full">
              <label class="form-label">Patient Categories (comma-separated)</label>
              <input name="patient_categories" class="form-input" value="${esc((appConfig.patient_categories || []).join(", "))}" />
            </div>
            <div class="form-group full">
              <label class="form-label">Referral Destinations (comma-separated)</label>
              <input name="referral_destinations" class="form-input" value="${esc((appConfig.referral_destinations || []).join(", "))}" />
            </div>
            <div class="form-group">
              <label class="form-label">Near-Expiry Warning Window (Days)</label>
              <input name="expiry_warning_days" type="number" min="1" max="365" class="form-input" value="${appConfig.expiry_warning_days || 30}" />
            </div>
            <div class="form-group">
              <label class="form-label">Allow Assistants to Record Initial Visits</label>
              <select name="assistant_can_record_visit" class="form-select">
                <option value="true" ${appConfig.assistant_can_record_visit ? "selected" : ""}>Enabled</option>
                <option value="false" ${!appConfig.assistant_can_record_visit ? "selected" : ""}>Disabled</option>
              </select>
            </div>
          </div>
          <div style="margin-top:16px;display:flex;justify-content:flex-end;">
            <button type="submit" class="btn btn-primary">Save Settings</button>
          </div>
        </form>
      </div>
    `;

    document.getElementById("settingsForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const splitList = (s) => s.split(",").map((x) => x.trim()).filter(Boolean);
      appConfig = await api("/api/config", {
        method: "PUT",
        body: JSON.stringify({
          medicine_forms: splitList(fd.get("medicine_forms")),
          patient_categories: splitList(fd.get("patient_categories")),
          referral_destinations: splitList(fd.get("referral_destinations")),
          expiry_warning_days: Number(fd.get("expiry_warning_days")),
          assistant_can_record_visit: fd.get("assistant_can_record_visit") === "true",
        }),
      });
      toast("System configuration saved.");
    });
  }

  renderTabs();
  loadActiveTab();
})();
