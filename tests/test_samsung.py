"""Tests du parseur Samsung et de l'analyse de tendances."""

from pathlib import Path

from apnea.parsers import samsung
from apnea.trends import analyze_trends

FOLDER = Path(__file__).resolve().parent.parent / "samples" / "samsung"


def test_parse_dossier():
    data = samsung.parse(FOLDER)
    assert len(data.nights) >= 30
    assert data.tz_offset.startswith("UTC")
    # chaque nuit a un début/fin et des valeurs plausibles
    for n in data.nights:
        assert n.start is not None and n.end is not None
        if n.spo2_min is not None:
            assert 50 <= n.spo2_min <= 100


def test_binning_charge():
    data = samsung.parse(FOLDER)
    avec_bins = [n for n in data.nights if n.bins]
    assert avec_bins, "au moins une nuit doit avoir un binning JSON chargé"
    b = avec_bins[0].bins[0]
    assert 50 <= b.spo2_min <= b.spo2 <= b.spo2_max <= 100 or b.spo2_min <= b.spo2_max


def test_lecture_csv_saute_ligne_meta():
    f = next(FOLDER.rglob("com.samsung.shealth.tracker.oxygen_saturation*.csv"))
    rows = samsung.read_samsung_csv(f)
    assert rows
    # les clés doivent être des noms de colonnes, pas la ligne de métadonnées
    assert any("start_time" in k for k in rows[0].keys())


def test_tendances_et_alertes():
    data = samsung.parse(FOLDER)
    trends = analyze_trends(data)
    assert trends.n_nights == len(data.nights)
    assert trends.n_at_risk >= 0
    assert trends.worst_min_spo2 <= trends.mean_min_spo2
    # on sait que l'échantillon contient des nuits basses (min ~76 %)
    assert trends.worst_min_spo2 <= 85
