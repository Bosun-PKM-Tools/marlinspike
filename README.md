# fid — PKM Multitool

> **STAX Format** • Lifecycle: `Active & Improving` • Security: `Internal` • [Governance](.orchestration/agent-instructions.md)

**A precision, offline-first data liberation engine and solopreneur dashboard.**

The PKM Multitool (`fid`) extracts raw data from legacy platforms (like Evernote), translates it into a high-fidelity canonical format, and exports it to clean Markdown structures (Obsidian vaults) or structured API integrations (Plane, Airtable). It features a robust Python CLI, a premium React/Vite local dashboard, and a background sync daemon.

---

## 🧭 Fitting Out Guide (Onboarding & Configuration)

This guide walks you through setting up `fid` in your personal environment, establishing sync routes, and running the data pipeline.

### 1. Prerequisites & Dependencies

`fid` requires Python 3.10+ and a few system-level dependencies for media downscaling and visual OCR.

#### Native Dependencies
*   **Linux (Ubuntu/Debian):**
    ```bash
    sudo apt-get update && sudo apt-get install -y tesseract-ocr tesseract-ocr-eng
    ```
*   **macOS:**
    ```bash
    brew install tesseract
    ```
*   **Windows:**
    1. Download and run the Tesseract installer from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki).
    2. Ensure Tesseract is installed to the default path: `C:\Program Files\Tesseract-OCR\tesseract.exe` (the library will automatically detect it there) or add the directory to your system `PATH`.

#### Python Package Setup
Clone this repository and install `fid` in editable mode inside your active virtual environment:
```bash
pip install -e .
```
This registers the global `fid` CLI command in your shell.

---

### 2. Core Concepts: Berths, Fairleads, and Routes

*   **Berth (Data Storage Unit):** A destination or storage vault (e.g. your local Obsidian vault or a Backblaze B2 bucket).
*   **Fairlead (Ingest Channels):** A directory watched for incoming files (e.g. `C:\Users\aewoo\drop-kikr`). Files dropped here are synced over Tailscale to the server's staging zone.
*   **Route:** The data translation pipeline (e.g. raw `.enex` or clipper HTML → canonical index database → Obsidian vault).

---

### 3. Setting Up Active Sync (Laptop ➔ VPS)

Your laptop's drops are routed to your VPS (`test-stax`) via Tailscale and Syncthing:
1.  **Laptop watch folder:** `C:\Users\aewoo\drop-kikr`
2.  **VPS staging zone:** `/root/idea-drop`
3.  **Active DB:** SQLite configuration database on the VPS (`/root/repos/idea-system/data/ideas.db`).

Files dropped into `drop-kikr` are synced automatically and processed by the background ingestion loops.

---

### 4. SQLite Configuration Store

`fid` uses a machine-local sqlite table inside `ideas.db` to securely store API keys and credentials (such as Plane, Backblaze B2, or GDrive tokens). Key tokens are encrypted with AES-256 using machine-specific keys to prevent accidental leaks.

To store a credential value:
```bash
# Set a configuration value (stored securely in SQLite)
fid config set b2:bucket:kikr-personal-bucket:key_id "your-key-id"
fid config set b2:bucket:kikr-personal-bucket:application_key "your-app-key"
```

---

### 5. CLI Usage Examples

#### Import Evernote Backup with Resumable Checkpoints
Ingest `.enex` files into an Obsidian vault. If the sync is interrupted, it uses the SQLite database checkpoint registry to skip already processed notes and resumes atomically where it left off:
```bash
fid import /path/to/backup.enex -o /path/to/obsidian/vault --db /path/to/ideas.db
```

#### Visual Crop OCR
Extract text from a specific bounding box `(x, y, width, height)` of an image or a PDF page. For scanned PDFs with no embedded text, it automatically renders the page and falls back to visual raster crop OCR:
```bash
# Image bounding box crop
fid ocr crop /path/to/screenshot.png --box 10 10 200 100

# PDF Page 1 bounding box crop
fid ocr crop /path/to/document.pdf --page 1 --box 50 50 300 150
```

#### DOM Text Density Web Clipper
Clean up scrapbooked HTML pages, extracting only high-density article containers:
```bash
# Simplified mode (strips ads, sidebars, media, and raw link targets)
fid clip https://example.com/article --mode simplified -o my_note.md
```

---

### 6. Managing Server-Side Ingestion Daemons (VPS)

On your VPS (`test-stax`), the ingestion API and directory watcher run as system-level systemd daemons:

*   **Intake API Daemon:** `idea-system-intake-api.service`
*   **Drop Watcher Daemon:** `idea-system-watcher.service`

#### Service Administration Commands:
```bash
# Restart the ingestion services
systemctl restart idea-system-intake-api.service
systemctl restart idea-system-watcher.service

# View live daemon logs
journalctl -u idea-system-intake-api.service -f --no-pager
journalctl -u idea-system-watcher.service -f --no-pager

# Check service status
systemctl status idea-system-intake-api.service
systemctl status idea-system-watcher.service
```

---

## 🛠️ Maintenance & Documentation Checklist

To prevent documentation rot, whenever changes are made to the codebase, you **must** update the corresponding files in this repository.

| Triggering Change | Documentation Files to Update |
| :--- | :--- |
| **New CLI commands, options, or environment variables** | Update the [Fitting Out Guide](#-fitting-out-guide-onboarding--configuration) in `README.md` |
| **Modifications to note metadata, tags, or JSON structure** | Update [docs/CANONICAL_MODEL.md](docs/CANONICAL_MODEL.md) and `docs/super_table_spec.json` |
| **Updates to image downscaling, PDF compression, or asset paths** | Update [docs/ATTACHMENTS_POLICY.md](docs/ATTACHMENTS_POLICY.md) |
| **New features completed or new milestone goals established** | Mark items as completed/add new items in [docs/ROADMAP.md](docs/ROADMAP.md) |

---

## Standalone Environment Testing

You can run the full test suite locally on your computer to verify imports, OCR logic, and sync states:

```powershell
# Set PYTHONPATH to find the src module and run pytest
$env:PYTHONPATH="src"; python -m pytest -s
```
*(Using `-s` is recommended to bypass Python 3.14 console capture warnings.)*

### Marlinspike e2e smoke (local, secrets-free)

One-command functional path covering `/health`, alpha parser jobs, `POST /parse` (markdown + ENEX), and CLI ENEX import:

```powershell
$env:PYTHONPATH="src"; python scripts/e2e_smoke.py
```

Or via unittest:

```powershell
$env:PYTHONPATH="src"; python -m unittest tests.test_e2e_parse tests.test_server_alpha_api -v
```