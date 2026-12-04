"use strict";
/* =====================================================================
   Labyrinthe Givré — La Mare, Nuit de l'Info 2026
   Un pingouin, un musée gelé, des portes farfelues et une seule sortie.
   Tout est dessiné en pixel art sur un <canvas>, les sons sont synthétisés
   (Web Audio) : aucune ressource externe à part la police.
   ===================================================================== */

/* ============================ Réglages ============================ */
const TILE = 16; // taille d'une case en pixels "art"
const CELLS = 25; // labyrinthe de 25 × 25 cellules
const MW = CELLS * 2 + 1; // largeur en cases (murs compris)
const MH = CELLS * 2 + 1;
const PLAYER_SPEED = 6.5; // cases / s
const GUARD_SPEED = 2.4;
const DOORS_NEAR = 4; // portes maintenues autour de chaque joueur
const EFFECT_TIME = { invert: 10, immortal: 12, blind: 12, vision: 14, squeak: 12, negative: 10, shot: 15 };
const QUEST_TIME = 45; // secondes pour rapporter l'objet perdu
const QUEST_REWARD = 3;
const ARMY_TIME = 20; // durée de l'armée de pingouins (code secret)
const VISION = { small: 2.3, normal: 4.8, big: 9 };
const EXIT_START = 35; // aucune sortie avant 35 s
const EXIT_RAMP = 200; // durée pour atteindre la probabilité maximale
const EXIT_MAX = 0.6; // probabilité max qu'une nouvelle porte soit la sortie
const CLOSING_TIME = 300; // 5 min : toutes les portes deviennent la sortie
const HARD_LIMIT = 360; // 6 min : le gardien met tout le monde dehors
const POINTS = [0, 1, 1, 1, 2]; // 1 point en moyenne par porte
const SHOT_SPEED = 13; // boules de neige, cases / s
const SHOT_RANGE = 9; // portée en cases
const SHOT_COOLDOWN = 0.45; // délai entre deux tirs
const SHOT_STUN = 3; // un Frigo-Tron touché est sonné 3 s
// Cases de la carte
const T_FLOOR = 0,
  T_WALL = 1,
  T_PEDESTAL = 2,
  T_CRACKED = 3, // mur fissuré : deux boules de neige le cassent
  T_FAKE = 4, // fausse fissure : n'est jamais cassée
  T_DAMAGED = 5; // mur fissuré déjà touché une fois
const DIRS = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
const NIGHT = "#081222";

// Probabilité relative de chaque effet de porte
const EFFECTS = [
  { id: "invert", w: 13 },
  { id: "teleport", w: 11 },
  { id: "sound", w: 12 },
  { id: "immortal", w: 9 },
  { id: "blind", w: 10 },
  { id: "vision", w: 10 },
  { id: "negative", w: 9 },
  { id: "quest", w: 9 },
  { id: "minigame", w: 10 },
  { id: "nothing", w: 7 },
  { id: "shots", w: 10 },
];
// Porte « tirs différents » : une invention change tes boules de neige un moment
const SHOT_MODES = {
  triple: { name: "Lance-neige Triplex", sub: "Tes boules partent par trois", chip: "TRIPLE", color: "#7fe0ff" },
  bounce: { name: "Boules Rebondix", sub: "Elles ricochent sur les murs", chip: "REBOND", color: "#9be7c4" },
  mega: { name: "Méga-Boule 3000", sub: "Un seul tir casse un mur fissuré", chip: "MÉGA", color: "#ffd23f" },
  back: { name: "Canon Rétro", sub: "Tes boules partent… derrière toi", chip: "À L'ENVERS", color: "#ff8a9a" },
};
const CHIPS = {
  invert: ["INVERSÉ", "#c99bff"],
  immortal: ["IMMORTEL", "#ffd23f"],
  blind: ["BUÉE", "#8fa3b8"],
  vision: ["LAMPE", "#fff3b0"],
  squeak: ["COUIC", "#ffb3c7"],
  negative: ["NÉGATIF", "#ff9df0"],
  shot: ["TIRS", "#7fe0ff"], // libellé remplacé par celui du mode de tir
};
// Message affiché quand un effet se termine
const END_MSG = {
  invert: ["Commandes rétablies", "#c99bff"],
  immortal: ["Tu n'es plus immortel", "#ffd23f"],
  blind: ["Tu y vois de nouveau", "#8fa3b8"],
  vision: ["Lampe frontale éteinte", "#fff3b0"],
  squeak: ["Tes pas ne couinent plus", "#ffb3c7"],
  negative: ["Couleurs normales", "#ff9df0"],
  shot: ["Boules de neige normales", "#7fe0ff"],
};
// Objets perdus des quêtes du conservateur
const QUEST_ITEMS = [
  "le monocle du conservateur",
  "le hareng d'or",
  "la clé à molette d'Edison",
  "la boule à neige",
  "le nœud papillon du gardien",
];

/* ============================ Outils ============================ */
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (arr) => arr[(Math.random() * arr.length) | 0];
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const idx = (x, y) => y * MW + x;
function shuffle(a) {
  for (let i = a.length - 1; i > 0; i--) {
    const j = (Math.random() * (i + 1)) | 0;
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
function weighted(list) {
  let r = Math.random() * list.reduce((s, e) => s + e.w, 0);
  for (const e of list) if ((r -= e.w) < 0) return e.id;
  return list[0].id;
}
function hash(x, y, s = 0) {
  let h = (x * 374761393 + y * 668265263 + s * 982451653) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}
const fmtTime = (t) => {
  t = Math.max(0, Math.floor(t));
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
};
const store = {
  get(k, d) {
    try {
      const v = localStorage.getItem(k);
      return v == null ? d : JSON.parse(v);
    } catch {
      return d;
    }
  },
  set(k, v) {
    try {
      localStorage.setItem(k, JSON.stringify(v));
    } catch {
      /* stockage indisponible : tant pis */
    }
  },
};

/* ============================ Sprites ============================ */
function makeSprite(rows, pal) {
  const c = document.createElement("canvas");
  c.width = c.height = TILE;
  const g = c.getContext("2d");
  rows.forEach((row, y) => {
    for (let x = 0; x < TILE; x++) {
      const col = pal[row[x]];
      if (!col) continue;
      g.fillStyle = col;
      g.fillRect(x, y, 1, 1);
    }
  });
  return c;
}
function flip(src) {
  const c = document.createElement("canvas");
  c.width = c.height = TILE;
  const g = c.getContext("2d");
  g.translate(TILE, 0);
  g.scale(-1, 1);
  g.drawImage(src, 0, 0);
  return c;
}

const PENGUIN = [
  "................",
  ".....kkkkk......",
  "....kkkkkkk.....",
  "...kkkkkkwwk....",
  "...kkkkkkwek....",
  "...kkkkkkkkooo..",
  "...kKkkkkkkoO...",
  "..kssssssssss...",
  "..kKSSSSSSsSk...",
  "..kKkwwwwwwk....",
  ".kKkwwwwwwwbk...",
  ".kKkwwwwwwwbk...",
  "..kKwwwwwwbbk...",
  "..kKkbbbbbbk....",
  "...kkkkkkkk.....",
];
const FEET = ["....oo...oo.....", "...oo.....oo...."];

function penguinSkin(scarf, scarfDark, gold = false) {
  const pal = {
    k: gold ? "#c8961e" : "#1b2333",
    K: gold ? "#8a6508" : "#33415e",
    w: gold ? "#fff6d0" : "#f4f8ff",
    b: gold ? "#e8d48a" : "#c8dcef",
    o: "#f39a2b",
    O: "#c46a12",
    e: "#0a0d14",
    s: scarf,
    S: scarfDark,
  };
  const r = FEET.map((f) => makeSprite([...PENGUIN, f], pal));
  return { r, l: r.map(flip) };
}

const GUARD_PAL = {
  y: "#ffd23f",
  m: "#6b7c93",
  l: "#c9d6e3",
  r: "#ff3b3b",
  g: "#3b4a60",
  a: "#8a9bb0",
  d: "#2a2f3a",
  w: "#ffffff",
};
const GUARD = [
  "....yyyyyyyy....",
  ".......mm.......",
  "...mmmmmmmmmm...",
  "...mlllllllwm...",
  "...mlrrllrrlm...",
  "...mllllllllm...",
  "...mlggggggxm...",
  "...mllllllllm...",
  "..ammmmmmmmmma..",
  ".a.mllllllllm.a.",
  "a..mllgggglllm.a",
  "...mllllllllm...",
  "...mmmmmmmmmm...",
  "....dd....dd....",
  "...dddd..dddd...",
  "................",
];
const GUARD_B = ["......yyyy......", ...GUARD.slice(1)];
GUARD_PAL.x = "#3b4a60";

const DOOR = [
  "................",
  "...FFFFFFFFFF...",
  "..FfwwwwwwwwfF..",
  "..FwWWWWWWWWwF..",
  "..FwWppppppWwF..",
  "..FwWpqqqqpWwF..",
  "..FwWppppqpWwF..",
  "..FwWpppqqpWwF..",
  "..FwWppqpppWwF..",
  "..FwWppppppWwF..",
  "..FwWppqpppWwF..",
  "..FwWWWWWWWnwF..",
  "..FwWxxxxxxWwF..",
  "..FwWWWWWWWWwF..",
  "..FxxxxxxxxxxF..",
  "..FFFFFFFFFFFF..",
];
const DOOR_PAL = {
  F: "#d9a93c",
  f: "#9a6f1c",
  w: "#955b31",
  W: "#7a4522",
  x: "#5c3114",
  p: "#ddf0f9",
  q: "#183f63",
  n: "#ffd23f",
};

let SPR = null;
function buildSprites() {
  SPR = {
    p1: penguinSkin("#3fa7ff", "#1f6fc0"),
    p2: penguinSkin("#ff5a6e", "#c0304a"),
    gold: penguinSkin("#ffffff", "#ffd23f", true),
    guard: [makeSprite(GUARD, GUARD_PAL), makeSprite(GUARD_B, GUARD_PAL)],
    door: makeSprite(DOOR, DOOR_PAL),
    items: QUEST_ITEMS.map((_, i) => itemSprite(i)),
    army: [
      ["#9be7c4", "#4fa88a"],
      ["#ffd23f", "#c08a10"],
      ["#c99bff", "#8a5ad0"],
      ["#ff9a5a", "#c0602a"],
      ["#ffffff", "#9ab8cf"],
    ].map(([a, b]) => penguinSkin(a, b)),
  };
}
// Objets perdus, dessinés pixel par pixel
function itemSprite(i) {
  const c = document.createElement("canvas");
  c.width = c.height = TILE;
  const g = c.getContext("2d");
  const p = (col, x, y, w = 1, h = 1) => px(g, col, x, y, w, h);
  switch (i) {
    case 0: // monocle
      p("#bfe6ff", 5, 5, 6, 6);
      p("#d9a93c", 5, 4, 6, 1);
      p("#d9a93c", 5, 11, 6, 1);
      p("#d9a93c", 4, 5, 1, 6);
      p("#d9a93c", 11, 5, 1, 6);
      p("#ffffff", 6, 6, 2, 1);
      p("#d9a93c", 12, 11, 1, 1);
      p("#d9a93c", 13, 12, 1, 2);
      break;
    case 1: // hareng d'or
      p("#ffd23f", 3, 7, 9, 3);
      p("#ffd23f", 4, 6, 7, 1);
      p("#ffd23f", 4, 10, 7, 1);
      p("#e0a800", 12, 7, 1, 3);
      p("#e0a800", 13, 6, 1, 5);
      p("#fff3b0", 6, 7, 4, 1);
      p("#1b2333", 4, 7, 1, 1);
      break;
    case 2: // clé à molette
      p("#8a9bb0", 7, 6, 2, 8);
      p("#8a9bb0", 5, 2, 6, 4);
      p("#081222", 7, 2, 2, 2);
      p("#c9d6e3", 5, 2, 1, 4);
      p("#c9d6e3", 7, 7, 1, 6);
      break;
    case 3: // boule à neige
      p("#bfe6ff", 5, 3, 6, 8);
      p("#bfe6ff", 4, 4, 8, 6);
      p("#7a4522", 4, 11, 8, 3);
      p("#1b2333", 7, 7, 2, 3);
      p("#ffffff", 8, 8, 1, 2);
      p("#ffffff", 5, 5, 1, 1);
      p("#ffffff", 9, 4, 1, 1);
      p("#ffffff", 10, 7, 1, 1);
      break;
    default: // nœud papillon
      p("#ff3b5c", 3, 6, 3, 5);
      p("#ff3b5c", 10, 6, 3, 5);
      p("#ff3b5c", 6, 7, 4, 3);
      p("#c0304a", 7, 7, 2, 3);
      p("#ff8a9a", 4, 7, 1, 1);
      p("#ff8a9a", 11, 7, 1, 1);
  }
  return c;
}

/* ============================ Labyrinthe ============================ */
// 0 = sol, 1 = mur de glace, 2 = socle d'exposition (infranchissable)
function genMaze() {
  const g = new Uint8Array(MW * MH).fill(1);
  const vis = new Uint8Array(CELLS * CELLS);
  const sx = (Math.random() * CELLS) | 0;
  const sy = (Math.random() * CELLS) | 0;
  const stack = [[sx, sy]];
  vis[sy * CELLS + sx] = 1;
  g[idx(sx * 2 + 1, sy * 2 + 1)] = 0;
  const N = [
    [1, 0],
    [-1, 0],
    [0, 1],
    [0, -1],
  ];
  while (stack.length) {
    const [cx, cy] = stack[stack.length - 1];
    const nb = shuffle(N.slice()).filter(([dx, dy]) => {
      const nx = cx + dx,
        ny = cy + dy;
      return nx >= 0 && ny >= 0 && nx < CELLS && ny < CELLS && !vis[ny * CELLS + nx];
    });
    if (!nb.length) {
      stack.pop();
      continue;
    }
    const [dx, dy] = nb[0];
    const nx = cx + dx,
      ny = cy + dy;
    vis[ny * CELLS + nx] = 1;
    g[idx(cx * 2 + 1 + dx, cy * 2 + 1 + dy)] = 0;
    g[idx(nx * 2 + 1, ny * 2 + 1)] = 0;
    stack.push([nx, ny]);
  }

  // On casse une partie des culs-de-sac pour créer des boucles
  for (let cy = 0; cy < CELLS; cy++)
    for (let cx = 0; cx < CELLS; cx++) {
      const x = cx * 2 + 1,
        y = cy * 2 + 1;
      const open = N.filter(([dx, dy]) => g[idx(x + dx, y + dy)] === 0);
      if (open.length !== 1 || Math.random() > 0.55) continue;
      const walls = N.filter(([dx, dy]) => {
        const nx = cx + dx,
          ny = cy + dy;
        return nx >= 0 && ny >= 0 && nx < CELLS && ny < CELLS && g[idx(x + dx, y + dy)] === 1;
      });
      if (walls.length) {
        const [dx, dy] = pick(walls);
        g[idx(x + dx, y + dy)] = 0;
      }
    }

  // Quelques salles d'exposition (5 × 5 cases) avec une invention au centre
  for (let r = 0; r < 5; r++) {
    const cx = 1 + ((Math.random() * (CELLS - 5)) | 0);
    const cy = 1 + ((Math.random() * (CELLS - 5)) | 0);
    for (let y = cy * 2 + 1; y <= cy * 2 + 5; y++)
      for (let x = cx * 2 + 1; x <= cx * 2 + 5; x++) g[idx(x, y)] = 0;
    g[idx(cx * 2 + 3, cy * 2 + 3)] = 2;
  }

  // Murs fissurés : un mur fin entre deux couloirs, à casser pour se faire un
  // raccourci… sauf quelques fissures en trompe-l'œil qui ne cèdent jamais.
  for (let y = 1; y < MH - 1; y++)
    for (let x = 1; x < MW - 1; x++) {
      if (g[idx(x, y)] !== T_WALL) continue;
      const h = g[idx(x - 1, y)] === T_FLOOR && g[idx(x + 1, y)] === T_FLOOR && g[idx(x, y - 1)] === T_WALL && g[idx(x, y + 1)] === T_WALL;
      const v = g[idx(x, y - 1)] === T_FLOOR && g[idx(x, y + 1)] === T_FLOOR && g[idx(x - 1, y)] === T_WALL && g[idx(x + 1, y)] === T_WALL;
      if (!h && !v) continue;
      const r = Math.random();
      if (r < 0.085) g[idx(x, y)] = T_CRACKED;
      else if (r < 0.11) g[idx(x, y)] = T_FAKE;
    }
  return g;
}

const state = {
  mode: "menu", // menu | play | pause | end
  grid: null,
  players: [],
  guards: [],
  doors: [],
  floaters: [],
  particles: [],
  time: 0,
  closing: false,
  warned: false,
  sleep: 0,
  maint: 0,
  finder: null,
  army: [], // pingouins du code secret
  shots: [], // boules de neige en vol
  codesUsed: new Set(),
};

// Partie en ligne (voir js/labyrinthe-online.js).
// role : null hors ligne, "host" = l'hôte fait tourner la partie,
// "player" = invité qui joue, "spectator" = invité qui regarde.
const net = { role: null, view: 0, events: [] };

const inMap = (x, y) => x >= 0 && y >= 0 && x < MW && y < MH;
// Tout ce qui n'est ni sol ni socle est un mur (fissuré ou non)
const isWall = (x, y) => {
  if (!inMap(x, y)) return true;
  const t = state.grid[idx(x, y)];
  return t !== T_FLOOR && t !== T_PEDESTAL;
};
const walkable = (x, y) => inMap(x, y) && state.grid[idx(x, y)] === T_FLOOR;
const doorAt = (x, y) => state.doors.find((d) => d.x === x && d.y === y);
function isCorridor(x, y) {
  const l = walkable(x - 1, y),
    r = walkable(x + 1, y),
    u = walkable(x, y - 1),
    d = walkable(x, y + 1);
  return (l && r && !u && !d) || (u && d && !l && !r);
}

function bfs(sx, sy) {
  const dist = new Int16Array(MW * MH).fill(-1);
  const q = new Int32Array(MW * MH);
  let h = 0,
    t = 0;
  dist[idx(sx, sy)] = 0;
  q[t++] = idx(sx, sy);
  while (h < t) {
    const c = q[h++];
    const x = c % MW,
      y = (c / MW) | 0;
    for (const [dx, dy] of Object.values(DIRS)) {
      const nx = x + dx,
        ny = y + dy;
      if (!walkable(nx, ny)) continue;
      const n = idx(nx, ny);
      if (dist[n] >= 0) continue;
      dist[n] = dist[c] + 1;
      q[t++] = n;
    }
  }
  return dist;
}

/* ---------- Rendu de la carte (une seule fois par partie) ---------- */
let mapCanvas = null;
function px(g, c, x, y, w = 1, h = 1) {
  g.fillStyle = c;
  g.fillRect(x, y, w, h);
}
function buildMapCanvas() {
  mapCanvas = document.createElement("canvas");
  mapCanvas.width = MW * TILE;
  mapCanvas.height = MH * TILE;
  const g = mapCanvas.getContext("2d");
  for (let y = 0; y < MH; y++) for (let x = 0; x < MW; x++) drawTile(g, x, y);
}
function drawTile(g, x, y) {
  const t = state.grid[idx(x, y)];
  const ox = x * TILE,
    oy = y * TILE;
  if (isWall(x, y)) {
    drawWall(g, x, y, ox, oy);
    if (t !== T_WALL) drawCracks(g, x, y, ox, oy, t === T_DAMAGED);
  } else {
    drawFloor(g, x, y, ox, oy);
    if (t === T_PEDESTAL) drawPedestal(g, x, y, ox, oy);
  }
}
// Change une case (mur cassé…) et redessine ses voisines
function setTile(i, v) {
  state.grid[i] = v;
  if (net.role === "host") net.events.push(["w", i, v]);
  if (!mapCanvas) return;
  const g = mapCanvas.getContext("2d");
  const cx = i % MW,
    cy = (i / MW) | 0;
  for (let y = cy - 1; y <= cy + 1; y++)
    for (let x = cx - 1; x <= cx + 1; x++) {
      if (!inMap(x, y)) continue;
      g.clearRect(x * TILE, y * TILE, TILE, TILE);
      drawTile(g, x, y);
    }
}
function drawCracks(g, x, y, ox, oy, damaged) {
  const front = y + 1 < MH && !isWall(x, y + 1);
  const top = front ? 8 : 16;
  const c = "#1d5480",
    hi = "#f4fbff";
  // Grande fissure en zigzag du haut jusqu'en bas du mur
  const zig = [
    [7, 0, 1, 2],
    [6, 2, 1, 2],
    [7, 4, 1, 2],
    [8, 5, 2, 1],
    [9, 6, 1, 2],
  ];
  for (const [a, b, w, h] of zig) if (b < top) px(g, c, ox + a, oy + b, w, h);
  px(g, hi, ox + 8, oy, 1, 2);
  px(g, hi, ox + 7, oy + 2, 1, 2);
  px(g, c, ox + 3, oy + 3, 3, 1); // branche
  if (front) {
    px(g, c, ox + 9, oy + 8, 1, 3);
    px(g, c, ox + 8, oy + 11, 1, 2);
    px(g, c, ox + 7, oy + 13, 1, 3);
    px(g, "#9fd0ec", ox + 10, oy + 9, 1, 3);
  } else {
    px(g, c, ox + 8, oy + 8, 1, 4);
    px(g, c, ox + 7, oy + 12, 1, 4);
  }
  if (damaged) {
    // Touché une fois : la glace part en morceaux
    px(g, c, ox + 11, oy + 1, 1, 3);
    px(g, c, ox + 12, oy + 4, 3, 1);
    px(g, c, ox + 1, oy + 5, 3, 1);
    px(g, "#6fb0d8", ox + 9, oy + 1, 2, 3);
    px(g, "#6fb0d8", ox + 4, oy + 4, 2, 1);
    px(g, hi, ox + 12, oy + 2, 1, 1);
    if (front) {
      px(g, c, ox + 3, oy + 9, 1, 5);
      px(g, c, ox + 12, oy + 10, 1, 4);
      px(g, "#3a82b5", ox + 4, oy + 12, 3, 2);
    }
  }
}
function drawFloor(g, x, y, ox, oy) {
  px(g, (x + y) & 1 ? "#cfe6f3" : "#d9eef8", ox, oy, 16, 16);
  px(g, "#c2dfee", ox, oy, 16, 1);
  px(g, "#c2dfee", ox, oy, 1, 16);
  if (hash(x, y, 1) < 0.5)
    px(g, "#ffffff", ox + 3 + ((hash(x, y, 2) * 10) | 0), oy + 4 + ((hash(x, y, 3) * 9) | 0));
  if (hash(x, y, 4) < 0.22) {
    const sx = ox + 2 + ((hash(x, y, 5) * 10) | 0),
      sy = oy + 6 + ((hash(x, y, 6) * 7) | 0);
    px(g, "#f4fbff", sx, sy, 4, 1);
    px(g, "#f4fbff", sx + 1, sy - 1, 2, 1);
    px(g, "#b9d8ea", sx, sy + 1, 4, 1);
  }
  if (isWall(x, y - 1)) {
    px(g, "#a8cce2", ox, oy, 16, 2);
    for (let i = 0; i < 16; i++)
      if (hash(x * 16 + i, y, 7) < 0.22) px(g, "#eaf8ff", ox + i, oy + 2, 1, 1 + ((hash(i, y, 8) * 3) | 0));
  }
  if (isWall(x - 1, y)) px(g, "#bcd8e9", ox, oy, 2, 16);
}
function drawWall(g, x, y, ox, oy) {
  const front = y + 1 < MH && !isWall(x, y + 1);
  const top = front ? 8 : 16;
  px(g, "#9fd0ec", ox, oy, 16, top);
  if (hash(x, y, 10) < 0.6) px(g, "#c6e6f7", ox + 2 + ((hash(x, y, 11) * 8) | 0), oy + 2 + ((hash(x, y, 12) * (top - 4)) | 0), 4, 1);
  if (hash(x, y, 13) < 0.4) px(g, "#86bfe0", ox + 3 + ((hash(x, y, 14) * 9) | 0), oy + 3 + ((hash(x, y, 15) * (top - 5)) | 0), 1, 3);
  if (!isWall(x, y - 1)) px(g, "#e8f7ff", ox, oy, 16, 1);
  if (!isWall(x - 1, y)) px(g, "#6fb0d8", ox, oy, 1, top);
  if (!isWall(x + 1, y)) px(g, "#6fb0d8", ox + 15, oy, 1, top);
  if (front) {
    px(g, "#4f97c7", ox, oy + 8, 16, 8);
    px(g, "#7fbde2", ox, oy + 8, 16, 1);
    px(g, "#3a82b5", ox, oy + 14, 16, 2);
    px(g, "#3f88bb", ox + (y % 4 ? 5 : 11), oy + 9, 1, 5);
    const h = hash(x, y, 16);
    if (h < 0.1) {
      // Tableau : un portrait de pingouin célèbre
      px(g, "#d9a93c", ox + 4, oy + 9, 8, 6);
      px(g, ["#ffb3c7", "#ffe08a", "#9be7c4", "#c8b6ff"][(hash(x, y, 17) * 4) | 0], ox + 5, oy + 10, 6, 4);
      px(g, "#1b2333", ox + 7, oy + 10, 2, 4);
      px(g, "#f4f8ff", ox + 8, oy + 12, 1, 2);
      px(g, "#f39a2b", ox + 9, oy + 11, 1, 1);
    } else if (h < 0.16) {
      // Cartel d'exposition
      px(g, "#ddf0f9", ox + 6, oy + 10, 4, 3);
      px(g, "#57a3d2", ox + 7, oy + 11, 2, 1);
    }
  }
}
function drawPedestal(g, x, y, ox, oy) {
  px(g, "#9ab8cf", ox + 2, oy + 14, 12, 2);
  px(g, "#eef3f8", ox + 4, oy + 9, 8, 5);
  px(g, "#c9d3de", ox + 4, oy + 12, 8, 2);
  px(g, "#ffffff", ox + 3, oy + 8, 10, 1);
  px(g, "#d9a93c", ox + 6, oy + 10, 4, 1);
  switch ((hash(x, y, 20) * 5) | 0) {
    case 0: // ampoule géante
      px(g, "#ffe36a", ox + 6, oy + 2, 4, 4);
      px(g, "#fff8c8", ox + 7, oy + 3, 1, 1);
      px(g, "#8a9bb0", ox + 7, oy + 6, 2, 2);
      break;
    case 1: // engrenage
      px(g, "#8a9bb0", ox + 5, oy + 3, 6, 4);
      px(g, "#8a9bb0", ox + 7, oy + 2, 2, 6);
      px(g, "#eef3f8", ox + 7, oy + 4, 2, 2);
      break;
    case 2: // fusée à glaçons
      px(g, "#f4f8ff", ox + 7, oy + 2, 2, 6);
      px(g, "#ff5a6e", ox + 7, oy + 1, 2, 1);
      px(g, "#ff5a6e", ox + 6, oy + 6, 4, 2);
      px(g, "#57a3d2", ox + 7, oy + 4, 2, 1);
      break;
    case 3: // hareng cryogénisé
      px(g, "#bfe6ff", ox + 5, oy + 2, 6, 6);
      px(g, "#f39a2b", ox + 6, oy + 4, 3, 2);
      px(g, "#f39a2b", ox + 9, oy + 3, 1, 4);
      px(g, "#ffffff", ox + 5, oy + 2, 2, 1);
      break;
    default: // chapeau-hélice pour pingouin
      px(g, "#ff5a6e", ox + 5, oy + 5, 6, 3);
      px(g, "#ffd23f", ox + 7, oy + 3, 2, 2);
      px(g, "#57a3d2", ox + 4, oy + 2, 8, 1);
  }
}

/* ============================ Audio ============================ */
const A = { ctx: null, master: null, sfx: null, music: null, noise: null, muted: store.get("laby_muted", false), timer: 0, nextT: 0, step: 0 };
function audioInit() {
  if (A.ctx) {
    A.ctx.resume();
    return;
  }
  try {
    A.ctx = new (window.AudioContext || window.webkitAudioContext)();
  } catch {
    return;
  }
  A.master = A.ctx.createGain();
  A.master.gain.value = A.muted ? 0 : 1;
  A.master.connect(A.ctx.destination);
  A.sfx = A.ctx.createGain();
  A.sfx.gain.value = 0.35;
  A.sfx.connect(A.master);
  A.music = A.ctx.createGain();
  A.music.gain.value = 0.1;
  A.music.connect(A.master);
  const len = A.ctx.sampleRate;
  A.noise = A.ctx.createBuffer(1, len, A.ctx.sampleRate);
  const d = A.noise.getChannelData(0);
  for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
}
function tone({ f0, f1 = f0, type = "square", t = 0, at, dur = 0.15, vol = 0.3, lp = 0, lfo = 0, lfoDepth = 0, dest }) {
  if (!A.ctx) return;
  const c = A.ctx;
  const st = at ?? c.currentTime + t;
  const o = c.createOscillator();
  o.type = type;
  o.frequency.setValueAtTime(f0, st);
  if (f1 !== f0) o.frequency.exponentialRampToValueAtTime(Math.max(1, f1), st + dur);
  const g = c.createGain();
  g.gain.setValueAtTime(0.0001, st);
  g.gain.exponentialRampToValueAtTime(vol, st + 0.01);
  g.gain.exponentialRampToValueAtTime(0.0001, st + dur);
  let node = o;
  if (lp) {
    const f = c.createBiquadFilter();
    f.type = "lowpass";
    f.frequency.value = lp;
    o.connect(f);
    node = f;
  }
  node.connect(g);
  g.connect(dest || A.sfx);
  if (lfo) {
    const l = c.createOscillator();
    l.frequency.value = lfo;
    const lg = c.createGain();
    lg.gain.value = lfoDepth;
    l.connect(lg);
    lg.connect(o.frequency);
    l.start(st);
    l.stop(st + dur + 0.05);
  }
  o.start(st);
  o.stop(st + dur + 0.05);
}
function noise({ t = 0, dur = 0.3, vol = 0.3, type = "lowpass", f0 = 2000, f1 = f0, q = 1 }) {
  if (!A.ctx) return;
  const c = A.ctx;
  const st = c.currentTime + t;
  const s = c.createBufferSource();
  s.buffer = A.noise;
  const f = c.createBiquadFilter();
  f.type = type;
  f.Q.value = q;
  f.frequency.setValueAtTime(f0, st);
  if (f1 !== f0) f.frequency.exponentialRampToValueAtTime(f1, st + dur);
  const g = c.createGain();
  g.gain.setValueAtTime(0.0001, st);
  g.gain.exponentialRampToValueAtTime(vol, st + 0.02);
  g.gain.exponentialRampToValueAtTime(0.0001, st + dur);
  s.connect(f);
  f.connect(g);
  g.connect(A.sfx);
  s.start(st);
  s.stop(st + dur + 0.05);
}

const sfx = {
  squeak: () => tone({ f0: 1300, f1: 2000, type: "square", dur: 0.07, vol: 0.07 }),
  door: () => [660, 880, 1320].forEach((f, i) => tone({ f0: f, type: "triangle", t: i * 0.07, dur: 0.18, vol: 0.25 })),
  invert: () => tone({ f0: 300, f1: 600, type: "square", dur: 0.4, vol: 0.15, lfo: 18, lfoDepth: 120 }),
  teleport: () => {
    tone({ f0: 200, f1: 2400, type: "sine", dur: 0.4, vol: 0.3 });
    noise({ f0: 800, f1: 6000, type: "bandpass", dur: 0.4, vol: 0.15 });
  },
  immortal: () => [523, 659, 784, 1047].forEach((f, i) => tone({ f0: f, type: "square", t: i * 0.08, dur: 0.2, vol: 0.12 })),
  blind: () => tone({ f0: 600, f1: 150, type: "triangle", dur: 0.5, vol: 0.3 }),
  vision: () => tone({ f0: 300, f1: 1200, type: "triangle", dur: 0.4, vol: 0.3 }),
  freeze: () => {
    noise({ f0: 7000, f1: 600, type: "bandpass", dur: 0.6, vol: 0.35, q: 2 });
    tone({ f0: 1800, f1: 900, type: "sine", dur: 0.4, vol: 0.15 });
  },
  bonk: () => tone({ f0: 240, f1: 80, type: "square", dur: 0.16, vol: 0.3 }),
  combo: () => [784, 988, 1175, 1568].forEach((f, i) => tone({ f0: f, type: "triangle", t: i * 0.06, dur: 0.25, vol: 0.25 })),
  warn: () => [0, 0.25].forEach((t) => tone({ f0: 880, type: "square", t, dur: 0.15, vol: 0.12 })),
  effectEnd: () => [0, 0.09].forEach((t, i) => tone({ f0: i ? 520 : 780, type: "triangle", t, dur: 0.12, vol: 0.14 })),
  nothing: () => tone({ f0: 140, f1: 90, type: "triangle", dur: 0.25, vol: 0.3 }),
  quest: () => [0, 0.1, 0.2].forEach((t, i) => tone({ f0: [440, 554, 659][i], type: "square", t, dur: 0.14, vol: 0.12 })),
  tick: (n = 0) => tone({ f0: 600 + n * 120, type: "square", dur: 0.07, vol: 0.12 }),
  win: () => [0, 0.08, 0.16, 0.24].forEach((t, i) => tone({ f0: [659, 784, 988, 1319][i], type: "triangle", t, dur: 0.18, vol: 0.25 })),
  fail: () => tone({ f0: 300, f1: 110, type: "sawtooth", dur: 0.45, vol: 0.2, lp: 900 }),
  negative: () => tone({ f0: 900, f1: 300, type: "sawtooth", dur: 0.35, vol: 0.12, lfo: 30, lfoDepth: 200 }),
  march: () =>
    [0, 0.15, 0.3, 0.45, 0.6, 0.9].forEach((t, i) =>
      tone({ f0: [392, 392, 392, 523, 659, 784][i], type: "square", t, dur: i === 5 ? 0.4 : 0.1, vol: 0.15 }),
    ),
  shoot: () => noise({ f0: 2500, f1: 900, type: "bandpass", dur: 0.12, vol: 0.18, q: 2 }),
  splat: () => noise({ f0: 1500, f1: 300, type: "lowpass", dur: 0.14, vol: 0.22 }),
  crack: () => {
    noise({ f0: 5000, f1: 1500, type: "highpass", dur: 0.15, vol: 0.25 });
    tone({ f0: 900, f1: 500, type: "square", dur: 0.06, vol: 0.08 });
  },
  smash: () => {
    noise({ f0: 6000, f1: 400, type: "lowpass", dur: 0.6, vol: 0.45 });
    [0, 0.05, 0.11, 0.18].forEach((t, i) => tone({ f0: 2200 - i * 300, type: "triangle", t, dur: 0.08, vol: 0.12 }));
  },
  gadget: () => [0, 0.07, 0.14, 0.21].forEach((t, i) => tone({ f0: [523, 392, 659, 784][i], type: "square", t, dur: 0.09, vol: 0.12 })),
  megaShot: () => {
    noise({ f0: 1200, f1: 300, type: "lowpass", dur: 0.3, vol: 0.35 });
    tone({ f0: 160, f1: 60, type: "square", dur: 0.25, vol: 0.2 });
  },
  boing: () => tone({ f0: 300, f1: 700, type: "sine", dur: 0.12, vol: 0.18 }),
  tonk: () => tone({ f0: 180, f1: 150, type: "square", dur: 0.12, vol: 0.25, lp: 800 }),
  exit: () =>
    [
      [523, 0],
      [659, 0.12],
      [784, 0.24],
      [1047, 0.36],
      [784, 0.52],
      [1047, 0.64],
    ].forEach(([f, t]) => tone({ f0: f, type: "square", t, dur: t > 0.6 ? 0.6 : 0.14, vol: 0.18 })),
};

// Les sons surprenants du Gramophone farceur
const SURPRISES = [
  { label: "COIN COIN ?!", play: () => [0, 0.22].forEach((t) => tone({ f0: 520, f1: 300, type: "sawtooth", t, dur: 0.16, vol: 0.35, lp: 1400 })) },
  { label: "BOING !", play: () => tone({ f0: 110, f1: 420, type: "sine", dur: 0.6, vol: 0.5, lfo: 14, lfoDepth: 60 }) },
  {
    label: "POUET POUET !",
    play: () => {
      tone({ f0: 440, type: "sawtooth", dur: 0.17, vol: 0.3, lp: 1800 });
      tone({ f0: 370, type: "sawtooth", t: 0.2, dur: 0.25, vol: 0.3, lp: 1800 });
    },
  },
  { label: "MEUH ?!", play: () => tone({ f0: 150, f1: 95, type: "sawtooth", dur: 1.0, vol: 0.4, lp: 700, lfo: 5, lfoDepth: 6 }) },
  { label: "PIOU PIOU !", play: () => [0, 0.14, 0.28].forEach((t) => tone({ f0: 1600, f1: 180, type: "square", t, dur: 0.12, vol: 0.2 })) },
  {
    label: "DING DONG !",
    play: () => {
      tone({ f0: 880, type: "sine", dur: 0.9, vol: 0.35 });
      tone({ f0: 1760, type: "sine", dur: 0.5, vol: 0.1 });
      tone({ f0: 660, type: "sine", t: 0.45, dur: 1.1, vol: 0.35 });
    },
  },
  {
    label: "ATCHOUM !",
    play: () => {
      noise({ f0: 600, f1: 3000, type: "bandpass", dur: 0.5, vol: 0.25 });
      noise({ t: 0.55, f0: 4000, f1: 800, type: "lowpass", dur: 0.25, vol: 0.6 });
    },
  },
  {
    label: "SPLOUF !",
    play: () => {
      noise({ f0: 3000, f1: 200, type: "lowpass", dur: 0.45, vol: 0.5 });
      tone({ f0: 300, f1: 80, type: "sine", dur: 0.3, vol: 0.4 });
    },
  },
];

// Petite musique de nuit glaciale (ré mineur), générée à la volée
const mtof = (m) => 440 * 2 ** ((m - 69) / 12);
const CHORDS = [
  { b: 38, n: [62, 65, 69] },
  { b: 34, n: [58, 62, 65] },
  { b: 41, n: [60, 65, 69] },
  { b: 36, n: [60, 64, 67] },
];
function musicTick() {
  const c = A.ctx;
  if (!c) return;
  while (A.nextT < c.currentTime + 0.3) {
    const s = A.step;
    const ch = CHORDS[(s >> 4) % 4];
    const notes = [...ch.n, ch.n[0] + 12];
    const pat = [0, 1, 2, 3, 2, 1, 2, 1];
    tone({ f0: mtof(notes[pat[s % 8]] + 12), type: "triangle", at: A.nextT, dur: 0.22, vol: 0.22, dest: A.music });
    if (s % 4 === 0) tone({ f0: mtof(ch.b), type: "square", at: A.nextT, dur: 0.6, vol: 0.16, lp: 450, dest: A.music });
    if (s % 64 === 56) tone({ f0: mtof(ch.n[2] + 24), type: "sine", at: A.nextT, dur: 1.4, vol: 0.2, dest: A.music });
    A.nextT += 0.18;
    A.step++;
  }
}
function musicStart() {
  if (!A.ctx) return;
  musicStop();
  A.nextT = A.ctx.currentTime + 0.1;
  A.step = 0;
  A.timer = setInterval(musicTick, 100);
}
function musicStop() {
  clearInterval(A.timer);
  A.timer = 0;
}
function setMuted(m) {
  A.muted = m;
  store.set("laby_muted", m);
  if (A.master) A.master.gain.value = m ? 0 : 1;
  soundBtn.textContent = m ? "Son : non" : "Son : oui";
}

/* ============================ Partie ============================ */
let goldSkin = store.get("laby_gold", false);

function makePlayer(i, name, x, y) {
  return {
    i,
    name,
    color: i === 0 ? "#7fd0ff" : "#ff8a9a",
    skin: i === 0 ? (goldSkin ? SPR.gold : SPR.p1) : SPR.p2,
    x,
    y,
    sx: x,
    sy: y,
    prog: 1,
    moving: false,
    facing: 1,
    aim: "down", // direction des boules de neige
    reload: 0,
    shots: 0,
    walls: 0,
    anim: 0,
    held: [],
    score: 0,
    doorsPassed: 0,
    steps: 0,
    presses: 0,
    secrets: 0,
    effectsTaken: 0,
    eff: { invert: 0, immortal: 0, blind: 0, vision: 0, squeak: 0, negative: 0, shot: 0 },
    shotMode: "triple", // variante active quand eff.shot > 0
    quest: null, // { item, name, x, y, t }
    mini: null, // mini-jeu en cours
    frozen: 0,
    invuln: 0,
    vr: VISION.normal,
    seen: new Uint8Array(MW * MH),
    history: [],
    toasts: [],
    toast: null,
  };
}
function pos(e) {
  if (!e.moving) return { x: e.x, y: e.y };
  return { x: e.sx + (e.x - e.sx) * e.prog, y: e.sy + (e.y - e.sy) * e.prog };
}
function randomFloorFar(minDist) {
  for (let tries = 0; tries < 400; tries++) {
    const x = 1 + ((Math.random() * (MW - 2)) | 0);
    const y = 1 + ((Math.random() * (MH - 2)) | 0);
    if (!walkable(x, y)) continue;
    if (state.players.every((p) => Math.hypot(p.x - x, p.y - y) >= minDist)) return [x, y];
  }
  return [1, 1];
}

function newGame(nPlayers, names) {
  state.grid = genMaze();
  buildMapCanvas();
  state.players = [];
  state.guards = [];
  state.doors = [];
  state.floaters = [];
  state.particles = [];
  state.time = 0;
  state.closing = false;
  state.warned = false;
  state.sleep = 0;
  state.maint = 0;
  state.finder = null;
  state.army = [];
  state.shots = [];
  state.codesUsed = new Set();
  typed = ["", ""];

  // Départ : une cellule proche du centre du musée
  let sx = CELLS | 1,
    sy = CELLS | 1;
  while (!walkable(sx, sy)) sx += 2;
  state.players.push(makePlayer(0, names[0], sx, sy));
  if (nPlayers > 1) {
    // J2 démarre sur une case voisine pour qu'on distingue les deux pingouins
    const [dx, dy] = Object.values(DIRS).find(([dx, dy]) => walkable(sx + dx, sy + dy)) || [0, 0];
    state.players.push(makePlayer(1, names[1], sx + dx, sy + dy));
  }

  const nGuards = nPlayers === 1 ? 5 : 7;
  for (let i = 0; i < nGuards; i++) {
    const [x, y] = randomFloorFar(12);
    state.guards.push({ x, y, sx: x, sy: y, prog: 1, moving: false, dir: [0, 0], t: Math.random() * 10, stun: 0 });
  }
  for (let i = 0; i < 4; i++) maintainDoors();

  for (const p of state.players) toast(p, "Trouve la sortie !", "Franchis les portes du musée", "#9be7c4", 3);
  state.mode = "play";
  musicStart();
}

function toast(p, title, sub = "", color = "#ffd23f", dur = 2.4) {
  if (p.toasts.length > 2) p.toasts.shift();
  p.toasts.push({ title, sub, color, dur, t: 0 });
}
function floater(x, y, text, color = "#ffd23f") {
  if (net.role === "host") net.events.push(["f", x, y, text, color]);
  state.floaters.push({ x: x + 0.5, y: y, text, color, t: 0, dur: 1.3 });
}
function burst(x, y, color, n = 12, speed = 4) {
  if (net.role === "host") net.events.push(["b", x, y, color, n, speed]);
  for (let i = 0; i < n; i++) {
    const a = Math.random() * Math.PI * 2;
    const v = rand(0.4, 1) * speed;
    state.particles.push({ x: x + 0.5, y: y + 0.5, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: rand(0.4, 0.9), t: 0, color });
  }
}
function addScore(p, n, color) {
  p.score = Math.max(0, p.score + n);
  const pp = pos(p);
  floater(pp.x, pp.y - 0.4, n > 0 ? `+${n}` : `${n}`, color || (n > 0 ? "#ffd23f" : n < 0 ? "#ff6b6b" : "#8fa3b8"));
}

function exitChance() {
  if (state.closing) return 1;
  const t = state.time - EXIT_START;
  if (t < 0) return 0;
  return Math.min(EXIT_MAX, 0.04 + (t / EXIT_RAMP) * EXIT_MAX);
}

/* ---------- Portes : elles apparaissent là où le joueur peut aller ---------- */
function maintainDoors() {
  const dists = state.players.map((p) => bfs(p.x, p.y));
  // Les portes trop loin de tout le monde disparaissent
  state.doors = state.doors.filter((d) => dists.some((ds) => {
    const v = ds[idx(d.x, d.y)];
    return v >= 0 && v <= d.keep;
  }));
  state.players.forEach((p, k) => {
    const ds = dists[k];
    let near = 0;
    for (const d of state.doors) {
      const v = ds[idx(d.x, d.y)];
      if (v >= 0 && v <= 22) near++;
    }
    if (near < DOORS_NEAR) spawnDoorNear(p, ds);
  });
}
function spawnDoorNear(p, dist) {
  // On cherche d'abord à 6–20 pas, puis plus loin si le coin est trop étroit
  const tries = [
    [6, 20, true],
    [6, 40, true],
    [3, 80, false],
  ];
  let cands = [];
  for (const [min, max, hidden] of tries) {
    cands = doorCandidates(dist, min, max, hidden);
    if (cands.length) break;
  }
  if (!cands.length) return;
  const i = pick(cands);
  // Une porte trop loin de tout le monde finit par disparaître
  const keep = Math.max(34, dist[i] + 12);
  state.doors.push({ x: i % MW, y: (i / MW) | 0, exit: Math.random() < exitChance(), t: 0, seed: Math.random() * 10, keep });
}
function doorCandidates(dist, min, max, hidden) {
  const cands = [];
  for (let i = 0; i < dist.length; i++) {
    const d = dist[i];
    if (d < min || d > max) continue;
    const x = i % MW,
      y = (i / MW) | 0;
    if (!isCorridor(x, y)) continue;
    if (state.doors.some((o) => Math.abs(o.x - x) + Math.abs(o.y - y) < 4)) continue;
    // Pas d'apparition sous les yeux d'un joueur
    if (hidden && state.players.some((q) => Math.hypot(q.x - x, q.y - y) < q.vr + 1.5)) continue;
    if (state.players.some((q) => q.x === x && q.y === y)) continue;
    cands.push(i);
  }
  return cands;
}

function passDoor(p, d) {
  state.doors.splice(state.doors.indexOf(d), 1);
  p.doorsPassed++;
  burst(d.x, d.y, "#ffd23f", 14);
  if (d.exit) {
    finish(p);
    return;
  }
  sfx.door();
  addScore(p, pick(POINTS));
  // Une seule quête à la fois
  applyEffect(p, weighted(p.quest ? EFFECTS.filter((e) => e.id !== "quest") : EFFECTS));
  state.maint = 0; // on remplace la porte tout de suite
}

function applyEffect(p, id) {
  const prev = p.history[p.history.length - 1];
  const prev2 = p.history[p.history.length - 2];
  p.history.push(id);
  p.effectsTaken++;
  switch (id) {
    case "invert":
      if (p.eff.invert > 0) {
        // Secret : une double inversion remet tout à l'endroit
        p.eff.invert = 0;
        p.secrets++;
        addScore(p, 2, "#9be7c4");
        toast(p, "Moins par moins = plus !", "Commandes rétablies · +2", "#9be7c4");
        sfx.combo();
      } else {
        p.eff.invert = EFFECT_TIME.invert;
        toast(p, "Inverseur Polaire", `Commandes inversées ${EFFECT_TIME.invert} s`, "#c99bff");
        sfx.invert();
      }
      break;
    case "teleport":
      teleport(p);
      if (prev === "teleport") {
        p.secrets++;
        addScore(p, 3, "#9be7c4");
        toast(p, "Pingouin quantique !", "2 téléportations d'affilée · +3", "#9be7c4");
        sfx.combo();
      } else toast(p, "Téléporteur à harengs", "Zou, ailleurs dans le musée !", "#7fe0ff");
      break;
    case "sound": {
      const s = pick(SURPRISES);
      s.play();
      p.eff.squeak = EFFECT_TIME.squeak;
      const pp = pos(p);
      floater(pp.x, pp.y - 1, s.label, "#ffb3c7");
      if (prev === "sound" && prev2 === "sound") {
        state.sleep = 8;
        p.secrets++;
        toast(p, "Orchestre de la banquise !", "Les Frigo-Trons s'endorment 8 s", "#9be7c4");
        setTimeout(sfx.combo, 500);
      } else toast(p, "Gramophone farceur", `…et tes pas couinent ${EFFECT_TIME.squeak} s`, "#ffb3c7");
      break;
    }
    case "immortal":
      p.eff.immortal = EFFECT_TIME.immortal;
      toast(p, "Combinaison anti-gel", `Immortel ${EFFECT_TIME.immortal} s · BONK = +1`, "#ffd23f");
      sfx.immortal();
      break;
    case "blind":
      p.eff.blind = EFFECT_TIME.blind;
      p.eff.vision = 0;
      toast(p, "Lunettes embuées", `Vision réduite ${EFFECT_TIME.blind} s`, "#8fa3b8");
      sfx.blind();
      break;
    case "vision":
      p.eff.vision = EFFECT_TIME.vision;
      p.eff.blind = 0;
      toast(p, "Lampe frontale 3000", `Vision augmentée ${EFFECT_TIME.vision} s`, "#fff3b0");
      sfx.vision();
      break;
    case "negative":
      p.eff.negative = EFFECT_TIME.negative;
      toast(p, "Négatoscope polaire", `Couleurs inversées ${EFFECT_TIME.negative} s`, "#ff9df0");
      sfx.negative();
      break;
    case "quest":
      startQuest(p);
      break;
    case "minigame":
      startMini(p, pick(["fish", "dance"]));
      break;
    case "shots": {
      // Une variante différente de celle en cours, si possible
      const modes = Object.keys(SHOT_MODES).filter((m) => !(p.eff.shot > 0 && m === p.shotMode));
      p.shotMode = pick(modes);
      p.eff.shot = EFFECT_TIME.shot;
      const m = SHOT_MODES[p.shotMode];
      toast(p, m.name, `${m.sub} · ${EFFECT_TIME.shot} s`, m.color);
      sfx.gadget();
      break;
    }
    case "nothing":
      toast(p, "Porte en carton", "Il ne se passe… rien du tout", "#c9b08a");
      sfx.nothing();
      break;
  }
}

/* ---------- Quêtes : rapporter un objet perdu au conservateur ---------- */
function startQuest(p) {
  const dist = bfs(p.x, p.y);
  const cands = [];
  for (let i = 0; i < dist.length; i++) {
    if (dist[i] < 12 || dist[i] > 30) continue;
    if (!doorAt(i % MW, (i / MW) | 0)) cands.push(i);
  }
  if (!cands.length) {
    applyEffect(p, "nothing");
    return;
  }
  const c = pick(cands);
  const item = (Math.random() * QUEST_ITEMS.length) | 0;
  p.quest = { item, name: QUEST_ITEMS[item], x: c % MW, y: (c / MW) | 0, t: QUEST_TIME };
  toast(p, "Quête du conservateur", `Trouve ${p.quest.name} (${QUEST_TIME} s)`, "#ffd23f", 3.2);
  sfx.quest();
}
function checkQuest(p) {
  const q = p.quest;
  if (!q || q.x !== p.x || q.y !== p.y) return;
  p.quest = null;
  burst(q.x, q.y, "#ffd23f", 20, 5);
  addScore(p, QUEST_REWARD, "#ffd23f");
  toast(p, "Quête réussie !", `Le conservateur te remercie · +${QUEST_REWARD}`, "#9be7c4");
  sfx.win();
}

/* ---------- Mini-jeux ---------- */
function startMini(p, type) {
  p.held = [];
  if (type === "fish") {
    // Pêche au hareng : appuyer quand le curseur est dans la zone verte
    p.mini = { type, t: 0, limit: 7, zone: rand(0.2, 0.8), width: 0.18, speed: rand(2.2, 3.2), cursor: 0, done: 0, ok: false };
    toast(p, "Mini-jeu : pêche au hareng", "Une flèche quand c'est vert ! (+2)", "#7fe0ff");
  } else {
    // Danse du pingouin : mémoriser puis reproduire 4 flèches
    const seq = Array.from({ length: 4 }, () => pick(Object.keys(DIRS)));
    p.mini = { type, t: 0, seq, i: 0, showFor: seq.length * 0.6 + 0.3, limit: 7, done: 0, ok: false };
    toast(p, "Mini-jeu : danse du pingouin", "Retiens les flèches, puis rejoue-les (+3)", "#c99bff");
  }
  sfx.quest();
}
function miniInput(p, dir) {
  const m = p.mini;
  if (!m || m.done) return;
  if (m.type === "fish") {
    endMini(p, Math.abs(m.cursor - m.zone) <= m.width / 2);
  } else {
    if (m.t < m.showFor) return; // encore en train de montrer la séquence
    if (dir === m.seq[m.i]) {
      m.i++;
      sfx.tick(m.i);
      if (m.i === m.seq.length) endMini(p, true);
    } else endMini(p, false);
  }
}
function updateMini(p, dt) {
  const m = p.mini;
  m.t += dt;
  if (m.done) {
    m.done += dt;
    if (m.done > 1.2) p.mini = null;
    return;
  }
  if (m.type === "fish") m.cursor = (Math.sin(m.t * m.speed - Math.PI / 2) + 1) / 2;
  else if (m.t < m.showFor && Math.floor(m.t / 0.6) !== Math.floor((m.t - dt) / 0.6)) sfx.tick(0);
  const limit = m.type === "fish" ? m.limit : m.showFor + m.limit;
  if (m.t > limit) endMini(p, false);
}
function endMini(p, ok) {
  const m = p.mini;
  m.done = 0.001;
  m.ok = ok;
  if (ok) {
    const pts = m.type === "fish" ? 2 : 3;
    addScore(p, pts, "#9be7c4");
    toast(p, m.type === "fish" ? "Joli hareng !" : "Quelle danse !", `Mini-jeu réussi · +${pts}`, "#9be7c4");
    sfx.win();
  } else {
    toast(p, "Raté !", "Pas de point cette fois", "#ff6b6b");
    sfx.fail();
  }
  p.invuln = Math.max(p.invuln, 1.5); // le temps de reprendre ses esprits
}

/* ---------- Codes secrets tapés au clavier pendant la partie ---------- */
let typed = ["", ""];
const CODES = {
  pingouin: armyCode,
  pinguin: armyCode,
  frigo: () => {
    state.sleep = 10;
    for (const p of state.players) toast(p, "Code FRIGO", "Les Frigo-Trons font dodo 10 s", "#9be7c4");
    sfx.combo();
  },
  nuit: () => {
    for (const p of state.players) {
      p.eff.vision = 20;
      p.eff.blind = 0;
      toast(p, "Code NUIT", "Lumières du musée allumées 20 s", "#fff3b0");
    }
    sfx.vision();
  },
};
function typeKey(ch, src = 0) {
  typed[src] = (typed[src] + ch).slice(-12);
  for (const code in CODES) {
    if (!typed[src].endsWith(code)) continue;
    typed[src] = "";
    const used = code === "pinguin" ? "pingouin" : code;
    if (state.codesUsed.has(used)) return; // une fois par partie
    state.codesUsed.add(used);
    for (const p of state.players) p.secrets++;
    CODES[code]();
    return;
  }
}
function armyCode() {
  for (const p of state.players) {
    const dist = bfs(p.x, p.y);
    const near = [];
    for (let i = 0; i < dist.length; i++) if (dist[i] >= 1 && dist[i] <= 6) near.push(i);
    for (let k = 0; k < 12 && near.length; k++) {
      const c = near.splice((Math.random() * near.length) | 0, 1)[0];
      const x = c % MW,
        y = (c / MW) | 0;
      state.army.push({ x, y, sx: x, sy: y, prog: 1, moving: false, dir: [0, 0], t: rand(0, 5), life: ARMY_TIME + rand(-2, 2), sk: (Math.random() * SPR.army.length) | 0, facing: 1 });
      burst(x, y, "#ffffff", 4, 2);
    }
    toast(p, "L'ARMÉE DES PINGOUINS !", `Ils assomment les Frigo-Trons (${ARMY_TIME} s)`, "#9be7c4", 3);
  }
  sfx.march();
}
function updateArmy(dt) {
  for (const a of state.army) {
    a.t += dt;
    a.life -= dt;
    if (!a.moving) {
      const opts = Object.values(DIRS).filter(([dx, dy]) => walkable(a.x + dx, a.y + dy));
      if (!opts.length) continue;
      let c = opts.filter(([dx, dy]) => !(dx === -a.dir[0] && dy === -a.dir[1]));
      if (!c.length) c = opts;
      const d = pick(c);
      a.dir = d;
      if (d[0]) a.facing = d[0];
      a.sx = a.x;
      a.sy = a.y;
      a.x += d[0];
      a.y += d[1];
      a.prog = 0;
      a.moving = true;
    }
    a.prog += dt * 4.5;
    if (a.prog >= 1) {
      a.prog = 1;
      a.moving = false;
    }
    // Un Frigo-Tron croisé est assommé
    const ap = pos(a);
    for (const g of state.guards) {
      if (g.stun > 0) continue;
      const gp = pos(g);
      if (Math.hypot(ap.x - gp.x, ap.y - gp.y) < 0.7) {
        g.stun = 5;
        burst(gp.x, gp.y, "#ffd23f", 10);
        floater(gp.x, gp.y - 0.5, "BONK !", "#ffd23f");
        sfx.bonk();
      }
    }
  }
  state.army = state.army.filter((a) => a.life > 0);
}

/* ---------- Boules de neige ---------- */
const dirName = (dx, dy) => Object.keys(DIRS).find((k) => DIRS[k][0] === dx && DIRS[k][1] === dy);
const shotMode = (p) => (p.eff.shot > 0 ? p.shotMode : null);
function fire(p) {
  if (!p || state.mode !== "play" || p.mini || p.frozen > 0 || p.reload > 0) return;
  const mode = shotMode(p);
  p.reload = SHOT_COOLDOWN;
  p.shots++;
  let [dx, dy] = DIRS[p.aim] || DIRS.down;
  if (mode === "back") [dx, dy] = [-dx, -dy];
  const pp = pos(p);
  const add = (dx, dy) =>
    state.shots.push({ x: pp.x, y: pp.y, dx, dy, d: 0, owner: p.i, dead: false, bounce: mode === "bounce" ? 3 : 0, big: mode === "mega" });
  add(dx, dy);
  if (mode === "triple") {
    // Deux boules en diagonale, de part et d'autre
    const k = Math.SQRT1_2,
      [qx, qy] = [-dy, dx];
    add((dx + qx) * k, (dy + qy) * k);
    add((dx - qx) * k, (dy - qy) * k);
  }
  if (mode === "mega") sfx.megaShot();
  else sfx.shoot();
}
function updateShots(dt) {
  for (const s of state.shots) {
    let move = dt * SHOT_SPEED;
    while (move > 0 && !s.dead) {
      const st = Math.min(move, 0.25);
      move -= st;
      s.x += s.dx * st;
      s.y += s.dy * st;
      s.d += st;
      // Case touchée par l'avant de la boule
      const tx = Math.round(s.x + s.dx * 0.25),
        ty = Math.round(s.y + s.dy * 0.25);
      if (!walkable(tx, ty)) {
        const t = inMap(tx, ty) ? state.grid[idx(tx, ty)] : T_WALL;
        if (s.bounce > 0 && t !== T_CRACKED && t !== T_DAMAGED) {
          // Boule rebondissante : demi-tour (les murs fissurés, eux, encaissent)
          s.bounce--;
          s.x -= s.dx * st;
          s.y -= s.dy * st;
          s.dx = -s.dx;
          s.dy = -s.dy;
          s.d = Math.max(0, s.d - 4); // un rebond lui redonne un peu de portée
          burst(s.x, s.y, "#9be7c4", 4, 2);
          sfx.boing();
        } else {
          hitTile(s, tx, ty);
          s.dead = true;
        }
      } else if (shotHitsActor(s)) s.dead = true;
      else if (s.d >= SHOT_RANGE) {
        burst(s.x, s.y, "#f4fbff", 5, 2);
        s.dead = true;
      }
    }
  }
  state.shots = state.shots.filter((s) => !s.dead);
}
function hitTile(s, x, y) {
  const owner = state.players[s.owner];
  const t = inMap(x, y) ? state.grid[idx(x, y)] : T_WALL;
  if (t === T_CRACKED && !s.big) {
    setTile(idx(x, y), T_DAMAGED);
    burst(x, y, "#e8f7ff", 8, 3);
    sfx.crack();
  } else if (t === T_DAMAGED || t === T_CRACKED) {
    // 2e tir, ou Méga-Boule : le mur cède
    setTile(idx(x, y), T_FLOOR);
    burst(x, y, "#bfe6ff", 22, 5);
    burst(x, y, "#ffffff", 10, 3);
    floater(x, y - 0.3, "CRAC !", "#7fe0ff");
    sfx.smash();
    if (owner) owner.walls++;
    state.maint = 0; // de nouveaux chemins : on revoit les portes
  } else if (t === T_FAKE) {
    burst(s.x, s.y, "#f4fbff", 6, 2);
    floater(x, y - 0.3, "TONK", "#8fa3b8");
    sfx.tonk();
  } else {
    burst(s.x, s.y, "#f4fbff", 6, 2);
    sfx.splat();
  }
}
function shotHitsActor(s) {
  for (const g of state.guards) {
    const gp = pos(g);
    if (Math.hypot(gp.x - s.x, gp.y - s.y) > (s.big ? 0.8 : 0.55)) continue;
    const stun = s.big ? SHOT_STUN * 2 : SHOT_STUN;
    if (g.stun < stun) g.stun = stun;
    burst(gp.x, gp.y, "#ffffff", 10, 3);
    floater(gp.x, gp.y - 0.5, "PAF !", "#ffd23f");
    sfx.bonk();
    return true;
  }
  for (const q of state.players) {
    if (q.i === s.owner || q.mini) continue;
    const qp = pos(q);
    if (Math.hypot(qp.x - s.x, qp.y - s.y) > (s.big ? 0.8 : 0.55)) continue;
    burst(qp.x, qp.y, "#ffffff", 10, 3);
    if (q.invuln <= 0 && q.eff.immortal <= 0) {
      q.frozen = Math.max(q.frozen, s.big ? 1.4 : 0.7);
      q.invuln = Math.max(q.invuln, 1.5);
      const from = state.players[s.owner];
      toast(q, "Boule de neige !", from ? `Lancée par ${from.name}` : "", "#e8f7ff", 1.6);
      sfx.splat();
    }
    return true;
  }
  return false;
}

function teleport(p) {
  const dist = bfs(p.x, p.y);
  const cands = [];
  for (let i = 0; i < dist.length; i++) {
    if (dist[i] < 14 || dist[i] > 45) continue;
    const x = i % MW,
      y = (i / MW) | 0;
    if (!doorAt(x, y)) cands.push(i);
  }
  if (!cands.length) return;
  burst(p.x, p.y, "#7fe0ff", 18, 5);
  const i = pick(cands);
  p.x = p.sx = i % MW;
  p.y = p.sy = (i / MW) | 0;
  p.moving = false;
  p.prog = 1;
  burst(p.x, p.y, "#7fe0ff", 18, 5);
  sfx.teleport();
}

function finish(p) {
  if (state.mode !== "play") return;
  state.mode = "end";
  state.finder = p;
  musicStop();
  if (p) {
    p.score += 3;
    floater(p.x, p.y - 0.6, "SORTIE ! +3", "#9be7c4");
    sfx.exit();
    for (let k = 0; k < 4; k++)
      setTimeout(() => burst(p.x + rand(-2, 2), p.y + rand(-2, 1), pick(["#ffd23f", "#9be7c4", "#ff8a9a", "#7fe0ff"]), 24, 6), k * 250);
  } else sfx.warn();
  for (const q of state.players) q.held = [];
  saveScores();
  if (net.role === "host") netHostEnd();
  setTimeout(showEnd, 1600);
}

/* ---------- Mise à jour ---------- */
function update(dt) {
  state.time += dt;

  if (!state.warned && state.time >= CLOSING_TIME - 30) {
    state.warned = true;
    for (const p of state.players) toast(p, "Le musée ferme dans 30 s", "Toutes les portes vont mener dehors", "#ff6b6b", 3);
    sfx.warn();
  }
  if (!state.closing && state.time >= CLOSING_TIME) {
    state.closing = true;
    for (const d of state.doors) d.exit = true;
    for (const p of state.players) toast(p, "Fermeture du musée !", "Chaque porte est une sortie", "#ff6b6b", 3);
    sfx.warn();
  }
  if (state.time >= HARD_LIMIT) {
    for (const p of state.players) toast(p, "Le gardien te raccompagne…", "", "#ff6b6b", 3);
    finish(null);
    return;
  }

  if (state.sleep > 0) state.sleep -= dt;

  for (const p of state.players) updatePlayer(p, dt);
  if (state.mode !== "play") return;

  state.maint -= dt;
  if (state.maint <= 0) {
    state.maint = 0.5;
    maintainDoors();
  }
  for (const d of state.doors) d.t += dt;
  for (const g of state.guards) updateGuard(g, dt);
  updateArmy(dt);
  updateShots(dt);
  collisions();
}

function updatePlayer(p, dt) {
  for (const k in p.eff)
    if (p.eff[k] > 0) {
      p.eff[k] = Math.max(0, p.eff[k] - dt);
      if (p.eff[k] === 0) {
        // On prévient le joueur quand un effet s'arrête
        const [msg, col] = END_MSG[k];
        toast(p, "Fin de l'effet", msg, col, 1.8);
        sfx.effectEnd();
      }
    }
  if (p.quest) {
    p.quest.t -= dt;
    if (p.quest.t <= 0) {
      toast(p, "Quête ratée…", `${p.quest.name} reste introuvable`, "#ff6b6b");
      sfx.fail();
      p.quest = null;
    }
  }
  if (p.invuln > 0) p.invuln -= dt;
  if (p.reload > 0) p.reload -= dt;
  const target = p.eff.blind > 0 ? VISION.small : p.eff.vision > 0 ? VISION.big : VISION.normal;
  p.vr += (target - p.vr) * Math.min(1, dt * 4);

  if (p.toast) {
    p.toast.t += dt;
    if (p.toast.t >= p.toast.dur) p.toast = null;
  }
  if (!p.toast && p.toasts.length) p.toast = p.toasts.shift();

  if (p.mini) {
    updateMini(p, dt);
    return;
  }
  if (p.frozen > 0) {
    p.frozen -= dt;
    return;
  }
  let budget = dt * PLAYER_SPEED;
  while (budget > 0 && state.mode === "play") {
    if (!p.moving) {
      const dir = p.held[p.held.length - 1];
      if (!dir) break;
      let [dx, dy] = DIRS[dir];
      if (p.eff.invert > 0) {
        dx = -dx;
        dy = -dy;
      }
      if (dx) p.facing = dx;
      p.aim = dirName(dx, dy);
      if (!walkable(p.x + dx, p.y + dy)) break;
      p.sx = p.x;
      p.sy = p.y;
      p.x += dx;
      p.y += dy;
      p.prog = 0;
      p.moving = true;
    }
    const step = Math.min(budget, 1 - p.prog);
    p.prog += step;
    budget -= step;
    if (p.prog >= 1) {
      p.moving = false;
      p.sx = p.x;
      p.sy = p.y;
      p.steps++;
      if (p.eff.squeak > 0) sfx.squeak();
      checkQuest(p);
      const d = doorAt(p.x, p.y);
      if (d) passDoor(p, d);
    }
  }
  if (p.moving) p.anim += dt;
}

function updateGuard(g, dt) {
  g.t += dt;
  if (g.stun > 0) {
    g.stun -= dt;
    return;
  }
  if (state.sleep > 0) return;
  if (!g.moving) {
    const opts = Object.values(DIRS).filter(([dx, dy]) => walkable(g.x + dx, g.y + dy));
    if (!opts.length) return;
    let c = opts.filter(([dx, dy]) => !(dx === -g.dir[0] && dy === -g.dir[1]));
    if (!c.length) c = opts;
    // Un peu de flair : la moitié du temps, il se rapproche d'un pingouin proche
    const prey = state.players.find((p) => p.eff.immortal <= 0 && Math.hypot(p.x - g.x, p.y - g.y) < 6);
    let d = pick(c);
    if (prey && Math.random() < 0.5) {
      c.sort((a, b) => Math.hypot(prey.x - g.x - a[0], prey.y - g.y - a[1]) - Math.hypot(prey.x - g.x - b[0], prey.y - g.y - b[1]));
      d = c[0];
    }
    g.dir = d;
    g.sx = g.x;
    g.sy = g.y;
    g.x += d[0];
    g.y += d[1];
    g.prog = 0;
    g.moving = true;
  }
  g.prog += dt * GUARD_SPEED;
  if (g.prog >= 1) {
    g.prog = 1;
    g.moving = false;
    g.sx = g.x;
    g.sy = g.y;
  }
}

function collisions() {
  if (state.sleep > 0) return;
  for (const p of state.players) {
    if (p.mini) continue; // pas d'attaque pendant un mini-jeu
    const pp = pos(p);
    for (const g of state.guards) {
      if (g.stun > 0) continue;
      const gp = pos(g);
      if (Math.hypot(pp.x - gp.x, pp.y - gp.y) > 0.65) continue;
      if (p.eff.immortal > 0) {
        burst(gp.x, gp.y, "#ffd23f", 16);
        floater(gp.x, gp.y - 0.5, "BONK !", "#ffd23f");
        addScore(p, 1);
        sfx.bonk();
        const [x, y] = randomFloorFar(12);
        Object.assign(g, { x, y, sx: x, sy: y, prog: 1, moving: false, stun: 0 });
      } else if (p.invuln <= 0 && p.frozen <= 0) {
        p.frozen = 1.5;
        p.invuln = 3.2;
        addScore(p, -1);
        toast(p, "Gelé par un Frigo-Tron !", "-1 point", "#7fe0ff");
        burst(pp.x, pp.y, "#e8f7ff", 14, 3);
        sfx.freeze();
      }
    }
  }
}

function updateFx(dt) {
  for (const f of state.floaters) f.t += dt;
  state.floaters = state.floaters.filter((f) => f.t < f.dur);
  for (const q of state.particles) {
    q.t += dt;
    q.x += q.vx * dt;
    q.y += q.vy * dt;
    q.vx *= 0.92;
    q.vy = q.vy * 0.92 + dt * 3;
  }
  state.particles = state.particles.filter((q) => q.t < q.life);
  for (const s of snow) {
    s.y += s.v * dt;
    s.x += Math.sin(menuT * 0.8 + s.ph) * dt * 0.01;
    if (s.y > 1) {
      s.y = 0;
      s.x = Math.random();
    }
  }
}

/* ============================ Rendu ============================ */
const canvas = document.getElementById("game");
const ctx = canvas.getContext("2d");
let dpr = 1;
let menuT = 0;
const snow = Array.from({ length: 70 }, () => ({ x: Math.random(), y: Math.random(), v: rand(0.02, 0.07), ph: rand(0, 6), big: Math.random() < 0.25 }));
const FOG = [0, 0.3, 0.55, 0.78, 0.94].map((a) => `rgba(8,18,34,${a})`);

function resize() {
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.floor(innerWidth * dpr);
  canvas.height = Math.floor(innerHeight * dpr);
  ctx.imageSmoothingEnabled = false;
}
addEventListener("resize", resize);

const scaleFor = (vw, vh) => Math.max(1, Math.floor(Math.min(vh / (TILE * 11.5), vw / (TILE * 9.5))));

function render() {
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = NIGHT;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  if (!mapCanvas) return;
  const W = canvas.width,
    H = canvas.height;

  if (state.mode === "menu") {
    const cx = MW / 2 + Math.sin(menuT * 0.07) * 14;
    const cy = MH / 2 + Math.cos(menuT * 0.05) * 14;
    renderView(null, 0, 0, W, H, cx, cy);
    return;
  }
  const ps = state.players;
  if (net.role) {
    const p = ps[net.view] || ps[0];
    if (p) renderView(p, 0, 0, W, H);
    drawOnlineBar(W, H);
  } else if (ps.length === 1) renderView(ps[0], 0, 0, W, H);
  else {
    const gap = Math.max(2, Math.round(3 * dpr));
    if (H > W) {
      const h = Math.floor((H - gap) / 2);
      renderView(ps[0], 0, 0, W, h);
      renderView(ps[1], 0, h + gap, W, H - h - gap);
      ctx.fillStyle = "#ddf0f9";
      ctx.fillRect(0, h, W, gap);
    } else {
      const w = Math.floor((W - gap) / 2);
      renderView(ps[0], 0, 0, w, H);
      renderView(ps[1], w + gap, 0, W - w - gap, H);
      ctx.fillStyle = "#ddf0f9";
      ctx.fillRect(w, 0, gap, H);
    }
  }
}

function renderView(p, vx, vy, vw, vh, camX, camY) {
  const S = scaleFor(vw, vh),
    T = TILE * S;
  if (p) {
    const pp = pos(p);
    camX = pp.x + 0.5;
    camY = pp.y + 0.5;
  }
  camX = Math.round(camX * TILE) / TILE;
  camY = Math.round(camY * TILE) / TILE;
  const ox = Math.round(vx + vw / 2 - camX * T),
    oy = Math.round(vy + vh / 2 - camY * T);

  ctx.save();
  ctx.beginPath();
  ctx.rect(vx, vy, vw, vh);
  ctx.clip();
  ctx.fillStyle = NIGHT;
  ctx.fillRect(vx, vy, vw, vh);

  const x0 = Math.max(0, Math.floor((vx - ox) / T)),
    y0 = Math.max(0, Math.floor((vy - oy) / T));
  const x1 = Math.min(MW - 1, Math.ceil((vx + vw - ox) / T)),
    y1 = Math.min(MH - 1, Math.ceil((vy + vh - oy) / T));
  if (x1 >= x0 && y1 >= y0) {
    const w = x1 - x0 + 1,
      h = y1 - y0 + 1;
    ctx.drawImage(mapCanvas, x0 * TILE, y0 * TILE, w * TILE, h * TILE, ox + x0 * T, oy + y0 * T, w * T, h * T);
  }

  if (!p) {
    // Menu : on survole le musée
    ctx.fillStyle = "rgba(8,18,34,0.55)";
    ctx.fillRect(vx, vy, vw, vh);
    drawSnow(vx, vy, vw, vh, S);
    ctx.restore();
    return;
  }

  // Portes (au sol), puis robots et pingouins triés par profondeur
  for (const d of state.doors) drawDoor(d, ox, oy, S, T);
  for (const q of state.players) if (q.quest) drawItem(q, ox, oy, S, T);
  const actors = [
    ...state.guards.map((g) => ({ g, y: pos(g).y })),
    ...state.army.map((a) => ({ a, y: pos(a).y })),
    ...state.players.map((q) => ({ q, y: pos(q).y })),
  ];
  actors.sort((a, b) => a.y - b.y);
  for (const a of actors)
    if (a.g) drawGuard(a.g, ox, oy, S, T);
    else if (a.a) drawArmy(a.a, ox, oy, S, T);
    else drawPenguin(a.q, ox, oy, S, T, a.q !== p);

  drawFog(p, ox, oy, T, x0, y0, x1, y1);
  for (const sh of state.shots) {
    const x = Math.round(ox + (sh.x + 0.5) * T),
      y = Math.round(oy + (sh.y + 0.5) * T - 3 * S);
    const r = sh.big ? 3 : 1; // demi-taille en pixels art
    ctx.fillStyle = "rgba(20,50,80,.4)";
    ctx.fillRect(x - r * S, y + (r + 3) * S, (2 * r + 1) * S, S);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(x - r * S, y - r * S, (2 * r + 1) * S, (2 * r + 1) * S);
    ctx.fillStyle = "#b9d8ea";
    ctx.fillRect(x, y + r * S, (r + 1) * S, S);
    if (sh.big) {
      ctx.fillRect(x + r * S, y - (r - 1) * S, S, 2 * r * S);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(x - (r - 1) * S, y - (r + 1) * S, (2 * r - 1) * S, S);
    }
  }

  // Particules et textes flottants par-dessus le brouillard
  for (const q of state.particles) {
    ctx.globalAlpha = 1 - q.t / q.life;
    ctx.fillStyle = q.color;
    ctx.fillRect(Math.round(ox + q.x * T - S), Math.round(oy + q.y * T - S), 2 * S, 2 * S);
  }
  ctx.globalAlpha = 1;
  const fs = Math.round(Math.max(9 * dpr, 3.4 * S));
  ctx.font = `${fs}px "Press Start 2P", monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (const f of state.floaters) {
    const k = f.t / f.dur;
    ctx.globalAlpha = k > 0.7 ? (1 - k) / 0.3 : 1;
    text(f.text, ox + f.x * T, oy + (f.y - k * 1.2) * T, f.color, S);
  }
  ctx.globalAlpha = 1;
  if (state.sleep > 0)
    for (const g of state.guards) {
      const gp = pos(g);
      const k = (menuT + g.t) % 1.5;
      ctx.globalAlpha = 1 - k / 1.5;
      text("z", ox + (gp.x + 0.8) * T, oy + (gp.y - 0.2 - k * 0.5) * T, "#ddf0f9", S);
    }
  ctx.globalAlpha = 1;

  drawSnow(vx, vy, vw, vh, S);
  if (p.quest) drawCompass(p, ox, oy, S, T);

  // Négatoscope : on inverse toutes les couleurs du monde (pas le HUD)
  if (p.eff.negative > 0) {
    ctx.globalCompositeOperation = "difference";
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(vx, vy, vw, vh);
    ctx.globalCompositeOperation = "source-over";
  }

  // Bordures d'état
  if (p.eff.invert > 0) {
    ctx.strokeStyle = `rgba(201,155,255,${0.5 + 0.3 * Math.sin(menuT * 8)})`;
    ctx.lineWidth = 3 * S;
    ctx.strokeRect(vx + 1.5 * S, vy + 1.5 * S, vw - 3 * S, vh - 3 * S);
  }
  if (p.frozen > 0) {
    ctx.fillStyle = "rgba(150,210,255,0.18)";
    ctx.fillRect(vx, vy, vw, vh);
  }

  drawHUD(p, vx, vy, vw, vh, S);
  if (p.mini) drawMini(p, vx, vy, vw, vh, S);
  drawToast(p, vx, vy, vw, vh, S);
  ctx.restore();
}

function text(str, x, y, color, S) {
  const o = Math.max(1, Math.round(S / 2));
  ctx.fillStyle = "#081222";
  ctx.fillText(str, x + o, y + o);
  ctx.fillStyle = color;
  ctx.fillText(str, x, y);
}

function drawDoor(d, ox, oy, S, T) {
  const x = ox + d.x * T,
    y = oy + d.y * T;
  ctx.globalAlpha = Math.min(1, d.t / 0.5);
  ctx.drawImage(SPR.door, x, y - 2 * S, T, T);
  // Indice discret : la vraie sortie scintille de temps en temps
  if (d.exit && (state.time + d.seed) % 3.2 < 0.3) {
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(x + 12 * S, y - 3 * S, S, 3 * S);
    ctx.fillRect(x + 11 * S, y - 2 * S, 3 * S, S);
  }
  ctx.globalAlpha = 1;
}

function drawGuard(g, ox, oy, S, T) {
  const gp = pos(g);
  const x = Math.round(ox + gp.x * T),
    y = Math.round(oy + gp.y * T);
  ctx.fillStyle = "rgba(20,50,80,.3)";
  ctx.fillRect(x + 3 * S, y + 14 * S, 10 * S, 2 * S);
  const asleep = state.sleep > 0;
  const fr = asleep ? 0 : Math.floor(g.t * 10) % 2;
  const bob = asleep ? 0 : Math.round(Math.sin(g.t * 6)) * S;
  if (asleep) ctx.globalAlpha = 0.75;
  ctx.drawImage(SPR.guard[fr], x, y - 3 * S + bob, T, T);
  ctx.globalAlpha = 1;
  if (g.stun > 0) {
    // Assommé : des étoiles tournent au-dessus de lui
    ctx.fillStyle = "#ffd23f";
    for (let k = 0; k < 3; k++) {
      const a = menuT * 5 + (k * Math.PI * 2) / 3;
      ctx.fillRect(Math.round(x + T / 2 + Math.cos(a) * 5 * S - S), Math.round(y - 5 * S + Math.sin(a) * 2 * S), 2 * S, 2 * S);
    }
  }
}

function drawArmy(a, ox, oy, S, T) {
  if (a.life < 1.5 && Math.floor(a.life * 8) % 2) return; // clignote avant de partir
  const ap = pos(a);
  const x = Math.round(ox + ap.x * T),
    y = Math.round(oy + ap.y * T);
  const fr = a.moving ? Math.floor(a.t * 10) % 2 : 0;
  const skin = SPR.army[a.sk];
  ctx.drawImage(a.facing < 0 ? skin.l[fr] : skin.r[fr], x, y - 3 * S - (fr ? S : 0), T, T);
}

function drawItem(q, ox, oy, S, T) {
  const it = q.quest;
  const x = ox + it.x * T,
    y = oy + it.y * T + Math.round(Math.sin(menuT * 4) * 1.5) * S - 2 * S;
  ctx.fillStyle = "rgba(255,210,63,0.35)";
  ctx.fillRect(x + 3 * S, oy + it.y * T + 13 * S, 10 * S, 2 * S);
  ctx.drawImage(SPR.items[it.item], x, y, T, T);
  if (Math.floor(menuT * 3) % 2) {
    ctx.fillStyle = q.color;
    ctx.fillRect(x + 13 * S, y + S, S, S);
  }
}

// Petite flèche autour du pingouin qui pointe vers l'objet de la quête
function drawCompass(p, ox, oy, S, T) {
  const pp = pos(p);
  const ang = Math.atan2(p.quest.y - pp.y, p.quest.x - pp.x);
  const cx = ox + (pp.x + 0.5) * T,
    cy = oy + (pp.y + 0.4) * T;
  ctx.fillStyle = "#ffd23f";
  [1.0, 1.25, 1.5].forEach((r, k) => {
    const z = (k + 1) * S;
    ctx.fillRect(Math.round(cx + Math.cos(ang) * r * T - z / 2), Math.round(cy + Math.sin(ang) * r * T - z / 2), z, z);
  });
}

// Flèche en pixels (pour les mini-jeux)
function drawArrow(dir, cx, cy, u, color) {
  ctx.fillStyle = color;
  for (let r = 0; r < 4; r++) {
    const len = (2 * r + 1) * u,
      off = (r - 2) * u;
    if (dir === "up") ctx.fillRect(cx - len / 2, cy + off, len, u);
    if (dir === "down") ctx.fillRect(cx - len / 2, cy - off - u, len, u);
    if (dir === "left") ctx.fillRect(cx + off, cy - len / 2, u, len);
    if (dir === "right") ctx.fillRect(cx - off - u, cy - len / 2, u, len);
  }
  if (dir === "up" || dir === "down") ctx.fillRect(cx - u, dir === "up" ? cy + 2 * u : cy - 5 * u, 2 * u, 3 * u);
  else ctx.fillRect(dir === "left" ? cx + 2 * u : cx - 5 * u, cy - u, 3 * u, 2 * u);
}

function drawMini(p, vx, vy, vw, vh, S) {
  const m = p.mini;
  const fs = Math.round(Math.max(10 * dpr, 3.6 * S));
  const w = Math.min(vw - 8 * S, fs * 22),
    h = fs * 9;
  const x = Math.round(vx + (vw - w) / 2),
    y = Math.round(vy + vh * 0.52 - h / 2);
  ctx.fillStyle = "#081222";
  ctx.fillRect(x - 2 * S, y - 2 * S, w + 4 * S, h + 4 * S);
  ctx.fillStyle = m.type === "fish" ? "#7fe0ff" : "#c99bff";
  ctx.fillRect(x - S, y - S, w + 2 * S, h + 2 * S);
  ctx.fillStyle = "#12304d";
  ctx.fillRect(x, y, w, h);
  ctx.font = `${fs}px "Press Start 2P", monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const title = m.type === "fish" ? "PÊCHE AU HARENG" : "DANSE DU PINGOUIN";
  text(title, x + w / 2, y + fs * 0.8, m.type === "fish" ? "#7fe0ff" : "#c99bff", S);
  const small = Math.round(fs * 0.6);
  ctx.font = `${small}px "Press Start 2P", monospace`;

  if (m.type === "fish") {
    // La barre, la zone verte et le curseur
    const bx = x + fs,
      bw = w - 2 * fs,
      by = y + fs * 3.2,
      bh = fs * 1.6;
    ctx.fillStyle = "#081222";
    ctx.fillRect(bx, by, bw, bh);
    ctx.fillStyle = "#4f97c7";
    ctx.fillRect(bx + S, by + S, bw - 2 * S, bh - 2 * S);
    ctx.fillStyle = m.done && !m.ok ? "#ff6b6b" : "#9be7c4";
    ctx.fillRect(bx + (m.zone - m.width / 2) * bw, by + S, m.width * bw, bh - 2 * S);
    const cx = Math.round(bx + m.cursor * bw);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(cx - S, by - 2 * S, 2 * S, bh + 4 * S);
    ctx.fillStyle = "#f39a2b";
    ctx.fillRect(cx - 3 * S, by + bh + 2 * S, 6 * S, 2 * S);
    text(m.done ? (m.ok ? "ATTRAPÉ ! +2" : "IL S'EST ENFUI…") : "Une flèche quand c'est VERT", x + w / 2, y + fs * 6.6, m.done ? (m.ok ? "#9be7c4" : "#ff6b6b") : "#ddf0f9", S);
  } else {
    const n = m.seq.length;
    const box = fs * 2.4,
      gap = fs * 0.6;
    const total = n * box + (n - 1) * gap;
    const showing = m.t < m.showFor;
    const cur = Math.floor(m.t / 0.6);
    for (let k = 0; k < n; k++) {
      const bx = Math.round(x + (w - total) / 2 + k * (box + gap)),
        by = Math.round(y + fs * 2.8);
      const lit = showing ? k === cur : k < m.i;
      ctx.fillStyle = lit ? (showing ? "#c99bff" : "#9be7c4") : "#081222";
      ctx.fillRect(bx, by, box, box);
      const u = Math.max(1, Math.round(box / 11));
      if (showing && k === cur) drawArrow(m.seq[k], bx + box / 2, by + box / 2, u, "#081222");
      else if (!showing && k < m.i) drawArrow(m.seq[k], bx + box / 2, by + box / 2, u, "#081222");
      else {
        ctx.font = `${fs}px "Press Start 2P", monospace`;
        ctx.textBaseline = "middle";
        text("?", bx + box / 2, by + box / 2 + S, "#4f97c7", S);
        ctx.textBaseline = "top";
        ctx.font = `${small}px "Press Start 2P", monospace`;
      }
    }
    let msg = showing ? "Retiens la séquence…" : "À toi ! Rejoue-la";
    let col = "#ddf0f9";
    if (m.done) [msg, col] = m.ok ? ["BRAVO ! +3", "#9be7c4"] : ["RATÉ…", "#ff6b6b"];
    text(msg, x + w / 2, y + fs * 6.6, col, S);
  }
  // Temps restant
  if (!m.done) {
    const total = m.type === "fish" ? m.limit : m.showFor + m.limit;
    const left = clamp(1 - m.t / total, 0, 1);
    ctx.fillStyle = "#ffd23f";
    ctx.fillRect(x, y + h - 2 * S, w * left, 2 * S);
  }
}

function drawPenguin(p, ox, oy, S, T, other) {
  const pp = pos(p);
  const x = Math.round(ox + pp.x * T),
    y = Math.round(oy + pp.y * T);
  ctx.fillStyle = "rgba(20,50,80,.35)";
  ctx.fillRect(x + 3 * S, y + 14 * S, 10 * S, 2 * S);
  const blink = p.invuln > 0 && p.frozen <= 0 && Math.floor(p.invuln * 10) % 2;
  if (!blink) {
    const fr = p.moving ? Math.floor(p.anim * 9) % 2 : 0;
    const spr = p.facing < 0 ? p.skin.l[fr] : p.skin.r[fr];
    ctx.drawImage(spr, x, y - 3 * S - (p.moving && fr ? S : 0), T, T);
  }
  if (p.eff.immortal > 0) {
    ctx.fillStyle = "#ffd23f";
    for (let k = 0; k < 6; k++) {
      const a = menuT * 4 + (k * Math.PI) / 3;
      ctx.fillRect(Math.round(x + T / 2 + Math.cos(a) * 8 * S - S), Math.round(y + T / 2 - 3 * S + Math.sin(a) * 8 * S - S), 2 * S, 2 * S);
    }
  }
  if (p.eff.invert > 0) {
    ctx.fillStyle = "#c99bff";
    for (let k = 0; k < 3; k++) {
      const a = -menuT * 6 + (k * Math.PI * 2) / 3;
      ctx.fillRect(Math.round(x + T / 2 + Math.cos(a) * 3 * S), Math.round(y - 5 * S + Math.sin(a) * 1.5 * S), S, S);
    }
  }
  if (p.frozen > 0) {
    ctx.fillStyle = "rgba(170,225,255,0.65)";
    ctx.fillRect(x + S, y - 4 * S, 14 * S, 19 * S);
    ctx.fillStyle = "rgba(255,255,255,0.85)";
    ctx.fillRect(x + 2 * S, y - 3 * S, 2 * S, 6 * S);
    ctx.fillRect(x + 12 * S, y + 8 * S, S, 4 * S);
  }
  if (!other && !p.mini && DIRS[p.aim]) {
    // Petit viseur : où partira la prochaine boule de neige
    const [dx, dy] = DIRS[p.aim];
    const mode = shotMode(p);
    ctx.fillStyle = p.reload > 0 ? "rgba(221,240,249,0.35)" : mode ? SHOT_MODES[mode].color : "rgba(255,210,63,0.9)";
    const cx = x + T / 2 + dx * 9 * S,
      cy = y + T / 2 - 2 * S + dy * 9 * S;
    ctx.fillRect(Math.round(cx - S), Math.round(cy - S), 2 * S, 2 * S);
    ctx.fillRect(Math.round(cx - S + dx * 2 * S), Math.round(cy - S + dy * 2 * S), 2 * S, 2 * S);
  }
  if (other || state.players.length > 1) {
    const fs = Math.round(Math.max(7 * dpr, 2.4 * S));
    ctx.font = `${fs}px "Press Start 2P", monospace`;
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    text(p.name, x + T / 2, y - 5 * S, p.color, S);
  }
}

function drawFog(p, ox, oy, T, x0, y0, x1, y1) {
  const pp = pos(p);
  const lights = [{ x: pp.x + 0.5, y: pp.y + 0.5, r: p.vr, own: true }];
  for (const q of state.players)
    if (q !== p) {
      const qp = pos(q);
      lights.push({ x: qp.x + 0.5, y: qp.y + 0.5, r: 2.2 });
    }
  for (const d of state.doors)
    if (d.x >= x0 - 2 && d.x <= x1 + 2 && d.y >= y0 - 2 && d.y <= y1 + 2)
      lights.push({ x: d.x + 0.5, y: d.y + 0.5, r: 1.7 * Math.min(1, d.t / 0.5) });
  for (const q of state.players) if (q.quest) lights.push({ x: q.quest.x + 0.5, y: q.quest.y + 0.5, r: 1.6 });

  const H = T / 2; // brouillard par demi-case : plus doux, toujours pixelisé
  for (let y = y0; y <= y1; y++)
    for (let x = x0; x <= x1; x++) {
      const i = idx(x, y);
      for (let sy = 0; sy < 2; sy++)
        for (let sx = 0; sx < 2; sx++) {
          const cx = x + 0.25 + sx * 0.5,
            cy = y + 0.25 + sy * 0.5;
          let b = 0;
          for (const l of lights) {
            const dx = cx - l.x,
              dy = cy - l.y;
            const v = (l.r - Math.sqrt(dx * dx + dy * dy)) / 1.6;
            if (v > b) b = v;
            if (l.own && v > 0.25) p.seen[i] = 1;
          }
          let q = Math.round((1 - clamp(b, 0, 1)) * 4);
          if (p.seen[i] && q > 3) q = 3;
          if (q) {
            ctx.fillStyle = FOG[q];
            ctx.fillRect(ox + x * T + sx * H, oy + y * T + sy * H, Math.ceil(H), Math.ceil(H));
          }
        }
    }
}

function drawSnow(vx, vy, vw, vh, S) {
  ctx.fillStyle = "rgba(244,251,255,0.7)";
  for (const s of snow) {
    const z = s.big ? 2 * S : S;
    ctx.fillRect(Math.round(vx + s.x * vw), Math.round(vy + s.y * vh), z, z);
  }
}

function drawHUD(p, vx, vy, vw, vh, S) {
  const fs = Math.round(Math.max(9 * dpr, 3.2 * S));
  const pad = Math.round(fs * 1.1);
  const lh = Math.round(fs * 1.7);
  ctx.font = `${fs}px "Press Start 2P", monospace`;
  ctx.textBaseline = "top";

  // Gauche : pseudo, score, portes, effets actifs
  ctx.textAlign = "left";
  let y = vy + pad;
  text(p.name, vx + pad, y, p.color, S);
  y += lh;
  text(`${p.score} PTS`, vx + pad, y, "#ffd23f", S);
  y += lh;
  text(`${p.doorsPassed} PORTE${p.doorsPassed > 1 ? "S" : ""}`, vx + pad, y, "#ddf0f9", S);
  y += lh * 1.3;
  for (const k in CHIPS)
    if (p.eff[k] > 0) {
      let [label, col] = CHIPS[k];
      if (k === "shot" && SHOT_MODES[p.shotMode]) ({ chip: label, color: col } = SHOT_MODES[p.shotMode]);
      text(`${label} ${Math.ceil(p.eff[k])}`, vx + pad, y, col, S);
      y += lh;
    }
  if (p.quest) {
    text(`QUÊTE ${Math.ceil(p.quest.t)}`, vx + pad, y, "#ffd23f", S);
    y += lh;
  }
  if (state.sleep > 0) {
    text(`DODO ${Math.ceil(state.sleep)}`, vx + pad, y, "#9be7c4", S);
    y += lh;
  }
  if (state.army.length) text(`ARMÉE ${Math.ceil(Math.max(...state.army.map((a) => a.life)))}`, vx + pad, y, "#9be7c4", S);

  // Droite : chrono + jauge de sortie
  ctx.textAlign = "right";
  const right = vx + vw - pad;
  const late = state.time >= CLOSING_TIME - 30;
  text(fmtTime(state.time), right, vy + pad, late && Math.floor(menuT * 3) % 2 ? "#ff6b6b" : "#ddf0f9", S);
  const ch = exitChance();
  text("SORTIE", right, vy + pad + lh, "#9be7c4", S);
  const seg = Math.max(3, Math.round(fs * 0.55)),
    gap = Math.max(1, Math.round(seg / 3));
  const n = 10;
  const filled = Math.ceil(ch * n - 1e-6);
  const gx = right - n * (seg + gap) + gap,
    gy = vy + pad + lh * 2;
  for (let k = 0; k < n; k++) {
    ctx.fillStyle = "#081222";
    ctx.fillRect(gx + k * (seg + gap) + 1, gy + 1, seg, seg * 1.6);
    ctx.fillStyle = k < filled ? (k >= 7 ? "#ff6b6b" : k >= 4 ? "#ffd23f" : "#9be7c4") : "rgba(179,220,239,0.25)";
    ctx.fillRect(gx + k * (seg + gap), gy, seg, seg * 1.6);
  }
}

function drawToast(p, vx, vy, vw, vh, S) {
  const t = p.toast;
  if (!t) return;
  const a = Math.min(1, t.t / 0.15, (t.dur - t.t) / 0.3);
  const fs = Math.round(Math.max(11 * dpr, 4.2 * S));
  const fs2 = Math.round(fs * 0.6);
  ctx.globalAlpha = clamp(a, 0, 1);
  ctx.font = `${fs}px "Press Start 2P", monospace`;
  const w1 = ctx.measureText(t.title).width;
  ctx.font = `${fs2}px "Press Start 2P", monospace`;
  const w2 = ctx.measureText(t.sub).width;
  const pad = fs;
  const w = Math.min(vw - 2 * S * 4, Math.max(w1, w2) + pad * 2);
  const h = fs * 1.6 + (t.sub ? fs2 * 2 : 0) + pad;
  const x = Math.round(vx + (vw - w) / 2),
    y = Math.round(vy + vh * 0.2 - (1 - Math.min(1, t.t / 0.15)) * 8 * S);
  ctx.fillStyle = "#081222";
  ctx.fillRect(x - S * 2, y - S * 2, w + S * 4, h + S * 4);
  ctx.fillStyle = t.color;
  ctx.fillRect(x - S, y - S, w + S * 2, h + S * 2);
  ctx.fillStyle = "#12304d";
  ctx.fillRect(x, y, w, h);
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  ctx.font = `${fs}px "Press Start 2P", monospace`;
  text(t.title, x + w / 2, y + pad / 2 + fs * 0.2, t.color, S);
  if (t.sub) {
    ctx.font = `${fs2}px "Press Start 2P", monospace`;
    text(t.sub, x + w / 2, y + pad / 2 + fs * 1.6, "#ddf0f9", S);
  }
  ctx.globalAlpha = 1;
}

/* ============================ Boucle ============================ */
let last = performance.now();
function step(dt) {
  menuT += dt;
  if (state.mode === "play") {
    if (net.role === "player" || net.role === "spectator") netClientTick(dt);
    else update(dt);
  }
  if (net.role === "host") netHostFrame(dt);
  if (state.mode !== "pause") updateFx(dt);
}
let lastRaf = 0;
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  lastRaf = performance.now();
  step(dt);
  render();
  requestAnimationFrame(frame);
}
// Page de l'hôte en arrière-plan : le navigateur coupe requestAnimationFrame,
// mais les invités attendent la suite. On continue la partie sans dessiner.
setInterval(() => {
  const now = performance.now();
  if (net.role !== "host" || now - lastRaf < 250) return;
  let dt = Math.min(1, (now - last) / 1000);
  last = now;
  while (dt > 0) {
    step(Math.min(0.05, dt));
    dt -= 0.05;
  }
}, 40);

/* ============================ Écrans & entrées ============================ */
const $ = (s) => document.querySelector(s);
const screens = { menu: $("#menu"), help: $("#help"), scores: $("#scores"), pause: $("#pause"), end: $("#end"), online: $("#online") };
const soundBtn = $("#sound");
const dpad = $("#dpad");
const coarse = matchMedia("(pointer: coarse)").matches;
let overlayReturn = null; // écran à rouvrir quand on ferme l'aide / le classement

function show(name) {
  for (const k in screens) screens[k].hidden = k !== name;
  const focus = name && screens[name].querySelector("button, input");
  if (focus && !coarse) focus.focus();
}
function currentScreen() {
  return Object.keys(screens).find((k) => !screens[k].hidden) || null;
}

const nMode = () => Number(new FormData($("#menu-form")).get("mode"));
function refreshMenu() {
  const duo = nMode() === 2;
  $("#field2").hidden = !duo;
  $("#keys1").textContent = duo ? "ZQSD + Espace" : "ZQSD/flèches + Espace";
}
document.querySelectorAll('input[name="mode"]').forEach((r) => r.addEventListener("change", refreshMenu));
$("#name1").value = store.get("laby_name1", "");
$("#name2").value = store.get("laby_name2", "");

let lastSetup = null;
function start(nPlayers, names) {
  audioInit();
  lastSetup = { nPlayers, names };
  newGame(nPlayers, names);
  show(null);
  dpad.hidden = !(coarse && nPlayers === 1);
}
$("#menu-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const n = nMode();
  const names = [($("#name1").value.trim() || "Pingu").slice(0, 12), ($("#name2").value.trim() || "Pinga").slice(0, 12)];
  store.set("laby_name1", $("#name1").value.trim());
  store.set("laby_name2", $("#name2").value.trim());
  start(n, names.slice(0, n));
});

document.querySelectorAll("[data-open]").forEach((b) =>
  b.addEventListener("click", () => {
    overlayReturn = currentScreen();
    if (b.dataset.open === "scores") renderScores();
    show(b.dataset.open);
  }),
);
document.querySelectorAll("[data-close]").forEach((b) =>
  b.addEventListener("click", () => {
    show(overlayReturn || "menu");
    overlayReturn = null;
  }),
);

function pause() {
  if (state.mode !== "play") return;
  if (net.role) {
    releaseAll();
    show("pause");
    return;
  }
  state.mode = "pause";
  for (const p of state.players) p.held = [];
  musicStop();
  show("pause");
}
function resume() {
  if (net.role && currentScreen() === "pause") {
    show(null);
    return;
  }
  if (state.mode !== "pause") return;
  state.mode = "play";
  show(null);
  last = performance.now();
  musicStart();
}
function toMenu() {
  musicStop();
  state.mode = "menu";
  dpad.hidden = true;
  show("menu");
}
function releaseAll() {
  for (const d of Object.keys(DIRS)) for (const pi of [0, 1]) releaseDir(pi, d);
}
$("#resume").addEventListener("click", resume);
$("#quit").addEventListener("click", () => (net.role ? netQuit() : toMenu()));
$("#again").addEventListener("click", () => {
  if (net.role === "host") netHostStart();
  else if (lastSetup && !net.role) start(lastSetup.nPlayers, lastSetup.names);
});
$("#to-menu").addEventListener("click", () => (net.role ? netToLobby() : toMenu()));
soundBtn.addEventListener("click", () => {
  audioInit();
  setMuted(!A.muted);
  soundBtn.blur();
});
setMuted(A.muted);

// Clavier : ZQSD/WASD (position physique, marche en AZERTY comme en QWERTY) et flèches
const KEYMAP = {
  KeyW: [0, "up"],
  KeyA: [0, "left"],
  KeyS: [0, "down"],
  KeyD: [0, "right"],
  ArrowUp: [1, "up"],
  ArrowLeft: [1, "left"],
  ArrowDown: [1, "down"],
  ArrowRight: [1, "right"],
};
// Quel pingouin commande ce clavier ? En ligne, l'hôte est toujours J1.
function localPlayer(pi) {
  if (net.role === "host") return state.players[0];
  if (net.role) return null;
  return state.players[state.players.length === 1 ? 0 : pi];
}
function pressDir(pi, dir) {
  if (net.role === "player") return netSend({ t: "in", d: dir, on: 1 });
  pressPlayer(localPlayer(pi), dir);
}
function pressPlayer(p, dir) {
  if (!p || state.mode !== "play" || !Object.hasOwn(DIRS, dir)) return;
  if (p.mini) {
    // Pendant un mini-jeu, les flèches servent au mini-jeu (jamais inversées)
    p.presses++;
    miniInput(p, dir);
    return;
  }
  if (!p.held.includes(dir)) {
    p.held.push(dir);
    p.presses++;
  }
}
// Tir : Espace (J1 / solo), Entrée (J2)
const FIREKEYS = { Space: 0, Enter: 1, NumpadEnter: 1 };
function shoot(pi) {
  if (net.role === "player") return netSend({ t: "fire" });
  fire(localPlayer(pi));
}
function releaseDir(pi, dir) {
  if (net.role === "player") return netSend({ t: "in", d: dir, on: 0 });
  const p = localPlayer(pi);
  if (p) p.held = p.held.filter((d) => d !== dir);
}

const KONAMI = ["arrowup", "arrowup", "arrowdown", "arrowdown", "arrowleft", "arrowright", "arrowleft", "arrowright", "b", "a"];
let konami = 0;

addEventListener("keydown", (e) => {
  const typing = e.target instanceof HTMLInputElement && e.target.type !== "radio";
  if (state.mode === "menu" && !currentScreen()?.match(/help|scores/)) {
    const k = e.key.toLowerCase();
    konami = k === KONAMI[konami] ? konami + 1 : k === KONAMI[0] ? 1 : 0;
    if (konami === KONAMI.length) {
      konami = 0;
      goldSkin = !goldSkin;
      store.set("laby_gold", goldSkin);
      $("#secret").hidden = !goldSkin;
      audioInit();
      sfx.combo();
    }
  }
  if (e.code === "Escape") {
    if (currentScreen() === "help" || currentScreen() === "scores") show(overlayReturn || "menu");
    else if (currentScreen() === "pause") resume();
    else if (state.mode === "play") pause();
    return;
  }
  if (typing) return;
  const inGame = state.mode === "play" && !currentScreen();
  // Spectateur : Tab ou Espace pour changer de joueur regardé
  if (net.role === "spectator" && inGame && (e.code === "Tab" || e.code === "Space")) {
    e.preventDefault();
    netNextView();
    return;
  }
  // Codes secrets : on écoute les lettres tapées pendant la partie
  if (inGame && /^[a-zà-ÿ]$/i.test(e.key)) {
    const ch = e.key.toLowerCase();
    if (net.role === "player") netSend({ t: "ch", c: ch });
    else if (net.role !== "spectator") typeKey(ch);
  }
  if (e.code === "KeyM") {
    audioInit();
    setMuted(!A.muted);
    return;
  }
  if (e.code in FIREKEYS && inGame && net.role !== "spectator") {
    e.preventDefault();
    if (!e.repeat) shoot(FIREKEYS[e.code]);
    return;
  }
  const m = KEYMAP[e.code];
  if (m && inGame) {
    e.preventDefault();
    if (!e.repeat) pressDir(m[0], m[1]);
  }
});
addEventListener("keyup", (e) => {
  const m = KEYMAP[e.code];
  if (m) releaseDir(m[0], m[1]);
});
addEventListener("blur", () => {
  releaseAll();
  // En ligne la partie ne s'arrête pas pour les autres
  if (state.mode === "play" && !net.role) pause();
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden && state.mode === "play" && !net.role) pause();
});

// Croix directionnelle tactile (+ bouton de tir au centre)
$("#dpad-fire").addEventListener("pointerdown", (e) => {
  e.preventDefault();
  shoot(0);
});
dpad.querySelectorAll("button[data-dir]").forEach((b) => {
  const dir = b.dataset.dir;
  const on = (e) => {
    e.preventDefault();
    b.classList.add("on");
    pressDir(0, dir);
  };
  const off = () => {
    b.classList.remove("on");
    releaseDir(0, dir);
  };
  b.addEventListener("pointerdown", on);
  b.addEventListener("pointerup", off);
  b.addEventListener("pointerleave", off);
  b.addEventListener("pointercancel", off);
});

/* ---------- Classement (local) ---------- */
// Chaque critère : comment comparer deux parties, et quelles parties comptent
const CRITERIA = {
  score: { label: "Points", cmp: (a, b) => b.score - a.score || a.time - b.time },
  doors: { label: "Portes", cmp: (a, b) => b.doors - a.doors || b.score - a.score },
  time: { label: "Temps", cmp: (a, b) => a.time - b.time || b.score - a.score, ok: (e) => e.found !== false },
  secrets: { label: "Secrets", cmp: (a, b) => (b.secrets || 0) - (a.secrets || 0) || b.score - a.score },
  walls: { label: "Murs", cmp: (a, b) => (b.walls || 0) - (a.walls || 0) || b.score - a.score },
};
const scoreView = { mode: "Solo", crit: "score" };
const nameKey = (n) => n.trim().toLowerCase();

// Meilleure partie de chaque pseudo pour un mode et un critère, triées
function bestPerName(list, mode, crit) {
  const c = CRITERIA[crit];
  const best = new Map();
  for (const e of list) {
    if (!e || typeof e.name !== "string") continue; // entrée abîmée : on l'ignore
    if (e.mode !== mode || (c.ok && !c.ok(e))) continue;
    const k = nameKey(e.name);
    const cur = best.get(k);
    if (!cur || c.cmp(e, cur) < 0) best.set(k, e);
  }
  return [...best.values()].sort(c.cmp);
}

function saveScores() {
  const list = store.get("laby_scores", []);
  const mode = state.players.length === 1 ? "Solo" : "Duo";
  state.records = [];
  if (net.role === "spectator") return;
  const mine = net.role ? [state.players[net.role === "host" ? 0 : 1]].filter(Boolean) : state.players;
  for (const p of mine) {
    const prev = bestPerName(list, mode, "score").find((e) => nameKey(e.name) === nameKey(p.name));
    if (!prev || p.score > prev.score) state.records.push(p.name);
    list.push({
      name: p.name,
      score: p.score,
      doors: p.doorsPassed,
      time: Math.round(state.time),
      steps: p.steps,
      presses: p.presses,
      secrets: p.secrets,
      walls: p.walls,
      shots: p.shots,
      found: state.finder === p,
      mode,
      date: Date.now(),
    });
  }
  // On ne garde que les parties utiles : la meilleure de chaque pseudo pour chaque critère
  const keep = new Set();
  for (const m of ["Solo", "Duo"]) for (const c in CRITERIA) bestPerName(list, m, c).forEach((e) => keep.add(e));
  store.set("laby_scores", list.filter((e) => keep.has(e)).slice(-500));
  scoreView.mode = mode;
}
function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  for (const c of kids) n.append(c);
  return n;
}
function table(headers, rows, highlight) {
  const t = el("table");
  t.append(el("tr", {}, ...headers.map(([h, num]) => el("th", num ? { class: "num" } : {}, h))));
  rows.forEach((r, i) => t.append(el("tr", highlight?.(i) ? { class: "me" } : {}, ...r.map((c, j) => el("td", headers[j][1] ? { class: "num" } : {}, String(c))))));
  return el("div", { class: "table-wrap" }, t);
}
function renderScores() {
  document.querySelectorAll("#tab-mode .tab").forEach((b) => b.setAttribute("aria-selected", b.dataset.mode === scoreView.mode));
  document.querySelectorAll("#tab-crit .tab").forEach((b) => b.setAttribute("aria-selected", b.dataset.crit === scoreView.crit));
  const box = $("#scores-list");
  box.replaceChildren();
  const list = bestPerName(store.get("laby_scores", []), scoreView.mode, scoreView.crit).slice(0, 10);
  if (!list.length) {
    box.append(
      el("p", { class: "empty" }, scoreView.crit === "time" ? "Personne n'a encore trouvé la sortie dans ce mode." : "Aucune partie pour l'instant. À toi de jouer !"),
    );
    return;
  }
  const cols = [
    ["score", "Points", (e) => e.score],
    ["doors", "Portes", (e) => e.doors],
    ["time", "Temps", (e) => (e.found === false ? "—" : fmtTime(e.time))],
    ["secrets", "Secrets", (e) => e.secrets ?? 0],
    ["walls", "Murs", (e) => e.walls ?? 0],
  ];
  const t = el("table");
  t.append(el("tr", {}, el("th", {}, "#"), el("th", {}, "Pseudo"), ...cols.map(([k, h]) => el("th", { class: k === scoreView.crit ? "num hl" : "num" }, h))));
  list.forEach((e, i) =>
    t.append(
      el(
        "tr",
        i === 0 ? { class: "me" } : {},
        el("td", {}, String(i + 1)),
        el("td", {}, e.name),
        ...cols.map(([k, , f]) => el("td", { class: k === scoreView.crit ? "num hl" : "num" }, String(f(e)))),
      ),
    ),
  );
  box.append(el("div", { class: "table-wrap" }, t));
}
document.querySelectorAll("#tab-mode .tab").forEach((b) =>
  b.addEventListener("click", () => {
    scoreView.mode = b.dataset.mode;
    renderScores();
  }),
);
document.querySelectorAll("#tab-crit .tab").forEach((b) =>
  b.addEventListener("click", () => {
    scoreView.crit = b.dataset.crit;
    renderScores();
  }),
);
$("#scores-clear").addEventListener("click", () => {
  if (!confirm("Effacer tout le classement de cet appareil ?")) return;
  store.set("laby_scores", []);
  renderScores();
});

function showEnd() {
  const ps = state.players;
  const f = state.finder;
  if (ps.length === 1) {
    $("#end-title").textContent = f ? "Sortie trouvée !" : "Le musée a fermé…";
    $("#end-sub").textContent = f ? `Évadé du musée en ${fmtTime(state.time)} avec ${ps[0].score} points.` : "Le gardien t'a raccompagné dehors.";
  } else {
    const best = [...ps].sort((a, b) => b.score - a.score || (b === f) - (a === f))[0];
    $("#end-title").textContent = `${best.name} gagne !`;
    $("#end-sub").textContent = f ? `${f.name} a trouvé la sortie (+3) en ${fmtTime(state.time)}.` : "Le musée a fermé ses portes.";
  }
  const rows = [
    ["Score", ...ps.map((p) => p.score)],
    ["Portes franchies", ...ps.map((p) => p.doorsPassed)],
    ["Pas", ...ps.map((p) => p.steps)],
    ["Touches pressées", ...ps.map((p) => p.presses)],
    ["Effets subis", ...ps.map((p) => p.effectsTaken)],
    ["Secrets trouvés", ...ps.map((p) => p.secrets)],
    ["Boules lancées", ...ps.map((p) => p.shots)],
    ["Murs cassés", ...ps.map((p) => p.walls)],
    ["Temps", ...ps.map(() => fmtTime(state.time))],
  ];
  // En ligne, seul l'hôte relance la partie
  $("#again").hidden = !!net.role && net.role !== "host";
  $("#end-stats").replaceChildren(table([[""], ...ps.map((p) => [p.name, 1])], rows, (i) => i === 0));
  const rec = state.records || [];
  $("#end-record").hidden = !rec.length;
  $("#end-record").textContent = rec.length ? `Nouveau record perso : ${rec.join(" et ")} !` : "";
  show("end");
}

/* ============================ Démarrage ============================ */
buildSprites();
resize();
state.grid = genMaze();
buildMapCanvas();
refreshMenu();
$("#secret").hidden = !goldSkin;
document.fonts?.load('10px "Press Start 2P"');
requestAnimationFrame(frame);
