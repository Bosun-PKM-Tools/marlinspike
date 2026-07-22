// kreature.js - Tesselated mascot companion behavior controller
document.addEventListener("DOMContentLoaded", () => {
  const widget = document.getElementById("kreature-widget");
  const mascot = document.getElementById("mascot-svg");
  const moodLabel = document.getElementById("mood-label");
  const energyFill = document.getElementById("energy-fill");
  
  // Skins mappings (re-binding SVG polygon elements color palette)
  const skins = {
    default: {
      leftForehead: "#3b2885", rightForehead: "#2d1d6e",
      leftCheek: "#231952", rightCheek: "#1b123d",
      chin: "#0f0724", chinRight: "#0c061a",
      eyes: "#00ffcc", horns: "#bd00ff"
    },
    fire: {
      leftForehead: "#8b1e00", rightForehead: "#5c1400",
      leftCheek: "#3d0e00", rightCheek: "#230800",
      chin: "#1f0200", chinRight: "#120100",
      eyes: "#ffaa00", horns: "#ff3c00"
    },
    void: {
      leftForehead: "#4c0f66", rightForehead: "#360b4a",
      leftCheek: "#230730", rightCheek: "#180521",
      chin: "#0a010d", chinRight: "#040005",
      eyes: "#ffa600", horns: "#00ffcc"
    },
    matrix: {
      leftForehead: "#004d0b", rightForehead: "#003307",
      leftCheek: "#002205", rightCheek: "#001102",
      chin: "#000a01", chinRight: "#000300",
      eyes: "#00ff22", horns: "#00ffcc"
    }
  };

  // Skin Selectors
  document.querySelectorAll(".skin-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      // Toggle button states
      document.querySelectorAll(".skin-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");

      // Apply theme CSS class
      const skinName = btn.dataset.skin;
      widget.className = "kreature-widget"; // reset
      if (skinName !== "default") {
        widget.classList.add(`theme-${skinName}`);
      }

      // Re-color SVG polygons
      const palette = skins[skinName];
      document.getElementById("poly-left-forehead").setAttribute("fill", palette.leftForehead);
      document.getElementById("poly-right-forehead").setAttribute("fill", palette.rightForehead);
      document.getElementById("poly-left-cheek").setAttribute("fill", palette.leftCheek);
      document.getElementById("poly-right-cheek").setAttribute("fill", palette.rightCheek);
      document.getElementById("poly-chin").setAttribute("fill", palette.chin);
      document.getElementById("poly-chin-right").setAttribute("fill", palette.chinRight);
      document.getElementById("eye-left").setAttribute("fill", palette.eyes);
      document.getElementById("eye-right").setAttribute("fill", palette.eyes);
      
      moodLabel.innerText = `Skin: ${skinName.toUpperCase()} 🪢`;
    });
  });

  // Feed note interaction
  let energy = 85;
  document.getElementById("feed-btn").addEventListener("click", () => {
    energy = Math.min(100, energy + 10);
    energyFill.style.width = `${energy}%`;
    moodLabel.innerText = "YUMMY NOTE! 🧶";
    
    // Jump animation
    mascot.style.transform = "scale(1.2) translateY(-10px)";
    setTimeout(() => {
      mascot.style.transform = "";
    }, 200);
  });

  // Pet interaction
  document.getElementById("pet-btn").addEventListener("click", () => {
    moodLabel.innerText = "HAPPY PURR! 💜";
    mascot.style.transform = "rotate(8deg) scale(1.1)";
    setTimeout(() => {
      mascot.style.transform = "";
    }, 250);
  });

  // Draggable widget helper simulation (for Electron windows)
  const header = document.querySelector(".widget-header");
  header.style.cursor = "move";
  header.addEventListener("mousedown", () => {
    moodLabel.innerText = "WEEEEE! 🪢";
  });
});
