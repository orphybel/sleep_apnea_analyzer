"""Génération d'un rapport HTML autonome (graphiques intégrés en base64)."""

from __future__ import annotations

import base64
import io
from datetime import datetime, timedelta

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .analysis import AnalysisResult, T90_LEVEL  # noqa: E402
from .recording import Waveform  # noqa: E402
from .trends import TrendsResult  # noqa: E402

_SEV_COLOR = {
    "normal": "#2e7d32",
    "léger": "#f9a825",
    "modéré": "#ef6c00",
    "sévère": "#c62828",
}

DISCLAIMER = (
    "⚠️ Outil informatif à usage personnel, <strong>ce n'est pas un dispositif "
    "médical</strong> et il ne pose aucun diagnostic. Les valeurs (ODI, sévérité) "
    "sont des <em>approximations</em> de l'indice d'apnées-hypopnées (IAH). "
    "En cas de doute ou de symptômes, consultez un médecin du sommeil."
)


def _fig_to_b64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _fmt_dur(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h} h {m:02d} min"
    if m:
        return f"{m} min {s:02d} s"
    return f"{s} s"


def _times_axis(res: AnalysisResult, wf: Waveform):
    """Convertit la grille de secondes en datetimes pour l'axe X."""
    start = wf.start or datetime(2000, 1, 1)
    return [start + timedelta(seconds=float(s)) for s in res.t_grid]


# --- Graphiques Viatom --------------------------------------------------------
def _chart_spo2(res: AnalysisResult, wf: Waveform) -> str:
    x = _times_axis(res, wf)
    fig, ax = plt.subplots(figsize=(11, 3.4))
    ax.plot(x, res.spo2_grid, color="#1565c0", lw=0.8, label="SpO₂")
    ax.plot(x, res.baseline_grid, color="#90a4ae", lw=0.9, ls="--", label="Baseline")
    ax.axhline(T90_LEVEL, color="#c62828", lw=0.8, ls=":", label="90 %")
    for ev in res.events3:
        a = wf.start + timedelta(seconds=ev.start_s) if wf.start else ev.start_s
        b = wf.start + timedelta(seconds=ev.end_s) if wf.start else ev.end_s
        ax.axvspan(a, b, color="#ef9a9a", alpha=0.35)
    ax.set_ylabel("SpO₂ (%)")
    ax.set_ylim(max(60, np.nanmin(res.spo2_grid) - 4), 100)
    ax.legend(loc="lower left", fontsize=8, ncol=4)
    ax.grid(alpha=0.25)
    if wf.start:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    fig.tight_layout()
    return _fig_to_b64(fig)


def _chart_pulse(res: AnalysisResult, wf: Waveform) -> str:
    if res.pulse_grid is None or np.all(np.isnan(res.pulse_grid)):
        return ""
    x = _times_axis(res, wf)
    fig, ax = plt.subplots(figsize=(11, 2.2))
    ax.plot(x, res.pulse_grid, color="#6a1b9a", lw=0.7)
    ax.set_ylabel("Pouls (bpm)")
    ax.grid(alpha=0.25)
    if wf.start:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    fig.tight_layout()
    return _fig_to_b64(fig)


def _chart_odi_per_hour(res: AnalysisResult, wf: Waveform) -> str:
    if not res.events3:
        return ""
    hours = {}
    for ev in res.events3:
        h = int(ev.nadir_s // 3600)
        hours[h] = hours.get(h, 0) + 1
    n_h = int(np.ceil(res.hours_total)) or 1
    xs = list(range(n_h))
    ys = [hours.get(h, 0) for h in xs]
    labels = []
    for h in xs:
        if wf.start:
            labels.append((wf.start + timedelta(hours=h)).strftime("%H:%M"))
        else:
            labels.append(f"h{h}")
    fig, ax = plt.subplots(figsize=(11, 2.4))
    ax.bar(xs, ys, color="#1565c0", alpha=0.8)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Désaturations")
    ax.set_title("Nombre de désaturations (≥3 %) par heure", fontsize=10)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    return _fig_to_b64(fig)


# --- Graphiques Samsung -------------------------------------------------------
def _chart_trend_min_spo2(trends: TrendsResult) -> str:
    nights = [s for s in trends.nights if s.night.spo2_min is not None]
    if not nights:
        return ""
    x = [s.night.start for s in nights]
    y = [s.night.spo2_min for s in nights]
    colors = ["#c62828" if s.at_risk else "#1565c0" for s in nights]
    fig, ax = plt.subplots(figsize=(11, 3.0))
    ax.bar(x, y, width=0.7, color=colors, alpha=0.85)
    ax.axhline(88, color="#c62828", ls=":", lw=0.9, label="Seuil d'alerte 88 %")
    ax.set_ylim(70, 100)
    ax.set_ylabel("SpO₂ min (%)")
    ax.set_title("SpO₂ minimale par nuit (rouge = nuit à risque)", fontsize=10)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    return _fig_to_b64(fig)


def _chart_trend_low_duration(trends: TrendsResult) -> str:
    nights = [s for s in trends.nights if s.night.low_duration_s is not None]
    if not nights:
        return ""
    x = [s.night.start for s in nights]
    y = [s.night.low_duration_s / 60.0 for s in nights]
    fig, ax = plt.subplots(figsize=(11, 2.6))
    ax.bar(x, y, width=0.7, color="#ef6c00", alpha=0.85)
    ax.set_ylabel("Durée basse (min)")
    ax.set_title("Temps cumulé en désaturation par nuit", fontsize=10)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    return _fig_to_b64(fig)


def _chart_night_bins(trends: TrendsResult) -> tuple[str, str]:
    """Courbe des bins 10 min de la nuit la plus basse disposant d'un binning."""
    candidates = [s for s in trends.nights if s.night.bins]
    if not candidates:
        return "", ""
    worst = min(candidates, key=lambda s: s.night.spo2_min or 100)
    bins = worst.night.bins
    x = [b.start for b in bins]
    mean = [b.spo2 for b in bins]
    lo = [b.spo2_min for b in bins]
    hi = [b.spo2_max for b in bins]
    fig, ax = plt.subplots(figsize=(11, 3.0))
    ax.fill_between(x, lo, hi, color="#90caf9", alpha=0.45, label="min–max du bin")
    ax.plot(x, mean, color="#1565c0", lw=1.2, marker="o", ms=3, label="SpO₂ moyenne")
    ax.axhline(90, color="#c62828", ls=":", lw=0.8, label="90 %")
    ax.set_ylim(70, 100)
    ax.set_ylabel("SpO₂ (%)")
    ax.set_title(
        f"Nuit du {worst.night.start:%d/%m/%Y} — bins de ~10 min (approximatif)",
        fontsize=10)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax.legend(fontsize=8, ncol=3)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    label = f"{worst.night.start:%d/%m/%Y}"
    return _fig_to_b64(fig), label


# --- Assemblage HTML ----------------------------------------------------------
_CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
  color:#1a1a1a;max-width:1000px;margin:0 auto;padding:24px;line-height:1.5;background:#fafafa}
h1{font-size:1.7em;margin-bottom:.2em}h2{margin-top:1.8em;border-bottom:2px solid #e0e0e0;padding-bottom:.3em}
.disclaimer{background:#fff8e1;border:1px solid #ffe082;border-radius:8px;padding:12px 16px;font-size:.92em;margin:16px 0}
.badge{display:inline-block;color:#fff;padding:6px 18px;border-radius:20px;font-weight:600;font-size:1.1em}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0}
.card{background:#fff;border:1px solid #e0e0e0;border-radius:8px;padding:14px}
.card .val{font-size:1.6em;font-weight:700}.card .lbl{font-size:.82em;color:#666}
img{max-width:100%;height:auto;margin:8px 0;border-radius:6px}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:.9em}
th,td{border:1px solid #e0e0e0;padding:6px 10px;text-align:left}th{background:#f5f5f5}
tr.risk{background:#ffebee}.foot{color:#888;font-size:.82em;margin-top:2em}
.estimate{background:#e3f2fd;border:1px solid #90caf9;border-radius:10px;padding:18px 22px;margin:16px 0;text-align:center}
.estimate .est-lbl{font-size:.95em;color:#37474f;text-transform:uppercase;letter-spacing:.5px}
.estimate .est-val{font-size:2.6em;font-weight:800;color:#0d47a1;line-height:1.1;margin:4px 0}
.estimate .est-sub{font-size:1.05em;color:#333}
.estimate .est-note{font-size:.85em;color:#555;margin-top:8px;max-width:640px;margin-left:auto;margin-right:auto}
"""


def _card(val: str, label: str) -> str:
    return f'<div class="card"><div class="val">{val}</div><div class="lbl">{label}</div></div>'


def build_viatom_report(res: AnalysisResult, wf: Waveform) -> str:
    color = _SEV_COLOR.get(res.severity, "#555")
    spo2_chart = _chart_spo2(res, wf)
    pulse_chart = _chart_pulse(res, wf)
    odi_chart = _chart_odi_per_hour(res, wf)

    def f(x, unit="", nd=1):
        return f"{x:.{nd}f}{unit}" if x == x else "—"  # NaN check

    cards = "".join([
        _card(f'<span style="color:{color}">{res.severity.upper()}</span>', "Sévérité estimée"),
        _card(f"{res.apnees_corroborees}–{res.apnees_possibles}", "Apnées possibles (nuit)"),
        _card(f(res.apnees_par_heure, "", 1), "Apnées possibles / heure"),
        _card(f(res.odi4, "", 1), "ODI-4 % (/h)"),
        _card(f(res.spo2_nadir, " %", 0), "SpO₂ minimale"),
        _card(f(res.spo2_mean, " %", 1), "SpO₂ moyenne"),
        _card(f(res.t90_pct, " %", 1), "Temps < 90 % (T90)"),
        _card(str(res.pulse_surges), "Corroborées par le pouls"),
        _card(_fmt_dur(res.longest_desat_s), "Plus longue désaturation"),
        _card(f(res.pulse_mean, " bpm", 0), "Pouls moyen"),
        _card(str(res.pulse_surges), "Accélérations du pouls"),
    ])

    # bloc « apnées possibles » (fourchette : corroborées → toutes désaturations)
    estimate_block = f"""<div class="estimate">
  <div class="est-lbl">Apnées / hypopnées possibles cette nuit (estimation)</div>
  <div class="est-val">{res.apnees_corroborees} – {res.apnees_possibles}</div>
  <div class="est-sub">soit <strong>{f(res.apnees_par_heure, '', 1)} par heure</strong>
  (sévérité estimée : <strong style="color:{color}">{res.severity}</strong>)</div>
  <div class="est-note">Fourchette : de {res.apnees_corroborees} événement(s)
  <em>corroboré(s) par une accélération du pouls</em> (haute confiance) à
  {res.apnees_possibles} désaturation(s) d'oxygène ≥ 3 % au total. Ces événements
  approchent l'IAH mais ne le remplacent pas.</div>
</div>"""

    # top désaturations
    top = sorted(res.events3, key=lambda e: e.drop, reverse=True)[:8]
    rows = ""
    for ev in top:
        t = (wf.start + timedelta(seconds=ev.nadir_s)).strftime("%H:%M:%S") if wf.start \
            else f"{ev.nadir_s:.0f}s"
        pouls = "♥ oui" if ev.pulse_surge else "—"
        rows += (f"<tr><td>{t}</td><td>{ev.nadir:.0f} %</td>"
                 f"<td>−{ev.drop:.0f} %</td><td>{_fmt_dur(ev.duration_s)}</td>"
                 f"<td>{pouls}</td></tr>")
    top_table = ""
    if rows:
        top_table = (
            "<h2>Principales désaturations</h2><table><tr><th>Heure (nadir)</th>"
            "<th>SpO₂ min</th><th>Chute</th><th>Durée</th>"
            "<th>Pouls ↑</th></tr>" + rows + "</table>")

    imgs = f'<h2>Courbe de la nuit</h2><img src="data:image/png;base64,{spo2_chart}">'
    if pulse_chart:
        imgs += f'<img src="data:image/png;base64,{pulse_chart}">'
    if odi_chart:
        imgs += f'<img src="data:image/png;base64,{odi_chart}">'

    start_txt = wf.start.strftime("%d/%m/%Y %H:%M") if wf.start else "—"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rapport d'analyse du sommeil — Viatom</title><style>{_CSS}</style></head><body>
<h1>Analyse du sommeil — oxymètre Viatom</h1>
<p>Enregistrement débuté le <strong>{start_txt}</strong> · durée
{f(res.hours_total,' h',1)} (dont {f(res.hours_valid,' h',1)} exploitables) · source : {wf.source}</p>
<div class="disclaimer">{DISCLAIMER}</div>
{estimate_block}
<h2>Synthèse</h2><div class="grid">{cards}</div>
<p style="font-size:.9em;color:#555">L'<strong>ODI</strong> (index de désaturation en
oxygène) compte les chutes de SpO₂ par heure. Indication : &lt;5 normal, 5–15 léger,
15–30 modéré, &gt;30 sévère — approximation de l'IAH.</p>
{imgs}
{top_table}
<p class="foot">Généré le {datetime.now():%d/%m/%Y %H:%M} par sleep_apnea_analyzer.</p>
</body></html>"""


def build_samsung_report(trends: TrendsResult) -> str:
    def f(x, unit="", nd=1):
        return f"{x:.{nd}f}{unit}" if x == x else "—"

    cards = "".join([
        _card(str(trends.n_nights), "Nuits analysées"),
        _card(str(trends.n_at_risk), "Nuits à risque"),
        _card(f(trends.worst_min_spo2, " %", 0), "SpO₂ min la plus basse"),
        _card(f(trends.mean_min_spo2, " %", 0), "SpO₂ min moyenne"),
        _card(f(trends.mean_low_duration_s / 60.0, " min", 0)
              if trends.mean_low_duration_s == trends.mean_low_duration_s else "—",
              "Durée basse moy./nuit"),
        _card(f(trends.mean_resp_rate, "/min", 1), "Fréq. respiratoire moy."),
    ])

    min_chart = _chart_trend_min_spo2(trends)
    low_chart = _chart_trend_low_duration(trends)
    bins_chart, bins_label = _chart_night_bins(trends)

    # tableau des nuits à risque
    rows = ""
    for s in trends.nights:
        if not s.at_risk:
            continue
        n = s.night
        rows += (f'<tr class="risk"><td>{n.start:%d/%m/%Y}</td>'
                 f"<td>{f(n.spo2_min,' %',0)}</td>"
                 f"<td>{f((n.low_duration_s or 0)/60,' min',0)}</td>"
                 f"<td>{'; '.join(s.reasons)}</td></tr>")
    risk_table = ""
    if rows:
        risk_table = ("<h2>Nuits à risque</h2><table><tr><th>Nuit</th><th>SpO₂ min</th>"
                      "<th>Durée basse</th><th>Motif</th></tr>" + rows + "</table>")
    else:
        risk_table = "<h2>Nuits à risque</h2><p>Aucune nuit ne dépasse les seuils d'alerte. ✅</p>"

    imgs = ""
    if min_chart:
        imgs += f'<h2>Tendance sur {trends.n_nights} nuits</h2><img src="data:image/png;base64,{min_chart}">'
    if low_chart:
        imgs += f'<img src="data:image/png;base64,{low_chart}">'
    if bins_chart:
        imgs += (f'<h2>Zoom sur une nuit ({bins_label})</h2>'
                 '<p style="font-size:.9em;color:#c62828"><strong>Approximatif</strong> : '
                 'la montre agrège la SpO₂ par tranches de ~10 min. Cette courbe montre la '
                 'tendance de la nuit mais ne permet pas de compter les apnées individuelles '
                 "(utilisez l'oxymètre pour un vrai ODI).</p>"
                 f'<img src="data:image/png;base64,{bins_chart}">')

    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rapport de tendances — Samsung Health</title><style>{_CSS}</style></head><body>
<h1>Tendances du sommeil — Samsung Health</h1>
<p>Analyse de <strong>{trends.n_nights} nuits</strong> (montre Samsung).</p>
<div class="disclaimer">{DISCLAIMER}<br><br>La montre fournit des <strong>résumés par
nuit</strong> et une SpO₂ agrégée par tranches de ~10 min : idéale pour suivre les
<em>tendances</em> et repérer les mauvaises nuits, mais moins précise qu'un oxymètre
au doigt pour détecter chaque apnée.</div>
<h2>Synthèse</h2><div class="grid">{cards}</div>
{imgs}
{risk_table}
<p class="foot">Généré le {datetime.now():%d/%m/%Y %H:%M} par sleep_apnea_analyzer.</p>
</body></html>"""
