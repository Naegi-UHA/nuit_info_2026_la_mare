/* Le détective en « captcha » : une fenêtre par-dessus la page, retirée une fois
   l'interrogatoire terminé. Aucun texte du serveur n'est interprété en HTML.
   Ajouter ?rejouer à l'adresse pour repasser l'interrogatoire. */
(function () {
  "use strict";

  const CLE = "musee-acces";
  const penguin = new URL("../../../images/pinguin.png", document.currentScript.src).href;
  const params = new URLSearchParams(location.search);
  try {
    if (params.has("rejouer")) sessionStorage.removeItem(CLE);
    if (sessionStorage.getItem(CLE)) return;
  } catch (_) { /* stockage refusé : le détective se présente à chaque visite */ }

  let partie = null; // { id, numero, etape }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /* ---------- Structure ---------- */
  const overlay = el("div", "det-overlay");
  const card = el("div", "det-card");
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-modal", "true");
  card.setAttribute("aria-labelledby", "det-titre");

  const head = el("div", "det-head");
  const avatar = el("div", "det-avatar");
  const image = el("img");
  image.src = penguin;
  image.alt = "";
  avatar.append(image);
  const titles = el("div", "det-titles");
  const title = el("h2", "det-title", "Contrôle d'entrée");
  title.id = "det-titre";
  const subtitle = el("p", "det-subtitle", "To IA or not to BE ?");
  titles.append(title, subtitle);
  const counter = el("span", "det-counter", "");
  head.append(avatar, titles, counter);

  const progress = el("div", "det-progress");
  const bar = el("div", "det-progress-bar");
  progress.append(bar);

  const log = el("div", "det-log");
  log.setAttribute("aria-live", "polite");
  const zone = el("div", "det-zone");
  const note = el("p", "det-note", "Ta saisie et tes temps de réponse sont analysés pendant la partie.");

  card.append(head, progress, log, zone, note);
  overlay.append(card);

  const behind = Array.from(document.body.children).filter((n) => n.tagName !== "SCRIPT");
  behind.forEach((n) => { n.inert = true; });
  document.documentElement.classList.add("det-locked");
  document.body.append(overlay);

  /* ---------- Affichage ---------- */
  function say(text, who) {
    const bubble = el("div", "det-bubble det-" + (who || "detective"), text);
    log.append(bubble);
    log.scrollTop = log.scrollHeight;
    return bubble;
  }

  /* La zone de saisie réduit la conversation : on redescend après l'avoir posée. */
  function dock(node) {
    zone.replaceChildren(node);
    log.scrollTop = log.scrollHeight;
  }

  function button(label, onClick, ghost) {
    const b = el("button", ghost ? "det-button det-ghost" : "det-button", label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }

  function actions(...buttons) {
    const row = el("div", "det-actions");
    row.append(...buttons);
    dock(row);
    buttons[0].focus();
  }

  function input({ placeholder, skip, noPaste, rows }) {
    const form = el("form", "det-form");
    const field = el("textarea", "det-input");
    field.rows = rows || 1;
    field.maxLength = 4000;
    field.placeholder = placeholder;
    field.setAttribute("aria-label", placeholder);
    field.autocomplete = "off";
    if (noPaste) ["paste", "drop"].forEach((t) => field.addEventListener(t, (e) => e.preventDefault()));
    const submit = el("button", "det-button", "Envoyer");
    submit.type = "submit";
    field.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        form.requestSubmit();
      }
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (field.value.trim()) send(field.value);
    });
    form.append(field, submit);
    if (skip) form.append(button("Passer", () => send(""), true));
    dock(form);
    field.focus();
  }

  function waiting() {
    zone.replaceChildren();
    const dots = el("div", "det-bubble det-detective det-typing");
    dots.setAttribute("aria-label", "Le détective réfléchit");
    dots.append(el("span"), el("span"), el("span"));
    log.append(dots);
    log.scrollTop = log.scrollHeight;
    return () => dots.remove();
  }

  /* ---------- Échanges avec le serveur ---------- */
  async function post(path, body) {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    if (!response.ok) {
      const error = new Error("HTTP " + response.status);
      error.status = response.status;
      throw error;
    }
    return response.json();
  }

  function failure(error, retry) {
    if (error.status === 404 && partie) {
      say("J'ai égaré ton dossier. On reprend depuis le début.");
      actions(button("Recommencer", start));
      return;
    }
    say("Le détective ne répond pas.");
    if (!partie && ["", "localhost", "127.0.0.1"].includes(location.hostname)) {
      say("Double-clique sur « demarrer_demo.bat » (dossier IA or NOT BE/detective), puis clique sur Réessayer.");
    }
    actions(button("Réessayer", retry), button("Entrer sans contrôle", enter, true));
  }

  /* ---------- Clé Groq, demandée seulement si le serveur n'en a pas ---------- */
  function shyPenguin() {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 120 112");
    svg.setAttribute("class", "det-penguin");
    svg.setAttribute("aria-hidden", "true");
    const shape = (tag, className, attributes) => {
      const node = document.createElementNS(ns, tag);
      node.setAttribute("class", className);
      Object.entries(attributes).forEach(([k, v]) => node.setAttribute(k, v));
      svg.append(node);
    };
    shape("ellipse", "det-p-body", { cx: 60, cy: 62, rx: 38, ry: 46 });
    shape("ellipse", "det-p-face", { cx: 60, cy: 72, rx: 28, ry: 34 });
    shape("ellipse", "det-p-face", { cx: 47, cy: 45, rx: 14, ry: 15 });
    shape("ellipse", "det-p-face", { cx: 73, cy: 45, rx: 14, ry: 15 });
    shape("circle", "det-p-eye", { cx: 48, cy: 45, r: 5 });
    shape("circle", "det-p-eye", { cx: 72, cy: 45, r: 5 });
    shape("path", "det-p-lid", { d: "M42 46q6 5 12 0M66 46q6 5 12 0" });
    shape("path", "det-p-beak", { d: "M51 56h18l-9 11z" });
    shape("path", "det-p-wing det-p-left", { d: "M25 62C8 76 8 96 20 104C34 94 40 80 38 66Z" });
    shape("path", "det-p-wing det-p-right", { d: "M95 62C112 76 112 96 100 104C86 94 80 80 82 66Z" });
    return svg;
  }

  function askKey() {
    counter.textContent = "Clé";
    const bird = shyPenguin();
    log.append(bird);
    say("Je n'ai pas de clé API Groq. Donne-m'en une : je ferme les yeux pendant que tu la tapes.");
    say("Elle reste sur ce PC, dans le fichier .env.", "detective");
    const form = el("form", "det-form");
    const field = el("input", "det-input");
    field.type = "password";
    field.placeholder = "gsk_…";
    field.setAttribute("aria-label", "Clé API Groq");
    field.autocomplete = "off";
    field.spellcheck = false;
    field.maxLength = 220;
    const look = () => bird.classList.toggle("det-shy", document.activeElement === field || field.value !== "");
    ["focus", "blur", "input"].forEach((t) => field.addEventListener(t, look));
    const submit = el("button", "det-button", "Donner");
    submit.type = "submit";
    form.append(field, submit, button("Continuer sans clé", openFile, true));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const key = field.value.trim();
      if (!key) return;
      submit.disabled = true;
      try {
        await post("/api/cle", { cle: key });
        field.value = "";
        bird.classList.remove("det-shy");
        say("Reçue. Je rouvre les yeux.");
        setTimeout(openFile, 900);
      } catch (error) {
        submit.disabled = false;
        if (error.status === 409) return openFile();
        const reasons = {
          401: "Groq refuse cette clé.",
          422: "Ça ne ressemble pas à une clé Groq (elle commence par gsk_).",
          503: "Je n'arrive pas à joindre Groq. Vérifie la connexion.",
        };
        say(reasons[error.status] || "Je n'ai pas pu enregistrer la clé.");
        field.value = "";
        field.focus();
      }
    });
    dock(form);
    field.focus();
  }

  /* Page ouverte autrement (Live Server, fichier) : si le serveur du détective
     tourne sur ce PC, on y va. « no-cors » : on teste seulement sa présence. */
  async function moveToServer() {
    const local = location.protocol === "file:" || ["localhost", "127.0.0.1"].includes(location.hostname);
    if (!local || location.port === "8000") return false;
    try {
      await fetch("http://127.0.0.1:8000/api/cle", { mode: "no-cors" });
    } catch (_) {
      return false;
    }
    location.replace("http://127.0.0.1:8000/pages/musee.html" + location.search);
    return true;
  }

  async function start() {
    partie = null;
    log.replaceChildren();
    counter.textContent = "";
    bar.style.width = "0";
    try {
      const response = await fetch("/api/cle");
      if (!response.ok) throw Object.assign(new Error("HTTP"), { status: response.status });
      if (!(await response.json()).presente) return askKey();
    } catch (error) {
      if (await moveToServer()) return;
      return failure(error, start);
    }
    openFile();
  }

  async function openFile() {
    log.replaceChildren();
    zone.replaceChildren();
    counter.textContent = "";
    const done = waiting();
    try {
      const data = await post("/api/partie");
      done();
      partie = data;
      say("Halte ! Avant d'entrer au musée, prouve-moi que c'est bien toi qui réponds.");
      say("Pour ouvrir ton dossier, lis ta devise d'agent. Tu la taperas juste après.");
      showMotto(data.devise);
      actions(button("Je l'ai lue", ready));
    } catch (error) {
      done();
      failure(error, openFile);
    }
  }

  function showMotto(text) {
    const motto = el("blockquote", "det-motto", "« " + text + " »");
    motto.addEventListener("copy", (e) => e.preventDefault());
    log.append(motto);
    log.scrollTop = log.scrollHeight;
  }

  async function ready() {
    zone.replaceChildren();
    try {
      partie = Object.assign(partie, await post(`/api/partie/${partie.id}/pret`));
      input({ placeholder: "Tape la devise", skip: true, noPaste: true });
    } catch (error) {
      failure(error, ready);
    }
  }

  async function send(text) {
    const mine = say(text.trim() || "(passé)", "visitor");
    const done = waiting();
    try {
      const data = await post(`/api/partie/${partie.id}/envoi`, { numero: partie.numero, texte: text });
      done();
      partie = Object.assign(partie, data);
      render(data);
    } catch (error) {
      done();
      mine.remove();
      failure(error, () => send(text));
    }
  }

  function render(data) {
    bar.style.width = (100 * data.reponses) / data.total + "%";
    if (data.etape === "verdict") return verdict(data.verdict);
    card.classList.toggle("det-rush", data.etape === "rafale");
    if (data.etape === "rafale") {
      counter.textContent = "Rafale";
      if (data.intro) say(data.intro);
      say(data.message);
      input({ placeholder: "Un seul mot !", skip: true });
      return;
    }
    counter.textContent = `${data.reponses + 1} / ${data.total}`;
    say(data.message);
    input({ placeholder: "Ta réponse…", rows: 2 });
  }

  /* ---------- Verdict et entrée ---------- */
  function list(titleText, items) {
    if (!items.length) return null;
    const block = el("div", "det-list");
    block.append(el("h4", null, titleText));
    const ul = el("ul");
    items.forEach((item) => ul.append(el("li", null, item)));
    block.append(ul);
    return block;
  }

  function verdict(v) {
    card.classList.remove("det-rush");
    counter.textContent = "Verdict";
    bar.style.width = "100%";
    const box = el("div", "det-verdict " + (v.label === "IA" ? "det-is-ia" : "det-is-human"));
    box.append(el("div", "det-stamp", v.label));
    box.append(el("p", "det-score", `P(IA) : ${v.pourcentage} % — ${v.certitude}`));
    const gauge = el("div", "det-gauge");
    const fill = el("div", "det-gauge-fill");
    gauge.append(fill);
    box.append(gauge);
    if (v.conclusion) box.append(el("p", "det-conclusion", v.conclusion));
    const details = el("details", "det-details");
    details.append(el("summary", null, "Voir le dossier"));
    [list("Côté IA", v.preuves), list("Côté humain", v.contre_preuves),
      list("Mes doutes", v.doutes), list("Ce qui m'aurait fait changer d'avis", [v.changement])]
      .filter(Boolean).forEach((block) => details.append(block));
    box.append(details);
    log.append(box);
    requestAnimationFrame(() => requestAnimationFrame(() => { fill.style.width = v.pourcentage + "%"; }));
    actions(button("Entrer dans le musée", enter));
  }

  function enter() {
    try { sessionStorage.setItem(CLE, "1"); } catch (_) { /* sans stockage : accès pour cette page */ }
    overlay.classList.add("det-leaving");
    const remove = () => {
      overlay.remove();
      behind.forEach((n) => { n.inert = false; });
      document.documentElement.classList.remove("det-locked");
    };
    setTimeout(remove, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 600);
  }

  start();
})();
