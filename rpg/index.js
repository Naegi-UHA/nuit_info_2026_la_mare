const canvas = document.querySelector('canvas')
const c = canvas.getContext('2d')

canvas.width = window.innerWidth
canvas.height = window.innerHeight

const collisionsData = typeof collisions !== 'undefined' ? collisions : []

class Boundary {
    static width = 48
    static height = 48

    constructor({ position }) {
        this.position = position
        this.width = 48
        this.height = 48
    }

    draw() {
        c.fillStyle = 'rgba(255, 0, 0, 0)'
        c.fillRect(this.position.x, this.position.y, this.width, this.height)
    }
}

const boundaries = []
const npcsMapData = typeof npcsData !== 'undefined' ? npcsData : []
const npcs = []
const SHOW_NPC_ZONES = false

const dialogues = [
    { name: 'Pingouin', lines: ['Bonjour voyageur !', 'Bienvenue sur notre île.'] },
    { name: 'Pingouin', lines: ['Il fait bon vivre ici...', 'Mais attention aux phoques.'] },
    { name: 'Pingouin', lines: ['...'] },
    { name: 'Pingouin', lines: ['Tu as vu le grand arbre au centre ?'] },
    { name: 'Pingouin', lines: ['Je garde la maison.', 'Reviens me voir plus tard !'] },
    { name: 'Pingouin', lines: ['Cette maison est à moi !'] }
]
const defaultDialogue = { name: 'Pingouin', lines: ['Salut !'] }

class NPC {
    constructor({ position, width, height, name, lines }) {
        this.position = position
        this.width = width
        this.height = height
        this.name = name
        this.lines = lines
    }

    draw() {
        if (!SHOW_NPC_ZONES) return
        c.fillStyle = 'rgba(0, 0, 255, 0.3)'
        c.fillRect(this.position.x, this.position.y, this.width, this.height)
    }
}

const dialogue = {
    active: false,
    npc: null,
    lineIndex: 0,
    chars: 0
}

const image = new Image()
image.src = './images/map.png'

const playerImage = new Image()
playerImage.src = './images/manchot.png'

const mapZoom = 4

class Sprite {
    constructor({ position, image, frames = { max: 1 }, scale = 1, customSize = null }) {
        this.position = position
        this.image = image
        this.frames = frames
        this.scale = scale
        this.customSize = customSize
        this.width = customSize ? customSize.width : 48
        this.height = customSize ? customSize.height : 48

        this.image.addEventListener('load', () => {
            if (this.customSize) {
                this.width = this.customSize.width
                this.height = this.customSize.height
            } else {
                this.width = (this.image.width / this.frames.max) * this.scale
                this.height = this.image.height * this.scale
            }
        })
    }

    draw() {
        c.drawImage(
            this.image,
            0,
            0,
            this.image.width / this.frames.max,
            this.image.height,
            this.position.x,
            this.position.y,
            this.width,
            this.height
        )
    }
}

const playerSize = 96

const player = new Sprite({
    position: {
        x: canvas.width / 2 - playerSize / 2,
        y: canvas.height / 2 - playerSize / 2
    },
    image: playerImage,
    frames: { max: 1 },
    customSize: { width: playerSize, height: playerSize }
})

const offset = { x: 0, y: 0 }

const background = new Sprite({
    position: { x: offset.x, y: offset.y },
    image: image,
    scale: mapZoom
})

image.addEventListener('load', () => {
    background.width = image.width * mapZoom
    background.height = image.height * mapZoom

    const spawnCol = 18.5
    const spawnRow = 22
    const mapCols = 500

    offset.x = (player.position.x + player.width / 2) - (spawnCol * Boundary.width + Boundary.width / 2)
    offset.y = (player.position.y + player.height) - (spawnRow * Boundary.height + Boundary.height)

    background.position.x = offset.x
    background.position.y = offset.y

    const collisionsMap = []
    for (let i = 0; i < collisionsData.length; i += mapCols) {
        collisionsMap.push(collisionsData.slice(i, mapCols + i))
    }

    collisionsMap.forEach((row, i) => {
        row.forEach((symbol, j) => {
            if (symbol !== 0) {
                boundaries.push(
                    new Boundary({
                        position: {
                            x: j * Boundary.width + offset.x,
                            y: i * Boundary.height + offset.y
                        }
                    })
                )
            }
        })
    })

    const npcMap = []
    for (let i = 0; i < npcsMapData.length; i += mapCols) {
        npcMap.push(npcsMapData.slice(i, i + mapCols))
    }

    const visited = npcMap.map((row) => row.map(() => false))
    let npcIndex = 0

    for (let i = 0; i < npcMap.length; i++) {
        for (let j = 0; j < npcMap[i].length; j++) {
            if (npcMap[i][j] === 0 || visited[i][j]) continue

            const stack = [[i, j]]
            visited[i][j] = true
            let minI = i, maxI = i, minJ = j, maxJ = j

            while (stack.length) {
                const [ci, cj] = stack.pop()
                minI = Math.min(minI, ci)
                maxI = Math.max(maxI, ci)
                minJ = Math.min(minJ, cj)
                maxJ = Math.max(maxJ, cj)

                for (let di = -1; di <= 1; di++) {
                    for (let dj = -1; dj <= 1; dj++) {
                        const ni = ci + di
                        const nj = cj + dj
                        if (ni < 0 || nj < 0 || ni >= npcMap.length || nj >= npcMap[ni].length) continue
                        if (npcMap[ni][nj] !== 0 && !visited[ni][nj]) {
                            visited[ni][nj] = true
                            stack.push([ni, nj])
                        }
                    }
                }
            }

            const data = dialogues[npcIndex] || defaultDialogue
            npcs.push(
                new NPC({
                    position: {
                        x: minJ * Boundary.width + offset.x,
                        y: minI * Boundary.height + offset.y
                    },
                    width: (maxJ - minJ + 1) * Boundary.width,
                    height: (maxI - minI + 1) * Boundary.height,
                    name: data.name,
                    lines: data.lines
                })
            )
            npcIndex++
        }
    }
    console.log(`${npcs.length} PNJ détectés`)
})

const keys = {
    up: { pressed: false },
    left: { pressed: false },
    down: { pressed: false },
    right: { pressed: false }
}

function rectangularCollision({ rectangle1, rectangle2 }) {
    const marginX = 16
    const feetX = rectangle1.position.x + marginX
    const feetWidth = rectangle1.width - marginX * 2
    const feetY = rectangle1.position.y + rectangle1.height / 2
    const feetHeight = rectangle1.height / 2

    return (
        feetX + feetWidth >= rectangle2.position.x &&
        feetX <= rectangle2.position.x + rectangle2.width &&
        feetY <= rectangle2.position.y + rectangle2.height &&
        feetY + feetHeight >= rectangle2.position.y
    )
}

function canMove(dx, dy) {
    const solids = [...boundaries, ...npcs]
    for (const s of solids) {
        if (
            rectangularCollision({
                rectangle1: player,
                rectangle2: {
                    position: { x: s.position.x + dx, y: s.position.y + dy },
                    width: s.width,
                    height: s.height
                }
            })
        ) {
            return false
        }
    }
    return true
}

function getNearbyNPC() {
    const reach = 20
    return npcs.find(
        (npc) =>
            player.position.x < npc.position.x + npc.width + reach &&
            player.position.x + player.width > npc.position.x - reach &&
            player.position.y < npc.position.y + npc.height + reach &&
            player.position.y + player.height > npc.position.y - reach
    )
}

function handleInteract() {
    if (dialogue.active) {
        const currentLine = dialogue.npc.lines[dialogue.lineIndex]
        if (dialogue.chars < currentLine.length) {
            dialogue.chars = currentLine.length
        } else if (dialogue.lineIndex < dialogue.npc.lines.length - 1) {
            dialogue.lineIndex++
            dialogue.chars = 0
        } else {
            dialogue.active = false
            dialogue.npc = null
        }
        return
    }

    const npc = getNearbyNPC()
    if (npc) {
        dialogue.active = true
        dialogue.npc = npc
        dialogue.lineIndex = 0
        dialogue.chars = 0
        Object.values(keys).forEach((k) => (k.pressed = false))
    }
}

function wrapText(text, maxWidth) {
    const words = text.split(' ')
    const lines = []
    let line = ''
    for (const word of words) {
        const test = line ? line + ' ' + word : word
        if (c.measureText(test).width > maxWidth && line) {
            lines.push(line)
            line = word
        } else {
            line = test
        }
    }
    lines.push(line)
    return lines
}

function drawDialogue() {
    if (!dialogue.active) {
        if (getNearbyNPC()) {
            c.font = 'bold 18px monospace'
            c.textAlign = 'center'
            c.fillStyle = 'white'
            c.strokeStyle = 'black'
            c.lineWidth = 4
            const label = '[Espace] Parler'
            const x = player.position.x + player.width / 2
            const y = player.position.y - 10
            c.strokeText(label, x, y)
            c.fillText(label, x, y)
            c.textAlign = 'left'
        }
        return
    }

    const line = dialogue.npc.lines[dialogue.lineIndex]
    dialogue.chars = Math.min(dialogue.chars + 0.7, line.length)

    const boxW = Math.min(canvas.width - 40, 800)
    const boxH = Math.min(150, canvas.height * 0.25)
    const x = (canvas.width - boxW) / 2
    const y = canvas.height - boxH - 25

    c.fillStyle = 'rgba(0, 0, 0, 0.85)'
    c.fillRect(x, y, boxW, boxH)
    c.strokeStyle = 'white'
    c.lineWidth = 4
    c.strokeRect(x, y, boxW, boxH)

    c.textAlign = 'left'
    c.fillStyle = '#ffd966'
    c.font = 'bold 22px monospace'
    c.fillText(dialogue.npc.name, x + 20, y + 35)

    c.fillStyle = 'white'
    c.font = '20px monospace'
    const wrapped = wrapText(line.slice(0, Math.floor(dialogue.chars)), boxW - 40)
    wrapped.forEach((l, i) => c.fillText(l, x + 20, y + 70 + i * 28))

    if (dialogue.chars >= line.length) {
        const isLast = dialogue.lineIndex === dialogue.npc.lines.length - 1
        c.font = '16px monospace'
        c.textAlign = 'right'
        c.fillText(isLast ? '[Espace] Fermer' : '[Espace] Suivant ▼', x + boxW - 20, y + boxH - 15)
        c.textAlign = 'left'
    }
}

let lastKey = ''
const speed = 3

function animate() {
    window.requestAnimationFrame(animate)

    c.fillStyle = 'black'
    c.fillRect(0, 0, canvas.width, canvas.height)

    c.imageSmoothingEnabled = false
    background.draw()

    boundaries.forEach((boundary) => boundary.draw())
    npcs.forEach((npc) => npc.draw())

    c.imageSmoothingEnabled = false
    player.draw()

    const movables = [background, ...boundaries, ...npcs]

    if (!dialogue.active) {
        let dir = null
        if (keys.up.pressed && lastKey === 'up') dir = { x: 0, y: speed }
        else if (keys.left.pressed && lastKey === 'left') dir = { x: speed, y: 0 }
        else if (keys.down.pressed && lastKey === 'down') dir = { x: 0, y: -speed }
        else if (keys.right.pressed && lastKey === 'right') dir = { x: -speed, y: 0 }

        if (dir && canMove(dir.x, dir.y)) {
            movables.forEach((m) => {
                m.position.x += dir.x
                m.position.y += dir.y
            })
        }
    }

    drawDialogue()
}
animate()

const bgMusic = document.getElementById('bg-music')
const muteBtn = document.getElementById('mute-btn')
let musicStarted = false

if (bgMusic) bgMusic.volume = 0.3

function startMusic() {
    if (!musicStarted && bgMusic) {
        bgMusic.play().catch(() => {})
        musicStarted = true
    }
}

if (muteBtn && bgMusic) {
    muteBtn.addEventListener('click', () => {
        startMusic()
        bgMusic.muted = !bgMusic.muted
        muteBtn.textContent = bgMusic.muted ? '🔇' : '🔊'
        muteBtn.blur()
    })
}

window.addEventListener('keydown', (e) => {
    startMusic()

    if (e.code === 'Space' || e.key === 'Enter') {
        e.preventDefault()
        if (!e.repeat) handleInteract()
        return
    }

    switch (e.key.toLowerCase()) {
        case 'z':
        case 'w':
        case 'arrowup':
            keys.up.pressed = true
            lastKey = 'up'
            break
        case 'q':
        case 'a':
        case 'arrowleft':
            keys.left.pressed = true
            lastKey = 'left'
            break
        case 's':
        case 'arrowdown':
            keys.down.pressed = true
            lastKey = 'down'
            break
        case 'd':
        case 'arrowright':
            keys.right.pressed = true
            lastKey = 'right'
            break
    }
})

window.addEventListener('keyup', (e) => {
    switch (e.key.toLowerCase()) {
        case 'z':
        case 'w':
        case 'arrowup':
            keys.up.pressed = false
            break
        case 'q':
        case 'a':
        case 'arrowleft':
            keys.left.pressed = false
            break
        case 's':
        case 'arrowdown':
            keys.down.pressed = false
            break
        case 'd':
        case 'arrowright':
            keys.right.pressed = false
            break
    }
})

window.addEventListener('resize', () => {
    const oldWidth = canvas.width
    const oldHeight = canvas.height

    canvas.width = window.innerWidth
    canvas.height = window.innerHeight

    player.position.x = canvas.width / 2 - player.width / 2
    player.position.y = canvas.height / 2 - player.height / 2

    const diffX = (canvas.width - oldWidth) / 2
    const diffY = (canvas.height - oldHeight) / 2

    background.position.x += diffX
    background.position.y += diffY

    boundaries.forEach((boundary) => {
        boundary.position.x += diffX
        boundary.position.y += diffY
    })

    npcs.forEach((npc) => {
        npc.position.x += diffX
        npc.position.y += diffY
    })
})

;(() => {
    const QUETES = [
        {
            titre: 'Matériaux',
            pnj: 3,
            cible: { col: 22.5, ligne: 29 },
            nomCible: 'Arbre',
            trouve: ['Tu fouilles... Tu as trouvé des matériaux !'],
            debut: [
                'Hé, toi ! Tu tombes bien.',
                "J'ai besoin de matériaux, ramène-m'en, s'il te plaît.",
                'Va fouiller les arbres et rapporte-les-moi !'
            ],
            recherche: ['Toujours rien ? Cherche dans les arbres.'],
            retour: [
                'Les matériaux ! Tu les as trouvés !',
                'Merci, tu es un bon pingouin.',
                '*** Quête terminée ! ***'
            ],
            fini: ['Grâce à toi, la construction de la base avance à grands pas.']
        },
        {
            titre: 'Nouvelle arme',
            pnj: 4,
            cible: { pnj: 2 },
            nomCible: 'Pingouin blessé',
            trouve: ["Tu fouilles autour du blessé... Tu as trouvé les matériaux pour l'arme !"],
            debut: [
                "Hé, toi ! Tu pourrais m'aider.",
                "J'ai trouvé de quoi faire une nouvelle arme, aide-moi à rassembler les matériaux.",
                "Va fouiller là où l'un des nôtres est blessé !"
            ],
            recherche: ['Pas trouvé ? Cherche autour du pingouin blessé.'],
            retour: [
                "C'est bon ! Ça suffit !",
                'Grâce à toi, nous avons une nouvelle arme contre les humains.',
                '*** Quête terminée ! ***'
            ],
            fini: ["L'armée te remercie."]
        }
    ]

    let enCours = null
    let pret = false

    QUETES.forEach((q) => (q.etat = 'debut'))

    function changerEtat(q, etat) {
        q.etat = etat
        npcs[q.pnj].lines = q[etat]
    }
    function preparer() {
        if (pret || !npcs.length) return
        QUETES.forEach((q) => {
            npcs[q.pnj].name = 'Pingouin'
            changerEtat(q, q.etat)
            if (q.cible.pnj !== undefined) npcs[q.cible.pnj].name = q.nomCible
        })
        pret = true
    }

    function caseEcran(cible) {
        return {
            x: background.position.x + cible.col * 48,
            y: background.position.y + cible.ligne * 48
        }
    }

    function presDeLaCase(cible) {
        const a = caseEcran(cible)
        return (
            Math.hypot(
                player.position.x + player.width / 2 - (a.x + 24),
                player.position.y + player.height * 0.75 - (a.y + 24)
            ) < 90
        )
    }

    function ouvrir(npc) {
        dialogue.active = true
        dialogue.npc = npc
        dialogue.lineIndex = 0
        dialogue.chars = 0
        Object.values(keys).forEach((k) => (k.pressed = false))
    }

    window.addEventListener('keydown', (e) => {
        if (e.key.toLowerCase() === 'p') {
            console.log(
                'case du joueur : col',
                Math.floor((player.position.x + player.width / 2 - background.position.x) / 48),
                'ligne',
                Math.floor((player.position.y + player.height * 0.75 - background.position.y) / 48)
            )
        }
        if ((e.code !== 'Space' && e.key !== 'Enter') || e.repeat || !pret) return

        if (enCours) {
            if (!dialogue.active) {
                enCours()
                enCours = null
            }
            return
        }

        for (const q of QUETES) {
            if (dialogue.active && dialogue.npc === npcs[q.pnj]) {
                if (q.etat === 'debut') enCours = () => changerEtat(q, 'recherche')
                if (q.etat === 'retour') enCours = () => changerEtat(q, 'fini')
                return
            }
            if (q.etat !== 'recherche') continue

            const cible = npcs[q.cible.pnj]
            if (cible && dialogue.active && dialogue.npc === cible) {
                const anciennes = cible.lines
                cible.lines = q.trouve
                enCours = () => {
                    cible.lines = anciennes
                    changerEtat(q, 'retour')
                }
                return
            }
            if (!cible && !dialogue.active && presDeLaCase(q.cible)) {
                ouvrir({ name: q.nomCible, lines: q.trouve })
                enCours = () => changerEtat(q, 'retour')
                return
            }
        }
    })

    function etiquette(texte, x, y, couleur) {
        c.strokeStyle = 'black'
        c.lineWidth = 4
        c.strokeText(texte, x, y)
        c.fillStyle = couleur
        c.fillText(texte, x, y)
    }

    function marque(symbole, npc) {
        c.textAlign = 'center'
        c.font = 'bold 36px monospace'
        etiquette(symbole, npc.position.x + npc.width / 2, npc.position.y - 8, 'gold')
    }

    function boucle() {
        window.requestAnimationFrame(boucle)
        preparer()
        if (!pret) return
        c.save()
        let hauteur = 32
        QUETES.forEach((q) => {
            if (q.etat === 'recherche' || q.etat === 'retour') {
                c.textAlign = 'left'
                c.font = 'bold 20px monospace'
                etiquette(
                    q.titre + (q.etat === 'recherche' ? ' : chercher' : ' : retourner voir le pingouin'),
                    16,
                    hauteur,
                    'white'
                )
                hauteur += 28
            }
            if (dialogue.active) return
            if (q.etat === 'debut') marque('!', npcs[q.pnj])
            if (q.etat === 'retour') marque('?', npcs[q.pnj])
            if (q.etat !== 'recherche') return

            if (q.cible.pnj !== undefined) {
                marque('✦', npcs[q.cible.pnj])
            } else {
                const a = caseEcran(q.cible)
                c.textAlign = 'center'
                c.font = 'bold 36px monospace'
                etiquette('✦', a.x + 24, a.y + 36, 'gold')
                if (presDeLaCase(q.cible)) {
                    c.font = 'bold 18px monospace'
                    etiquette(
                        '[Espace] Fouiller',
                        player.position.x + player.width / 2,
                        player.position.y - 32,
                        'white'
                    )
                }
            }
        })
        c.restore()
    }
    boucle()
})()