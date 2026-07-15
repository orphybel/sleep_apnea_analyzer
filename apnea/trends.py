"""Analyse des tendances Samsung multi-nuits + courbe grossière par nuit (bins 10 min).

IMPORTANT : le binning Samsung est à ~10 min de résolution. On ne peut donc PAS
calculer un vrai ODI (impossible de séparer les événements). On fournit un
indicateur *approximatif* de charge de désaturation, clairement étiqueté.
Le vrai ODI vient de l'oxymètre Viatom (voir apnea/analysis.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from .recording import NightSummary, SamsungData

# Seuils d'alerte (nuit à risque)
ALERT_MIN_SPO2 = 88.0        # min SpO2 <= 88 % sur la nuit
ALERT_LOW_DURATION_S = 600.0  # >= 10 min cumulées en désaturation
BIN_LOW_LEVEL = 90.0          # un bin est "bas" si son min <= 90 %
BIN_DROP = 4.0                # chute du min sous la moyenne du bin


@dataclass
class NightStats:
    night: NightSummary
    at_risk: bool
    reasons: list[str]
    low_bins: int
    total_bins: int
    desat_load_per_h: float  # indicateur approximatif (bins "bas" par heure)


@dataclass
class TrendsResult:
    nights: list[NightStats]
    n_nights: int
    n_at_risk: int
    mean_min_spo2: float
    worst_min_spo2: float
    mean_low_duration_s: float
    mean_resp_rate: float


def analyze_night_bins(night: NightSummary) -> tuple[int, int, float]:
    """Compte les bins 'bas' et l'indicateur approximatif de charge / heure."""
    if not night.bins:
        return 0, 0, 0.0
    low = 0
    for b in night.bins:
        if b.spo2_min <= BIN_LOW_LEVEL or (b.spo2 - b.spo2_min) >= BIN_DROP:
            low += 1
    hours = max(night.duration_h, 1e-6)
    return low, len(night.bins), low / hours


def _mean(xs: list[float]) -> float:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else float("nan")


def analyze_trends(data: SamsungData) -> TrendsResult:
    stats: list[NightStats] = []
    for n in data.nights:
        reasons: list[str] = []
        if n.spo2_min is not None and n.spo2_min <= ALERT_MIN_SPO2:
            reasons.append(f"SpO2 min {n.spo2_min:.0f} % ≤ {ALERT_MIN_SPO2:.0f} %")
        if n.low_duration_s is not None and n.low_duration_s >= ALERT_LOW_DURATION_S:
            reasons.append(f"{n.low_duration_s / 60:.0f} min en désaturation")
        low_bins, total_bins, load = analyze_night_bins(n)
        stats.append(NightStats(
            night=n,
            at_risk=bool(reasons),
            reasons=reasons,
            low_bins=low_bins,
            total_bins=total_bins,
            desat_load_per_h=load,
        ))

    return TrendsResult(
        nights=stats,
        n_nights=len(stats),
        n_at_risk=sum(1 for s in stats if s.at_risk),
        mean_min_spo2=_mean([n.spo2_min for n in data.nights]),
        worst_min_spo2=min([n.spo2_min for n in data.nights if n.spo2_min is not None],
                           default=float("nan")),
        mean_low_duration_s=_mean([n.low_duration_s for n in data.nights]),
        mean_resp_rate=_mean([n.resp_rate for n in data.nights]),
    )
