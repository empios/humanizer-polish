"""Testy szkieletów zdań i porównania z próbką autora. Uruchom: python3 -m unittest discover -s tests"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import metryki_pl  # noqa: E402
import odcisk_pl  # noqa: E402

AUTOR = (
    "Wczoraj poszedłem nad rzekę i długo patrzyłem na wodę. Kaczki pływały przy brzegu, a dzieci "
    "rzucały im chleb. Potem wróciłem do domu, zrobiłem herbatę i usiadłem przy oknie. Deszcz padał "
    "do wieczora, więc nie wychodziłem już nigdzie. Sąsiad przyniósł jabłka z działki, kwaśne, ale dobre. "
)
MODEL = (
    "Kluczowym aspektem jest kompleksowe podejście do kluczowych wyzwań. Kluczowe znaczenie ma "
    "holistyczna perspektywa, która stanowi kluczowy element strategii. Kompleksowe rozwiązania "
    "odgrywają kluczową rolę w procesie transformacji, podkreślając znaczenie innowacji. "
)


class Szkielety(unittest.TestCase):
    def test_klasy_slow(self):
        k = metryki_pl.klasa
        self.assertEqual([k(s) for s in ("w", "2020", "podkreślając", "wykonanie", "napisał", "prawny", "dom")],
                         ["w", "NUM", "IMIES", "NABS", "CZAS", "PRZ", "X"])

    def test_szkielet_zdania(self):
        self.assertEqual(metryki_pl.szkielet("Sąd oddalił apelację, podkreślając jej wagę."),
                         ["X", "CZAS", "NABS", ",", "IMIES", "X", "X"])

    def test_szkielety_w_wyniku(self):
        w = metryki_pl.zmierz(["Sąd oddalił pozew, podkreślając jej wagę. Sąd oddalił skargę, wskazując jej braki. "
                               "Sąd oddalił wniosek, uznając go za spóźniony."])
        s = w["szkielety"]
        self.assertEqual(s["powtorzone_poczatki_proc"], 100.0)
        self.assertEqual(s["przyklady"][0], "X CZAS X (3)")
        self.assertEqual(w["szkielety"]["imieslow_po_przecinku_na_1000_slow"], round(3000 / w["slowa"], 1))
        self.assertIsNotNone(s["kompresja"])


class Odcisk(unittest.TestCase):
    def test_ncd(self):
        self.assertLess(odcisk_pl.ncd(AUTOR, AUTOR), 0.2)
        self.assertGreater(odcisk_pl.ncd(AUTOR, MODEL), odcisk_pl.ncd(AUTOR, AUTOR))

    def test_kawalki(self):
        k = odcisk_pl.kawalki("słowo " * 1000, 1000)
        self.assertEqual(len(k), 6)
        self.assertTrue(all(len(x) <= 1000 for x in k))
        self.assertEqual(odcisk_pl.kawalki("krótki tekst", 1000), ["krótki tekst"])

    def test_log_odds_wskazuje_slowa_szkicu(self):
        w = odcisk_pl.log_odds(odcisk_pl.liczniki(MODEL * 3), odcisk_pl.liczniki(AUTOR * 3))
        self.assertEqual(w[0]["slowo"], "kluczowym")
        self.assertGreater(w[0]["z"], 1.96)
        self.assertTrue(all(x["z"] > 0 for x in w))

    def test_analiza_plikow_i_katalogu(self):
        with tempfile.TemporaryDirectory() as katalog:
            probka = Path(katalog) / "autor"
            probka.mkdir()
            (probka / "a.txt").write_text(AUTOR * 8, encoding="utf-8")
            (probka / "b.md").write_text(AUTOR * 8, encoding="utf-8")
            przed = Path(katalog) / "przed.txt"
            po = Path(katalog) / "po.txt"
            przed.write_text(MODEL * 8, encoding="utf-8")
            po.write_text(AUTOR * 4 + MODEL * 2, encoding="utf-8")
            w = odcisk_pl.analizuj([przed, po], [probka])
            self.assertEqual(w["probka"]["pliki"], 2)
            self.assertLess(w["teksty"][1]["ncd"], w["teksty"][0]["ncd"])
            self.assertIn("kluczowym", [x["slowo"] for x in w["teksty"][0]["nadmiar"]])
            raport = odcisk_pl.raport(w)
            self.assertIn("przed.txt", raport)


class Wersja160(unittest.TestCase):
    def test_sylaby_i_fog(self):
        self.assertEqual([metryki_pl.sylaby(s) for s in ("nie", "się", "dom", "przedsiębiorstwo")], [1, 1, 1, 4])
        # 2 zdania, 6 słów, 1 słowo trudne (4+ sylaby): 0,4 * (3 + 100/6)
        self.assertEqual(metryki_pl.fog_pl(["Sąd orzekł szybko.", "Przedsiębiorstwo upadło dziś."]), round(0.4 * (3 + 100 / 6), 1))
        self.assertIsNone(metryki_pl.fog_pl([]))

    def test_skupienie_slownictwa(self):
        rozne = metryki_pl.zmierz(["Ala ma kota. Pies biega po łące. Dziadek czyta gazetę. Woda kapie z dachu. "
                                   "Rower stoi w garażu. Szkoła zaczyna lekcje rano. Babcia piecze chleb."])
        skupione = metryki_pl.zmierz(["Światło pada na światło. Światło gaśnie w świetle. Ciche światło zostaje. "
                                      "Światło i cisza. Cisza pełna światła."])
        self.assertGreater(skupione["roznorodnosc"]["skupienie_top10_proc"], rozne["roznorodnosc"]["skupienie_top10_proc"])
        self.assertIn("fog_pl", rozne["zdanie"])

    def test_seria(self):
        with tempfile.TemporaryDirectory() as katalog:
            k = Path(katalog)
            teksty = [
                "W dzisiejszych czasach światło miasta budzi ciszę. Ciche światło trwa w każdym oknie.",
                "W dzisiejszych czasach światło gór niesie ciszę. Światło wraca nad dolinę.",
                "W dzisiejszych czasach światło morza koi ciszę. Fale niosą światło do brzegu.",
                "Rano kupiłem chleb i mleko w sklepie na rogu ulicy.",
            ]
            for i, t in enumerate(teksty):
                (k / f"t{i}.txt").write_text(t, encoding="utf-8")
            w = odcisk_pl.analizuj_serie([k])
            self.assertEqual(w["teksty"], 4)
            self.assertIn("światło", [x["slowo"] for x in w["slowa_w_polowie_tekstow"]])
            self.assertEqual(w["wspolne_otwarcia"][0], {"otwarcie": "w dzisiejszych", "tekstow": 3})
            self.assertGreater(w["jaccard_srednio"], 0)
            self.assertIn("Seria", odcisk_pl.raport_serii(w))

    def test_seria_wymaga_dwoch_tekstow(self):
        with tempfile.TemporaryDirectory() as katalog:
            (Path(katalog) / "a.txt").write_text("Jeden tekst.", encoding="utf-8")
            self.assertEqual(odcisk_pl.analizuj_serie([Path(katalog)])["teksty"], 1)
            self.assertIsNone(odcisk_pl.analizuj_serie([Path(katalog)])["jaccard_srednio"])


if __name__ == "__main__":
    unittest.main()
