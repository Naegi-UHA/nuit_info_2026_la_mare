/* Labyrinthe Givré — partie en ligne, sans compte ni serveur à nous.
 *
 * L'hôte crée un salon et partage un lien. Les invités l'ouvrent et choisissent
 * de jouer (J2) ou de regarder. Les navigateurs se parlent en direct (WebRTC) ;
 * PeerJS fournit gratuitement le serveur de mise en relation.
 *
 * L'hôte fait tourner toute la partie (labyrinthe, portes, robots, scores).
 * Les invités lui envoient leurs touches et reçoivent ~30 fois par seconde
 * un instantané de l'état, plus les sons et effets visuels à rejouer.
 * S'appuie sur les globales de js/labyrinthe.js (state, net, sfx…).
 */
"use strict";

const PEERJS_URL = "https://cdnjs.cloudflare.com/ajax/libs/peerjs/1.5.4/peerjs.min.js";
const ROOM_PREFIX = "lamare-labygivre-";
const ROOM_ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // sans 0/O ni 1/I
const SNAP_EVERY = 1 / 30; // instantanés par seconde envoyés par l'hôte
const MAX_GUESTS = 8;

const room = {
  peer: null,
  code: "",
  conns: [], // côté hôte : { conn, name, want, role }
  host: null, // côté invité : la connexion vers l'hôte
  hostName: "",
  snapT: 0,
  joining: false,
};

/* ---------- Chargement de PeerJS (uniquement si on joue en ligne) ---------- */
let peerLoading = null;
function loadPeer() {
  if (window.Peer) return Promise.resolve();
  peerLoading ??= new Promise((ok, ko) => {
    const s = document.createElement("script");
    s.src = PEERJS_URL;
    s.onload = ok;
    s.onerror = () => {
      peerLoading = null;
      s.remove();
      ko(new Error("peerjs"));
    };
    document.head.append(s);
  });
  return peerLoading;
}

function errText(err) {
  switch (err?.type) {
    case "peer-unavailable":
      return "Salon introuvable : l'hôte a peut-être fermé sa page.";
    case "browser-incompatible":
      return "Ce navigateur ne permet pas de jouer en ligne.";
    case "network":
    case "server-error":
    case "socket-error":
    case "socket-closed":
      return "Impossible de joindre le serveur de mise en relation. Vérifie ta connexion.";
    default:
      return "La connexion a échoué. Réessaie dans un instant.";
  }
}
const cleanName = (n, fallback) => String(n || "").trim().slice(0, 12) || fallback;
const r3 = (v) => Math.round(v * 1000) / 1000;

/* ============================ Écran « En ligne » ============================ */
const on$ = {
  title: $("#on-title"),
  status: $("#on-status"),
  host: $("#on-host"),
  link: $("#on-link"),
  copy: $("#on-copy"),
  join: $("#on-join"),
  name: $("#on-name"),
  play: $("#on-play"),
  watch: $("#on-watch"),
  people: $("#on-people"),
  start: $("#on-start"),
  leave: $("#on-leave"),
};

function onStatus(msg, bad = false) {
  on$.status.textContent = msg;
  on$.status.classList.toggle("bad", bad);
}

// Liste des participants (hôte, joueur, spectateurs)
function renderPeople(host, people) {
  const items = [[`${host} (hôte)`, "joue"]];
  let playerTaken = false;
  for (const p of people) {
    const plays = p.w === "play" && !playerTaken;
    if (plays) playerTaken = true;
    items.push([p.n, plays ? "joue" : "regarde"]);
  }
  on$.people.replaceChildren(
    ...items.map(([n, r]) => {
      const li = el("li", {}, n, " ");
      li.append(el("span", { class: r === "joue" ? "tag play" : "tag" }, r));
      return li;
    }),
  );
}

/* ============================ Côté hôte ============================ */
async function netHostOpen() {
  audioInit();
  room.hostName = cleanName($("#name1").value, "Pingu");
  store.set("laby_name1", $("#name1").value.trim());
  on$.title.textContent = "Partie en ligne";
  on$.host.hidden = true;
  on$.join.hidden = true;
  on$.start.hidden = true;
  on$.people.replaceChildren();
  show("online");
  onStatus("Création du salon…");
  try {
    await loadPeer();
  } catch {
    onStatus("Impossible de charger le module réseau. Es-tu connecté à Internet ?", true);
    return;
  }
  openRoom(0);
}

function openRoom(tries) {
  let code = "";
  for (let k = 0; k < 5; k++) code += ROOM_ALPHA[(Math.random() * ROOM_ALPHA.length) | 0];
  const peer = new Peer(ROOM_PREFIX + code, { debug: 0 });
  room.peer = peer;
  peer.on("open", () => {
    if (room.peer !== peer) return;
    room.code = code;
    room.conns = [];
    net.role = "host";
    net.view = 0;
    on$.link.value = `${location.origin}${location.pathname}#salon=${code}`;
    on$.host.hidden = false;
    on$.start.hidden = false;
    on$.copy.textContent = "Copier le lien";
    onStatus(`Salon ${code} ouvert. Envoie le lien : le premier invité qui choisit « Jouer » sera J2, les autres regardent.`);
    hostLobby();
  });
  peer.on("connection", hostAccept);
  peer.on("disconnected", () => {
    // Le serveur de mise en relation a coupé : les parties en cours continuent,
    // on se reconnecte pour que d'autres puissent encore rejoindre.
    if (room.peer === peer && !peer.destroyed) setTimeout(() => !peer.destroyed && peer.reconnect(), 1000);
  });
  peer.on("error", (err) => {
    if (room.peer !== peer) return;
    if (err.type === "unavailable-id" && tries < 4) {
      peer.destroy();
      openRoom(tries + 1);
    } else if (net.role !== "host") onStatus(errText(err), true);
  });
}

function hostAccept(conn) {
  const c = { conn, name: "Invité", want: "watch", role: null };
  conn.on("data", (m) => hostData(c, m));
  conn.on("close", () => hostDrop(c));
  conn.on("error", () => hostDrop(c));
}

function hostSend(c, m) {
  if (c.conn.open) c.conn.send(m);
}
function hostBroadcast(m) {
  for (const c of room.conns) hostSend(c, m);
}

function hostLobby() {
  const people = room.conns.map((c) => ({ n: c.name, w: c.want }));
  if (currentScreen() === "online") renderPeople(room.hostName, people);
  hostBroadcast({ t: "lobby", host: room.hostName, people });
}

function hostData(c, m) {
  if (!m || typeof m !== "object") return;
  if (m.t === "hello") {
    if (room.conns.includes(c)) return;
    if (room.conns.length >= MAX_GUESTS) {
      hostSend(c, { t: "full" });
      setTimeout(() => c.conn.close(), 300);
      return;
    }
    c.name = cleanName(m.name, "Invité");
    c.want = m.want === "play" ? "play" : "watch";
    room.conns.push(c);
    hostSend(c, { t: "welcome", host: room.hostName });
    hostLobby();
    const me = state.players[0];
    if (state.mode === "play") {
      // Partie déjà lancée : il regarde, et jouera à la suivante
      c.role = "spectator";
      sendStart(c);
      if (me) toast(me, `${c.name} te regarde`, c.want === "play" ? "Place de J2 à la prochaine partie" : "", "#7fe0ff", 2);
    }
    return;
  }
  if (!room.conns.includes(c)) return;
  const p = c.role === "player" ? state.players[1] : null;
  if (!p) return;
  if (m.t === "in" && Object.hasOwn(DIRS, m.d)) {
    if (m.on) pressPlayer(p, m.d);
    else p.held = p.held.filter((d) => d !== m.d);
  } else if (m.t === "fire") fire(p);
  else if (m.t === "ch" && /^[a-zà-ÿ]$/.test(m.c) && state.mode === "play") typeKey(m.c, 1);
}

function hostDrop(c) {
  const i = room.conns.indexOf(c);
  if (i < 0) return;
  room.conns.splice(i, 1);
  if (c.role === "player" && state.players[1]) {
    state.players[1].held = [];
    if (state.mode === "play") toast(state.players[0], `${c.name} s'est déconnecté`, "Son pingouin reste planté là", "#ff6b6b");
  }
  hostLobby();
}

// Lance (ou relance) une partie avec les invités présents
function netHostStart() {
  if (net.role !== "host") return;
  audioInit();
  const pl = room.conns.find((c) => c.want === "play");
  for (const c of room.conns) c.role = c === pl ? "player" : "spectator";
  const names = [room.hostName, ...(pl ? [pl.name] : [])];
  lastSetup = null;
  newGame(names.length, names);
  net.view = 0;
  net.events = [];
  room.snapT = 0;
  show(null);
  dpad.hidden = !coarse;
  for (const c of room.conns) sendStart(c);
}

function sendStart(c) {
  hostSend(c, {
    t: "start",
    role: c.role,
    grid: Array.from(state.grid).join(""),
    names: state.players.map((p) => p.name),
    gold: goldSkin,
  });
}

const P_KEYS = ["x", "y", "sx", "sy", "moving", "facing", "aim", "shotMode", "shots", "walls", "score", "doorsPassed", "steps", "presses", "secrets", "effectsTaken", "quest", "mini", "toast"];
const P_FLOATS = ["prog", "anim", "frozen", "invuln", "vr", "reload"];
function snapshot() {
  return {
    t: "snap",
    time: r3(state.time),
    closing: state.closing,
    sleep: r3(state.sleep),
    p: state.players.map((p) => {
      const o = {};
      for (const k of P_KEYS) o[k] = p[k];
      for (const k of P_FLOATS) o[k] = r3(p[k]);
      o.eff = {};
      for (const k in p.eff) o.eff[k] = r3(p.eff[k]);
      return o;
    }),
    g: state.guards.map((g) => [g.x, g.y, g.sx, g.sy, r3(g.prog), g.moving ? 1 : 0, r3(g.t), r3(g.stun)]),
    d: state.doors.map((d) => [d.x, d.y, d.exit ? 1 : 0, r3(d.t), r3(d.seed)]),
    s: state.shots.map((b) => [r3(b.x), r3(b.y), r3(b.dx), r3(b.dy), b.big ? 1 : 0]),
    a: state.army.map((a) => [a.x, a.y, a.sx, a.sy, r3(a.prog), a.moving ? 1 : 0, r3(a.life), a.sk, a.facing, r3(a.t)]),
    ev: net.events.splice(0),
  };
}

// Appelé à chaque image chez l'hôte
function netHostFrame(dt) {
  if (!room.conns.length || (state.mode !== "play" && state.mode !== "end")) {
    net.events.length = 0;
    return;
  }
  room.snapT -= dt;
  if (room.snapT > 0) return;
  room.snapT = SNAP_EVERY;
  hostBroadcast(snapshot());
}

function netHostEnd() {
  hostBroadcast(snapshot());
  hostBroadcast({ t: "end", finder: state.players.indexOf(state.finder) });
}

/* ============================ Côté invité ============================ */
function netOpenJoin(code) {
  room.code = code.toUpperCase();
  on$.title.textContent = "Rejoindre une partie";
  on$.host.hidden = true;
  on$.start.hidden = true;
  on$.join.hidden = false;
  on$.play.disabled = on$.watch.disabled = false;
  on$.name.value = store.get("laby_name1", "");
  on$.people.replaceChildren();
  onStatus(`Salon ${room.code} : choisis ton pseudo, puis joue ou regarde.`);
  show("online");
}

async function netJoin(want) {
  if (room.joining) return;
  room.joining = true;
  audioInit();
  const name = cleanName(on$.name.value, "Pinga");
  store.set("laby_name1", on$.name.value.trim());
  on$.play.disabled = on$.watch.disabled = true;
  onStatus("Connexion au salon…");
  const fail = (msg) => {
    room.joining = false;
    closePeer();
    on$.play.disabled = on$.watch.disabled = false;
    onStatus(msg, true);
  };
  try {
    await loadPeer();
  } catch {
    fail("Impossible de charger le module réseau. Es-tu connecté à Internet ?");
    return;
  }
  const peer = new Peer({ debug: 0 });
  room.peer = peer;
  const timer = setTimeout(() => room.peer === peer && !room.host?.open && fail("L'hôte ne répond pas. Vérifie le lien ou réessaie."), 15000);
  peer.on("error", (err) => {
    if (room.peer !== peer) return;
    clearTimeout(timer);
    if (room.host?.open) return;
    fail(errText(err));
  });
  peer.on("open", () => {
    const conn = peer.connect(ROOM_PREFIX + room.code, { reliable: true, serialization: "json" });
    room.host = conn;
    conn.on("open", () => {
      clearTimeout(timer);
      room.joining = false;
      conn.send({ t: "hello", name, want });
    });
    conn.on("data", guestData);
    conn.on("close", () => room.host === conn && guestLost("L'hôte a quitté la partie."));
  });
}

function guestData(m) {
  if (!m || typeof m !== "object") return;
  switch (m.t) {
    case "welcome":
      net.role = "spectator"; // en attendant le lancement
      room.hostName = m.host;
      on$.join.hidden = true;
      onStatus(`Connecté à la partie de ${m.host}. En attente du lancement…`);
      break;
    case "full":
      guestLost("Le salon est plein.");
      break;
    case "lobby":
      room.hostName = m.host;
      renderPeople(m.host, m.people);
      break;
    case "start":
      guestStart(m);
      break;
    case "snap":
      if (state.mode === "play" || state.mode === "end") applySnapshot(m);
      break;
    case "end":
      if (state.mode !== "play") break;
      state.mode = "end";
      state.finder = state.players[m.finder] || null;
      for (const p of state.players) p.held = [];
      musicStop();
      saveScores();
      setTimeout(() => state.mode === "end" && net.role && showEnd(), 1600);
      break;
    case "abort":
      if (!net.role) break;
      backToLobby(`${room.hostName} a arrêté la partie. En attente de la suivante…`);
      break;
    case "bye":
      guestLost("L'hôte a fermé le salon.");
      break;
  }
}

function guestStart(m) {
  const names = Array.isArray(m.names) ? m.names.slice(0, 2).map((n) => cleanName(n, "?")) : [];
  if (typeof m.grid !== "string" || m.grid.length !== MW * MH || !names.length) return;
  net.role = m.role === "player" && names.length > 1 ? "player" : "spectator";
  net.view = net.role === "player" ? 1 : 0;
  state.grid = Uint8Array.from(m.grid, Number);
  buildMapCanvas();
  state.players = names.map((n, i) => makePlayer(i, n, 0, 0));
  state.players[0].skin = m.gold ? SPR.gold : SPR.p1;
  Object.assign(state, { guards: [], doors: [], army: [], shots: [], floaters: [], particles: [], time: 0, closing: false, sleep: 0, finder: null, records: [] });
  state.mode = "play";
  show(null);
  dpad.hidden = !(coarse && net.role === "player");
  musicStop();
  musicStart();
}

function applySnapshot(m) {
  state.time = m.time;
  state.closing = m.closing;
  state.sleep = m.sleep;
  // On ne recopie que les champs attendus
  m.p.forEach((d, i) => {
    const p = state.players[i];
    if (!p || !d) return;
    for (const k of P_KEYS) if (k in d) p[k] = d[k];
    for (const k of P_FLOATS) if (typeof d[k] === "number") p[k] = d[k];
    if (d.eff) for (const k in p.eff) if (typeof d.eff[k] === "number") p.eff[k] = d.eff[k];
  });
  state.guards = m.g.map(([x, y, sx, sy, prog, mv, t, stun]) => ({ x, y, sx, sy, prog, moving: !!mv, t, stun, dir: [0, 0] }));
  state.doors = m.d.map(([x, y, exit, t, seed]) => ({ x, y, exit: !!exit, t, seed }));
  state.shots = m.s.map(([x, y, dx, dy, big]) => ({ x, y, dx, dy, big: !!big }));
  state.army = m.a.map(([x, y, sx, sy, prog, mv, life, sk, facing, t]) => ({ x, y, sx, sy, prog, moving: !!mv, life, sk: sk % SPR.army.length, facing, t }));
  for (const e of m.ev) playEvent(e);
}

// Sons et effets visuels déclenchés chez l'hôte, rejoués ici
function playEvent(e) {
  switch (e[0]) {
    case "f":
      floater(e[1], e[2], String(e[3]), e[4]);
      break;
    case "b":
      burst(e[1], e[2], e[3], Math.min(40, e[4] | 0), e[5]);
      break;
    case "s":
      if (Object.hasOwn(sfx, e[1])) sfx[e[1]](...(e[2] || []));
      break;
    case "u":
      SURPRISES[e[1]]?.play();
      break;
    case "w": // mur cassé ou fissuré chez l'hôte
      if (e[1] >= 0 && e[1] < MW * MH && [T_FLOOR, T_DAMAGED].includes(e[2])) setTile(e[1], e[2]);
      break;
  }
}

// Entre deux instantanés, on fait avancer les animations pour rester fluide
function netClientTick(dt) {
  state.time += dt;
  if (state.sleep > 0) state.sleep -= dt;
  for (const p of state.players) {
    if (p.moving) {
      p.prog = Math.min(1, p.prog + dt * PLAYER_SPEED);
      p.anim += dt;
    }
    for (const k in p.eff) if (p.eff[k] > 0) p.eff[k] = Math.max(0, p.eff[k] - dt);
    if (p.quest) p.quest.t -= dt;
    if (p.invuln > 0) p.invuln -= dt;
    if (p.frozen > 0) p.frozen -= dt;
    if (p.toast) p.toast.t += dt;
    const mi = p.mini;
    if (mi) {
      mi.t += dt;
      if (mi.done) mi.done += dt;
      else if (mi.type === "fish") mi.cursor = (Math.sin(mi.t * mi.speed - Math.PI / 2) + 1) / 2;
    }
  }
  for (const g of state.guards) {
    g.t += dt;
    if (g.stun > 0) g.stun -= dt;
    else if (g.moving && state.sleep <= 0) g.prog = Math.min(1, g.prog + dt * GUARD_SPEED);
  }
  for (const a of state.army) {
    a.t += dt;
    a.life -= dt;
    if (a.moving) a.prog = Math.min(1, a.prog + dt * 4.5);
  }
  for (const d of state.doors) d.t += dt;
  for (const b of state.shots) {
    b.x += b.dx * dt * SHOT_SPEED;
    b.y += b.dy * dt * SHOT_SPEED;
  }
}

function netSend(m) {
  if (room.host?.open) room.host.send(m);
}

function guestLost(msg) {
  if (!net.role && !room.peer) return;
  closePeer();
  net.role = null;
  musicStop();
  state.mode = "menu";
  dpad.hidden = true;
  on$.title.textContent = "Partie en ligne";
  on$.join.hidden = true;
  on$.host.hidden = true;
  on$.start.hidden = true;
  on$.people.replaceChildren();
  onStatus(msg, true);
  show("online");
}

/* ============================ Commun ============================ */
// Spectateur : passer d'un joueur à l'autre
function netNextView() {
  if (state.players.length) net.view = (net.view + 1) % state.players.length;
}

// Bandeau du bas : scores de tout le monde (et mode spectateur)
function drawOnlineBar(W, H) {
  const ps = state.players;
  if (state.mode === "menu" || (ps.length < 2 && net.role !== "spectator")) return;
  const S = scaleFor(W, H);
  const fs = Math.round(Math.max(8 * dpr, 2.8 * S));
  ctx.font = `${fs}px "Press Start 2P", monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  const scores = ps.map((p) => `${p.name} ${p.score}`).join("  ·  ");
  let line = scores;
  if (net.role === "spectator") line = `SPECTATEUR  ·  ${scores}${ps.length > 1 ? "  ·  TAB : changer" : ""}`;
  const w = ctx.measureText(line).width + fs * 2;
  const h = fs * 2.2;
  const x = Math.round((W - w) / 2),
    y = Math.round(H - h - 56 * dpr); // au-dessus du bouton Son
  ctx.fillStyle = "rgba(8,18,34,0.8)";
  ctx.fillRect(x, y, w, h);
  text(line, W / 2, y + h - fs * 0.6, net.role === "spectator" ? "#7fe0ff" : "#ddf0f9", S);
}

// Retour au salon (fin de partie ou partie arrêtée)
function backToLobby(msg) {
  musicStop();
  state.mode = "menu";
  dpad.hidden = true;
  if (net.role !== "host") net.role = "spectator";
  on$.title.textContent = net.role === "host" ? "Partie en ligne" : "Rejoindre une partie";
  on$.join.hidden = true;
  on$.host.hidden = net.role !== "host";
  on$.start.hidden = net.role !== "host";
  onStatus(msg);
  show("online");
  if (net.role === "host") hostLobby();
}

// Bouton « Menu » de l'écran de fin
function netToLobby() {
  backToLobby(net.role === "host" ? "Relance quand tout le monde est prêt." : `En attente de la prochaine partie de ${room.hostName}…`);
}

// Bouton « Abandonner » du menu pause
function netQuit() {
  if (net.role === "host") {
    hostBroadcast({ t: "abort" });
    backToLobby("Partie arrêtée. Relance quand tout le monde est prêt.");
  } else netLeave();
}

function closePeer() {
  const peer = room.peer;
  room.peer = null;
  room.host = null;
  room.conns = [];
  room.joining = false;
  if (peer && !peer.destroyed) peer.destroy();
}

// Quitter complètement le salon et revenir au menu principal
function netLeave() {
  if (net.role === "host") hostBroadcast({ t: "bye" });
  const peer = room.peer;
  room.peer = null;
  room.host = null;
  room.conns = [];
  room.joining = false;
  // On laisse le temps au message d'au revoir de partir
  if (peer) setTimeout(() => !peer.destroyed && peer.destroy(), 300);
  net.role = null;
  net.view = 0;
  if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  toMenu();
}

/* ---------- Sons : l'hôte les transmet aux invités ---------- */
for (const k of Object.keys(sfx)) {
  const f = sfx[k];
  sfx[k] = (...a) => {
    if (net.role === "host") net.events.push(["s", k, a.filter((v) => typeof v === "number")]);
    return f(...a);
  };
}
SURPRISES.forEach((s, i) => {
  const f = s.play;
  s.play = () => {
    if (net.role === "host") net.events.push(["u", i]);
    f();
  };
});

/* ---------- Boutons ---------- */
$("#online-btn").addEventListener("click", netHostOpen);
on$.start.addEventListener("click", netHostStart);
on$.leave.addEventListener("click", netLeave);
on$.play.addEventListener("click", () => netJoin("play"));
on$.watch.addEventListener("click", () => netJoin("watch"));
on$.copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(on$.link.value);
    on$.copy.textContent = "Lien copié !";
  } catch {
    on$.link.select();
    on$.copy.textContent = "Ctrl+C pour copier";
  }
});
on$.link.addEventListener("focus", () => on$.link.select());
on$.name.addEventListener("keydown", (e) => e.key === "Enter" && !on$.join.hidden && netJoin("play"));
canvas.addEventListener("click", () => net.role === "spectator" && state.mode === "play" && netNextView());

// Arrivée par un lien d'invitation : …/labyrinthe.html#salon=ABCDE
function checkInvite() {
  const m = location.hash.match(/salon=([A-Z0-9]{4,8})/i);
  // Pas pendant une partie locale : on ouvrira le salon depuis le menu
  if (m && !net.role && state.mode !== "play" && state.mode !== "pause") netOpenJoin(m[1]);
}
addEventListener("hashchange", checkInvite);
checkInvite();
