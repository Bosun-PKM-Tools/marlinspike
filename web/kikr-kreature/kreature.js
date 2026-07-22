// kreature.js - Tesselated mascot companion behavior controller
document.addEventListener("DOMContentLoaded", () => {
  const widget = document.getElementById("kreature-widget");
  const mascot = document.getElementById("mascot-svg");
  const moodLabel = document.getElementById("mood-label");
  const energyFill = document.getElementById("energy-fill");
  
  const skins = {
    default: {
      leftForehead: "#3b2885", rightForehead: "#2d1d6e",
      leftCheek: "#231952", rightCheek: "#1b123d",
      chin: "#0f0724", chinRight: "#0c061a",
      eyes: "#00ffcc", capTop: "#f8fafc", capRim: "#bd00ff",
      scarfLeft: "#bd00ff", scarfRight: "#8b00cc"
    },
    kikker: {
      leftForehead: "#ff8800", rightForehead: "#ff7700",
      leftCheek: "#e66600", rightCheek: "#cc5500",
      chin: "#993d00", chinRight: "#803300",
      eyes: "#00ffcc", capTop: "#f8fafc", capRim: "#0033cc",
      scarfLeft: "#0033cc", scarfRight: "#0022aa"
    },
    fire: {
      leftForehead: "#8b1e00", rightForehead: "#5c1400",
      leftCheek: "#3d0e00", rightCheek: "#230800",
      chin: "#1f0200", chinRight: "#120100",
      eyes: "#ffaa00", capTop: "#230800", capRim: "#ff5500",
      scarfLeft: "#ff3c00", scarfRight: "#b81b00"
    },
    void: {
      leftForehead: "#4c0f66", rightForehead: "#360b4a",
      leftCheek: "#230730", rightCheek: "#180521",
      chin: "#0a010d", chinRight: "#040005",
      eyes: "#ffa600", capTop: "#180521", capRim: "#bd00ff",
      scarfLeft: "#ffa600", scarfRight: "#d90000"
    },
    matrix: {
      leftForehead: "#004d0b", rightForehead: "#003307",
      leftCheek: "#002205", rightCheek: "#001102",
      chin: "#000a01", chinRight: "#000300",
      eyes: "#00ff22", capTop: "#001102", capRim: "#00ff22",
      scarfLeft: "#00ffcc", scarfRight: "#00b894"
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
