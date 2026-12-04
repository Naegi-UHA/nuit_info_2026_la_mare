const overlay = document.getElementById("histoireOverlay");
const bulle = document.getElementById("texteHistoire");
const objets = document.querySelector(".objets");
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

function lancer(cat) {
  derniereCible = cat;
  const titre = cat.querySelector(".titleProjet h2")?.textContent ?? "";
  ouvrir(cat.dataset.texte || `${titre} : description à venir.`);
}

objets.addEventListener("click", (event) => {
  const cat = event.target.closest(".categorie");
  if (cat) lancer(cat);
});

objets.addEventListener("keydown", (event) => {
  const cat = event.target.closest(".categorie");
  if (!cat || (event.key !== "Enter" && event.key !== " ")) return;

  event.preventDefault();
  lancer(cat);
});

overlay.addEventListener("click", fermer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") fermer();
});