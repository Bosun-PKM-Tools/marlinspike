---
id: sws-multitool-identity
title: sws-multitool Naming and Identity Guidelines
type: guidelines
status: active
project: sws-multitool
created_at: 2026-05-19T19:48:00Z
updated_at: 2026-05-19T19:48:00Z
tags:
  - identity
  - naming-rules
  - documentation
---

# sws-multitool — Naming & Identity Guidelines

> [!NOTE]
> This document originated during the repository normalization process to establish consistent project identity guidelines.

This document establishes the official names, descriptors, and import patterns for this project. These guidelines must be followed across all documentation, metadata, configurations, and code to maintain a clean codebase and prevent confusion.

## Project Metadata

*   **Canonical Repo & Project Name**: `sws-multitool`
    *   *Usage*: Used for GitHub repositories, command-line tool descriptions, and human-facing titles.
*   **Python Package/Import Name**: `sws_multitool`
    *   *Usage*: Used for the directory holding python source files and in Python `import` statements (e.g., `import sws_multitool`).
*   **Descriptive Title**: `PKM Multitool`
    *   *Usage*: Serves as a descriptive subtitle/phrase to explain what the project does (e.g., `sws-multitool — PKM Multitool`).

## Historical Context

*   **Historical Codenames**:
    *   `See-What-Sticks` (or `sws` in legacy code/directories).
    *   `Evernote Bridge` (the original conversion tool).
    *   *Usage*: These names should be kept only in historical contexts (e.g., legacy directories, changelogs, build history logs) and should not be used as primary identifiers for the active project.

## Isolation from Other Projects

> [!WARNING]
> `sws-multitool` is a standalone, isolated repository. Do not confuse it or merge its documentation/rules with other multitool repositories in the STAX ecosystem (such as `ap_multitool`). Naming rules and configuration files are specific to this repository and must not be cross-applied without deliberate developer decisions.
