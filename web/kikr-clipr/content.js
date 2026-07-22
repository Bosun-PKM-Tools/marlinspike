// content.js - DOM Text Density Web Clipper
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.action === "get_clip") {
    try {
      const cleanData = extractCleanContent();
      sendResponse(cleanData);
    } catch (err) {
      sendResponse({ error: err.message });
    }
  }
  return true;
});

function extractCleanContent() {
  const title = document.title || "Untitled Clipped Page";
  const url = window.location.href;
  
  // Find highest-density text blocks (e.g. article containers)
  const paragraphs = Array.from(document.querySelectorAll("p, article, section"));
  let bestContainer = document.body;
  let maxScore = 0;
  
  const containerScores = new Map();
  
  paragraphs.forEach(p => {
    const parent = p.parentElement;
    if (!parent) return;
    
    // Density score based on text length and commas/punctuation (representing prose)
    const text = p.innerText || "";
    if (text.length < 50) return;
    
    const score = text.length + (text.split(",").length * 10);
    const currentScore = containerScores.get(parent) || 0;
    containerScores.set(parent, currentScore + score);
    
    if (currentScore + score > maxScore) {
      maxScore = currentScore + score;
      bestContainer = parent;
    }
  });

  // Extract clean text from best container, formatting simply as Markdown
  let markdown = "";
  const childNodes = bestContainer.querySelectorAll("h1, h2, h3, h4, p, li");
  
  if (childNodes.length > 0) {
    childNodes.forEach(node => {
      const tag = node.tagName.toLowerCase();
      const text = (node.innerText || "").trim();
      if (!text) return;
      
      if (tag.startsWith("h")) {
        const level = tag[1];
        markdown += "\n" + "#".repeat(level) + " " + text + "\n";
      } else if (tag === "li") {
        markdown += "* " + text + "\n";
      } else {
        markdown += "\n" + text + "\n";
      }
    });
  } else {
    markdown = bestContainer.innerText || "";
  }

  // Prepend metadata frontmatter
  const finalBody = `---
title: ${title}
source: ${url}
clipped_at: ${new Date().toISOString()}
---

${markdown}`;

  return {
    title: title,
    body: finalBody,
    url: url
  };
}
