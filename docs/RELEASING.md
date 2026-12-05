# Releasing Marlinspike

Author: Alan Woodyard

This guide outlines the publish checklist and provides the copy-ready release notes draft for Marlinspike v0.3.0.

---

## 📋 Publish Checklist

### 1. Pre-Release Verification
- [ ] Run the test suite on a clean worktree and confirm all 158 tests pass successfully:
  ```bash
  python -m pytest
  ```
- [ ] Verify that package metadata in `pyproject.toml` has the version set to `0.3.0`.
- [ ] Ensure the codebase is clean with no untracked/uncommitted debug files.

### 2. Commit and Pull Request
- [ ] Commit all changes to the release branch:
  ```bash
  git add pyproject.toml CHANGELOG.md docs/RELEASING.md .orchestration/AUDIT-LOG.md
  git commit -m "chore: bump version to v0.3.0 and add release notes/changelog"
  ```
- [ ] Push the release branch to GitHub:
  ```bash
  git push origin ops/marlinspike-release-package
  ```
- [ ] Open a Pull Request on GitHub and merge `ops/marlinspike-release-package` into `main`.

### 3. Tagging the Release
- [ ] Once the PR is merged, switch to `main`, pull the latest changes, and tag the release:
  ```bash
  git checkout main
  git pull origin main
  git tag -a v0.3.0 -m "Release v0.3.0 - Conversation Parsers and Marlinspike Rename"
  git push origin v0.3.0
  ```

### 4. Create GitHub Release Draft
- [ ] Navigate to the repository's **Releases** page on GitHub.
- [ ] Click **Draft a new release**.
- [ ] Select tag **v0.3.0**.
- [ ] Set title to: `v0.3.0 - Rebranding & Conversation Parsers`.
- [ ] Copy and paste the **GitHub Release Draft Text** below into the description.
- [ ] Click **Publish release**.

### 5. Post-Release Verification
- [ ] Install the package locally from the clean checkout or distribution:
  ```bash
  pip install .
  ```
- [ ] Test the command line entrypoint and print help:
  ```bash
  marlinspike --help
  ```
- [ ] Verify the CLI conversation parsing by running:
  ```bash
  marlinspike sniff tests/fixtures/claude_conversation_minimal.json
  ```

---

## 📝 GitHub Release Draft Text (Copy-Ready)

```markdown
# Marlinspike v0.3.0

## ⛵ Overview
This release marks a major milestone for **Marlinspike**: the official transition from the legacy `fid`/`sws-multitool` namespaces to the unified, production-ready `marlinspike` package. 

Alongside this core package reorganization, we are introducing built-in parsers for extracting structured conversation history from **ChatGPT**, **Claude**, and **Cursor** exports, as well as a cross-platform CI pipeline.

---

## 🛠️ What's New

### 🤖 Multi-Platform Conversation Parsers
You can now import and structure your AI dialogues into a canonical Markdown/JSON format.
*   **ChatGPT**: Supports single-conversation JSON files and full ZIP export backups (parsing the `conversations.json` structure).
*   **Claude**: Parses Claude Desktop and chat history JSON export structures (`conversations` and `chats`).
*   **Cursor**: Parses Cursor chat tab history (`tabs` array) and single-tab exports.

### 🔎 Intelligent CLI (Sniff & Parse)
*   `marlinspike sniff <path>`: Scans a file or directory, detects the source platform (e.g., Evernote, Apple Notes, ChatGPT, Cursor, Bear), and reports confidence levels and the corresponding parser.
*   `marlinspike parse <path> [--json]`: Automatically detects the format and runs the correct parser, outputting a clear summary of extracted notes or a full JSON array of canonical note structures.

### 🔌 New Ingestion Adapters
*   **Evernote (ENEX)**: Legacy `.enex` format adapter support.
*   **Yummly**: Parses recipes into structured fields.
*   **OCR & Crop Enrichment**: Integrates crop-OCR selection to extract text from staging attachments.

### ⚙️ Infrastructure & Reliability
*   **Cross-Platform GHA Matrix**: Automated testing pipeline running across Windows, macOS, and Linux runners to ensure zero regression in platform compatibility.
*   **Daemon & Services**: Full instructions for setting up systemd watchers and automatic recovery.

---

## 📝 CLI Usage Snippets

### Sniffing a source:
```bash
marlinspike sniff path/to/chatgpt_export.zip
```

**Output:**
```text
🔎 Sniffing path/to/chatgpt_export.zip...
   Detected type:  chatgpt
   Confidence:     high
   Likely parser:  chatgpt
   Reason:         Zip contains conversations.json matching ChatGPT export format.
```

### Parsing into canonical JSON:
```bash
marlinspike parse path/to/claude_chats.json --json
```
```
