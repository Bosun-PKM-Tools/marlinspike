# STAX Idea System: Dashboard UI Design Spec & Mockups

Author: Alan Woodyard

This document defines the futuristic visual tokens, interface layout guidelines, and ASCII wireframes for the **STAX "Spotify for Ideas" Dashboard**.

---

## 1. Glassmorphism Design System Tokens

The visual language is premium, futuristic, dark-mode heavy, and elegant, moving away from generic SaaS white boxes toward a clean, glassy solopreneur command console.

```css
:root {
  /* HSL Harmonious Palettes */
  --bg-dark-void: hsl(220, 24%, 7%);
  --bg-glass-frosted: hsla(220, 20%, 12%, 0.65);
  --bg-glass-active: hsla(220, 20%, 20%, 0.8);
  
  /* Glowing Brand Accents */
  --neon-cyan: hsl(180, 100%, 50%);
  --neon-purple: hsl(280, 100%, 65%);
  --neon-amber: hsl(40, 100%, 60%);
  
  /* Text Layers */
  --text-primary: hsl(210, 20%, 98%);
  --text-secondary: hsl(210, 15%, 70%);
  --text-muted: hsl(210, 10%, 45%);
  
  /* Visual Effects */
  --glass-border: 1px solid hsla(210, 20%, 100%, 0.08);
  --glass-glow: 0 8px 32px 0 rgba(0, 0, 0, 0.4);
  --backdrop-blur: blur(16px);
}
```

---

## 2. Complete Layout Wireframe

The dashboard implements a **three-column responsive layout**:
1. **Left Sidebar**: Navigation, Lane Filters, and Logic Mode Toggle.
2. **Main Feed**: Triage/Inbox cards with sequential ID headings and Opportunity charts.
3. **Right Detail Drawer**: Full content viewer, metadata triage options, and graduation triggers.

```
+=============================================================================================+
|  STAX IDEA DASHBOARD  [ Inbox ]  [ Projects ]  [ Sync Queue ]            [o] LOGIC MODE: ON |
+=============================================================================================+
| FILTERS            | MAIN INBOX BROWSE (Top 20% Hot Highlighted) | DETAILED NOTE PREVIEW     |
|                    |                                             |                           |
| Lane:              | +-----------------------------------------+ | ID: ID0000021             |
| [x] Software       | | ID0000021 - Universal PDF Merger [HOT]  | | Title: PDF Bates Stamper  |
| [ ] Branding       | | Niche: Software | Type: Micro-Utility   | | Lane: access-paralegal    |
| [ ] podcasting     | | "A standard electron Bates-stamper..."  | |                           |
|                    | +-----------------------------------------+ | [ METADATA TRIAGE PANEL ] |
| Stages:            |                                             | | Set Excitement: [ 8 ]   |
| [x] Inbox (12)     | +-----------------------------------------+ | | Set Profit:     [ 9 ]   |
| [x] Triage (4)     | | ID0000045 - Podcast Audio Assayer       | | | Set Readiness:  [ 7 ]   |
| [ ] Enriched       | | Niche: podcasting | Type: Sandbox       | | | Set Risk:       [ 3 ]   |
|                    | | "Autonomous podcast audio harvesters..."| | |                         |
| METAPHOR RATINGS   | +-----------------------------------------+ | | [c] Commit | [s] Skip   |
|                    |                                             | |                         |
| Tree: Sapling      | +-----------------------------------------+ | [ GRADUATION CONTROLS ]   |
| Star: Nebula       | | ID0000078 - SVG Inline Vector Importer  | |                           |
|                    | | Niche: see-what-sticks                  | | [ GRADUATE TO PLANE ⚡ ] |
|                    | | "Offline-first XML vector extractor..." | | Status: ELIGIBLE          |
|                    | +-----------------------------------------+ | Queue State: PENDING      |
+=============================================================================================+
```

---

## 3. Core Screen Spec Detail

### 3.1 Main Browse Grid (Inbox / Hot Ideas View)
* Displays cards in a clean multi-grid flex wrap.
* Cards ranked as **"Hot"** (top 20% in their lane) display a dynamic, animated, glowing neon-cyan border (`box-shadow: 0 0 12px var(--neon-cyan)`).
* Displays metadata tags (`[Lane]`, `[Type]`) using small, frosted pills.

### 3.2 Dynamic Right Detail Drawer
* Slides smoothly from the right edge (`transform: translateX(100%)` to `0` with a `0.25s cubic-bezier(0.16, 1, 0.3, 1)` transition).
* Shows the extracted SVG inline attachment thumbnails in a beautiful media preview tray.

### 3.3 Metadata Triage Panel
* An intuitive panel inside the drawer.
* When active, highlights missing properties in neon-amber to draw focus.
* Enables lightning-fast keyboard-only workflows (numbers `1` through `0` keys directly map scores, `enter` saves/commits, `esc` closes the drawer).

### 3.4 Logic Mode Sidebar Drawer
* Displays a detailed breakdown of the ranking parameters.
* Shows the exact score formula (`Excitement + Profit`) and indicates how the current lane's 20% "Hot" cutoff is computed.
* Prevents the platform ranking from ever being a confusing black box.
