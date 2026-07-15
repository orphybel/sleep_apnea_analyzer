"""Tests du parseur Viatom."""

from pathlib import Path

import numpy as np

from apnea.parsers import viatom

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "Checkme_O2_sample.csv"


def test_parse_echantillon():
    wf = viatom.parse(SAMPLE)
    assert wf.spo2.size > 50
    assert wf.pulse is not None
    # SpO2 stable autour de 96 dans l'échantillon
    valeurs = wf.spo2[~np.isnan(wf.spo2)]
    assert 90 <= np.median(valeurs) <= 100
    # pas d'échantillonnage ~4 s
    assert 3 <= wf.fs <= 5


def test_valeurs_manquantes_deviennent_nan():
    # la dernière ligne de l'échantillon contient "- -"
    wf = viatom.parse(SAMPLE)
    assert np.isnan(wf.spo2[-1]) or np.isnan(wf.pulse[-1])


def test_detection_format(tmp_path):
    assert viatom.looks_like_viatom(SAMPLE)
    # un fichier Samsung ne doit pas être pris pour du Viatom
    fake = tmp_path / "com.samsung.test.csv"
    fake.write_text("com.samsung.health.x,1,2\na,b,c\n", encoding="utf-8")
    assert not viatom.looks_like_viatom(fake)


def test_parse_valeur():
    assert np.isnan(viatom._parse_value("- -"))
    assert viatom._parse_value("96") == 96.0
    assert viatom._parse_value("96,5") == 96.5
