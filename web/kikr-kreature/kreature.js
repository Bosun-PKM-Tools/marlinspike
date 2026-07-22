// kreature.js - Tesselated mascot companion behavior controller
document.addEventListener("DOMContentLoaded", () => {
  const widget = document.getElementById("kreature-widget");
  const mascot = document.getElementById("mascot-svg");
  const moodLabel = document.getElementById("mood-label");
  const energyFill = document.getElementById("energy-fill");
  
  const skins = {
    default: {
      leftForehead: "#ffffff", rightForehead: "#f4f6f7",
      leftCheek: "#eaeded", rightCheek: "#d5dbdb",
      chin: "#bdc3c7", chinRight: "#95a5a6",
      eyes: "#5c3a21", capTop: "#f5f2eb", capRim: "#1e3a8a",
      scarfLeft: "#1e3a8a", scarfRight: "#172554",
      earLeft: "#c68a4c", earRight: "#b0773d", nose: "#1a1a1a"
    },
    kikker: {
      leftForehead: "#ff8800", rightForehead: "#ff7700",
      leftCheek: "#e66600", rightCheek: "#cc5500",
      chin: "#993d00", chinRight: "#803300",
      eyes: "#5c3a21", capTop: "#f8fafc", capRim: "#0033cc",
      scarfLeft: "#0033cc", scarfRight: "#0022aa",
      earLeft: "none", earRight: "none", nose: "none"
    },
    fire: {
      leftForehead: "#fef3c7", rightForehead: "#fde68a",
      leftCheek: "#fcd34d", rightCheek: "#fbbf24",
      chin: "#f59e0b", chinRight: "#d97706",
      eyes: "#111111", capTop: "#fef3c7", capRim: "#f59e0b",
      scarfLeft: "#d97706", scarfRight: "#b45309",
      earLeft: "#d97706", earRight: "#b45309", nose: "#1a1a1a"
    },
    void: {
      leftForehead: "#cbd5e1", rightForehead: "#94a3b8",
      leftCheek: "#64748b", rightCheek: "#475569",
      chin: "#334155", chinRight: "#1e293b",
      eyes: "#ffffff", capTop: "#cbd5e1", capRim: "#334155",
      scarfLeft: "#475569", scarfRight: "#1e293b",
      earLeft: "#475569", earRight: "#1e293b", nose: "#1a1a1a"
    },
    matrix: {
      leftForehead: "#ccfbf1", rightForehead: "#99f6e4",
      leftCheek: "#5eead4", rightCheek: "#2dd4bf",
      chin: "#0d9488", chinRight: "#0f766e",
      eyes: "#111111", capTop: "#ccfbf1", capRim: "#0d9488",
      scarfLeft: "#0f766e", scarfRight: "#115e59",
      earLeft: "#0f766e", earRight: "#115e59", nose: "#1a1a1a"
    }
  };

  document.querySelectorAll(".skin-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".skin-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");

      const skinName = btn.dataset.skin;
      widget.className = "kreature-widget";
      if (skinName !== "default") {
        widget.classList.add(`theme-${skinName}`);
      }

      const palette = skins[skinName];
      document.getElementById("poly-left-forehead").setAttribute("fill", palette.leftForehead);
      document.getElementById("poly-right-forehead").setAttribute("fill", palette.rightForehead);
      document.getElementById("poly-left-cheek").setAttribute("fill", palette.leftCheek);
      document.getElementById("poly-right-cheek").setAttribute("fill", palette.rightCheek);
      document.getElementById("poly-chin").setAttribute("fill", palette.chin);
      document.getElementById("poly-chin-right").setAttribute("fill", palette.chinRight);
      document.getElementById("eye-left").setAttribute("fill", palette.eyes);
      document.getElementById("eye-right").setAttribute("fill", palette.eyes);
      document.getElementById("poly-sailor-cap-top").setAttribute("fill", palette.capTop);
      document.getElementById("poly-sailor-cap-rim").setAttribute("fill", palette.capRim);
      document.getElementById("poly-sailor-scarf-left").setAttribute("fill", palette.scarfLeft);
      document.getElementById("poly-sailor-scarf-right").setAttribute("fill", palette.scarfRight);
      document.getElementById("poly-ear-left").setAttribute("fill", palette.earLeft);
      document.getElementById("poly-ear-right").setAttribute("fill", palette.earRight);
      document.getElementById("poly-nose").setAttribute("fill", palette.nose);
      
      moodLabel.innerText = `Skin: ${skinName.toUpperCase()} 🪢`;
    });
  });

  let energy = 85;
  document.getElementById("feed-btn").addEventListener("click", () => {
    energy = Math.min(100, energy + 10);
    energyFill.style.width = `${energy}%`;
    moodLabel.innerText = "YUMMY NOTE! 🧶";
    
    mascot.style.transform = "scale(1.2) translateY(-10px)";
    setTimeout(() => {
      mascot.style.transform = "";
    }, 200);
  });

  document.getElementById("pet-btn").addEventListener("click", () => {
    moodLabel.innerText = "HAPPY PURR! 💜";
    mascot.style.transform = "rotate(8deg) scale(1.1)";
    setTimeout(() => {
      mascot.style.transform = "";
    }, 250);
  });

  // Electron draggable window helper
  const header = document.querySelector(".widget-header");
  header.style.cursor = "move";
  header.addEventListener("mousedown", () => {
    moodLabel.innerText = "WEEEEE! 🪢";
  });
});
