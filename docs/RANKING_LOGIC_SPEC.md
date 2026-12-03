# STAX Idea System: Ranking & Highlighting Logic Spec

Author: Alan Woodyard

This document details the formulaic calculations, highlighting rules, and "Logic Mode" configurations for ranking ideas in the **STAX Idea System**.

---

## 1. The Core Scoring Formula

To identify solopreneur concepts that combine high internal drive with strong market potential, we compute a simple baseline score:

$$\text{Idea Score} = \text{personal\_excitement} + \text{potential\_profit}$$

### Field Scaling:
* `personal_excitement`: Integer scale from `1` (bored) to `10` (obsessed).
* `potential_profit`: Integer scale from `1` (niche/low ticket) to `10` (high volume/premium utility).
* **Maximum Score**: `20`
* **Minimum Score**: `2`

---

## 2. Defining "Hot" Ideas (Top 20% Cutoff)

Rather than establishing an arbitrary, static score threshold (e.g. "every idea above 15 is hot"), we utilize a dynamic, lane-based percentile cutoff. This accounts for different distributions of ideas across different domains:

$$\text{Hot Status} = \text{Idea Score} \ge \text{80th Percentile of Scores within Lane}$$

### Calculation Rules:
1. **Lane Grouping**: Group all non-archived canonical notes by their `lane` classification.
2. **Sort and Score**: For each lane, sort all notes in descending order of their `Idea Score`.
3. **Determine Threshold**: Find the score threshold that isolates the top 20% of notes in that lane.
   - *Example*: If a lane has 20 ideas, the top 4 ideas with the highest scores are designated as `HOT`.
   - *Tie-Breaker Rule*: If multiple ideas tie at the boundary threshold, the idea with the higher `readiness` score (easier execution) is selected. If they are still tied, both receive `HOT` status.

---

## 3. Highlighting Mechanics

When an idea is designated as `HOT`, the dashboard applies premium highlight triggers:
* **UI Border Glow**: Glow effect matching `--neon-cyan`.
* **Obsidian Tag Injection**: Adds a `#hot` tag to the Obsidian note during markdown exportation.
* **Triage Promotion Priority**: Placed at the top of the queue for the weekly solopreneur review session.

---

## 4. The UI "Logic Mode" Toggle

To prevent these calculations from acting as a confusing black box, the dashboard features a prominent, user-controlled **Logic Mode** toggle in the header.

### When Logic Mode is ON:
1. **Mathematical Overlays**: The simple scores on cards are replaced by the full equation: `Score: 16 (Ex: 8 + Pr: 8)`.
2. **Percentile Indicators**: Displays the card's exact percentile rank within its lane (e.g. `Percentile: 92% | Rank: 2/25`).
3. **Threshold Badges**: Renders the current lane's threshold target in the sidebar (e.g. `Software Hot Cutoff: >= 14`).
4. **Interactive DFI Scatter Plot**: Renders the WebGL opportunity plot, placing a boundary circle around the top 20% hot zone.
