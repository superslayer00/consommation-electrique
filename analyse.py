"""Analyse de la consommation électrique d'un logement.

Usage :
    python3 analyse.py

Le script lit donnees.csv, nettoie les mesures, les range dans conso.db
(SQLite), calcule les indicateurs avec SQL et écrit tableau_de_bord.html.
"""

import sqlite3
from pathlib import Path

import pandas as pd

DOSSIER = Path(__file__).resolve().parent
FICHIER_CSV = DOSSIER / "donnees.csv"
FICHIER_BASE = DOSSIER / "conso.db"
FICHIER_HTML = DOSSIER / "tableau_de_bord.html"

# Une journée de consommation d'un logement au-dessus de 80 kWh est aberrante.
SEUIL_ABERRANT = 80.0

MOIS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def charger_et_nettoyer(chemin=FICHIER_CSV):
    """Lit le CSV, nettoie les lignes et renvoie (donnees, compteurs)."""
    brut = pd.read_csv(chemin, dtype={"date": str, "consommation_kwh": str})
    compteurs = {"lues": len(brut)}

    brut["date"] = pd.to_datetime(brut["date"], errors="coerce")
    compteurs["dates_invalides"] = int(brut["date"].isna().sum())
    donnees = brut.dropna(subset=["date"]).copy()

    donnees["consommation_kwh"] = pd.to_numeric(donnees["consommation_kwh"], errors="coerce")
    compteurs["manquantes"] = int(donnees["consommation_kwh"].isna().sum())
    donnees = donnees.dropna(subset=["consommation_kwh"])

    avant = len(donnees)
    donnees = donnees.drop_duplicates(subset=["date"], keep="first")
    compteurs["doublons"] = avant - len(donnees)

    avant = len(donnees)
    donnees = donnees[donnees["consommation_kwh"] >= 0]
    compteurs["negatives"] = avant - len(donnees)

    avant = len(donnees)
    donnees = donnees[donnees["consommation_kwh"] <= SEUIL_ABERRANT]
    compteurs["aberrantes"] = avant - len(donnees)

    donnees = donnees.sort_values("date").reset_index(drop=True)
    donnees["mois"] = donnees["date"].dt.strftime("%Y-%m")
    compteurs["retenues"] = len(donnees)
    return donnees, compteurs


def enregistrer_sql(donnees, chemin=FICHIER_BASE):
    """Range les mesures nettoyées dans une table SQLite."""
    con = sqlite3.connect(chemin)
    table = donnees[["date", "consommation_kwh", "mois"]].copy()
    table["date"] = table["date"].dt.strftime("%Y-%m-%d")
    table.to_sql("mesures", con, if_exists="replace", index=False)
    return con


def calculer_sql(con):
    """Calcule les indicateurs avec des requêtes SQL."""
    mensuel = con.execute(
        "SELECT mois, ROUND(SUM(consommation_kwh), 1) AS total"
        " FROM mesures GROUP BY mois ORDER BY mois"
    ).fetchall()
    pics = con.execute(
        "SELECT date, consommation_kwh FROM mesures"
        " ORDER BY consommation_kwh DESC LIMIT 5"
    ).fetchall()
    jours, total, moyenne = con.execute(
        "SELECT COUNT(*), ROUND(SUM(consommation_kwh), 1), ROUND(AVG(consommation_kwh), 2)"
        " FROM mesures"
    ).fetchone()
    saisons = dict(
        con.execute(
            "SELECT CASE"
            "  WHEN substr(mois, 6, 2) IN ('12', '01', '02') THEN 'hiver'"
            "  WHEN substr(mois, 6, 2) IN ('06', '07', '08') THEN 'ete'"
            "  ELSE 'mi-saison' END AS saison,"
            " ROUND(AVG(consommation_kwh), 1)"
            " FROM mesures GROUP BY saison"
        ).fetchall()
    )
    return {
        "mensuel": mensuel,
        "pics": pics,
        "jours": jours,
        "total": total,
        "moyenne": moyenne,
        "saisons": saisons,
    }


def fr(valeur, decimales=1):
    """Formate un nombre à la française : 6123.4 -> '6 123,4'."""
    texte = f"{valeur:,.{decimales}f}"
    return texte.replace(",", " ").replace(".", ",")


def date_fr(iso):
    """'2025-01-15' -> '15/01/2025'."""
    annee, mois, jour = iso.split("-")
    return f"{jour}/{mois}/{annee}"


def mois_lisible(mois):
    """'2025-01' -> ('janv.', '2025')."""
    annee, numero = mois.split("-")
    return MOIS_FR[int(numero) - 1], annee


def construire_html(resultats, compteurs):
    """Fabrique le tableau de bord HTML à partir des résultats SQL."""
    mensuel = resultats["mensuel"]
    max_mois = max(total for _, total in mensuel)
    mois_fort, total_fort = max(mensuel, key=lambda ligne: ligne[1])
    pic_date, pic_valeur = resultats["pics"][0]
    moyenne = resultats["moyenne"]
    nom_fort, annee_fort = mois_lisible(mois_fort)

    colonnes = []
    for mois, total in mensuel:
        nom, annee = mois_lisible(mois)
        hauteur = max(2, round(total / max_mois * 100))
        classe = "bar is-max" if total == max_mois else "bar"
        colonnes.append(
            '<div class="col">'
            f'<div class="bar-area"><div class="{classe}" style="height:{hauteur}%"'
            f' title="{nom} {annee} : {fr(total)} kWh"></div></div>'
            f'<div class="mois">{nom}<span>{annee[2:]}</span></div>'
            "</div>"
        )

    lignes_pics = "".join(
        f"<tr><td>{date_fr(date)}</td><td class='num'>{fr(valeur)} kWh</td>"
        f"<td class='num'>+{fr((valeur / moyenne - 1) * 100, 0)} %</td></tr>"
        for date, valeur in resultats["pics"]
    )

    nettoyage = [
        ("Lignes lues", compteurs["lues"]),
        ("Dates invalides", compteurs["dates_invalides"]),
        ("Valeurs manquantes", compteurs["manquantes"]),
        ("Doublons retirés", compteurs["doublons"]),
        ("Valeurs négatives", compteurs["negatives"]),
        ("Valeurs aberrantes (> 80 kWh)", compteurs["aberrantes"]),
        ("Lignes retenues", compteurs["retenues"]),
    ]
    lignes_nettoyage = "".join(
        f'<div class="clean-row"><span>{libelle}</span><strong class="num">{valeur}</strong></div>'
        for libelle, valeur in nettoyage
    )

    return f"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Consommation électrique · tableau de bord</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: #EEF0F3; color: #14181F;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }}
    .topbar {{ background: #101319; color: #fff; }}
    .topbar-inner {{ max-width: 1080px; margin: 0 auto; padding: 14px 20px;
      display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: baseline; justify-content: space-between; }}
    .topbar strong {{ font-size: 17px; }}
    .topbar span {{ font-size: 13px; color: #AEB6C2; }}
    .page {{ max-width: 1080px; margin: 0 auto; padding: 24px 20px 40px; }}
    h2 {{ margin: 0 0 12px; font-size: 18px; font-weight: 700; }}
    .lead {{ margin: -6px 0 14px; font-size: 13px; color: #5B6472; }}
    .kpis {{ display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); }}
    .kpi {{ background: #fff; border: 1px solid #CBD2DC; border-radius: 4px; padding: 14px 16px; }}
    .kpi-label {{ font-size: 13px; color: #5B6472; }}
    .kpi-value {{ margin-top: 6px; font-size: 26px; font-weight: 700; letter-spacing: -0.01em;
      font-variant-numeric: tabular-nums; }}
    .kpi-note {{ margin-top: 4px; font-size: 12px; color: #5B6472; }}
    .panel {{ margin-top: 20px; background: #fff; border: 1px solid #CBD2DC; border-radius: 4px; padding: 18px 20px; }}
    .chart-scroll {{ overflow-x: auto; }}
    .chart {{ display: flex; align-items: flex-end; gap: 4px; min-width: 720px; padding-top: 6px; }}
    .col {{ flex: 1 0 26px; display: flex; flex-direction: column; align-items: center; gap: 5px; }}
    .bar-area {{ width: 100%; height: 190px; display: flex; align-items: flex-end; justify-content: center;
      border-bottom: 1px solid #CBD2DC;
      background-image: linear-gradient(to top, #E4E8EE 1px, transparent 1px);
      background-size: 100% 25%; }}
    .bar {{ width: 70%; max-width: 26px; min-height: 2px; background: #1B4FD8; border-radius: 2px 2px 0 0; }}
    .bar.is-max {{ background: #FFD028; outline: 1px solid #101319; }}
    .mois {{ font-size: 10px; color: #5B6472; text-align: center; line-height: 1.15; white-space: nowrap; }}
    .mois span {{ display: block; font-size: 9px; color: #8A93A0; }}
    .duo {{ display: grid; gap: 20px; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); margin-top: 20px; }}
    .duo .panel {{ margin-top: 0; }}
    .table-scroll {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    th {{ text-align: left; font-size: 12px; font-weight: 600; color: #5B6472; background: #F5F7FA;
      padding: 8px 10px; border: 1px solid #CBD2DC; }}
    td {{ padding: 8px 10px; border: 1px solid #E4E8EE; }}
    .num {{ text-align: right; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .clean-row {{ display: flex; justify-content: space-between; gap: 12px; padding: 7px 0;
      border-bottom: 1px solid #E4E8EE; font-size: 14px; }}
    .clean-row:last-child {{ border-bottom: 0; }}
    .clean-row span {{ color: #5B6472; }}
    footer {{ margin-top: 22px; font-size: 12px; color: #5B6472; }}
    @media (max-width: 640px) {{
      .kpi-value {{ font-size: 22px; }}
      .panel {{ padding: 14px; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <strong>Consommation électrique</strong>
      <span>Python · pandas · SQL · données d'exemple</span>
    </div>
  </header>

  <main class="page">
    <h2>Chiffres clés</h2>
    <div class="kpis">
      <div class="kpi">
        <div class="kpi-label">Total sur 24 mois</div>
        <div class="kpi-value">{fr(resultats["total"], 0)} kWh</div>
        <div class="kpi-note">sur {resultats["jours"]} jours</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Moyenne par jour</div>
        <div class="kpi-value">{fr(moyenne)} kWh</div>
        <div class="kpi-note">hiver {fr(resultats["saisons"].get("hiver", 0))} · été {fr(resultats["saisons"].get("ete", 0))} kWh/j</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Mois le plus élevé</div>
        <div class="kpi-value">{fr(total_fort, 0)} kWh</div>
        <div class="kpi-note">{nom_fort} {annee_fort}</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Pic journalier</div>
        <div class="kpi-value">{fr(pic_valeur)} kWh</div>
        <div class="kpi-note">le {date_fr(pic_date)}</div>
      </div>
    </div>

    <section class="panel">
      <h2>Consommation par mois</h2>
      <p class="lead">Somme des kWh par mois. Le mois le plus élevé est en jaune.</p>
      <div class="chart-scroll">
        <div class="chart">{"".join(colonnes)}</div>
      </div>
    </section>

    <div class="duo">
      <section class="panel">
        <h2>5 jours de plus forte consommation</h2>
        <div class="table-scroll">
          <table>
            <thead><tr><th>Date</th><th class="num">Consommation</th><th class="num">Écart à la moyenne</th></tr></thead>
            <tbody>{lignes_pics}</tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <h2>Ce que le script a nettoyé</h2>
        {lignes_nettoyage}
      </section>
    </div>

    <footer>Données d'exemple, à remplacer par un export Linky / Enedis. Tableau de bord généré par analyse.py.</footer>
  </main>
</body>
</html>
"""


def main():
    if not FICHIER_CSV.exists():
        print(f"Fichier introuvable : {FICHIER_CSV}")
        return 1

    donnees, compteurs = charger_et_nettoyer()
    con = enregistrer_sql(donnees)
    resultats = calculer_sql(con)
    con.close()

    FICHIER_HTML.write_text(construire_html(resultats, compteurs), encoding="utf-8")

    print(f"{compteurs['lues']} lignes lues, {compteurs['retenues']} retenues après nettoyage.")
    print(f"Base SQLite : {FICHIER_BASE.name}")
    print(f"Tableau de bord : {FICHIER_HTML.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
