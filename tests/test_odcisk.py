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


if __name__ == "__main__":
    unittest.main()
