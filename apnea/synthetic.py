"""Génération d'une nuit synthétique avec des désaturations connues.

Sert à valider le détecteur (le nombre d'événements injectés doit être retrouvé)
et à fournir une démo réaliste (`samples/nuit_synthetique.csv`).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from .recording import Waveform


def make_night(
    n_events: int = 40,
    hours: float = 8.0,
    fs: float = 4.0,
    baseline: float = 96.0,
    drop: float = 8.0,
    event_width_s: float = 24.0,
    surge_fraction: float = 0.7,
    seed: int = 42,
    start: datetime | None = None,
) -> Waveform:
    """Crée une Waveform : SpO2 stable à `baseline` avec `n_events` creux en V.

    Chaque creux descend de ~`drop` % sur ~`event_width_s` s, régulièrement espacé.
    Une fraction `surge_fraction` des creux s'accompagne d'une accélération du pouls
    (micro-éveil) — comme dans la réalité, tous les événements n'en provoquent pas.
    """
    rng = np.random.default_rng(seed)
    n = int(hours * 3600 / fs)
    t = np.arange(n) * fs
    spo2 = np.full(n, baseline) + rng.normal(0, 0.3, n)
    pulse = np.full(n, 60.0) + rng.normal(0, 1.0, n)

    if n_events > 0:
        centers = np.linspace(0.06, 0.94, n_events) * (n * fs)
        half = event_width_s / 2.0
        for k, c in enumerate(centers):
            idx = (t >= c - half) & (t <= c + half)
            # profil en V (triangulaire)
            local = 1.0 - np.abs(t[idx] - c) / half
            spo2[idx] -= drop * local
            # accélération du pouls après le nadir, pour une partie des événements
            if (k / max(1, n_events)) < surge_fraction:
                post = (t >= c) & (t <= c + 15)
                pulse[post] += 10.0

    spo2 = np.clip(spo2, 50, 100)
    start = start or datetime(2026, 1, 1, 23, 0, 0)
    return Waveform(time_s=t.astype(float), spo2=spo2, pulse=pulse,
                    start=start, source="synthétique", fs=fs)


def write_csv(wf: Waveform, path: str) -> None:
    """Écrit la Waveform au format CSV Viatom (en-têtes FR)."""
    lines = ["Temps,Niveau d'oxygène,Fréquence du pouls"]
    start = wf.start
    for i in range(len(wf.time_s)):
        ts = start + timedelta(seconds=float(wf.time_s[i]))
        sp = wf.spo2[i]
        pu = wf.pulse[i] if wf.pulse is not None else float("nan")
        sp_s = f"{int(round(sp))}" if sp == sp else "- -"
        pu_s = f"{int(round(pu))}" if pu == pu else "- -"
        lines.append(f"{ts:%H:%M:%S %d/%m/%Y},{sp_s},{pu_s}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "samples/nuit_synthetique.csv"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    wf = make_night(n_events=n)
    write_csv(wf, out)
    print(f"Écrit {out} ({n} désaturations injectées, 8 h @4 s)")
