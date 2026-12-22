"""Tests de analyse.py sur de petits fichiers temporaires."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

import analyse


class AnalyseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def ecrire_csv(self, lignes):
        chemin = self.dossier / "mesures.csv"
        pd.DataFrame(lignes, columns=["date", "consommation_kwh"]).to_csv(chemin, index=False)
        return chemin

    def test_supprime_les_lignes_invalides(self):
        csv = self.ecrire_csv([
            ("2025-01-01", "12.5"),
            ("2025-01-02", ""),
            ("2025-01-03", "-4"),
            ("2025-01-04", "250"),
            ("2025-01-05", "8"),
            ("2025-01-05", "99"),
            ("date-inconnue", "10"),
        ])
        donnees, compteurs = analyse.charger_et_nettoyer(csv)

        self.assertEqual(list(donnees["consommation_kwh"]), [12.5, 8.0])
        self.assertEqual(compteurs["lues"], 7)
        self.assertEqual(compteurs["dates_invalides"], 1)
        self.assertEqual(compteurs["manquantes"], 1)
        self.assertEqual(compteurs["negatives"], 1)
        self.assertEqual(compteurs["aberrantes"], 1)
        self.assertEqual(compteurs["doublons"], 1)
        self.assertEqual(compteurs["retenues"], 2)

    def test_calculs_sql(self):
        csv = self.ecrire_csv([
            ("2025-01-10", "10"),
            ("2025-01-11", "20"),
            ("2025-07-01", "4"),
            ("2025-07-02", "6"),
            ("2025-07-03", "50"),
        ])
        donnees, _ = analyse.charger_et_nettoyer(csv)
        con = analyse.enregistrer_sql(donnees, self.dossier / "test.db")
        resultats = analyse.calculer_sql(con)
        con.close()

        self.assertEqual(resultats["total"], 90.0)
        self.assertEqual(resultats["moyenne"], 18.0)
        self.assertEqual(resultats["jours"], 5)
        self.assertEqual(resultats["mensuel"], [("2025-01", 30.0), ("2025-07", 60.0)])
        self.assertEqual(resultats["pics"][0], ("2025-07-03", 50.0))
        self.assertEqual(resultats["saisons"]["hiver"], 15.0)
        self.assertEqual(resultats["saisons"]["ete"], 20.0)

    def test_html_genere(self):
        resultats = {
            "mensuel": [("2025-01", 30.0)],
            "pics": [("2025-01-11", 20.0)],
            "jours": 2,
            "total": 30.0,
            "moyenne": 15.0,
            "saisons": {"hiver": 15.0, "ete": 0.0},
        }
        compteurs = {
            "lues": 3,
            "dates_invalides": 0,
            "manquantes": 0,
            "doublons": 0,
            "negatives": 0,
            "aberrantes": 0,
            "retenues": 2,
        }
        html = analyse.construire_html(resultats, compteurs)

        self.assertIn("30 kWh", html)
        self.assertIn("janv.", html)
        self.assertIn("11/01/2025", html)
        self.assertIn("Lignes retenues", html)


if __name__ == "__main__":
    unittest.main()
