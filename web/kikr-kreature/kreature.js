// kreature.js - Mascot companion behavior controller
document.addEventListener("DOMContentLoaded", () => {
  const widget = document.getElementById("kreature-widget");
  const mascot = document.getElementById("mascot-img");
  const moodLabel = document.getElementById("mood-label");
  const energyFill = document.getElementById("energy-fill");
  const container = document.getElementById("mascot-container");
  const eyeL = document.getElementById("eye-l");
  const eyeR = document.getElementById("eye-r");
  const pupilL = eyeL.querySelector(".pupil");
  const pupilR = eyeR.querySelector(".pupil");

  // Switch skin and adjust eye layouts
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
        
        // Reposition and color frog eyes
        eyeL.style.left = "28%";
        eyeL.style.top = "36.5%";
        eyeL.style.background = "#1a1a1a";
        eyeL.style.width = "18px";
        eyeL.style.height = "18px";

        eyeR.style.left = "72%";
        eyeR.style.top = "36.5%";
        eyeR.style.background = "#1a1a1a";
        eyeR.style.width = "18px";
        eyeR.style.height = "18px";
      } else {
        mascot.src = "./dog_face.jpg";
        if (skinName === "canvas") {
          mascot.style.filter = "sepia(0.2) saturate(1.1) brightness(1.02)";
        } else if (skinName === "brightwork") {
          mascot.style.filter = "sepia(0.55) hue-rotate(-12deg) saturate(1.3) contrast(1.15) brightness(0.88)";
        } else {
          mascot.style.filter = "none";
        }

        // Reposition and color dog eyes
        eyeL.style.left = "38%";
        eyeL.style.top = "46.5%";
        eyeL.style.background = "#5c3a21";
        eyeL.style.width = "15px";
        eyeL.style.height = "15px";

        eyeR.style.left = "62%";
        eyeR.style.top = "46.5%";
        eyeR.style.background = "#5c3a21";
        eyeR.style.width = "15px";
        eyeR.style.height = "15px";
      }
      
      moodLabel.innerText = `Skin: ${skinName.toUpperCase()} 🪢`;
    });
  });

  // Eye and head tracking mouse movement
  document.addEventListener("mousemove", (e) => {
    // 1. Pupil tracking
    [ { eye: eyeL, pupil: pupilL }, { eye: eyeR, pupil: pupilR } ].forEach(({ eye, pupil }) => {
      const rect = eye.getBoundingClientRect();
      const eyeX = rect.left + rect.width / 2;
      const eyeY = rect.top + rect.height / 2;
      const angle = Math.atan2(e.clientY - eyeY, e.clientX - eyeX);
      
      const maxDist = 3;
      const dist = Math.min(maxDist, Math.hypot(e.clientX - eyeX, e.clientY - eyeY) / 45);
      
      const dx = Math.cos(angle) * dist;
      const dy = Math.sin(angle) * dist;
      pupil.style.transform = `translate(${dx}px, ${dy}px)`;
    });

    // 2. Smooth Head Tilt
    const containerRect = container.getBoundingClientRect();
    const cX = containerRect.left + containerRect.width / 2;
    const cY = containerRect.top + containerRect.height / 2;
    
    const angleX = (e.clientX - cX) / window.innerWidth;
    const angleY = (e.clientY - cY) / window.innerHeight;
    
    container.style.transform = `rotate(${angleX * 6}deg) translate(${angleX * 4}px, ${angleY * 4}px)`;
  });

  // Reset tilt on leave
  document.addEventListener("mouseleave", () => {
    container.style.transform = "";
    pupilL.style.transform = "";
    pupilR.style.transform = "";
  });

  // Particle burst spawner helper
  function spawnParticle(emoji) {
    const particle = document.createElement("div");
    particle.className = "particle";
    particle.innerText = emoji;
    
    // Center of the mascot avatar container
    particle.style.left = "50%";
    particle.style.top = "50%";
    
    container.appendChild(particle);
    setTimeout(() => {
      particle.remove();
    }, 1000);
  }

  let energy = 85;
  document.getElementById("feed-btn").addEventListener("click", () => {
    energy = Math.min(100, energy + 10);
    energyFill.style.width = `${energy}%`;
    moodLabel.innerText = "YUMMY NOTE! 📥";
    
    spawnParticle("📥");
    
    container.style.transform = "scale(1.1) translateY(-6px)";
    setTimeout(() => {
      container.style.transform = "";
    }, 180);
  });

  document.getElementById("pet-btn").addEventListener("click", () => {
    moodLabel.innerText = "HAPPY PURR! 💜";
    
    spawnParticle("💜");
    
    container.style.transform = "rotate(5deg) scale(1.08)";
    setTimeout(() => {
      container.style.transform = "";
    }, 220);
  });

  // Electron draggable window helper
  const header = document.querySelector(".widget-header");
  header.style.cursor = "move";
  header.addEventListener("mousedown", () => {
    moodLabel.innerText = "WEEEEE! 🪢";
  });
});
