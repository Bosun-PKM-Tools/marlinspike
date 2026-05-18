# STAX PKM Multitool: Frontend Architecture Specification

This document details the frontend architecture, folder organization, state management, and CLI boundaries for the premium **STAX PKM Multitool Local Dashboard UI**.

---

## 1. Project Directory Structure

The frontend shell is scaffolding under `/web` as a highly performant React + Vite single-page application (SPA).

```
web/
├── index.html                   # Entry page template
├── package.json                 # Node modules & build tasks
├── vite.config.js               # Dev server and static bundle options
└── src/
    ├── main.jsx                 # Scaffolding entry point
    ├── index.css                # Global Vanilla CSS tokens & variables
    ├── components/              # Isolated, reusable presentation blocks
    │   ├── Sidebar.jsx          # Sidebar filters and branding logo
    │   ├── OpportunityPlot.jsx  # WebGL 3D scatter chart (Plotly.js)
    │   ├── NoteGrid.jsx         # Card view displaying note list
    │   ├── NoteDetail.jsx       # Sliding right drawer displaying GFM text
    │   └── TriagePanel.jsx      # Numerical quick rating entry (1-10 keys)
    ├── hooks/                   # Custom utility logic
    │   └── useKeyboardTriage.js # Keydown hooks for lightning triage
    └── state/
        └── NoteContext.jsx      # Simple React state wrapper for data fixtures
```

---

## 2. CLI & Backend Boundaries: Offline-First Constraints

To comply with the **STAX Soul** (zero monthly subscription costs, offline security, clean local storage):
*   **Static Fixture Generation**: The frontend does not write directly to server databases. Instead, the SWS CLI acts as the secure compiler, exporting clean canonical databases to `stax/data/canonical_notes.json`.
*   **Static Asset Middleware**: Large images or XML vectors are served as local files via relative URLs (`/attachments/notes/<note-id>/`) resolving directly against the static Obsidian Vault cache.
*   **WebSocket Hot Reload**: In production, the React client listens to local port `8080` (WebSocket) and swaps note lists dynamically whenever the background sync daemon or importer updates the dataset on disk.

---

## 3. "Logic Mode" Toggle & Transparency

To keep internal priority algorithms completely transparent, the dashboard implements a core **Logic Mode** toggle:

```
+=========================================+
| [Logic Mode: ON]                        |
|                                         |
|  - Card ID0000021 displays:             |
|    "Score: 17 (Excitement: 9 | Profit: 8)"
|  - Renders dynamic lane cutoffs.         |
|  - Overlays opportunity chart vectors.   |
+=========================================+
```
*   **Formula Transparency**: Disables generic rating badges, showing the raw calculations on all screens.
*   **Percentile Calculations**: Renders exact local percentile positions relative to other ideas inside the same Solopreneur product lane.
