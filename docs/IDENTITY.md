---
id: sws-multitool-identity
title: sws-multitool Naming and Identity Guidelines
type: guidelines
status: active
project: sws-multitool
created_at: 2026-05-19T19:48:00Z
updated_at: 2026-05-20T00:52:00Z
tags:
  - identity
  - naming-rules
  - documentation
author: Alan Woodyard
---

# sws-multitool: Naming & Identity Guidelines

> [!NOTE]
> This document originated during the repository normalization process to establish consistent project identity guidelines.

This document establishes the official names, descriptors, and import patterns for this project. These guidelines must be followed across all documentation, metadata, configurations, and code to maintain a clean codebase and prevent confusion.

## Project Metadata

*   **Canonical Repo & Project Name**: `sws-multitool`
    *   *Usage*: Used for GitHub repositories, command-line tool descriptions, and human-facing titles.
*   **Python Package Distribution Name**: `sws_multitool` (or `sws-multitool`)
    *   *Usage*: Used for repository packaging configurations (e.g., setuptools, `pyproject.toml`, and `.egg-info`).
*   **Python Import Name (Namespace)**: `sws`
    *   *Usage*: Used inside all python source files for imports (e.g., `from sws.canonical.models import CanonicalNote`). The directory under `src/` is `sws`. This namespace is maintained for historical continuity and compatibility with older trees that still import `sws`.
*   **Descriptive Title**: `PKM Multitool`
    *   *Usage*: Serves as a descriptive subtitle/phrase to explain what the project does (e.g., `sws-multitool: PKM Multitool`).

## Historical Context

*   **Historical Codenames**:
    *   `See-What-Sticks` (or `sws` in legacy code/directories).
    *   `Evernote Bridge` (the original conversion tool).
    *   *Usage*: These names should be kept only in historical contexts (e.g., legacy directories, changelogs, build history logs) and should not be used as primary identifiers for the active project.

## Isolation from Other Projects

> [!WARNING]
> `sws-multitool` is a standalone, isolated repository. Do not confuse it or merge its documentation/rules with other multitool repositories in the STAX fleet, such as `ap_multitool`. Naming rules and configuration files are specific to this repository and must not be cross-applied without deliberate developer decisions.
