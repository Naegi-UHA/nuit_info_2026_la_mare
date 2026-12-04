/* Le conservateur en « captcha » : un tableau accroché devant le musée. Il
   disparaît derrière un rideau une fois l'interrogatoire terminé (ou passé).
   Aucun texte du serveur n'est interprété en HTML.
   Ajouter ?rejouer à l'adresse pour repasser le contrôle. */
(function () {
  "use strict";

  const ACCES = "musee-acces";
  const PARTIE = "musee-partie";
  const SERVEUR = "http://127.0.0.1:8000";
  const calm = matchMedia("(prefers-reduced-motion: reduce)");

  const store = {
    get(key) { try { return sessionStorage.getItem(key); } catch (_) { return null; } },
    set(key, value) { try { sessionStorage.setItem(key, value); } catch (_) { /* refusé */ } },
    drop(key) { try { sessionStorage.removeItem(key); } catch (_) { /* refusé */ } },
  };
  if (new URLSearchParams(location.search).has("rejouer")) { store.drop(ACCES); store.drop(PARTIE); }
  if (store.get(ACCES)) return;

  let partie = null; // { id, numero, etape, reponses, total }
  let generation = 0; // « Recommencer » ou « Passer » périment les réponses en route
  let leaving = false;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function svg(tag, attributes, ...children) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attributes || {}).forEach(([k, v]) => node.setAttribute(k, v));
    node.append(...children);
    return node;
  }

  /* ---------- Le manchot conservateur ---------- */
  function conservator() {
    const shape = (tag, className, attributes) => svg(tag, { class: className, ...attributes });
    const pupils = svg("g", { class: "det-pupils" },
      shape("circle", "det-p-eye", { cx: 82, cy: 78, r: 6.5 }),
      shape("circle", "det-p-eye", { cx: 118, cy: 78, r: 6.5 }),
      shape("circle", "det-p-glint", { cx: 84.5, cy: 75.5, r: 2 }),
      shape("circle", "det-p-glint", { cx: 120.5, cy: 75.5, r: 2 }));
    const bird = svg("svg", { viewBox: "0 0 200 210", class: "det-bird", "aria-hidden": "true" },
      svg("g", { class: "det-breathe" },
        shape("path", "det-p-foot", { d: "M68 194q-18 2-22 11h40zM132 194q18 2 22 11h-40z" }),
        shape("path", "det-p-body", { d: "M100 20C52 20 38 66 38 112c-4 52 18 88 62 88s66-36 62-88c0-46-14-92-62-92Z" }),
        shape("path", "det-p-belly", { d: "M100 94c-32 0-45 26-45 52 0 30 18 50 45 50s45-20 45-50c0-26-13-52-45-52Z" }),
        shape("ellipse", "det-p-face", { cx: 80, cy: 78, rx: 23, ry: 25 }),
        shape("ellipse", "det-p-face", { cx: 120, cy: 78, rx: 23, ry: 25 }),
        pupils,
        shape("path", "det-p-lid", { d: "M72 80q10 9 20 0M108 80q10 9 20 0" }),
        shape("circle", "det-p-monocle", { cx: 119, cy: 78, r: 17 }),
        shape("path", "det-p-chain", { d: "M133 88q16 22 4 52" }),
        shape("path", "det-p-beak", { d: "M85 97q15-7 30 0-7 15-15 19-8-4-15-19Z" }),
        shape("path", "det-p-tie", { d: "M100 130l-24-11v24zM100 130l24-11v24z" }),
        shape("circle", "det-p-knot", { cx: 100, cy: 130, r: 6 }),
        shape("path", "det-p-wing det-p-left", { d: "M45 108C20 128 16 162 30 180c20-14 30-40 28-68Z" }),
        shape("path", "det-p-wing det-p-right", { d: "M155 108c25 20 29 54 15 72-20-14-30-40-28-68Z" })));
    return { bird, pupils };
  }

  /* ---------- Structure ---------- */
  /* Des div, pas de header ni de section : les styles du musée les visent. */
  const overlay = el("div", "det-overlay");
  const hung = el("div", "det-hung");
  const frame = el("div", "det-frame");
  frame.setAttribute("role", "dialog");
  frame.setAttribute("aria-modal", "true");
  frame.setAttribute("aria-labelledby", "det-titre");
  const canvas = el("div", "det-canvas");

  const portrait = el("div", "det-portrait");
  const niche = el("div", "det-niche");
  const { bird, pupils } = conservator();
  niche.append(bird);
  const plaque = el("div", "det-plaque");
  const title = el("h2", null, "Le Conservateur");
  title.id = "det-titre";
  plaque.append(title, el("p", null, "Contrôle d'entrée du musée"));
  const steps = el("ol", "det-steps");
  const stepNodes = {};
  [["cle", "La clé"], ["devise", "La devise"], ["question", "L'interrogatoire"], ["verdict", "Le verdict"]]
    .forEach(([id, label]) => { stepNodes[id] = el("li", null, label); steps.append(stepNodes[id]); });
  stepNodes.cle.hidden = true;
  portrait.append(niche, plaque, steps);

  const dossier = el("div", "det-dossier");
  const top = el("div", "det-top");
  const counter = el("span", "det-counter");
  const skip = el("button", "det-skip", "Passer le contrôle");
  skip.type = "button";
  top.append(counter, skip);
  const pips = el("div", "det-pips");
  pips.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 8; i++) pips.append(el("i"));
  const log = el("div", "det-log");
  log.setAttribute("aria-live", "polite");
  const zone = el("div", "det-zone");
  const note = el("p", "det-note", "Ta saisie et tes temps de réponse sont analysés pendant la partie.");
  dossier.append(top, pips, log, zone, note);

  canvas.append(portrait, dossier);
  frame.append(canvas);
  hung.append(el("div", "det-wire"), frame);
  overlay.append(hung);

  const behind = Array.from(document.body.children).filter((n) => n.tagName !== "SCRIPT");
  behind.forEach((n) => { n.inert = true; });
  document.documentElement.classList.add("det-locked");
  document.body.append(overlay);

  /* Clavier mobile : la fenêtre suit la zone réellement visible. */
  const fit = () => {
    if (!window.visualViewport) return;
    overlay.style.height = visualViewport.height + "px";
    overlay.style.top = visualViewport.offsetTop + "px";
    log.scrollTop = log.scrollHeight;
  };
  if (window.visualViewport) {
    visualViewport.addEventListener("resize", fit);
    visualViewport.addEventListener("scroll", fit);
  }

  /* ---------- Regard et humeur ---------- */
  let frameAsked = false;
  function look(x, y) {
    pupils.style.transform = `translate(${x}px, ${y}px)`;
  }
  function follow(event) {
    if (frameAsked || bird.classList.contains("det-shy") || bird.classList.contains("det-thinking")) return;
    frameAsked = true;
    requestAnimationFrame(() => {
      frameAsked = false;
      const box = bird.getBoundingClientRect();
      const dx = event.clientX - (box.left + box.width / 2);
      const dy = event.clientY - (box.top + box.height * 0.37);
      const length = Math.hypot(dx, dy) || 1;
      const reach = Math.min(1, length / 220) * 7;
      look((dx / length) * reach, (dy / length) * reach);
    });
  }
  if (matchMedia("(pointer: fine)").matches && !calm.matches) overlay.addEventListener("pointermove", follow);

  function mood(name) {
    bird.classList.remove("det-shy", "det-thinking", "det-happy", "det-stern");
    if (name) bird.classList.add("det-" + name);
    if (name === "thinking") look(4, -6);
    else look(0, 0);
  }

  function step(name) {
    const order = ["cle", "devise", "question", "verdict"];
    order.forEach((id, i) => {
      stepNodes[id].classList.toggle("det-now", id === name);
      stepNodes[id].classList.toggle("det-done", i < order.indexOf(name));
    });
  }

  function progress(count) {
    Array.from(pips.children).forEach((pip, i) => pip.classList.toggle("det-on", i < count));
  }

  /* ---------- Conversation ---------- */
  const bottom = () => log.scrollTo({ top: log.scrollHeight, behavior: calm.matches ? "auto" : "smooth" });

  function say(text, who, delay) {
    const bubble = el("div", "det-bubble det-" + (who || "detective"), text);
    if (delay) bubble.style.animationDelay = delay + "ms";
    log.append(bubble);
    bottom();
    return bubble;
  }

  /* La zone de saisie réduit la conversation : on redescend après l'avoir posée. */
  function dock(node) {
    zone.replaceChildren(node);
    bottom();
  }

  function button(label, onClick, ghost) {
    const b = el("button", ghost ? "det-button det-ghost" : "det-button", label);
    b.type = "button";
    if (onClick) b.addEventListener("click", onClick);
    return b;
  }

  function actions(...buttons) {
    const row = el("div", "det-actions");
    row.append(...buttons);
    dock(row);
    buttons[0].focus({ preventScroll: true });
  }

  function input({ placeholder, skippable, noPaste }) {
    const form = el("form", "det-form");
    const field = el("textarea", "det-input");
    field.rows = 1;
    field.maxLength = 4000;
    field.placeholder = placeholder;
    field.setAttribute("aria-label", placeholder);
    field.setAttribute("enterkeyhint", "send");
    field.autocomplete = "off";
    const submit = el("button", "det-button", "Répondre");
    submit.type = "submit";
    submit.disabled = true;
    if (noPaste) ["paste", "drop"].forEach((t) => field.addEventListener(t, (e) => e.preventDefault()));
    field.addEventListener("input", () => {
      submit.disabled = !field.value.trim();
      field.style.height = "auto";
      field.style.height = Math.min(field.scrollHeight + 2, 140) + "px";
      look(((field.value.length % 30) / 30) * 8 - 4, 7); // il lit par-dessus ton épaule
    });
    field.addEventListener("blur", () => look(0, 0));
    field.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        if (!event.repeat) form.requestSubmit();
      }
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (field.value.trim()) send(field.value);
    });
    form.append(field, submit);
    if (skippable) form.append(button("Je passe", () => send(""), true));
    dock(form);
    field.focus({ preventScroll: true });
  }

  function waiting(label) {
    zone.replaceChildren();
    mood("thinking");
    const dots = el("div", "det-bubble det-detective det-typing");
    dots.setAttribute("role", "status");
    dots.setAttribute("aria-label", label || "Le conservateur réfléchit");
    dots.append(el("span"), el("span"), el("span"));
    log.append(dots);
    bottom();
    return () => { dots.remove(); mood(); };
  }

  /* ---------- Échanges avec le serveur ---------- */
  async function api(path, body, method) {
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), 60000);
    try {
      const response = await fetch(path, {
        method: method || "POST",
        headers: { "Content-Type": "application/json" },
        body: method === "GET" ? undefined : JSON.stringify(body || {}),
        signal: abort.signal,
      });
      if (!response.ok) throw Object.assign(new Error("HTTP " + response.status), { status: response.status });
      return await response.json();
    } finally {
      clearTimeout(timer);
    }
  }

  function failure(error, retry) {
    mood();
    if (error.status === 404 && partie) {
      say("J'ai égaré ton dossier. On reprend depuis le début.");
      actions(button("Recommencer", () => { store.drop(PARTIE); start(); }));
      return;
    }
    const asleep = !partie && onThisComputer();
    if (asleep) {
      say("Je dors encore sur cet ordinateur.");
      say("Ouvre « LANCER-LE-MUSEE », à la racine du projet : je me réveille tout seul ici.", "detective", 120);
    } else {
      say("La liaison est coupée pour le moment.");
    }
    actions(button("Réessayer", retry), button("Entrer sans contrôle", enter, true));
    if (asleep) watch(generation);
  }

  const onThisComputer = () => location.protocol === "file:" || ["localhost", "127.0.0.1"].includes(location.hostname);

  /* Tant que cet écran est affiché, on guette le démarrage du serveur. */
  function watch(turn) {
    setTimeout(async () => {
      if (turn !== generation || !overlay.isConnected) return;
      if (await moveToServer()) return;
      if (location.port === "8000") {
        try {
          await api("/api/cle", undefined, "GET");
          if (turn === generation) start();
          return;
        } catch (_) { /* toujours endormi */ }
      }
      watch(turn);
    }, 2000);
  }

  /* Page ouverte autrement (Live Server, fichier) : si le serveur du détective
     tourne sur ce PC, on y va. « no-cors » : on teste seulement sa présence. */
  async function moveToServer() {
    if (!onThisComputer() || location.port === "8000") return false;
    try {
      await fetch(SERVEUR + "/api/cle", { mode: "no-cors" });
    } catch (_) {
      return false;
    }
    location.replace(SERVEUR + "/pages/musee.html" + location.search);
    return true;
  }

  /* ---------- Début, reprise, clé ---------- */
  function reset() {
    generation += 1;
    log.replaceChildren();
    zone.replaceChildren();
    counter.textContent = "";
    frame.classList.remove("det-rush");
    progress(0);
    mood();
  }

  async function start() {
    reset();
    partie = null;
    const turn = generation;
    try {
      const saved = store.get(PARTIE);
      if (saved) {
        try {
          const data = await api("/api/partie/" + saved, undefined, "GET");
          if (turn === generation) resume(saved, data);
          return;
        } catch (error) {
          if (error.status !== 404) throw error;
          store.drop(PARTIE);
        }
      }
      const key = await api("/api/cle", undefined, "GET");
      if (turn !== generation) return;
      if (!key.presente) return askKey(key.fournisseurs);
    } catch (error) {
      if (turn !== generation || await moveToServer()) return;
      return failure(error, start);
    }
    openFile();
  }

  function askKey(providers) {
    reset();
    stepNodes.cle.hidden = false;
    step("cle");
    counter.textContent = "Avant de commencer";
    say("Je n'ai pas encore de clé API pour rédiger mes questions. Confie-m'en une : je me cache les yeux.");
    say("Groq, Grok, Gemini, OpenAI, OpenRouter, Anthropic ou Mistral. Elle reste sur ce PC.", "detective", 120);

    const form = el("form", "det-form det-keyform");
    const field = el("input", "det-input");
    field.type = "password";
    field.placeholder = "Colle ta clé ici";
    field.setAttribute("aria-label", "Clé API");
    field.autocomplete = "off";
    field.spellcheck = false;
    field.maxLength = 300;
    const select = el("select", "det-select");
    select.setAttribute("aria-label", "Fournisseur de la clé");
    select.append(new Option("Reconnaître automatiquement", ""));
    providers.forEach((p) => select.append(new Option(p.nom, p.id)));
    const found = el("p", "det-found");
    const submit = el("button", "det-button", "Confier");
    submit.type = "submit";
    submit.disabled = true;

    const detect = () => providers.find((p) => p.prefixe && field.value.trim().startsWith(p.prefixe));
    const update = () => {
      const guess = detect();
      submit.disabled = field.value.trim().length < 20;
      found.textContent = select.value ? ""
        : guess ? "Clé reconnue : " + guess.nom
          : field.value.length > 7 ? "Forme inconnue : choisis le fournisseur dans la liste." : "";
      mood(document.activeElement === field || field.value ? "shy" : undefined);
    };
    ["focus", "blur", "input"].forEach((t) => field.addEventListener(t, update));
    select.addEventListener("change", update);

    form.append(field, submit, select, found, button("Continuer sans clé", openFile, true));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const key = field.value.trim();
      if (submit.disabled) return;
      submit.disabled = true;
      found.textContent = "Vérification auprès du fournisseur…";
      const turn = generation;
      try {
        const data = await api("/api/cle", { cle: key, fournisseur: select.value || null });
        if (turn !== generation) return;
        field.value = "";
        mood("happy");
        found.textContent = "";
        say(`Parfait : ${data.fournisseur}, modèle ${data.modele}. Je rouvre les yeux.`);
        zone.replaceChildren();
        setTimeout(() => { if (turn === generation) openFile(); }, 1400);
      } catch (error) {
        if (turn !== generation) return;
        if (error.status === 409) return openFile();
        const reasons = {
          400: "Je ne reconnais pas cette clé : choisis son fournisseur dans la liste.",
          401: "Le fournisseur refuse cette clé.",
          422: "Ça ne ressemble pas à une clé API (pas d'espace, au moins 20 caractères).",
          503: "Je n'obtiens pas de réponse du fournisseur. Vérifie la connexion ou le fournisseur choisi.",
        };
        found.textContent = "";
        say(reasons[error.status] || "Je n'ai pas pu enregistrer la clé.");
        if (error.status === 401 || error.status === 422) field.value = "";
        update();
        field.focus();
      }
    });
    dock(form);
    field.focus({ preventScroll: true });
  }

  async function openFile() {
    reset();
    step("devise");
    const turn = generation;
    const done = waiting("Le conservateur ouvre un dossier");
    try {
      const data = await api("/api/partie");
      if (turn !== generation) return;
      done();
      partie = data;
      store.set(PARTIE, data.id);
      greet(data.devise);
      actions(button("Je l'ai lue", ready));
    } catch (error) {
      if (turn !== generation) return;
      done();
      failure(error, openFile);
    }
  }

  function greet(motto) {
    say("Halte ! Avant d'entrer au musée, prouve-moi que c'est bien toi qui réponds.");
    say("Lis ta devise de visiteur. Tu la recopieras juste après.", "detective", 140);
    showMotto(motto);
  }

  function showMotto(text) {
    const motto = el("blockquote", "det-motto", "« " + text + " »");
    motto.addEventListener("copy", (e) => e.preventDefault());
    log.append(motto);
    bottom();
  }

  function resume(id, data) {
    partie = { ...data, id };
    greet(data.devise);
    data.historique.forEach((line) => say(line.texte, line.qui));
    if (data.etape === "lecture") { step("devise"); actions(button("Je l'ai lue", ready)); return; }
    render(data, true);
  }

  async function ready() {
    zone.replaceChildren();
    const turn = generation;
    try {
      const data = await api(`/api/partie/${partie.id}/pret`);
      if (turn !== generation) return;
      partie = { ...partie, ...data };
      render(data, true);
    } catch (error) {
      if (turn === generation) failure(error, ready);
    }
  }

  async function send(text) {
    const turn = generation;
    const numero = partie.numero;
    const mine = say(text.trim() || "(passé)", "visitor");
    const done = waiting();
    try {
      const data = await api(`/api/partie/${partie.id}/envoi`, { numero, texte: text });
      if (turn !== generation) return;
      done();
      partie = { ...partie, ...data };
      render(data);
    } catch (error) {
      if (turn !== generation) return;
      done();
      mine.remove();
      if (error.status === 409) return start(); // l'écran retarde : on reprend l'état du serveur
      failure(error, () => send(text));
    }
  }

  /* silent : le texte de l'étape est déjà affiché (reprise ou devise). */
  function render(data, silent) {
    if (data.etape === "verdict") return verdict(data.verdict, silent);
    progress(data.reponses);
    frame.classList.toggle("det-rush", data.etape === "rafale");
    if (data.etape === "etalon") {
      step("devise");
      counter.textContent = "Recopie la devise";
      input({ placeholder: "Recopie la devise", skippable: true, noPaste: true });
      return;
    }
    step("question");
    if (!silent) {
      if (data.intro) say(data.intro);
      say(data.message, "detective", data.intro ? 120 : 0);
    }
    if (data.etape === "rafale") {
      counter.textContent = "Rafale : un seul mot";
      input({ placeholder: "Un seul mot !", skippable: true });
      return;
    }
    counter.textContent = `Question ${data.reponses + 1} sur ${data.total} au plus`;
    input({ placeholder: "Ta réponse…" });
  }

  /* ---------- Verdict : le billet d'entrée ---------- */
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
    step("verdict");
    progress(8);
    frame.classList.remove("det-rush");
    counter.textContent = "Dossier bouclé";
    const human = v.label !== "IA";
    mood(human ? "happy" : "stern");

    const ticket = el("article", "det-ticket " + (human ? "det-is-human" : "det-is-ia"));
    const head = el("div", "det-ticket-head");
    head.append(el("span", null, "Musée des inventions givrées"), el("span", null, "Billet d'entrée"));
    const seal = el("div", "det-seal", v.label);
    const score = el("p", "det-score", `Probabilité d'IA : ${v.pourcentage} % (${v.certitude})`);
    const gauge = el("div", "det-gauge");
    gauge.setAttribute("role", "img");
    gauge.setAttribute("aria-label", `Probabilité d'IA ${v.pourcentage} %`);
    const needle = el("i");
    gauge.append(needle);
    const scale = el("div", "det-scale");
    scale.append(el("span", null, "Humain"), el("span", null, "IA"));
    ticket.append(head, seal, score, gauge, scale);
    if (v.conclusion) ticket.append(el("p", "det-conclusion", v.conclusion));
    const details = el("details", "det-details");
    details.append(el("summary", null, "Consulter le dossier"));
    [list("Côté IA", v.preuves), list("Côté humain", v.contre_preuves),
      list("Mes doutes", v.doutes), list("Ce qui m'aurait fait changer d'avis", [v.changement])]
      .filter(Boolean).forEach((block) => details.append(block));
    ticket.append(details);
    log.append(ticket);
    actions(button("Entrer dans le musée", enter), button("Repasser le contrôle", () => { store.drop(PARTIE); start(); }, true));
    requestAnimationFrame(() => requestAnimationFrame(() => { needle.style.left = v.pourcentage + "%"; }));
  }

  /* ---------- Sortie : passer, ou entrer derrière le rideau ---------- */
  let armed = 0;
  function disarm() {
    clearTimeout(armed);
    armed = 0;
    skip.textContent = "Passer le contrôle";
    skip.classList.remove("det-armed");
  }
  function askSkip() {
    if (armed) { disarm(); enter(); return; }
    skip.textContent = "Confirmer : entrer sans contrôle";
    skip.classList.add("det-armed");
    armed = setTimeout(disarm, 4000);
  }
  skip.addEventListener("click", askSkip);
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !event.repeat) { askSkip(); skip.focus(); }
  });

  function release() {
    behind.forEach((n) => { n.inert = false; });
    document.documentElement.classList.remove("det-locked");
    if (window.visualViewport) {
      visualViewport.removeEventListener("resize", fit);
      visualViewport.removeEventListener("scroll", fit);
    }
  }

  function enter() {
    if (leaving) return;
    leaving = true;
    generation += 1;
    store.set(ACCES, "1");
    store.drop(PARTIE);
    if (calm.matches) { overlay.remove(); release(); return; }
    const curtain = el("div", "det-curtain");
    curtain.setAttribute("aria-hidden", "true");
    curtain.append(el("div"), el("div"));
    document.body.append(curtain);
    setTimeout(() => { overlay.remove(); curtain.classList.add("det-open"); }, 520);
    setTimeout(() => { curtain.remove(); release(); }, 1750);
  }

  start();
})();
