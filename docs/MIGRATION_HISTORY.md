# Migration History: STAX to Standalone

Author: Alan Woodyard

**Date**: May 18, 2026  
**Event**: Standalone Repository Extraction  

## What Moved
During Batch 3A, the core `see-what-sticks` package was formally extracted from the `stax/projects/see-what-sticks` monorepo directory into this standalone `sws-multitool` repository. 

*   `src/sws/`: Core Python package including CLI, Importers, Exporters, and Daemon.
*   `web/`: The Vite + React + Vanilla CSS glassmorphic frontend shell.
*   `docs/`: Product-specific specifications and architectural plans.
*   `tests/`: Hardened unit testing suites and Edge-case ENEX fixtures.

## What Remains in STAX
*   The actual live Notion, Airtable, and Plane configurations managed by the central orchestrator.
*   Global `ops/` automation scripts that rely on cross-repo interactions.

## Deliberate Leftovers
*   The `sws` package namespace is deliberately preserved to avoid breaking internal imports.
*   The legacy name `see-what-sticks` may occasionally appear as a `lane` label referring to the original STAX internal project lane categorization.
