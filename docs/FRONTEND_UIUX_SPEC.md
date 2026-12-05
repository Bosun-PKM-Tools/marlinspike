# STAX PKM Multitool: Frontend UI/UX & Journeys Spec

Author: Alan Woodyard

This document designs the primary user flows, transitions, and layout mockups for the **STAX PKM Multitool Local Dashboard**.

---

## 1. Journey 1: Import / Ingest Overview

When starting a data liberation session, the solopreneur requires instant feedback on the conversion process.

### UI Ingestion Progress Grid:
```
+====================================================================+
| [ Ingest Evernote DB ]  Drag & drop a .enex database here or browse|
|                                                                    |
| Ingestion Log:                                                     |
| [✓] Parsed XML records (125 notes)                                 |
| [✓] Extracted 42 embedded vector files (SVG)                       |
| [✓] Downscaled 18 high-resolution images below 1500px              |
| [!] Warning: 3 notes lacked creation dates (backfilled with now)   |
|                                                                    |
| [ CONTINUE TO TRIAGE PANEL ]                                       |
+====================================================================+
```

---

## 2. Journey 2: Browsing & Ratings Triage

An offline browse view that highlights highly lucrative concepts and provides single-click editing of rating metrics.

### Main Grid & Note Drawer Mockup:
```
+===========================================================================================+
|  STAX MULTITOOL BROWSE  [ Filter: All Lanes ]   [ Triage Queue ]        [o] LOGIC MODE: ON|
+===========================================================================================+
| NOTES LIST                               | SLIDING NOTE PREVIEW DRAWER                    |
|                                          |                                                |
| +--------------------------------------+ | ID: ID0000001                                  |
| | ID0000001 - PDF Bates Stamper  [HOT] | | Title: Bates Pagination Tool                  |
| | Score: 17 (Ex: 9 + Pr: 8)            | | Lane: access-paralegal | Type: micro-utility   |
| | "A high-fidelity Bates pagination..."| |                                                |
| +--------------------------------------+ | [✓] Structure: 100% compliant                  |
|                                          | [✓] Link Integrity: 0 broken links             |
| +--------------------------------------+ | [⚠] Lossy Assets: 1 image compressed            |
| | ID0000002 - Podcast Telemetry [NEEDS] | |                                                |
| | Score: 10 (Ex: 5 + Pr: 5)            | | Core Body GFM Content:                         |
| | "Real-time assayer logs..."          | | This utility provides automated paralegal...   |
| +--------------------------------------+ |                                                |
|                                          | [ RATINGS TRIAGE ]  [1] [2] ... [8] [9] [10]   |
|                                          |                                                |
|                                          | [ GRADUATE TO PLANE ⚡ ]                        |
+===========================================================================================+
```

---

## 3. Journey 3: Conversion Fidelity Reports

Every converted card displays a transparent **Fidelity Score Card** in the detail drawer, highlighting any lossy transformations that occurred:

```
┌──────────────────────────────────────────────┐
│ 🛡️ FIDELITY COMPLIANCE REPORT                │
├──────────────────────────────────────────────┤
│ Overall Integrity Score: 92% (High Fidelity) │
│                                              │
│ * Structure Compliance: [■■■■■■■■■■] 100%    │
│ * Metadata Retention:   [■■■■■■■■■■] 100%    │
│ * Asset Quality:        [■■■■■■■■□□] 80%     │
│   (1 large file downscaled to 1500px JPG)    │
│ * Link Persistence:     [■■■■■■■■■■] 100%    │
└──────────────────────────────────────────────┘
```
This ensures the solopreneur knows exactly when data compression or mapping backfills are applied to their notes.
