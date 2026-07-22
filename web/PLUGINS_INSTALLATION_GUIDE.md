# Kikr Plugin Suite — Installation & Webstore Distribution Guide

This document describes how to install, load, configure, and publish the official plugins for the Kikr/Fid knowledge network:
1.  **Kikr Clipr** (Web Clipper Browser Extension)
2.  **Kikr Panel** (Obsidian Triage Sidebar Plugin)
3.  **Kikr Search** (Raycast Quick-Search Launcher)

---

## ⚓ 1. Kikr Clipr (Chrome/Firefox Web Clipper)

Kikr Clipr extracts clean markdown articles from arbitrary web pages using text density analysis.

### Manual Installation (Developer Mode)
1. Open your Google Chrome browser and navigate to `chrome://extensions/`.
2. In the top-right corner, toggle the **Developer mode** switch to **ON**.
3. In the top-left, click the **Load unpacked** button.
4. Select the `web/kikr-clipr/` directory from this repository.
5. The extension is now loaded and available in your browser toolbar! Click the extension icon, configure your tags/lane, and click **Clip Article** to automatically stage notes into your local Syncthing drop folder.

### Official Webstore Publishing Pathway
To list Kikr Clipr on the Chrome Web Store for one-click installation:
1. Create a zip archive of the files: `manifest.json`, `content.js`, `popup.html`, and `popup.js`.
2. Register for a Chrome Web Store Developer account via the [Google Play Console / Chrome Developer Console](https://chrome.google.com/webstore/devconsole). (Requires a one-time $5 developer registration fee).
3. Create a **New Item**, upload your `.zip` archive, and fill in the Store listing metadata:
   *   *Name:* Kikr Clipr
   *   *Description:* Zero-boilerplate web page clipper using text-density prose extraction for the Kikr knowledge base.
   *   *Screenshots:* Upload visual graphics displaying the tesselated card UI.
4. Submit for review. Reviews typically complete in 24-72 hours.

---

## 💜 2. Kikr Panel (Obsidian Community Plugin)

Kikr Panel stages notes directly inside your Obsidian vault sidebar, letting you triage and graduate ideas from the remote Kikr VPS database.

### Manual Installation (Local Vault)
1. Open your Obsidian vault folder on your disk.
2. Ensure hidden files are visible, and locate the directory `.obsidian/plugins/`. (If the `plugins` folder does not exist, create it).
3. Create a new subdirectory named `kikr-panel`.
4. Copy the following files from `web/kikr-panel/` into your vault's `.obsidian/plugins/kikr-panel/` folder:
   *   `manifest.json`
   *   `main.js`
   *   `styles.css`
5. Open Obsidian, go to **Settings** -> **Community Plugins**, and turn on **Community Plugins**.
6. Find **Kikr Panel** in your list of installed plugins and toggle it to **Enabled**.
7. Click the gear icon next to the plugin to set your **Kikr API Endpoint** (e.g. `http://127.0.0.1:8765`) and your **Bearer Token** to authenticate sync requests.

### Official Obsidian Store Submissions
To list Kikr Panel in Obsidian's official Community Plugins directory:
1. Ensure your plugin version and release tag match. Compile your assets into `main.js`, `manifest.json`, and `styles.css`.
2. Create a GitHub Release in your repository (e.g., `v1.0.0`) attaching these three files as release assets.
3. Fork the [obsidian-releases](https://github.com/obsidianmd/obsidian-releases) repository.
4. Edit `community-plugins.json` and append your plugin declaration block:
   ```json
   {
     "id": "kikr-panel",
     "name": "Kikr Panel",
     "author": "Kikr HQ",
     "description": "Triage staging queue notes directly inside Obsidian.",
     "repo": "woodyardae/fid-multitool"
   }
   ```
5. Submit a Pull Request. The Obsidian developer team reviews plugins to ensure code safety, then merges the PR, making your plugin immediately searchable inside the Obsidian client!

---

## 🔍 3. Kikr Search (Raycast Quick Launcher Extension)

Kikr Search executes semantic search queries against your local ideas database right from the OS launcher bar.

### Manual Installation & Development Testing
1. Ensure you have Node.js (v18+) and npm installed.
2. Open a terminal inside the `web/kikr-search/` directory.
3. Run the dependency installation:
   ```bash
   npm install
   ```
4. Start the developer preview mode:
   ```bash
   npm run dev
   ```
5. The extension will automatically load in Raycast. Type your search query to verify local database indexing and results copy shortcuts.

### Official Raycast Store Submissions
1. Ensure your `package.json` configurations are fully populated.
2. Run metadata validation tests locally using:
   ```bash
   npx ray lint
   ```
3. Publish and list the extension in the official Raycast Store:
   ```bash
   npx ray publish
   ```
4. This command uploads the package to the Raycast catalog registry. Once approved, users can install it by searching "Kikr Search" in the Raycast Store!
