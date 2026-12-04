"""Heure de référence et contexte de jeu (config/context.yaml).

Toujours des heures avec fuseau explicite, jamais d'heure naïve.
- Terminal : l'horloge locale, dans le fuseau de context.yaml.
- Version web (à venir) : l'heure et le fuseau envoyés par le NAVIGATEUR du
  visiteur, via reference_time(client_time, client_zone), jamais l'heure du
  serveur.
"""

from datetime import datetime, tzinfo
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from backend.config import PROJECT_ROOT


CONTEXT_PATH = PROJECT_ROOT / "config" / "context.yaml"


@lru_cache(maxsize=1)
def load_context() -> dict[str, Any]:
    return yaml.safe_load(CONTEXT_PATH.read_text(encoding="utf-8"))


def zone(name: str | None = None) -> tzinfo:
    try:
        return ZoneInfo(name or load_context()["fuseau_defaut"])
    except (ZoneInfoNotFoundError, ValueError):
        # Sans base de fuseaux (paquet tzdata absent) : décalage local explicite.
        return datetime.now().astimezone().tzinfo


def reference_time(client_time: str | None = None, client_zone: str | None = None) -> datetime:
    """Heure du visiteur. Sans données du navigateur : horloge locale du terminal."""
    if client_time:
        moment = datetime.fromisoformat(client_time)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=zone(client_zone))
        return moment.astimezone(zone(client_zone)) if client_zone else moment
    return datetime.now(zone())


def aware(value: str | datetime) -> datetime:
    """Relit une heure enregistrée ; une ancienne heure naïve prend le fuseau par défaut."""
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    return moment if moment.tzinfo else moment.replace(tzinfo=zone())


def event() -> dict[str, Any]:
    return load_context()["evenement"]


def event_active(now: datetime) -> bool:
    spec = event()
    where = zone(spec.get("fuseau"))
    start = datetime.fromisoformat(spec["debut"]).replace(tzinfo=where)
    end = datetime.fromisoformat(spec["fin"]).replace(tzinfo=where)
    return start <= aware(now) <= end
