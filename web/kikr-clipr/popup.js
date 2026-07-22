// popup.js - Trigger page clip and POST to Syncthing drop folder or Kikr API
document.addEventListener("DOMContentLoaded", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const titleInput = document.getElementById("title");
  titleInput.value = tab.title || "";

  document.getElementById("clip-btn").addEventListener("click", () => {
    const statusDiv = document.getElementById("status");
    statusDiv.innerText = "⏳ Extracting page content...";
    
    chrome.tabs.sendMessage(tab.id, { action: "get_clip" }, (response) => {
      if (!response || response.error) {
        statusDiv.innerText = "❌ Extraction failed: " + (response ? response.error : "No response");
        return;
      }
      
      const payload = {
        title: titleInput.value,
        body: response.body,
        lane: document.getElementById("lane").value,
        tags: document.getElementById("tags").value.split(",").map(t => t.trim()).filter(Boolean),
        source_system: "web-clip",
        source_url: response.url
      };
      
      // Save locally as a download into Syncthing local paired folder!
      const filename = `${payload.title.replace(/[^a-zA-Z0-9_\-]/g, "_")}_faceted.txt`;
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      
      chrome.downloads.download({
        url: url,
        filename: filename,
        saveAs: false
      }, (downloadId) => {
        if (downloadId) {
          statusDiv.innerText = "✓ Saved directly to synced drop folder! 🚀";
        } else {
          statusDiv.innerText = "❌ Download cancelled";
        }
      });
    });
  });
});
