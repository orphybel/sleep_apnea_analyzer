"""Tests du moteur de détection des désaturations."""

import numpy as np
import pytest

from apnea.analysis import (
    analyze,
    detect_desaturations,
    resample,
    rolling_baseline,
    severity_from_odi,
)
from apnea.synthetic import make_night


def test_detecte_le_bon_nombre_evenements():
    wf = make_night(n_events=40, hours=8.0)
    res = analyze(wf)
    # tolérance de ±2 sur 40 événements injectés
    assert abs(res.n_events3 - 40) <= 2
    assert res.hours_valid == pytest.approx(8.0, abs=0.1)


def test_odi_proportionnel_au_nombre():
    for n in (16, 40, 120):
        res = analyze(make_night(n_events=n, hours=8.0))
        attendu = n / 8.0
        assert res.odi3 == pytest.approx(attendu, abs=1.0)


def test_bandes_de_severite():
    assert severity_from_odi(2) == "normal"
    assert severity_from_odi(10) == "léger"
    assert severity_from_odi(20) == "modéré"
    assert severity_from_odi(45) == "sévère"


def test_nuit_calme_zero_evenement():
    wf = make_night(n_events=0, hours=6.0)
    res = analyze(wf)
    assert res.n_events3 == 0
    assert res.severity == "normal"
    assert res.spo2_min >= 94


def test_estimation_apnees():
    res = analyze(make_night(n_events=40))
    # estimation haute = toutes les désaturations ; basse = corroborées par le pouls
    assert res.apnees_possibles == res.n_events3 == 40 or abs(res.apnees_possibles - 40) <= 2
    assert res.apnees_corroborees == res.pulse_surges
    assert 0 < res.apnees_corroborees <= res.apnees_possibles
    assert res.apnees_par_heure == res.odi3
    # les événements corroborés sont bien marqués
    marques = sum(1 for e in res.events3 if e.pulse_surge)
    assert marques == res.apnees_corroborees


def test_metriques_coherentes():
    res = analyze(make_night(n_events=40))
    assert 50 <= res.spo2_min <= 100
    assert 0 <= res.t90_pct <= 100
    assert res.longest_desat_s > 0
    assert res.pulse_surges > 0  # le pouls accélère après chaque creux


def test_resample_invalide_les_gros_trous():
    # signal avec un grand trou (>8 s) : la grille doit contenir des NaN
    t = np.array([0, 4, 8, 60, 64, 68], dtype=float)
    spo2 = np.array([96, 96, 96, 96, 96, 96], dtype=float)
    wf_like = type("W", (), {"time_s": t, "spo2": spo2, "pulse": None})()
    from apnea.recording import Waveform
    wf = Waveform(time_s=t, spo2=spo2)
    _, spo2_g, _, mask = resample(wf)
    assert np.isnan(spo2_g).any()


def test_baseline_bornee_a_100():
    spo2 = np.full(300, 99.5)
    b = rolling_baseline(spo2, hz=1.0, window_s=120)
    assert np.nanmax(b) <= 100.0
