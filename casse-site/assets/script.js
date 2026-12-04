(() => {
  "use strict";

  const GRAVITE = 0.35;
  const REBOND = 0.4;
  const INTOUCHABLE = ".untouchable, .pinguin";

  const son = new Audio(new URL("../gun.mp3", document.currentScript.src).href);

  const style = document.createElement("style");
  style.textContent = `
    .trouNoir {
      position: absolute;
      width: 12px; height: 12px;
      transform: translate(-50%, -50%);
      border-radius: 50%;
      background: radial-gradient(circle, #000 0 30%, rgba(0,0,0,.35) 55%, transparent 70%);
      pointer-events: none;
      z-index: 999998;
    }
    .eclat {
      position: fixed; top: 0; left: 0;
      width: 10px; height: 10px;
      border-radius: 50%;
      box-shadow: 0 1px 10px rgba(0,0,0,.27);
      pointer-events: none;
      z-index: 999999;
      transition: opacity .6s;
    }
  `;
  document.head.append(style);

  let pingouin = null;
  let flash = null;
  const bouton = document.getElementById("btnCasse");

  const chutes = [];
  const eclats = [];
  let actif = false;
  let dernier = 0;

  const alea = () => (Math.random() - 0.5) * 2;

  function tremble() {
    pingouin.classList.remove("tremble");
    flash.classList.remove("flash");
    void pingouin.offsetWidth;
    void flash.offsetWidth;
    pingouin.classList.add("tremble");
    flash.classList.add("flash");
  }

  function tire() {
    const s = son.cloneNode();
    s.volume = 0.5;
    s.play().catch(() => {});

    tremble()

  }

  function couleurFond() {
    for (const el of [document.body, document.documentElement]) {
      const c = getComputedStyle(el).backgroundColor;
      if (c !== "rgba(0, 0, 0, 0)" && c !== "transparent") return c;
    }
    return "#fff";
  }

  function figer(el) {
    const noeuds = [el, ...el.querySelectorAll("*")];
    const styles = noeuds.map(n => getComputedStyle(n));
    noeuds.forEach((n, i) => {
      const cs = styles[i];
      for (const prop of cs) n.style.setProperty(prop, cs.getPropertyValue(prop));
    });
  }

  function surClic(e) {
    const cible = e.target;
    if (cible.closest(INTOUCHABLE)) return;

    e.preventDefault();
    e.stopPropagation();
    tire();

    if (cible === document.body || cible === document.documentElement) {
      impactFond(e);
      return;
    }
    detruire(cible, e);
  }

  const BLOQUES = ["mousedown", "mouseup", "pointerdown", "pointerup", "dblclick", "auxclick", "contextmenu", "submit"];
  function bloque(e) {
    if (e.target.closest?.(INTOUCHABLE)) return;
    e.preventDefault();
    e.stopPropagation();
  }

  function lancerCasse() {
    pingouin = document.createElement("div");
    pingouin.className = "pinguin untouchable";
    pingouin.innerHTML = '<img class="untouchable" src="/casse-site/gun.png" alt="pinguin">';

    flash = document.createElement("div");
    flash.className = "untouchable";

    document.body.append(flash, pingouin);
    document.body.classList.add("casse-actif");

    document.addEventListener("click", surClic, true);
    BLOQUES.forEach(t => document.addEventListener(t, bloque, true));
    bouton.textContent = "Réparer le site";
  }

  bouton.addEventListener("click", () => {
    if (pingouin) location.reload();
    else lancerCasse();
  });

  function impactFond(e) {
    const trou = document.createElement("div");
    trou.className = "trouNoir untouchable";
    trou.style.left = e.pageX + "px";
    trou.style.top = e.pageY + "px";
    document.body.append(trou);

    const couleur = couleurFond();
    for (let i = 0; i < 3; i++) {
      const el = document.createElement("div");
      el.className = "eclat untouchable";
      el.style.background = couleur;
      document.body.append(el);
      eclats.push({
        el, x: e.clientX, y: e.clientY,
        vx: alea() * 5, vy: -Math.random() * 8 - 2,
      });
    }
    lancer();
  }

  function detruire(el, e) {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    const display = cs.display;
    const margin = cs.margin;

    figer(el);

    const vide = document.createElement("div");
    vide.setAttribute("aria-hidden", "true");
    vide.style.cssText =
      `display:${display === "inline" ? "inline-block" : display.startsWith("table") ? "block" : display};` +
      `width:${r.width}px;height:${r.height}px;margin:${margin};` +
      `visibility:hidden;pointer-events:none;flex:none;`;
    el.replaceWith(vide);

    document.body.append(el);
    Object.assign(el.style, {
      position: "fixed",
      left: "0", top: "0", right: "auto", bottom: "auto",
      margin: "0",
      boxSizing: "border-box",
      width: r.width + "px",
      height: r.height + "px",
      display: display === "inline" || display.startsWith("table") ? "block" : display,
      transformOrigin: "50% 50%",
      zIndex: "9999",
      pointerEvents: "none",
      willChange: "transform",
      transition: "none",
    });

    const poussee = Math.max(-1, Math.min(1,
      ((r.left + r.width / 2) - e.clientX) / Math.max(r.width, 1) * 2));

    chutes.push({
      el, w: r.width, h: r.height,
      x: r.left, y: r.top,
      vx: poussee * 1.5 + alea() * 0.5,
      vy: -2,
      rot: 0,
      vrot: poussee * 1.2 + alea() * 0.5,
    });
    place(chutes[chutes.length - 1]);
    lancer();
  }

  function place(c) {
    c.el.style.transform = `translate(${c.x}px, ${c.y}px) rotate(${c.rot}deg)`;
  }

  function lancer() {
    if (actif) return;
    actif = true;
    dernier = performance.now();
    requestAnimationFrame(boucle);
  }

  function boucle(t) {
    const dt = Math.min((t - dernier) / 16.667, 3);
    dernier = t;
    const L = window.innerWidth;
    const H = window.innerHeight;

    for (let i = chutes.length - 1; i >= 0; i--) {
      const c = chutes[i];
      c.vy += GRAVITE * dt;
      c.x += c.vx * dt;
      c.y += c.vy * dt;
      c.rot += c.vrot * dt;

      if (c.w < L) {
        if (c.x < 0) { c.x = 0; c.vx *= -REBOND; }
        else if (c.x + c.w > L) { c.x = L - c.w; c.vx *= -REBOND; }
      }

      if (c.y + c.h >= H) {
        c.y = H - c.h;
        if (c.vy > 2.5) {
          c.vy *= -REBOND;
          c.vx *= 0.7;
          c.vrot *= 0.4;
        } else {
          c.rot = 0;
          c.el.style.transition = "transform .25s ease-out";
          place(c);
          chutes.splice(i, 1);
          continue;
        }
      }
      place(c);
    }

    for (let i = eclats.length - 1; i >= 0; i--) {
      const p = eclats[i];
      p.vy += GRAVITE * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;

      if (p.x < 0 || p.x + 10 > L) {
        p.vx *= -REBOND;
        p.x = Math.max(0, Math.min(p.x, L - 10));
      }
      const fini = p.y + 10 >= H;
      if (fini) p.y = H - 10;
      p.el.style.transform = `translate(${p.x}px, ${p.y}px)`;

      if (fini) {
        eclats.splice(i, 1);
        setTimeout(() => { p.el.style.opacity = "0"; }, 1500);
        setTimeout(() => p.el.remove(), 2200);
      }
    }

    if (chutes.length || eclats.length) requestAnimationFrame(boucle);
    else actif = false;
  }
})();