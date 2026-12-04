"""Rassemble le moteur dans frontend/moteur-paquet.js, lu par le navigateur.

    python scripts/construire_web.py

À relancer après toute modification de backend/, config/ ou data/ (un test le
vérifie). Seuls ces dossiers et le dictionnaire entrent : jamais .env ni games/.
Un fichier .js, et non des fichiers lus un à un, pour que le musée marche aussi
ouvert directement depuis le disque.
"""

import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.cle import FOURNISSEURS  # noqa: E402


TARGET = ROOT / "frontend" / "moteur-paquet.js"
SOURCES = {"backend": (".py", ".md", ".yaml"), "config": (".yaml",), "data": (".yaml",)}
# Inutiles dans une page : serveur, terminal, Oculus (torch).
EXCLUDED = {"backend/main.py", "backend/cli.py", "backend/terminal.py",
            "backend/check_api.py", "backend/tools/oculus_worker.py"}
DICTIONARY = ("fr.aff", "fr.dic")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def build() -> str:
    files: dict[str, str] = {}
    for folder, suffixes in SOURCES.items():
        for path in sorted((ROOT / folder).rglob("*")):
            name = path.relative_to(ROOT).as_posix()
            if path.suffix in suffixes and "__pycache__" not in path.parts and name not in EXCLUDED:
                files[f"detective/{name}"] = _read(path)
    for name in DICTIONARY:
        files[f"models/dict/{name}"] = _read(ROOT.parent / "models" / "dict" / name)
    package = {
        "fournisseurs": [{"id": f.id, "nom": f.nom, "prefixe": f.prefixe} for f in FOURNISSEURS],
        "fichiers": files,
    }
    return ("/* Généré par scripts/construire_web.py : ne pas modifier à la main.\n"
            "   Dictionnaire français : licence MPL 2.0. */\n"
            "window.DET_PAQUET = " + json.dumps(package, ensure_ascii=False, sort_keys=True) + ";\n")


if __name__ == "__main__":
    TARGET.write_text(build(), encoding="utf-8", newline="\n")
    print(f"{TARGET.relative_to(ROOT)} : {TARGET.stat().st_size / 1e6:.1f} Mo")
