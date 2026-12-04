/* ---------- Info-bulles des écriteaux ----------
     Elles sont en 2D (position: fixed) pour rester lisibles,
     même quand l'écriteau est sur un mur en perspective. */
const tip = document.getElementById("tooltip");

function showTip(sign) {
  tip.querySelector("h2").textContent = sign.dataset.title;
  tip.querySelector("p").textContent = sign.dataset.text;
  tip.querySelector(".hint").textContent = sign.dataset.hint || "";

  const r = sign.getBoundingClientRect();
  const t = tip.getBoundingClientRect();
  const margin = 12;

  // Centré au-dessus de l'écriteau, recadré dans l'écran
  let x = r.left + r.width / 2 - t.width / 2;
  let y = r.top - t.height - margin;
  if (y < margin) y = r.bottom + margin; // pas la place au-dessus -> en dessous
  x = Math.max(margin, Math.min(x, innerWidth - t.width - margin));

  tip.style.left = x + "px";
  tip.style.top = y + "px";
  tip.classList.add("is-visible");
  sign.setAttribute("aria-describedby", "tooltip");
}

function hideTip(sign) {
  tip.classList.remove("is-visible");
  sign.removeAttribute("aria-describedby");
}

let current = null; // écriteau dont la bulle est affichée

document.querySelectorAll(".sign").forEach((sign) => {
  // Souris : survol
  sign.addEventListener("pointerenter", (e) => {
    if (e.pointerType === "mouse") {
      current = sign;
      showTip(sign);
    }
  });
  sign.addEventListener("pointerleave", (e) => {
    if (e.pointerType === "mouse") {
      current = null;
      hideTip(sign);
    }
  });
  // Tactile : un tap ouvre la bulle (un tap ailleurs la ferme)
  sign.addEventListener("click", (e) => {
    e.stopPropagation();
    current = sign;
    showTip(sign);
  });
  // Clavier
  sign.addEventListener("focus", () => {
    current = sign;
    showTip(sign);
  });
  sign.addEventListener("blur", () => {
    if (current === sign) {
      current = null;
      hideTip(sign);
    }
  });
});

// Tap ailleurs, Échap : on ferme la bulle ; redimensionnement : on la recale
document.addEventListener("click", () => {
  if (current) {
    hideTip(current);
    current = null;
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && current) {
    hideTip(current);
    current = null;
  }
});
addEventListener("resize", () => {
  if (current) showTip(current);
});

/* ---------- Portes : s'ouvrent au clic, puis on change de page ---------- */
const fade = document.querySelector(".fade");
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

document.querySelectorAll(".door").forEach((door) => {
  door.addEventListener("click", (e) => {
    e.preventDefault();
    if (door.classList.contains("is-open")) return;
    door.classList.add("is-open");
    fade.classList.add("is-on");
    setTimeout(
      () => {
        location.href = door.href;
      },
      reduceMotion ? 0 : 1000,
    );
  });
});

// Retour arrière du navigateur : on referme tout
addEventListener("pageshow", () => {
  document
    .querySelectorAll(".door")
    .forEach((d) => d.classList.remove("is-open"));
  fade.classList.remove("is-on");
});
