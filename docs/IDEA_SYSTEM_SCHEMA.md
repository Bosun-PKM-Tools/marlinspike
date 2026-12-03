# STAX Idea System: Schema Specification v1.0

Author: Alan Woodyard

This document defines the canonical field schemas, workflow states, and the dual-metaphor classification systems for the **STAX Idea System**.

---

## 1. Canonical Workflow State Vocabulary

The workflow state defines the current operational status of an idea. The list below represents the proposed six-state sequence.

> [!NOTE]
> **Status**: 🟡 Awaiting Human Approval for final canonization.

| Workflow State | Operational Definition | Suggested Transition Rules |
| :--- | :--- | :--- |
| `Inbox` | Universal quick-capture point. Metadata is blank. | Automatically assigned to all new imports. |
| `Triage` | Undergoing active metadata enrichment and review. | Promoted from `Inbox` once manual review begins. |
| `Enriched` | All required metadata fields completed. | Set when all canonical score metrics are filled. |
| `Reviewed` | Human-vetted, scores verified, decision pending. | Promoted after score ranking validation. |
| `Promoted` | Graduated to Project status and sent to Plane. | Promoted manually or when score exceeds the hot threshold. |
| `Archived` | Inactive, parked, or rejected thoughts. | Can be archived from any state. |

---

## 2. Canonical Field Schema

Below is the strict schema blueprint for all Idea System records, whether stored as Obsidian frontmatter or Airtable records.

| Field Name | Type | Allowed Values / Format | Description |
| :--- | :--- | :--- | :--- |
| `id` | String | `ID0000001` to `ID9999999` | Sequential, unique, human-readable identifier. |
| `title` | String | Plain string | Primary heading of the concept. |
| `blurb` | String | 1-2 sentences | Short, punchy summary of the core idea value. |
| `lane` | String (Enum) | `software`, `see-what-sticks`, `access-paralegal`, `podcasting`, `branding` | The STAX product lane this idea belongs to. |
| `type` | String (Enum) | `micro-utility`, `saas`, `info-product`, `newsletter`, `sandbox` | Product deliverable structure. |
| `workflow_state` | String (Enum) | `Inbox`, `Triage`, `Enriched`, `Reviewed`, `Promoted`, `Archived` | System workflow state. |
| `tree_stage` | String (Enum) | `Seedling`, `Sapling`, `Young Tree`, `Mature Tree`, `Old Growth` | **Dual-Metaphor 1**: Staying power / longevity. |
| `star_stage` | String (Enum) | `Nebula`, `Protostar`, `Main Sequence`, `Red Giant`, `Supernova` | **Dual-Metaphor 2**: Execution momentum. |
| `source` | String | e.g. `evernote`, `slack`, `obsidian` | System of origin. |
| `created_at` | DateTime | ISO-8601 (e.g. `2026-05-18T05:00:00Z`) | Creation timestamp. |
| `updated_at` | DateTime | ISO-8601 (e.g. `2026-05-18T05:00:00Z`) | Last modification timestamp. |
| `personal_excitement` | Integer | `1` to `10` | Solopreneur excitement level. |
| `potential_profit` | Integer | `1` to `10` | Expected business revenue generation potential. |
| `readiness` | Integer | `1` to `10` | Tech/knowledge execution readiness (1=complex, 10=ready). |
| `risk_level` | Integer | `1` to `10` | Execution/regulatory risk (1=low risk, 10=high risk). |
| `assets` | List[String] | Array of relative path strings | Local image or vector asset paths. |
| `plane_sync_status` | String (Enum) | `ELIGIBLE`, `QUEUED`, `SYNCED`, `NOT_ELIGIBLE` | Integration state with Plane downstream queue. |
| `plane_issue_id` | String | e.g. `PROJ-123` | Sync identifier once successfully pushed. |

---

## 3. The Dual-Metaphor System

To prevent multidimensional concepts from being flattened into a single score, the schema implements two independent, first-class metaphorical metrics.

### 3.1 Tree Stage: Staying Power / Longevity
Measures how an idea endures over time. Good ideas gain weight as they sit in the mind; weak ideas fade away.

* **Seedling**: A fresh, raw thought. Minimal longevity.
* **Sapling**: Survives initial review and is revisited after 1 week with continued relevance.
* **Young Tree**: Survives 1 month in the database, demonstrating constant utility or interest.
* **Mature Tree**: Highly durable idea, validated through external discussions, light prototyping, or active sandbox testing.
* **Old Growth**: Deeply foundational strategy. An absolute business pillars that remains valid indefinitely.

#### Suggested Update Rules:
1. **Intake Default**: Every incoming idea defaults to `Seedling`.
2. **Weekly Engine Sweep**: Auto-promote `Seedling` to `Sapling` if it remains active/un-archived after 7 days and has been touched during triage.
3. **Monthly Retention Filter**: Promote to `Young Tree` if the idea persists for 30+ days without excitement drops.

---

### 3.2 Star Stage: Rapid Promotion Momentum
Measures how quickly an idea gathers velocity and progresses toward immediate execution or public release.

* **Nebula**: A diffuse cloud of raw thoughts and scattered notes.
* **Protostar**: Gathering mass. Active metadata triage and research files are being attached.
* **Main Sequence**: The core active state. Standard development has commenced, or it has entered the Plane sync queue.
* **Red Giant**: Expanding scope. High resource utilization, deep testing, or early customer acquisition.
* **Supernova**: Immediate explosion/release. Deployed to storefront, public launch, or complete monetization.

#### Suggested Update Rules:
1. **Intake Default**: Every incoming idea defaults to `Nebula`.
2. **Triage Trigger**: Promoted to `Protostar` immediately when manual metadata enrichment begins.
3. **Promotion Trigger**: Promoted to `Main Sequence` upon graduation to Plane project status.
