# STAX PKM Multitool: Repository Governance

## The Orchestration Source of Truth
The **STAX monorepo** (`/stax`) remains the orchestration source of truth for the Solopreneur Command Center. It manages global automation, overarching master plans, and centralized reporting.

## The Standalone Repository (`sws-multitool`)
This repository serves as the dedicated, decoupled product shell for the **STAX PKM Multitool**. It is designed to be fully self-sufficient. 
- **Code Portability**: Modules should use dynamic path resolvers to work in both environments.
- **Run Logs**: Executed command logs and historical handoff documentation generated within the context of STAX are mirrored here to ensure product history remains intact for downstream developers.
- **Product Focus**: Issues, PRs, and features built here must exclusively serve the PKM translation and frontend product goals.
