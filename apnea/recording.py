"""Structures de données communes aux différentes sources de mesure."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import numpy as np


@dataclass
class Waveform:
    """Signal continu SpO2 (+ pouls) d'une nuit — typiquement l'oxymètre Viatom.

    time_s : temps en secondes (float) depuis le début de l'enregistrement.
    spo2   : saturation en % (NaN = valeur manquante).
    pulse  : fréquence du pouls en bpm (NaN = manquant), optionnel.
    """

    time_s: np.ndarray
    spo2: np.ndarray
    pulse: Optional[np.ndarray] = None
    start: Optional[datetime] = None
    source: str = ""
    fs: float = 4.0  # pas d'échantillonnage médian en secondes

    def __post_init__(self) -> None:
        self.time_s = np.asarray(self.time_s, dtype=float)
        self.spo2 = np.asarray(self.spo2, dtype=float)
        if self.pulse is not None:
            self.pulse = np.asarray(self.pulse, dtype=float)

    @property
    def duration_h(self) -> float:
        if self.time_s.size < 2:
            return 0.0
        return float(self.time_s[-1] - self.time_s[0]) / 3600.0


@dataclass
class NightSummary:
    """Résumé d'une nuit (Samsung Health : une ligne par nuit)."""

    date: datetime
    start: datetime
    end: datetime
    spo2_mean: Optional[float] = None
    spo2_min: Optional[float] = None
    spo2_max: Optional[float] = None
    low_duration_s: Optional[float] = None
    coverage: Optional[float] = None
    resp_rate: Optional[float] = None
    tag_id: Optional[int] = None
    datauuid: str = ""
    # Courbe reconstruite depuis le binning JSON (bins ~10 min), si disponible
    bins: Optional["list[SpO2Bin]"] = None

    @property
    def duration_h(self) -> float:
        return (self.end - self.start).total_seconds() / 3600.0


@dataclass
class SpO2Bin:
    """Un bin de ~10 minutes du binning Samsung."""

    start: datetime
    end: datetime
    spo2: float
    spo2_min: float
    spo2_max: float
    irregular: bool = False


@dataclass
class SamsungData:
    """Ensemble des données Samsung parsées depuis un dossier d'export."""

    nights: list[NightSummary] = field(default_factory=list)
    tz_offset: str = "UTC+0000"
