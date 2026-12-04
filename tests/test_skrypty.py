"""Testy skryptów humanizer-polish. Uruchom: python3 -m unittest discover -s tests"""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import metryki_pl  # noqa: E402
import porownaj_wersje  # noqa: E402
from tekst_pl import slowa, wczytaj_akapity, zdania  # noqa: E402


class PodzialNaZdania(unittest.TestCase):
    def test_skroty_i_inicjaly_nie_koncza_zdania(self):
        tekst = "Zob. art. 5 ust. 2 k.c. Sąd uznał, że J. Kowalski ma rację. Dalej m.in. Dz. U. Nr 5. Tak."
        self.assertEqual(
            zdania(tekst),
            ["Zob. art. 5 ust. 2 k.c.", "Sąd uznał, że J. Kowalski ma rację.", "Dalej m.in. Dz. U. Nr 5.", "Tak."],
        )

    def test_rok_ze_skrotem_konczy_zdanie(self):
        self.assertEqual(zdania("Ustawa weszła w życie w 2020 r. Sąd ją stosuje."),
                         ["Ustawa weszła w życie w 2020 r.", "Sąd ją stosuje."])

    def test_wyraz_z_lacznikiem_to_jedno_slowo(self):
        self.assertEqual(slowa("spór polsko-niemiecki o 0,53"), ["spór", "polsko-niemiecki", "o", "0,53"])


class Wczytywanie(unittest.TestCase):
    def test_markdown_bez_naglowkow_kodu_i_bibliografii(self):
        with tempfile.TemporaryDirectory() as katalog:
            plik = Path(katalog) / "t.md"
            plik.write_text(
                "# Wstęp\n\nPierwszy akapit ma jedno zdanie.\n\n```\nkod()\n```\n\n"
                "Drugi akapit też.\n\n## Bibliografia\n\n[1] Kowalski J. Tytuł. 2020.\n",
                encoding="utf-8",
            )
            self.assertEqual(wczytaj_akapity(plik), ["Pierwszy akapit ma jedno zdanie.", "Drugi akapit też."])

    def test_docx(self):
        w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        xml = (
            f'<w:document xmlns:w="{w}"><w:body>'
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Tytuł</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>Zdanie pierwsze. </w:t></w:r><w:r><w:t>Zdanie drugie.</w:t></w:r></w:p>'
            "</w:body></w:document>"
        )
        with tempfile.TemporaryDirectory() as katalog:
            plik = Path(katalog) / "t.docx"
            with zipfile.ZipFile(plik, "w") as archiwum:
                archiwum.writestr("word/document.xml", xml)
            self.assertEqual(wczytaj_akapity(plik), ["Zdanie pierwsze. Zdanie drugie."])


class Metryki(unittest.TestCase):
    def test_frazy_trojki_i_typografia(self):
        akapity = [
            "W dobie zmian warto podkreślić, że metoda odgrywa kluczową rolę. "
            "Nie chodzi tu wyłącznie o szybkość, lecz o wiarygodność. "
            "Narzędzie zwiększa przejrzystość, poprawia czytelność oraz wzmacnia zaufanie. "
            "W oparciu o zbiór złoty uzyskano AUC 0.61 — to zmienia wszystko."
        ]
        wynik = metryki_pl.zmierz(akapity)
        for numer in (1, 2, 4, 13, 14, 18):
            self.assertIn(numer, wynik["frazy"], numer)
        self.assertEqual(wynik["trojki"]["liczba"], 1)
        self.assertEqual(wynik["typografia"]["pauza (—)"], 1)
        self.assertEqual(wynik["typografia"]["kropka dziesiętna (do sprawdzenia)"], 1)

    def test_kreski_typograficzne_i_lacznik_ze_spacjami(self):
        wynik = metryki_pl.zmierz(["Dane z lat 2019–2024 – jak wynika z raportu – są pełne. Spór polsko-niemiecki - trwa."])
        self.assertEqual(wynik["typografia"]["półpauza (–)"], 3)
        self.assertEqual(wynik["typografia"]["łącznik ze spacjami ( - ), czyli myślnik"], 1)
        self.assertNotIn("pauza (—)", wynik["typografia"])

    def test_metafory_resztki_czatu_i_polska_perspektywa(self):
        wynik = metryki_pl.zmierz([
            "Archiwum stało się paliwem dla algorytmów i bezpieczną przystanią treści. "
            "Zgodnie z Twoją prośbą opisuję zjawisko. Jak pisze [Imię i nazwisko autora], to ważne. "
            "Z polskiej perspektywy spór nie jest abstrakcyjny."
        ])
        self.assertEqual(wynik["frazy"][3]["liczba"], 2)
        self.assertEqual(wynik["frazy"][21]["liczba"], 2)
        self.assertIn(25, wynik["frazy"])

    def test_zwrot_w_cudzyslowie_i_slowa_kluczowe_to_nie_wzorzec(self):
        wynik = metryki_pl.zmierz(["Reguła zamienia „warto wskazać” na nic. Słowa kluczowe: prawo, styl."])
        self.assertEqual(wynik["frazy"], {})

    def test_numer_sekcji_to_nie_kropka_dziesietna(self):
        wynik = metryki_pl.zmierz(["Opis jest w sekcji 3.2 i w tabeli 1.4 tego artykułu."])
        self.assertNotIn("kropka dziesiętna (do sprawdzenia)", wynik["typografia"])

    def test_przecinek_dziesietny_to_nie_trojka(self):
        zdanie = "Wynik od 0,215 do 0,285 uznajemy za graniczny i nie rozstrzygamy o nim."
        self.assertEqual(metryki_pl.trojki(zdanie), [])

    def test_zdanie_podrzedne_to_nie_trojka(self):
        self.assertEqual(metryki_pl.trojki("Nie ma reguł, które poprawiają styl i nie zmieniają treści."), [])

    def test_seria_tych_samych_poczatkow(self):
        wynik = metryki_pl.zmierz(["Model czyta tekst. Model wskazuje frazy. Model proponuje zmiany."])
        self.assertEqual(wynik["poczatki"]["serie_3_plus"], [{"slowo": "model", "zdan": 3}])


class Porownanie(unittest.TestCase):
    def test_zmiana_zapisu_liczby_to_nie_roznica(self):
        przed = "Czułość wyniosła 0.91 na 1804 dokumentach, a 8 z nich odrzucono."
        po = "Na 1 804 dokumentach czułość wyniosła 0,91; osiem z nich odrzucono."
        self.assertNotIn("liczby", porownaj_wersje.porownaj(przed, po))

    def test_zmiana_wartosci_przepisu_modalnosci_i_stron(self):
        przed = "Najemca musi zapłacić czynsz 1 200 zł do 10 dnia miesiąca (art. 659 § 1 k.c.)."
        po = "Wynajmujący może zapłacić czynsz 1 300 zł do 10 dnia miesiąca (art. 659 k.c.)."
        roznice = porownaj_wersje.porownaj(przed, po)
        self.assertEqual(roznice["liczby"], {"zniknelo": ["1200"], "pojawilo_sie": ["1300"]})
        self.assertEqual(roznice["przepisy"]["zniknelo"], ["§ 1"])
        self.assertEqual(roznice["modalność"]["zmiany"], {"musieć": [1, 0], "móc": [0, 1]})
        self.assertEqual(roznice["strony"]["zmiany"], {"najemca": [1, 0], "wynajmujący": [0, 1]})

    def test_przeczenie_i_cytat(self):
        roznice = porownaj_wersje.porownaj("Strona nie może „zrzec się prawa”.", "Strona może „zrzec się praw”.")
        self.assertEqual(roznice["przeczenia"]["zmiany"], {"nie": [1, 0]})
        self.assertEqual(roznice["cytaty"], {"zniknelo": ["zrzec się prawa"], "pojawilo_sie": ["zrzec się praw"]})

    def test_polpauza_w_przedziale_na_lacznik_to_nie_roznica(self):
        roznice = porownaj_wersje.porownaj("Dane z lat 2019–2024, s. 10–12 [3–5].", "Dane z lat 2019-2024, s. 10-12 [3-5].")
        self.assertEqual(roznice, {})

    def test_hash_commita_to_nie_liczba(self):
        self.assertNotIn("liczby", porownaj_wersje.porownaj("commit 65a8ec7", "commit 3e14aac"))



class NoweSygnaly(unittest.TestCase):
    def test_frazy_z_poradnika_umcs(self):
        w = metryki_pl.zmierz([
            "To miejsce, gdzie sztuka spotyka się z biznesem. Tworzy się przestrzeń do rozmowy o nauce. "
            "Program obejmuje wszystko, od literatury, przez sztukę, aż po biznes."
        ])
        self.assertEqual(w["frazy"][3]["liczba"], 2)
        self.assertEqual(w["frazy"][6]["liczba"], 1)

    def test_doslowne_spotkanie_nie_jest_wzorcem(self):
        w = metryki_pl.zmierz(["Dyrektor spotyka się z radą w piątek."])
        self.assertNotIn(3, w["frazy"])

    def test_przecinek_po_okoliczniku(self):
        w = metryki_pl.zmierz([
            "W przypadku umów najmu, termin wynosi 14 dni. W przypadku umowy, którą zawarto w marcu, "
            "termin już minął. W przypadku umów najmu termin wynosi 14 dni. "
            "Przez analizę tych dzieł oraz odwołanie do kontekstów, postaram się ukazać konflikt. "
            "Przez lata nikt tego nie sprawdzał, bo nie było narzędzi. "
            "W ramach badania sprawdzono jakość tekstów, dając je do oceny pisarzom."
        ])
        self.assertEqual(w["typografia"]["przecinek po okoliczniku na początku zdania (do sprawdzenia)"], 2)

    def test_cudzyslow_po_tzw_i_czestosc_ktory(self):
        w = metryki_pl.zmierz(["Model, który pisze, to tzw. „duży model”, którego nikt nie sprawdza."])
        self.assertEqual(w["typografia"]["cudzysłów po „tzw.”"], 1)
        self.assertEqual(w["zdanie"]["ktory_na_1000_slow"], round(1000 * 2 / w["slowa"], 1))


class MiaryZBadan(unittest.TestCase):
    def test_pasmo_i_zmiennosc_lokalna(self):
        self.assertEqual(metryki_pl.zmiennosc_lokalna([10, 20, 10]), 10 / (40 / 3))
        self.assertIsNone(metryki_pl.zmiennosc_lokalna([7]))
        w = metryki_pl.zmierz(["Tak. " + "To zdanie ma dokładnie dziesięć słów i kończy się tutaj teraz. " * 3])
        self.assertEqual(w["zdanie"]["pasmo_10_30_proc"], 75.0)

    def test_kompresja_rosnie_z_powtorzeniami(self):
        rozne = "Sąd oddalił apelację, bo pozwany nie wykazał szkody. Biegły ocenił dach inaczej niż inwestor."
        self.assertGreater(metryki_pl.kompresja(rozne * 10), metryki_pl.kompresja(rozne))
        self.assertIsNone(metryki_pl.kompresja(""))

    def test_czestosci_na_1000_slow_i_nowy_kontrast(self):
        w = metryki_pl.zmierz(["To coś więcej niż narzędzie, to nowy sposób pracy. Styl: jasny, krótki i rzeczowy."])
        self.assertEqual(w["frazy"][1]["liczba"], 1)
        self.assertEqual(w["frazy"][1]["na_1000_slow"], round(1000 / w["slowa"], 1))
        self.assertEqual(w["trojki"]["na_1000_slow"], round(1000 / w["slowa"], 1))

    def test_znaki_niewidoczne_i_cyrylica(self):
        w = metryki_pl.zmierz(["Ten mоdel​ pisze po polsku, a model pisze też słowo модель."])
        self.assertEqual(w["typografia"]["znaki niewidoczne (zerowa szerokość, miękki dywiz)"], 1)
        self.assertEqual(w["typografia"]["cyrylica w słowie łacińskim"], 1)


class Wersja140(unittest.TestCase):
    def test_nowe_frazy(self):
        w = metryki_pl.zmierz([
            "Z jednej strony model pisze szybko. Nie jest to wada, lecz cecha. "
            "W praktyce oznacza to więcej pracy. Dokonano ustalenia stanu faktycznego. "
            "Sąd przeprowadził badanie i udzielił odpowiedzi w chwili obecnej. "
            "Środek jest konieczny i niezbędny, a wynik jest świadectwem zmian."
        ])
        self.assertEqual(w["frazy"][1]["liczba"], 2)
        self.assertEqual(w["frazy"][2]["liczba"], 1)
        self.assertEqual(w["frazy"][11]["liczba"], 4)
        self.assertEqual(w["frazy"][13]["liczba"], 2)

    def test_ponieważ_to_lacznik(self):
        w = metryki_pl.zmierz(["Sąd oddalił wniosek, ponieważ był spóźniony."])
        self.assertEqual(w["laczniki"]["liczby"].get("ponieważ"), 1)

    def test_powtorzone_ngramy_mimo_odmiany(self):
        w = metryki_pl.zmierz([
            "Metoda ma kluczowe znaczenie dla wyniku badania. Dane mają kluczowe znaczenia dla wyniku analizy. "
            "W 2020 r. sąd wydał 15 wyroków. W 2020 r. sąd wydał 15 wyroków."
        ])
        p = w["powtorzenia"]
        self.assertGreater(p["powtorzone_4gramy_proc"], 0)
        self.assertEqual(p["przyklady"][0], "kluczowe znaczenie dla wyniku")
        self.assertFalse(any("2020" in x or "15" in x for x in p["przyklady"]))
        adresy = metryki_pl.powtorzenia(["Zob. https://github.com/empios/humanize-pl.", "Zob. https://github.com/empios/humanize-pl."])
        self.assertEqual(adresy["przyklady"], [])

    def test_spojnosc_i_echo(self):
        self.assertEqual(metryki_pl.spojnosc(["Sąd oddalił apelację powoda.", "Sąd oddalił apelację powoda."])["srednia"], 1.0)
        self.assertEqual(metryki_pl.spojnosc(["Sąd oddalił apelację.", "Biegły ocenił dach."])["srednia"], 0.0)
        w = metryki_pl.spojnosc([
            "Biegły ocenił stan dachu budynku przy ulicy Długiej.", "Inwestor nie zgodził się z tą oceną.",
            "Ostatecznie biegły ocenił stan dachu tego budynku.",
        ])
        self.assertEqual(w["echo"], 1)

    def test_yule_k(self):
        self.assertEqual(metryki_pl.yule_k(["a", "b", "c"]), 0.0)
        self.assertEqual(metryki_pl.yule_k(["a", "a"]), 5000.0)
        self.assertIsNone(metryki_pl.yule_k([]))

    def test_gestosc_rzeczowniki_i_przecinki(self):
        w = metryki_pl.zmierz(["Wykonanie zadania wymaga zaangażowania, staranności i przygotowania. Sąd orzekł."])
        self.assertEqual(w["zdanie"]["rzeczowniki_odczasownikowe_na_1000_slow"], round(1000 * 5 / w["slowa"], 1))
        self.assertEqual(w["roznorodnosc"]["gestosc_leksykalna"], round(8 / 9, 3))
        self.assertEqual(w["zdanie"]["przecinki_na_zdanie"], 0.5)


class PorownanieWersja140(unittest.TestCase):
    def test_indeks_gorny_w_przepisie(self):
        r = porownaj_wersje.porownaj("Zob. art. 449¹ k.c.", "Zob. art. 449 k.c.")
        self.assertEqual(r["przepisy"], {"zniknelo": ["art. 449¹"], "pojawilo_sie": ["art. 449"]})
        self.assertNotIn("liczby", r)

    def test_skroty_kodeksow_i_sygnatury_tk_kio(self):
        r = porownaj_wersje.porownaj("Spółka (art. 5 k.s.h.) wygrała w sprawie KIO 123/24 i K 12/05.",
                                     "Spółka (art. 5) wygrała w sprawie.")
        self.assertEqual(r["przepisy"]["zniknelo"], ["k.s.h."])
        self.assertEqual(r["sygnatury"]["zniknelo"], ["K 12/05", "KIO 123/24"])

    def test_zapowiedz_to_nie_modalnosc(self):
        r = porownaj_wersje.porownaj("Należy wskazać, że najemca musi zapłacić. Można zauważyć, że to trwa.",
                                     "Najemca musi zapłacić. To trwa.")
        self.assertNotIn("modalność", r)

    def test_nie_musi_i_nie_nalezy(self):
        r = porownaj_wersje.porownaj("Najemca nie musi płacić.", "Najemca nie należy płacić.")
        self.assertEqual(r["modalność"]["zmiany"]["nie musieć"], [1, 0])
        self.assertEqual(r["modalność"]["zmiany"]["nie należy"], [0, 1])

    def test_statystyki_redakcji(self):
        s = porownaj_wersje.redakcja("Sąd oddalił apelację. Biegły ocenił dach.",
                                     "Sąd oddalił apelację. Biegły ocenił stan dachu.")
        self.assertEqual(s["zdania_bez_zmian_proc"], 50.0)
        self.assertEqual(set(s["gestosc_leksykalna"]), {"przed", "po"})


if __name__ == "__main__":
    unittest.main()
