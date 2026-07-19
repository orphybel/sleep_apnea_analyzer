#!/usr/bin/env python3
"""Analyseur d'apnée du sommeil — interface en ligne de commande.

Exemples :
    python analyse.py samples/Checkme_O2_sample.csv
    python analyse.py samples/Checkme_O2_sample.csv -o rapport.html
    python analyse.py samples/samsung -o tendances.html

Détecte automatiquement la source (oxymètre Viatom ou export Samsung Health).
Génère un rapport HTML autonome, en français.

⚠️ Outil informatif — ce n'est pas un dispositif médical.
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

from apnea.analysis import analyze
from apnea.parsers import detect_kind
from apnea.parsers import samsung as samsung_parser
from apnea.parsers import viatom as viatom_parser
from apnea.report import build_samsung_report, build_viatom_report
from apnea.trends import analyze_trends


def _print_viatom_summary(res) -> None:
    def f(x, nd=1):
        return f"{x:.{nd}f}" if x == x else "—"
    print("\n=== Analyse Viatom (oxymètre) ===")
    print(f"  Durée exploitable : {f(res.hours_valid)} h")
    print(f"  APNÉES POSSIBLES  : {res.apnees_corroborees} à {res.apnees_possibles} "
          f"sur la nuit  ({f(res.apnees_par_heure)}/h)")
    print(f"     ({res.apnees_corroborees} corroborées par le pouls, "
          f"{res.apnees_possibles} désaturations au total)")
    print(f"  Sévérité estimée  : {res.severity.upper()}  (ODI-3% = {f(res.odi3)}/h)")
    print(f"  ODI-4%            : {f(res.odi4)}/h  ({res.n_events4} événements)")
    print(f"  SpO2 min / moy    : {f(res.spo2_nadir,0)} % / {f(res.spo2_mean)} %")
    print(f"  Temps < 90% (T90) : {f(res.t90_pct)} %")
    print(f"  Désaturations ≥3% : {res.n_events3}")
    print(f"  Pouls moyen       : {f(res.pulse_mean,0)} bpm  "
          f"({res.pulse_surges} accélérations)")
    print("  ⚠️  Approximatif, non médical.")


def _print_samsung_summary(trends) -> None:
    def f(x, nd=0):
        return f"{x:.{nd}f}" if x == x else "—"
    print("\n=== Tendances Samsung Health ===")
    print(f"  Nuits analysées   : {trends.n_nights}")
    print(f"  Nuits à risque    : {trends.n_at_risk}")
    print(f"  SpO2 min la + basse: {f(trends.worst_min_spo2)} %")
    print(f"  SpO2 min moyenne  : {f(trends.mean_min_spo2)} %")
    if trends.mean_low_duration_s == trends.mean_low_duration_s:
        print(f"  Durée basse moy.  : {f(trends.mean_low_duration_s/60)} min/nuit")
    print(f"  Fréq. respiratoire: {f(trends.mean_resp_rate,1)}/min")
    print("  ⚠️  Résumés à 10 min → tendances, pas un vrai ODI.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Analyse approximative des apnées du sommeil "
                    "(oxymètre Viatom ou export Samsung Health).")
    ap.add_argument("chemin", help="fichier CSV Viatom ou dossier d'export Samsung")
    ap.add_argument("-o", "--sortie", help="fichier HTML de sortie", default=None)
    ap.add_argument("--ouvrir", action="store_true",
                    help="ouvrir le rapport dans le navigateur")
    args = ap.parse_args(argv)

    path = Path(args.chemin)
    if not path.exists():
        print(f"Erreur : chemin introuvable — {path}", file=sys.stderr)
        return 2

    try:
        kind = detect_kind(path)
    except ValueError as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 2

    if kind == "samsung":
        data = samsung_parser.parse(path)
        trends = analyze_trends(data)
        _print_samsung_summary(trends)
        html = build_samsung_report(trends)
        default_out = "rapport_samsung.html"
    elif kind == "samsung-file":
        print("Erreur : pour Samsung, indiquez le DOSSIER d'export "
              "(contenant les fichiers com.samsung.*.csv), pas un seul fichier.",
              file=sys.stderr)
        return 2
    else:  # viatom
        wf = viatom_parser.parse(path if path.is_file()
                                 else next(path.glob("*.csv")))
        res = analyze(wf)
        _print_viatom_summary(res)
        html = build_viatom_report(res, wf)
        default_out = "rapport_viatom.html"

    out = Path(args.sortie) if args.sortie else Path(default_out)
    out.write_text(html, encoding="utf-8")
    print(f"\n✅ Rapport écrit : {out.resolve()}")

    if args.ouvrir:
        webbrowser.open(out.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
