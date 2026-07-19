"""Moteur d'analyse des désaturations en oxygène (proxy d'apnée du sommeil).

Ce module est la SOURCE DE VÉRITÉ des seuils. L'appli web `web/analyseur.html`
réimplémente exactement les mêmes constantes et le même algorithme en JavaScript.

Rappel : outil informatif, PAS un dispositif médical. L'ODI (index de
désaturation en oxygène) est une approximation de l'IAH (indice apnées-hypopnées).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .recording import Waveform

# --- Constantes / seuils (identiques côté JS) ---------------------------------
SPO2_MIN_VALID = 50.0        # en dessous = artefact (doigt mal placé, etc.)
SPO2_MAX_VALID = 100.0
PULSE_MIN_VALID = 25.0
PULSE_MAX_VALID = 220.0

BASELINE_WINDOW_S = 120.0    # fenêtre de la baseline glissante (médiane)
DESAT_DROP_DEFAULT = 3.0     # chute (%) sous la baseline pour ODI-3
DESAT_DROP_STRICT = 4.0      # chute (%) pour ODI-4
MIN_EVENT_S = 10.0           # durée minimale d'un événement de désaturation
MERGE_GAP_S = 10.0           # fusionne deux événements séparés de moins de 10 s
MAX_INTERP_GAP_S = 8.0       # interpole les trous <= 8 s, sinon coupure

T90_LEVEL = 90.0             # seuil pour le temps passé en dessous (T90)
T88_LEVEL = 88.0

PULSE_SURGE_BPM = 6.0        # hausse de pouls corroborant un micro-éveil
PULSE_SURGE_WINDOW_S = 30.0  # fenêtre après le nadir pour chercher la hausse

RESAMPLE_HZ = 1.0            # grille de rééchantillonnage pour l'analyse


@dataclass
class DesatEvent:
    start_s: float
    nadir_s: float
    end_s: float
    baseline: float
    nadir: float
    pulse_surge: bool = False  # accélération du pouls détectée après le nadir

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

    @property
    def drop(self) -> float:
        return self.baseline - self.nadir


@dataclass
class AnalysisResult:
    hours_valid: float
    hours_total: float
    spo2_mean: float
    spo2_min: float
    spo2_nadir: float
    t90_pct: float
    t88_pct: float
    odi3: float
    odi4: float
    n_events3: int
    n_events4: int
    longest_desat_s: float
    pulse_mean: float
    pulse_surges: int
    events3: list[DesatEvent]
    events4: list[DesatEvent]
    # signaux rééchantillonnés (pour les graphiques)
    t_grid: np.ndarray
    spo2_grid: np.ndarray
    pulse_grid: np.ndarray
    baseline_grid: np.ndarray
    severity: str
    severity_index: float  # = odi3

    # --- Estimation du nombre d'apnées possibles sur la nuit ------------------
    @property
    def apnees_possibles(self) -> int:
        """Estimation haute : toutes les désaturations ≥3 % (apnées + hypopnées)."""
        return self.n_events3

    @property
    def apnees_corroborees(self) -> int:
        """Estimation prudente : désaturations confirmées par une accélération du pouls."""
        return self.pulse_surges

    @property
    def apnees_par_heure(self) -> float:
        """Index d'apnées possibles par heure (= ODI-3 %, proxy de l'IAH)."""
        return self.odi3


# --- Nettoyage ----------------------------------------------------------------
def clean_signal(values: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Remplace les valeurs hors bornes par NaN."""
    v = np.array(values, dtype=float)
    v[(v < lo) | (v > hi)] = np.nan
    return v


def _interp_small_gaps(t: np.ndarray, v: np.ndarray, max_gap_s: float) -> np.ndarray:
    """Interpole linéairement les trous de NaN plus courts que max_gap_s."""
    v = v.copy()
    n = len(v)
    valid = ~np.isnan(v)
    if valid.sum() < 2:
        return v
    idx = np.where(valid)[0]
    for a, b in zip(idx[:-1], idx[1:]):
        if b - a > 1:  # trou entre a et b
            gap = t[b] - t[a]
            if gap <= max_gap_s:
                v[a + 1:b] = np.interp(t[a + 1:b], [t[a], t[b]], [v[a], v[b]])
    return v


def resample(wf: Waveform, hz: float = RESAMPLE_HZ):
    """Rééchantillonne SpO2 et pouls sur une grille régulière (défaut 1 Hz).

    Retourne (t_grid, spo2_grid, pulse_grid, mask_valid) où mask_valid indique
    les points issus de vraies mesures (hors gros trous).
    """
    t = wf.time_s
    spo2 = clean_signal(wf.spo2, SPO2_MIN_VALID, SPO2_MAX_VALID)
    if wf.pulse is not None:
        pulse = clean_signal(wf.pulse, PULSE_MIN_VALID, PULSE_MAX_VALID)
    else:
        pulse = np.full_like(spo2, np.nan)

    if t.size < 2:
        return t, spo2, pulse, ~np.isnan(spo2)

    step = 1.0 / hz
    t_grid = np.arange(t[0], t[-1] + step, step)

    # Interpolation en marquant NaN les zones couvertes par de gros trous.
    spo2_g = np.interp(t_grid, t, np.nan_to_num(spo2, nan=np.interp(
        t, t[~np.isnan(spo2)] if (~np.isnan(spo2)).any() else t,
        spo2[~np.isnan(spo2)] if (~np.isnan(spo2)).any() else np.zeros_like(t))))
    pulse_g = np.interp(t_grid, t, np.nan_to_num(pulse, nan=0.0))

    # Détermine les gros trous (> MAX_INTERP_GAP_S) pour invalider la grille.
    valid = ~np.isnan(spo2)
    invalid_grid = np.zeros(t_grid.shape, dtype=bool)
    idx = np.where(valid)[0]
    if idx.size:
        # avant la première / après la dernière mesure valide
        invalid_grid |= (t_grid < t[idx[0]]) | (t_grid > t[idx[-1]])
        for a, b in zip(idx[:-1], idx[1:]):
            if t[b] - t[a] > MAX_INTERP_GAP_S:
                invalid_grid |= (t_grid > t[a]) & (t_grid < t[b])
    spo2_g[invalid_grid] = np.nan
    pulse_g[invalid_grid | (pulse_g <= 0)] = np.nan
    mask_valid = ~np.isnan(spo2_g)
    return t_grid, spo2_g, pulse_g, mask_valid


def rolling_baseline(spo2_grid: np.ndarray, hz: float, window_s: float) -> np.ndarray:
    """Baseline = médiane glissante (fenêtre antérieure), bornée à 100."""
    w = max(1, int(round(window_s * hz)))
    n = len(spo2_grid)
    baseline = np.full(n, np.nan)
    # médiane glissante centrée-arrière avec fenêtre partielle au début
    for i in range(n):
        a = max(0, i - w + 1)
        seg = spo2_grid[a:i + 1]
        seg = seg[~np.isnan(seg)]
        if seg.size:
            baseline[i] = min(100.0, np.median(seg))
    return baseline


# --- Détection des désaturations ---------------------------------------------
def detect_desaturations(
    t_grid: np.ndarray,
    spo2_grid: np.ndarray,
    baseline: np.ndarray,
    drop: float,
) -> list[DesatEvent]:
    """Détecte les événements où SpO2 chute d'au moins `drop` % sous la baseline.

    Un événement = zone contiguë sous (baseline - drop), d'une durée >= MIN_EVENT_S.
    Les zones séparées de moins de MERGE_GAP_S sont fusionnées.
    """
    below = spo2_grid <= (baseline - drop)
    below = np.where(np.isnan(spo2_grid), False, below)

    # runs contigus
    runs: list[list[int]] = []
    i = 0
    n = len(below)
    while i < n:
        if below[i]:
            j = i
            while j + 1 < n and below[j + 1]:
                j += 1
            runs.append([i, j])
            i = j + 1
        else:
            i += 1

    # fusion des runs proches
    merged: list[list[int]] = []
    for r in runs:
        if merged and (t_grid[r[0]] - t_grid[merged[-1][1]]) < MERGE_GAP_S:
            merged[-1][1] = r[1]
        else:
            merged.append(r)

    events: list[DesatEvent] = []
    for a, b in merged:
        dur = t_grid[b] - t_grid[a]
        if dur < MIN_EVENT_S:
            continue
        seg = spo2_grid[a:b + 1]
        nadir_local = np.nanargmin(seg)
        nadir_idx = a + int(nadir_local)
        base = baseline[a] if not np.isnan(baseline[a]) else np.nanmax(baseline[max(0, a - 5):a + 1])
        events.append(DesatEvent(
            start_s=float(t_grid[a]),
            nadir_s=float(t_grid[nadir_idx]),
            end_s=float(t_grid[b]),
            baseline=float(base),
            nadir=float(spo2_grid[nadir_idx]),
        ))
    return events


def mark_pulse_surges(
    t_grid: np.ndarray,
    pulse_grid: np.ndarray,
    events: list[DesatEvent],
) -> int:
    """Marque `ev.pulse_surge=True` pour chaque désaturation suivie d'une
    accélération du pouls (proxy de micro-éveil). Retourne le nombre marqué."""
    if pulse_grid is None or np.all(np.isnan(pulse_grid)):
        return 0
    surges = 0
    for ev in events:
        i0 = int(np.searchsorted(t_grid, ev.nadir_s))
        i1 = int(np.searchsorted(t_grid, ev.nadir_s + PULSE_SURGE_WINDOW_S))
        pre = pulse_grid[max(0, i0 - 5):i0 + 1]
        post = pulse_grid[i0:i1 + 1]
        pre = pre[~np.isnan(pre)]
        post = post[~np.isnan(post)]
        if pre.size and post.size and (np.max(post) - np.min(pre)) >= PULSE_SURGE_BPM:
            ev.pulse_surge = True
            surges += 1
    return surges


def severity_from_odi(odi: float) -> str:
    if odi < 5:
        return "normal"
    if odi < 15:
        return "léger"
    if odi < 30:
        return "modéré"
    return "sévère"


def _time_below(spo2_grid: np.ndarray, level: float, hz: float) -> float:
    """Secondes passées sous `level`."""
    v = spo2_grid[~np.isnan(spo2_grid)]
    return float(np.sum(v < level)) / hz


def analyze(wf: Waveform, hz: float = RESAMPLE_HZ) -> AnalysisResult:
    """Analyse complète d'une nuit à partir d'une Waveform (Viatom)."""
    t_grid, spo2_g, pulse_g, mask = resample(wf, hz)
    baseline = rolling_baseline(spo2_g, hz, BASELINE_WINDOW_S)

    valid_spo2 = spo2_g[mask]
    hours_valid = float(mask.sum()) / hz / 3600.0
    hours_total = (t_grid[-1] - t_grid[0]) / 3600.0 if t_grid.size > 1 else 0.0

    events3 = detect_desaturations(t_grid, spo2_g, baseline, DESAT_DROP_DEFAULT)
    events4 = detect_desaturations(t_grid, spo2_g, baseline, DESAT_DROP_STRICT)

    odi3 = len(events3) / hours_valid if hours_valid > 0 else 0.0
    odi4 = len(events4) / hours_valid if hours_valid > 0 else 0.0

    longest = max((e.duration_s for e in events3), default=0.0)
    pulse_valid = pulse_g[~np.isnan(pulse_g)]
    n_surges = mark_pulse_surges(t_grid, pulse_g, events3)

    return AnalysisResult(
        hours_valid=hours_valid,
        hours_total=hours_total,
        spo2_mean=float(np.mean(valid_spo2)) if valid_spo2.size else float("nan"),
        spo2_min=float(np.min(valid_spo2)) if valid_spo2.size else float("nan"),
        spo2_nadir=float(np.min(valid_spo2)) if valid_spo2.size else float("nan"),
        t90_pct=100.0 * _time_below(spo2_g, T90_LEVEL, hz) / (hours_valid * 3600.0)
        if hours_valid > 0 else 0.0,
        t88_pct=100.0 * _time_below(spo2_g, T88_LEVEL, hz) / (hours_valid * 3600.0)
        if hours_valid > 0 else 0.0,
        odi3=odi3,
        odi4=odi4,
        n_events3=len(events3),
        n_events4=len(events4),
        longest_desat_s=longest,
        pulse_mean=float(np.mean(pulse_valid)) if pulse_valid.size else float("nan"),
        pulse_surges=n_surges,
        events3=events3,
        events4=events4,
        t_grid=t_grid,
        spo2_grid=spo2_g,
        pulse_grid=pulse_g,
        baseline_grid=baseline,
        severity=severity_from_odi(odi3),
        severity_index=odi3,
    )
