"""Parseur d'un export Samsung Health (dossier de fichiers `com.samsung.*.csv`).

Ces CSV ont une particularité : la 1re ligne est une ligne de métadonnées
(nom du type de donnée, version…), la 2e ligne contient les vrais en-têtes, et
chaque ligne de données se termine par une virgule superflue.

Sources exploitées :
- `com.samsung.shealth.tracker.oxygen_saturation*.csv` : 1 ligne par nuit
  (min / max / moyenne SpO2, `low_duration`, couverture, `tag_id`, `binning`).
- binning JSON (`jsons/**/<uuid>*.binning.json`) : bins de ~10 min
  {spo2, spo2_min, spo2_max, start_time, end_time (epoch ms), isIrregular}.
- `com.samsung.health.respiratory_rate*.csv` : fréquence respiratoire moyenne / nuit.

Le fichier `oxygen_saturation.raw` (signal PPG optique brut) est ignoré.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from ..recording import NightSummary, SamsungData, SpO2Bin

TAG_SLEEP = 31301  # mesure continue pendant le sommeil (vs 31000 = mesure ponctuelle)


def _to_float(s: str):
    s = (s or "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_dt(s: str):
    s = (s or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def read_samsung_csv(path: Path):
    """Retourne (liste de dicts) en gérant la ligne de métadonnées Samsung."""
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        rows = list(reader)
    if len(rows) < 2:
        return []
    header = rows[1]
    out = []
    for row in rows[2:]:
        if not any(c.strip() for c in row):
            continue
        d = {header[i]: (row[i] if i < len(row) else "") for i in range(len(header))}
        out.append(d)
    return out


def _col(d: dict, suffix: str):
    """Récupère une valeur par nom exact ou par suffixe (préfixe com.samsung…)."""
    if suffix in d:
        return d[suffix]
    for k, v in d.items():
        if k == suffix or k.endswith("." + suffix):
            return v
    return None


def _find_binning_file(root: Path, binning_name: str | None, datauuid: str | None):
    """Cherche le fichier binning JSON par nom ou par datauuid (récursif)."""
    if binning_name:
        matches = list(root.rglob(binning_name.strip()))
        if matches:
            return matches[0]
    if datauuid:
        matches = list(root.rglob(f"{datauuid.strip()}*binning*.json"))
        if matches:
            return matches[0]
    return None


def _load_bins(path: Path) -> list[SpO2Bin]:
    try:
        data = json.load(open(path, "r", encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    bins: list[SpO2Bin] = []
    for e in data:
        if not isinstance(e, dict) or "spo2" not in e:
            continue
        try:
            bins.append(SpO2Bin(
                start=datetime.fromtimestamp(e["start_time"] / 1000.0),
                end=datetime.fromtimestamp(e["end_time"] / 1000.0),
                spo2=float(e["spo2"]),
                spo2_min=float(e.get("spo2_min", e["spo2"])),
                spo2_max=float(e.get("spo2_max", e["spo2"])),
                irregular=bool(e.get("isIrregular", 0)),
            ))
        except (KeyError, TypeError, ValueError):
            continue
    bins.sort(key=lambda b: b.start)
    return bins


def _resp_rate_by_date(folder: Path) -> dict:
    """Fréquence respiratoire moyenne indexée par (date de start_time)."""
    out: dict = {}
    for f in folder.rglob("com.samsung.health.respiratory_rate*.csv"):
        for d in read_samsung_csv(f):
            start = _parse_dt(_col(d, "start_time"))
            avg = _to_float(_col(d, "average"))
            if start and avg is not None:
                out[start] = avg
    return out


def is_samsung_dir(path: Path) -> bool:
    if not path.is_dir():
        return False
    return any(path.rglob("com.samsung.shealth.tracker.oxygen_saturation*.csv"))


def parse(folder: str | Path) -> SamsungData:
    folder = Path(folder)
    oxy_files = list(folder.rglob("com.samsung.shealth.tracker.oxygen_saturation*.csv"))
    if not oxy_files:
        raise ValueError(
            "Aucun fichier com.samsung.shealth.tracker.oxygen_saturation*.csv trouvé "
            f"dans {folder}")

    resp = _resp_rate_by_date(folder)
    nights: list[NightSummary] = []
    tz = "UTC+0000"

    for oxy in oxy_files:
        for d in read_samsung_csv(oxy):
            start = _parse_dt(_col(d, "start_time"))
            end = _parse_dt(_col(d, "end_time"))
            if start is None or end is None:
                continue
            tag = _to_float(_col(d, "tag_id"))
            binning = _col(d, "binning")
            # On garde les nuits (mesure continue) : tag 31301 ou présence d'un binning.
            if not (tag == TAG_SLEEP or (binning and binning.strip())):
                continue
            tzoff = _col(d, "time_offset")
            if tzoff:
                tz = tzoff
            datauuid = _col(d, "datauuid") or ""
            bin_file = _find_binning_file(folder, binning, datauuid)
            bins = _load_bins(bin_file) if bin_file else None

            # fréquence respiratoire : correspondance exacte ou même nuit
            rr = resp.get(start)
            if rr is None:
                for k, v in resp.items():
                    if abs((k - start).total_seconds()) < 3600:
                        rr = v
                        break

            nights.append(NightSummary(
                date=start,
                start=start,
                end=end,
                spo2_mean=_to_float(_col(d, "spo2")),
                spo2_min=_to_float(_col(d, "min")),
                spo2_max=_to_float(_col(d, "max")),
                low_duration_s=_to_float(_col(d, "low_duration")),
                coverage=_to_float(_col(d, "coverage_rate")),
                resp_rate=rr,
                tag_id=int(tag) if tag is not None else None,
                datauuid=datauuid,
                bins=bins,
            ))

    nights.sort(key=lambda n: n.start)
    return SamsungData(nights=nights, tz_offset=tz)
