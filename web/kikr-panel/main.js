// main.js - Kikr Panel Obsidian Community Plugin
const { Plugin, ItemView, WorkspaceLeaf } = require("obsidian");

const VIEW_TYPE_KIKR = "kikr-triage-view";

class KikrTriageView extends ItemView {
  constructor(leaf, plugin) {
    super(leaf);
    this.plugin = plugin;
  }

  getViewType() {
    return VIEW_TYPE_KIKR;
  }

  getDisplayText() {
    return "Kikr Inbox Triage";
  }

  async onOpen() {
    const container = this.containerEl.children[1];
    container.empty();
    container.addClass("kikr-panel-container");

    const header = container.createEl("h3", { text: "💜 Kikr Staging Inbox" });
    header.style.textAlign = "center";
    header.style.borderBottom = "1px solid var(--border-color)";
    header.style.paddingBottom = "8px";

    const contentDiv = container.createEl("div");
    contentDiv.id = "kikr-inbox-list";
    
    // Set loading state
    contentDiv.createEl("p", { text: "Loading inbox from Kikr server..." });

    // Fetch notes from local or remote VPS
    this.loadNotes(contentDiv);
  }

  async loadNotes(contentDiv) {
    try {
      const response = await fetch(`${this.plugin.settings.serverUrl}/api/notes`, {
        headers: {
          "Authorization": `Bearer ${this.plugin.settings.token}`
        }
      });
      const data = await response.json();
      contentDiv.empty();

      if (!data.notes || data.notes.length === 0) {
        contentDiv.createEl("p", { text: "🎉 No pending ideas needing triage!" });
        return;
      }

      data.notes.forEach(note => {
        const card = contentDiv.createEl("div", { cls: "kikr-note-card" });
        card.createEl("strong", { text: note.title });
        card.createEl("p", { text: note.blurb || "No description provided." });
        
        // Add triage fields
        const triageRow = card.createEl("div", { cls: "kikr-triage-row" });
        triageRow.createEl("span", { text: `Ex: ${note.personal_excitement || '?'} | Pr: ${note.potential_profit || '?'}` });
        
        const actionBtn = card.createEl("button", { text: "Load Note 📥" });
        actionBtn.addEventListener("click", () => {
          this.importNoteToVault(note);
        });
      });
    } catch (err) {
      contentDiv.empty();
      contentDiv.createEl("p", { text: "❌ Failed to reach Kikr API. Check your settings." });
    }
  }

  async importNoteToVault(note) {
    const filename = `${note.title.replace(/[^a-zA-Z0-9_\- ]/g, "")}.md`;
    const folder = this.app.vault.getAbstractFileByPath("Inbox") || this.app.vault.getRoot();
    
    const fileContent = `---
id: ${note.id}
lane: ${note.lane}
triage_score: ${note.personal_excitement + note.potential_profit}
source: ${note.source_system}
---

# ${note.title}

${note.body}
`;

    await this.app.vault.create(`${folder.path}/${filename}`, fileContent);
    new Notification("Kikr Panel", { body: `Clipped "${note.title}" into Obsidian Vault!` });
  }
}

class KikrPanelPlugin extends Plugin {
  async onload() {
    this.settings = {
      serverUrl: "http://127.0.0.1:8765",
      token: ""
    };

    // Load settings from configuration
    await this.loadSettings();

    this.registerView(VIEW_TYPE_KIKR, (leaf) => new KikrTriageView(leaf, this));

    this.addCommand({
      id: "open-kikr-inbox",
      name: "Open Staging Inbox View",
      callback: () => this.activateView()
    });

    this.addSettingTab(new KikrSettingTab(this.app, this));
  }

  async activateView() {
    this.app.workspace.detachLeavesOfType(VIEW_TYPE_KIKR);
    await this.app.workspace.getRightLeaf(false).setViewState({
      type: VIEW_TYPE_KIKR,
      active: true,
    });
    this.app.workspace.revealLeaf(this.app.workspace.getLeavesOfType(VIEW_TYPE_KIKR)[0]);
  }

  async loadSettings() {
    this.settings = Object.assign({}, this.settings, await this.loadData());
  }

  async saveSettings() {
    await this.saveData(this.settings);
  }
}

// Simple setting tab class
class KikrSettingTab extends require("obsidian").PluginSettingTab {
  constructor(app, plugin) {
    super(app, plugin);
    this.plugin = plugin;
  }

  display() {
    const { containerEl } = this;
    containerEl.empty();
    containerEl.createEl("h2", { text: "Settings for Kikr Panel" });

    new (require("obsidian").Setting)(containerEl)
      .setName("Kikr API Endpoint")
      .setDesc("The port and host where your local/remote Kikr FastAPI Intake API runs")
      .addText((text) =>
        text
          .setPlaceholder("http://127.0.0.1:8765")
          .setValue(this.plugin.settings.serverUrl)
          .onChange(async (value) => {
            this.plugin.settings.serverUrl = value;
            await this.plugin.saveSettings();
          })
      );

    new (require("obsidian").Setting)(containerEl)
      .setName("Authentication Bearer Token")
      .setDesc("Your INTAKE_TOKEN set in ops/.env file")
      .addText((text) =>
        text
          .setPlaceholder("Bearer Token")
          .setValue(this.plugin.settings.token)
          .onChange(async (value) => {
            this.plugin.settings.token = value;
            await this.plugin.saveSettings();
          })
      );
  }
}

module.exports = KikrPanelPlugin;
