const overlay = document.getElementById("histoireOverlay");
const bulle = document.getElementById("texteHistoire");
const reduit = matchMedia("(prefers-reduced-motion: reduce)").matches;
let timer = null;
let depart = null;
let derniereCible = null;

function ecrire(texte) {
  clearInterval(timer);
  clearTimeout(depart);
  if (reduit) { bulle.textContent = texte; return; }
  bulle.textContent = "";
  let i = 0;
  depart = setTimeout(() => {
    timer = setInterval(() => {
      bulle.textContent = texte.slice(0, ++i);
      if (i >= texte.length) clearInterval(timer);
    }, 28);
  }, 1000);
}

function ouvrir(texte) {
  overlay.classList.add("ouvert");
  overlay.setAttribute("aria-hidden", "false");
  document.body.style.overflow = "hidden";
  ecrire(texte);
}

function fermer() {
  overlay.classList.remove("ouvert");
  overlay.setAttribute("aria-hidden", "true");
  document.body.style.overflow = "";
  clearInterval(timer);
  clearTimeout(depart);
  derniereCible?.focus();
}

document.querySelectorAll(".objets .categorie").forEach((cat) => {
  const lancer = () => {
    derniereCible = cat;
    const titre = cat.querySelector("h2")?.textContent ?? "";
    ouvrir(cat.dataset.texte || `${titre} : description à venir.`);
  };
  cat.addEventListener("click", lancer);
  cat.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); lancer(); }
  });
});

overlay.addEventListener("click", fermer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") fermer();
});