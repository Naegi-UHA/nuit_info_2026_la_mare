const overlay = document.getElementById("histoireOverlay");
const bouton = document.getElementById("histoire");
const bulle = document.getElementById("texteHistoire");
const texteComplet = bulle.textContent.trim();
const reduit = matchMedia("(prefers-reduced-motion: reduce)").matches;
let timer = null;
let depart = null;

function ecrire() {
  clearInterval(timer);
  clearTimeout(depart);
  if (reduit) { bulle.textContent = texteComplet; return; }
  bulle.textContent = "";
  let i = 0;
  depart = setTimeout(() => {
    timer = setInterval(() => {
      bulle.textContent = texteComplet.slice(0, ++i);
      if (i >= texteComplet.length) clearInterval(timer);
    }, 28);
  }, 1000);
}

function ouvrir() {
  overlay.classList.add("ouvert");
  overlay.setAttribute("aria-hidden", "false");
  document.body.style.overflow = "hidden";
  ecrire();
}

function fermer() {
  overlay.classList.remove("ouvert");
  overlay.setAttribute("aria-hidden", "true");
  document.body.style.overflow = "";
  clearInterval(timer);
  clearTimeout(depart);
}

bouton.addEventListener("click", ouvrir);
overlay.addEventListener("click", fermer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") fermer();
});