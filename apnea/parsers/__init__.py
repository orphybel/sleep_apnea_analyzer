"""Détection automatique de la source et dispatch vers le bon parseur."""

from __future__ import annotations

from pathlib import Path

from . import samsung, viatom


def detect_kind(path: str | Path) -> str:
    """Retourne 'samsung', 'viatom' ou lève une erreur."""
    p = Path(path)
    if p.is_dir():
        if samsung.is_samsung_dir(p):
            return "samsung"
        # dossier ne contenant qu'un CSV Viatom ?
        csvs = list(p.glob("*.csv"))
        if any(viatom.looks_like_viatom(c) for c in csvs):
            return "viatom"
        raise ValueError(f"Type de données non reconnu dans le dossier : {p}")
    # fichier unique
    if p.name.startswith("com.samsung") or "samsung" in p.name.lower():
        return "samsung-file"
    if viatom.looks_like_viatom(p):
        return "viatom"
    raise ValueError(f"Type de fichier non reconnu : {p}")
