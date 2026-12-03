# PKM Multitool: Repository Governance

Author: Alan Woodyard

## Standalone Product Identity
This repository (`sws-multitool`) is the exclusive home of the **PKM Multitool**. It is a standalone, fully self-sufficient product. 
It does **not** depend on the STAX monorepo or any external orchestrator to function. 

- **Independence**: The codebase, testing suites, UI, and data models have zero external dependencies on STAX.
- **Product Focus**: Issues, PRs, and features built here strictly serve the PKM translation and local dashboard frontend goals.
- **Interoperability**: External systems (like a user's digital brain or the STAX operating system) may consume the data this tool exports, but the tool itself remains completely isolated and agnostic to those consumers.
