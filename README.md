# STAX PKM Multitool

**A precision, offline-first data liberation engine and solopreneur dashboard.**

The STAX PKM Multitool extracts raw data from closed platforms (like Evernote), maps it through a high-fidelity canonical model, and outputs it to clean Markdown structures or structured databases. It features a robust Python CLI, a premium React/Vite local dashboard, and a background sync daemon.

## Architecture

*   **`src/sws/`**: The core Python package handling parsing, canonical modeling, sequential IDs, and translations.
*   **`web/`**: A Vite + React + Vanilla CSS glassmorphic frontend shell for triaging and reviewing notes.
*   **`tests/`**: A hardened `unittest` suite covering edge cases and sync payload translations.
*   **`docs/`**: Comprehensive specifications and architectural plans.

*Note: The Python package retains the `sws` (See-What-Sticks) namespace for historical continuity and internal monorepo compatibility.*

## Standalone Setup & Execution

You can clone and run this repository entirely independently of the STAX command center monorepo.

### 1. Python Environment Setup

```bash
# Install requirements
pip install -r requirements.txt
```

### 2. Running the CLI & Tests

The CLI commands (`migrate`, `triage`) can be executed locally. To run the tests, ensure `src` is in your PYTHONPATH:

```powershell
# Run the test suite
$env:PYTHONPATH="src"; python -m unittest tests/test_sws.py

# Run the CLI
python src/sws/cli.py --help
```

### 3. Running the React Dashboard

The frontend is a lightweight SPA built with Vite.

```bash
cd web
npm install
npm run dev
```

### 4. Running the Sync Daemon

The sync daemon translates canonical data into Plane REST payloads. In standalone mode, it defaults to a safe dry-run logging mode using local paths:

```bash
python src/sws/sync_daemon.py --dry-run
```

Logs will be written to `logs/plane_sync_dry_run.log`.

## Legacy Scripts

Early prototype conversion scripts (like `enex2obsidian.py`) have been preserved in the root directory for historical reference but are not part of the active, modular `sws` package ecosystem.

## Governance & Identity

Please see `docs/IDENTITY.md` and `docs/GOVERNANCE.md` for information regarding naming conventions and how this standalone repository interacts with the broader STAX ecosystem.
