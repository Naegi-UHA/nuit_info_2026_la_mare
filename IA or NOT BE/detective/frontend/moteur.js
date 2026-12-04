/* Fait tourner le moteur Python du détective dans le navigateur (Pyodide, dans
   un Web Worker) : rien à installer. Les fichiers viennent de moteur-paquet.js. */
(function () {
  "use strict";

  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";

  /* Cette fonction est recopiée telle quelle dans le worker. */
  function worker(base) {
    let moteur;
    async function installer(fichiers) {
      importScripts(base + "pyodide.js");
      const py = await self.loadPyodide({ indexURL: base });
      await py.loadPackage(["pydantic", "pyyaml", "micropip", "tzdata"], { messageCallback() {} });
      await py.pyimport("micropip").install(["spylls==0.1.7", "python-dotenv==1.2.1"]);
      for (const [nom, texte] of Object.entries(fichiers)) {
        const chemin = "/app/" + nom;
        py.FS.mkdirTree(chemin.slice(0, chemin.lastIndexOf("/")));
        py.FS.writeFile(chemin, texte);
      }
      py.runPython(`
import os, sys
os.environ["OCULUS_ENABLED"] = "0"
sys.path.insert(0, "/app/detective")
from backend import navigateur_openai
navigateur_openai.install()
from backend import navigateur
navigateur.run_without_threads()
from backend.tools import spelling
spelling.load_dictionary()
moteur = navigateur.Navigateur()
`);
      return py.globals.get("moteur");
    }
    self.onmessage = async ({ data }) => {
      if (data.fichiers) {
        moteur = installer(data.fichiers);
        moteur.then(() => self.postMessage({ pret: true }),
          (e) => self.postMessage({ panne: String(e && e.message || e) }));
        return;
      }
      try {
        const m = await moteur;
        self.postMessage({ id: data.id, reponse: m.requete(data.methode, data.chemin, data.corps) });
      } catch (e) {
        self.postMessage({ id: data.id, erreur: String(e && e.message || e) });
      }
    };
  }

  window.creerMoteur = function (paquet) {
    const source = "(" + worker.toString() + ")(" + JSON.stringify(PYODIDE) + ");";
    const fil = new Worker(URL.createObjectURL(new Blob([source], { type: "text/javascript" })));
    const attentes = new Map();
    let numero = 0, annoncer, refuser, mort = false;
    const pret = new Promise((ok, non) => { annoncer = ok; refuser = non; });
    pret.catch(() => {});

    const abandonner = (raison) => {
      mort = true;
      refuser(new Error(raison));
      attentes.forEach((a) => a.non(new Error(raison)));
      attentes.clear();
    };
    fil.onmessage = ({ data }) => {
      if (data.pret) return annoncer();
      if (data.panne) { console.error("Moteur du détective :", data.panne); return abandonner(data.panne); }
      const attente = attentes.get(data.id);
      if (!attente) return;
      attentes.delete(data.id);
      if (data.erreur) attente.non(new Error(data.erreur));
      else attente.ok(JSON.parse(data.reponse));
    };
    fil.onerror = (e) => abandonner(e.message || "worker");
    fil.postMessage({ fichiers: paquet.fichiers });

    return {
      pret,
      mort: () => mort,
      fermer: () => fil.terminate(),
      requete(methode, chemin, corps) {
        return new Promise((ok, non) => {
          if (mort) return non(new Error("moteur arrêté"));
          numero += 1;
          attentes.set(numero, { ok, non });
          fil.postMessage({ id: numero, methode, chemin, corps: JSON.stringify(corps || {}) });
        });
      },
    };
  };
})();
