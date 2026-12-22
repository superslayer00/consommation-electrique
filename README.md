# Consommation électrique

Petit projet data : nettoyer des mesures de consommation électrique avec pandas, les interroger en SQL et produire un tableau de bord HTML.

![Aperçu du tableau de bord](apercu.png)

## Données

`donnees.csv` est un jeu de données d'exemple sur 24 mois : la consommation quotidienne en kWh d'un logement. Il contient volontairement des anomalies pour que le nettoyage ait du sens : dates invalides, doublons, valeurs manquantes, négatives et aberrantes. Pour un vrai suivi, remplacez-le par un export Linky / Enedis avec les mêmes colonnes (`date`, `consommation_kwh`).

## Ce que fait le script

1. Lit `donnees.csv` et nettoie les lignes : dates invalides, doublons, valeurs manquantes, négatives ou au-dessus de 80 kWh par jour.
2. Range les mesures nettoyées dans `conso.db` (SQLite, sans serveur à installer).
3. Calcule avec SQL les totaux par mois, la moyenne par jour, les moyennes hiver / été et les 5 jours de plus forte consommation.
4. Écrit `tableau_de_bord.html` : chiffres clés, graphique en barres par mois, tableau des pics et résumé du nettoyage.

## Lancer le projet

Python 3.9 ou plus récent est nécessaire.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 analyse.py
python3 -m unittest -v
```

Ouvrez ensuite `tableau_de_bord.html` dans un navigateur.

## Structure

```text
donnees.csv             mesures d'exemple sur 24 mois
analyse.py              nettoyage, SQL et tableau de bord
test_analyse.py         tests du nettoyage et des calculs
tableau_de_bord.html    résultat généré
conso.db                base SQLite générée (non versionnée)
apercu.png              capture du tableau de bord
```

## Limites

- Le jeu de données livré est un exemple, pas une mesure réelle.
- Le tableau de bord est un fichier statique, régénéré à chaque exécution.
