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
      scarfLeft: "#ef4444", scarfRight: "#dc2626",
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
    canvas: {
      leftForehead: "#faf8f5", rightForehead: "#f0ede6",
      leftCheek: "#e6e0d4", rightCheek: "#d6cdbe",
      chin: "#c6bba9", chinRight: "#b5a894",
      eyes: "#5c3a21", capTop: "#ffffff", capRim: "#1e3a8a",
      scarfLeft: "#1e3a8a", scarfRight: "#172554",
      earLeft: "#a38c6b", earRight: "#8f7857", nose: "#1a1a1a"
    },
    brightwork: {
      leftForehead: "#d97706", rightForehead: "#b45309",
      leftCheek: "#b45309", rightCheek: "#92400e",
      chin: "#78350f", chinRight: "#451a03",
      eyes: "#5c3a21", capTop: "#f5f2eb", capRim: "#1e3a8a",
      scarfLeft: "#15803d", scarfRight: "#166534",
      earLeft: "#92400e", earRight: "#78350f", nose: "#1a1a1a"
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
      const dogGroup = document.getElementById("group-dog");
      const frogGroup = document.getElementById("group-frog");

      if (skinName === "kikker") {
        dogGroup.style.display = "none";
        frogGroup.style.display = "block";
        
        // Color frog specific elements
        document.getElementById("poly-frog-cf").setAttribute("fill", palette.leftForehead);
        document.getElementById("poly-frog-cfr").setAttribute("fill", palette.rightForehead);
        document.getElementById("poly-frog-led").setAttribute("fill", palette.leftCheek);
        document.getElementById("poly-frog-red").setAttribute("fill", palette.rightCheek);
        document.getElementById("poly-frog-lch").setAttribute("fill", palette.chin);
        document.getElementById("poly-frog-rch").setAttribute("fill", palette.chinRight);
        document.getElementById("poly-frog-llc").setAttribute("fill", palette.chin);
        document.getElementById("poly-frog-lrc").setAttribute("fill", palette.chinRight);
      } else {
        dogGroup.style.display = "block";
        frogGroup.style.display = "none";

        // Color dog specific elements
        document.getElementById("poly-left-forehead").setAttribute("fill", palette.leftForehead);
        document.getElementById("poly-right-forehead").setAttribute("fill", palette.rightForehead);
        document.getElementById("poly-left-cheek").setAttribute("fill", palette.leftCheek);
        document.getElementById("poly-right-cheek").setAttribute("fill", palette.rightCheek);
        document.getElementById("poly-chin").setAttribute("fill", palette.chin);
        document.getElementById("poly-chin-right").setAttribute("fill", palette.chinRight);
        document.getElementById("eye-left").setAttribute("fill", palette.eyes);
        document.getElementById("eye-right").setAttribute("fill", palette.eyes);
        document.getElementById("poly-ear-left").setAttribute("fill", palette.earLeft);
        document.getElementById("poly-ear-right").setAttribute("fill", palette.earRight);
        document.getElementById("poly-nose").setAttribute("fill", palette.nose);
      }

      // Neckerchief colors are always updated
      document.getElementById("poly-sailor-scarf-left").setAttribute("fill", palette.scarfLeft);
      document.getElementById("poly-sailor-scarf-right").setAttribute("fill", palette.scarfRight);
      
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
