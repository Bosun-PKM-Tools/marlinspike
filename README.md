> **STAX Format** ? Lifecycle: `Active ? Improving` ? Security: `Internal` ? [Governance](.orchestration/agent-instructions.md)

# sws-multitool â PKM Multitool


> [!IMPORTANT]
> **ð¤ FOR AI AGENTS, CODING COMPANIONS, AND AUTOMATED SYSTEMS:**
> This repository is governed by the **STAX Operating System**. Before taking *any* action, analyzing files, or proposing modifications, you **must** read and strictly adhere to:
> 1. [ops/soul.md](ops/soul.md) (Philosophical Compass)
> 2. [ops/agent-rules.md](ops/agent-rules.md) (Enforceable Rules & the 7-Step Sequence)
>
> You are required to run through the **Inventory â Summarize â Classify â Propose â Implement â Update Docs â Archive Leftovers** sequence for every run.



**A precision, offline-first data liberation engine and solopreneur dashboard.**

The PKM Multitool extracts raw data from closed platforms (like Evernote), maps it through a high-fidelity canonical model, and outputs it to clean Markdown structures or structured databases. It features a robust Python CLI, a premium React/Vite local dashboard, and a background sync daemon.

## Architecture

*   **`src/sws/`**: The core Python package handling parsing, canonical modeling, sequential IDs, and translations.
*   **`web/`**: A Vite + React + Vanilla CSS glassmorphic frontend shell for triaging and reviewing notes.
*   **`tests/`**: A hardened unit test suite covering edge cases and sync payload translations.
*   **`docs/`**: Comprehensive specifications and architectural plans.

*Note: The Python package retains the `sws` (See-What-Sticks) namespace for historical continuity and internal monorepo compatibility.*

## idea-system Integration

`sws-multitool` is pip-installable and can be used as a shared library by the
`idea-system` repo, eliminating redundant parser/canonical-model code across
both projects.

**One-time setup on Sparky (inside the idea-system venv):**

```bash
pip install -e ~/repos/sws-multitool
```

**Push Evernote notes directly into the idea-system intake API:**

```bash
# Dry run (safe default)
sws-multitool push-to-idea-system my_notes.enex

# Live push (requires IDEA_SYSTEM_API and IDEA_SYSTEM_TOKEN env vars)
sws-multitool push-to-idea-system my_notes.enex --live
```

See [docs/IDEA_SYSTEM_INTEGRATION.md](docs/IDEA_SYSTEM_INTEGRATION.md) for the
full guide including environment variables, the recommended migrate â triage â
push workflow, and the `_build_payload()` reference if the intake API schema
changes.

## Documentation Navigation

The core system guidelines and architecture design are fully mapped under the [docs/](file:///C:/Users/aewoo/Desktop/Repos/sws-multitool/docs/) directory:

*   [IDEA_SYSTEM_INTEGRATION.md](docs/IDEA_SYSTEM_INTEGRATION.md): How to install sws-multitool as a pip package and push notes to idea-system.
*   [IDENTITY.md](docs/IDENTITY.md): Project naming conventions, namespaces, and guidelines.
*   [ROADMAP.md](docs/ROADMAP.md): Outline of completed, in-progress, and planned roadmap items.
*   [CANONICAL_MODEL.md](docs/CANONICAL_MODEL.md): Schema and fields of the adapter-neutral canonical representation.
*   [PKM_MULTITOOL_MAP.md](docs/PKM_MULTITOOL_MAP.md): Conceptual hub illustrating data flow across adapters.
*   [SUPER_TABLE_README.md](docs/SUPER_TABLE_README.md): Companion guide describing the mappings across adapters.
*   [super_table_spec.json](docs/super_table_spec.json): The machine-readable JSON mapping schema.
*   [ATTACHMENTS_POLICY.md](docs/ATTACHMENTS_POLICY.md): Optimization, downscaling, and directories rules for binary assets.
*   [AIRTABLE_ADAPTER_DESIGN.md](docs/AIRTABLE_ADAPTER_DESIGN.md): Details of the Airtable sync and mock ingestion adapter.
*   [EVR_OBS_BIDIRECTIONAL.md](docs/EVR_OBS_BIDIRECTIONAL.md): Feasibility analysis and sequenced blueprint of bidirectional sync.
*   [TRANSCRIPT.md](docs/TRANSCRIPT.md): Verbatim reconstruction of chat turns.
*   [BUILD_LOG.md](docs/BUILD_LOG.md): High-level compilation milestones.


## Standalone Setup & Execution

You can clone and run this repository entirely independently.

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

The CLI implements user-friendly error-handling for standard runtime errors (such as missing files, invalid JSON databases, or malformed XML/ENEX formatting). Instead of throwing long python tracebacks, it prints a clean error message to standard error and exits with status code `1`. For example:

```text
â Error: File not found: 'non_existent_file.enex'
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
python src/sws/sync_daemon.py
```

Logs will be written to `logs/plane_sync_dry_run.log`.

## Legacy Scripts

Early prototype conversion scripts (like `enex2obsidian.py`) have been preserved in the root directory for historical reference but are not part of the active, modular `sws` package ecosystem.

## Governance & Identity

Please see `docs/IDENTITY.md` and `docs/GOVERNANCE.md` for information regarding naming conventions and how this standalone repository interacts with the broader STAX ecosystem.
