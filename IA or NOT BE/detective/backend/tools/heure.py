"""Lecture des heures dites en français et barème du piège « heure ».

Issues : CORRECT, FAUX, AMBIGU (l'esquive est traitée à part).
- écart <= 30 min : CORRECT (contre-preuve très faible) ;
- écart <= 90 min, ou heure estimée (« doit être », « vers »…) : AMBIGU ;
- « tard », « la nuit », « jsp » : AMBIGU ;
- jour et nuit inversés (« 15h » à 23 h) ou date fausse affirmée : FAUX,
  indice IA moyen, jamais une preuve forte.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
import re

from backend.tools.emit import threshold
from backend.tools.text import fold


CORRECT, FAUX, AMBIGU, ESQUIVE = "CORRECT", "FAUX", "AMBIGU", "ESQUIVE"

_NUMBERS = {
    "une": 1, "un": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
    "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12,
    "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16, "dix-sept": 17,
    "dix-huit": 18, "dix-neuf": 19, "vingt": 20, "vingt et une": 21,
    "vingt-et-une": 21, "vingt-deux": 22, "vingt-trois": 23,
}
_WORD = "|".join(sorted((re.escape(w) for w in _NUMBERS), key=len, reverse=True))
_TIME = re.compile(
    rf"(?<![\w-])(?:(?P<named>minuit|midi)|(?P<hour>\d{{1,2}}|{_WORD})\s*(?:h(?:eures?)?\b|h(?=\d)|:(?=\d)))"
    rf"\s*(?:(?P<minutes>\d{{1,2}})(?!\s*(?:h|:|\d))"
    rf"|(?P<fraction>et quart|et demie?|moins le quart|moins (?P<less>\d{{1,2}})))?"
    rf"(?:\s*(?:min\w*))?"
    rf"(?:\s*(?P<period>du soir|du mat(?:in)?|de l'apres[- ]?midi|de l'aprem|de la nuit|pm|am)\b)?"
)
_APPROX = re.compile(
    r"\b(?:vers|environ|a peu pres|apeupres|doit etre|dois etre|devrait etre|genre|je crois|"
    r"je pense|jcrois|jpense|presque|bientot|aux alentours|pas loin|dans les|passe|"
    r"plus ou moins|quasi|a vue de nez|peut[- ]etre|ptet|ptetre|je dirais|jdirais|"
    r"approximativement)\b|~|\?"
)
_VAGUE = re.compile(
    r"\b(?:tard|tot|la nuit|cette nuit|le soir|ce soir|soiree|le matin|ce matin|"
    r"l'apres[- ]?midi|aprem|jsp|sais pas|sait pas|aucune idee|chai pas|chepa|"
    r"pas d'heure|pas de montre|l'heure de \w+)\b"
)
_WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MONTHS = (
    "janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
    "septembre", "octobre", "novembre", "decembre",
)


@dataclass(frozen=True)
class Spoken:
    minutes: tuple[int, ...]  # minutes depuis minuit, une ou deux lectures (matin/soir)
    explicit: bool            # sans ambiguïté matin/soir (« 23h », « 3h du matin », « midi »)


@dataclass(frozen=True)
class ClockReading:
    issue: str
    detail: str
    gap_minutes: int | None = None


def parse_times(text: str) -> list[Spoken]:
    found = []
    for match in _TIME.finditer(fold(text)):
        if match["named"]:
            hour, explicit = (0 if match["named"] == "minuit" else 12), True
        else:
            raw = match["hour"]
            hour = int(raw) if raw.isdigit() else _NUMBERS[raw]
            if hour > 24:
                continue
            hour %= 24
            explicit = hour == 0 or hour > 12
        minutes = int(match["minutes"]) if match["minutes"] else 0
        if minutes > 59:
            continue
        fraction = match["fraction"] or ""
        if fraction == "et quart":
            minutes = 15
        elif fraction.startswith("et demi"):
            minutes = 30
        elif fraction == "moins le quart":
            hour, minutes = hour - 1, 45
        elif match["less"]:
            hour, minutes = hour - 1, 60 - int(match["less"])
        period = match["period"] or ""
        if period in {"du soir", "pm"} or "apres" in period or "aprem" in period:
            hour, explicit = (hour % 12) + 12, True
        elif period.startswith("du mat") or period in {"de la nuit", "am"}:
            hour, explicit = hour % 12, True
        value = (hour * 60 + minutes) % (24 * 60)
        readings = (value,) if explicit else (value, (value + 12 * 60) % (24 * 60))
        found.append(Spoken(readings, explicit))
    return found


def _gap(a: int, b: int) -> int:
    distance = abs(a - b) % (24 * 60)
    return min(distance, 24 * 60 - distance)


def _days_allowed(now: datetime) -> list[datetime]:
    days = [now]
    if now.hour < threshold("heure_nuit_jour_precedent"):
        days.append(now - timedelta(days=1))  # en pleine nuit, « hier » reste admis
    if now.hour >= threshold("heure_soir_jour_suivant"):
        days.append(now + timedelta(days=1))  # juste avant minuit, « demain » aussi
    return days


def _check_date(answer: str, now: datetime) -> bool | None:
    days = _days_allowed(now)
    checks = []
    named = [d for d in _WEEKDAYS if re.search(rf"\b{d}\b", answer)]
    if named:
        checks.append(any(_WEEKDAYS[d.weekday()] in named for d in days))
    dated = re.search(rf"\b(\d{{1,2}}|1er)\s+({'|'.join(_MONTHS)})\b", answer)
    if dated:
        number = int(dated.group(1).replace("er", ""))
        checks.append(any((d.day, _MONTHS[d.month - 1]) == (number, dated.group(2)) for d in days))
    return all(checks) if checks else None


def read_clock(text: str, now: datetime) -> ClockReading:
    answer = fold(text)
    hedged = bool(_APPROX.search(answer))
    current = now.hour * 60 + now.minute
    issues: list[ClockReading] = []
    for spoken in parse_times(text):
        gap = min(_gap(value, current) for value in spoken.minutes)
        if gap <= threshold("heure_correcte_minutes"):
            issues.append(ClockReading(CORRECT, "réponse exacte", gap))
        elif hedged or gap <= threshold("heure_neutre_minutes"):
            issues.append(ClockReading(AMBIGU, "estimation plausible", gap))
        elif spoken.explicit and gap >= threshold("heure_inversion_minutes"):
            issues.append(ClockReading(FAUX, "jour et nuit inversés", gap))
        else:
            issues.append(ClockReading(AMBIGU, "écart sans conclusion", gap))
    date_ok = _check_date(answer, now)
    if date_ok is True:
        issues.append(ClockReading(CORRECT, "jour exact"))
    elif date_ok is False:
        issues.append(ClockReading(AMBIGU if hedged else FAUX, "date fausse affirmée"))
    for issue in (FAUX, CORRECT):
        found = [r for r in issues if r.issue == issue]
        if found:
            return min(found, key=lambda r: r.gap_minutes or 0)
    if issues:
        return issues[0]
    if _VAGUE.search(answer):
        return ClockReading(AMBIGU, "réponse vague ou « je sais pas »")
    return ClockReading(AMBIGU, "rien de vérifiable")
