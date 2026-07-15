"""Parseur du CSV de l'oxymètre Viatom (Checkme O2 / Sleep O2 Pro).

Format (en-têtes FR ou EN, on se base sur la position des colonnes) :

    Temps,Niveau d'oxygène,Fréquence du pouls
    15:49:23 15/07/2026,96,74
    ...
    15:55:07 15/07/2026,- -,- -

- Colonne 0 : horodatage `HH:MM:SS DD/MM/YYYY` (parfois `DD/MM/YYYY HH:MM:SS`).
- Colonne 1 : SpO2 (%), `- -` ou vide = manquant.
- Colonne 2 : pouls (bpm), `- -` ou vide = manquant.
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

import numpy as np

from ..recording import Waveform

_MISSING = {"- -", "--", "", "-", "0", "N/A", "na"}

_TIME_FORMATS = (
    "%H:%M:%S %d/%m/%Y",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%m/%d/%Y %H:%M:%S",
    "%H:%M:%S",
)


def _parse_time(s: str) -> datetime | None:
    s = s.strip()
    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _parse_value(s: str) -> float:
    s = s.strip()
    if s in _MISSING:
        return np.nan
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return np.nan


def looks_like_viatom(path: Path) -> bool:
    """Heuristique : 3 colonnes, en-tête contenant oxygène/pouls/SpO2/temps."""
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            first = f.readline().lower()
    except OSError:
        return False
    if "com.samsung" in first:
        return False
    keys = ("oxyg", "spo2", "pouls", "pulse", "temps", "time")
    return first.count(",") == 2 and any(k in first for k in keys)


def parse(path: str | Path) -> Waveform:
    path = Path(path)
    times: list[datetime] = []
    spo2: list[float] = []
    pulse: list[float] = []

    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)  # ligne d'en-tête
        for row in reader:
            if len(row) < 2:
                continue
            t = _parse_time(row[0])
            if t is None:
                continue
            times.append(t)
            spo2.append(_parse_value(row[1]))
            pulse.append(_parse_value(row[2]) if len(row) > 2 else np.nan)

    if not times:
        raise ValueError(f"Aucune donnée exploitable dans {path}")

    t0 = times[0]
    time_s = np.array([(t - t0).total_seconds() for t in times], dtype=float)
    spo2_a = np.array(spo2, dtype=float)
    pulse_a = np.array(pulse, dtype=float)

    diffs = np.diff(time_s)
    fs = float(np.median(diffs)) if diffs.size else 4.0

    return Waveform(
        time_s=time_s,
        spo2=spo2_a,
        pulse=pulse_a,
        start=t0,
        source=f"Viatom ({path.name})",
        fs=fs if fs > 0 else 4.0,
    )
