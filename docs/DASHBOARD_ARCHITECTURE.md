# STAX Idea System: Local Dashboard UI Product Architecture

Author: Alan Woodyard

This document outlines the product architecture, stack choices, and offline synchronization strategies for the **STAX "Spotify for Ideas" Local Dashboard UI**.

---

## 1. Frontend Stack Decision & Rationale

To build a premium, transparent, glassmorphic solopreneur utility that runs client-side at zero hosting costs, we utilize the following frontend stack:

```
+-------------------------------------------------------------+
|               React v18 + Vite Developer Server             |
|  - Fast hot-module-reloading (HMR) during triage.           |
|  - Client-side static rendering with zero server overhead.  |
+-------------------------------------------------------------+
                              |
                              v
+-------------------------------------------------------------+
|             Vanilla CSS3 (with Custom Variables)            |
|  - Full control over glassmorphism backdrop-filters.        |
|  - HSL-driven harmonious theme tokens.                      |
|  - Zero bundle bloat. No complex utility engine overhead.   |
+-------------------------------------------------------------+
                              |
                              v
+-------------------------------------------------------------+
|             Lucide-React Icons & Plotly.js (WebGL)          |
|  - SVG micro-icon pack with smooth hover animations.        |
|  - High-performance, WebGL-accelerated 3D opportunity plot. |
+-------------------------------------------------------------+
```

### Stack Selection Justifications:
* **React + Vite**: Enables modular component isolation (Inbox, Triage Panel, Detail Drawer, Logic Mode). Compiles to a highly compressed, zero-cost static HTML/JS package that can be opened locally in a browser without complex databases or servers.
* **Vanilla CSS**: Gives us precise control over CSS `backdrop-filter: blur()`, frosted transparent borders, glowing neon neon-cyan/neon-purple box shadows, and smooth hardware-accelerated animations that Tailwind utility classes make highly verbose.
* **Offline-First Vibe**: Aligns with the **STAX Soul**, avoiding subscriptions, running fast on standard local workstations, and having zero developer/server runtime maintenance.

---

## 2. Local Asset Storage & Media Pipeline

A premium dashboard experience must load high-resolution mockups, diagrams, and vector assets instantly:

```mermaid
graph LR
    A[Obsidian Notes / Airtable Cache] -->|Attachment Scanner| B[Pillow Compression Engine]
    B -->|Downscaled 1500px JPG/PNG| C[Local Vault static directory]
    C -->|Vite Asset Routing| D[Frosted Cards / SVG Vectors UI]
```

1. **Static Attachment Servicing**: The local dashboard serves images and attachments out of the local Obsidian vault's normalized attachments folder: `vault/attachments/notes/<note-id>/`.
2. **Dynamic Vector Injection**: XML `<svg>` files extracted by SWS are read and embedded directly as inline React components, enabling clean CSS hover transitions and responsive resizing.
3. **Bandwidth Preservation**: Large raster images exceeding 1500px are caught by the SWS attachment compression pipeline prior to rendering, keeping memory utilization under 50 MB for the browser.

---

## 3. Data Synchronization & Websocket Daemon

To keep the local UI in lockstep with raw captures and Airtable row edits:
* **The File Watcher Sync Daemon**: A lightweight background daemon (`ops/airtable_sync_daemon.py`) watches the markdown files in Obsidian and the local JSON cache.
* **Local WebSocket Server**: A tiny zero-dependency python WebSockets daemon runs on port `8080`, broadcasting a `db-reload` event whenever a file modification, ENEX import, or Airtable sync completes.
* **Hot-Swapping Store**: The React client listens to `db-reload` and immediately refreshes its local state (stored in a client-side memory store or React Context) without requiring a full page refresh, preserving current scroll positions and search queries.
