# Namal-MedCare (NMC)

Digital patient record, visit management, and dispensary inventory system for the **Namal University, Mianwali — Medical Unit**.

## Quick Start

1. Install dependencies (if not already installed):
   ```bash
   pip install -r requirements.txt
   ```
2. Start the application:
   ```bash
   python3 run.py
   ```
3. Open your browser to `http://127.0.0.1:8000/login` (automatically opens on desktop).

## Initial Accounts

On first launch, all patient, visit, inventory, audit, and synchronization records start completely empty. Use these initial accounts to sign in and begin adding data step by step:

| Role | Username | Password |
| :--- | :--- | :--- |
| Doctor | `doctor` | `Doctor@2026` |
| Assistant | `assistant` | `Assist@2026` |
| Administrator | `admin` | `Admin@2026` |

## File-Based Storage

All application data is persisted locally in `data/` using atomic JSON writes and encrypted sensitive clinical fields, with full `.zip` backups stored in `backups/`.
