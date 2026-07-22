// kreature.js - Mascot companion behavior controller
document.addEventListener("DOMContentLoaded", () => {
  const widget = document.getElementById("kreature-widget");
  const mascot = document.getElementById("mascot-img");
  const moodLabel = document.getElementById("mood-label");
  const energyFill = document.getElementById("energy-fill");
  
  document.querySelectorAll(".skin-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".skin-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");

      const skinName = btn.dataset.skin;
      widget.className = "kreature-widget";
      if (skinName !== "default") {
        widget.classList.add(`theme-${skinName}`);
      }

      if (skinName === "kikker") {
        mascot.src = "./frog_face.jpg";
        mascot.style.filter = "none";
      } else {
        mascot.src = "./dog_face.jpg";
        if (skinName === "canvas") {
          mascot.style.filter = "sepia(0.2) saturate(1.1) brightness(1.02)";
        } else if (skinName === "brightwork") {
          mascot.style.filter = "sepia(0.55) hue-rotate(-12deg) saturate(1.3) contrast(1.15) brightness(0.88)";
        } else {
          mascot.style.filter = "none";
        }
      }
      
      moodLabel.innerText = `Skin: ${skinName.toUpperCase()} 🪢`;
    });
  });

  let energy = 85;
  document.getElementById("feed-btn").addEventListener("click", () => {
    energy = Math.min(100, energy + 10);
    energyFill.style.width = `${energy}%`;
    moodLabel.innerText = "YUMMY NOTE! 📥";
    
    mascot.style.transform = "scale(1.15) translateY(-5px)";
    setTimeout(() => {
      mascot.style.transform = "";
    }, 200);
  });

  document.getElementById("pet-btn").addEventListener("click", () => {
    moodLabel.innerText = "HAPPY PURR! 💜";
    mascot.style.transform = "rotate(6deg) scale(1.08)";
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
