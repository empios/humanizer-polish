#!/usr/bin/env python3
"""Porównuje tekst z próbką autora: odległość kompresyjną (NCD) i słowa, które szkic nadużywa.

Użycie: python3 scripts/odcisk_pl.py --probka PLIK_LUB_KATALOG [--probka ...] TEKST [TEKST ...] [--json] [--linie]
       python3 scripts/odcisk_pl.py --seria PLIK_LUB_KATALOG [--seria ...] [--json] [--linie]
Próbka to teksty autora (.txt, .md, .docx; katalog jest czytany rekurencyjnie). Podaj kilka tekstów,
np. wersję przed i po redakcji: wersja bliżej próbki ma niższe NCD. Seria to kilka tekstów jednego źródła
(np. wpisy z bloga): skrypt pokazuje, jak bardzo są do siebie podobne. Wynik to wskazówka, nie wykrywacz AI.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
import zlib
from collections import Counter
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metryki_pl import _BEZ_TEMATU, _rdzen  # noqa: E402
from tekst_pl import slowa, wczytaj_akapity, zdania  # noqa: E402

ROZSZERZENIA = {".txt", ".md", ".docx"}
# NCD liczymy na kawałkach tej samej długości, bo długość tekstu zmienia wynik bardziej niż styl.
# Dwa kawałki razem mieszczą się w oknie zlib (32 KB), więc kompresor widzi oba naraz.
KAWALEK = 4000
LIMIT_KAWALKOW = 12
# Prior Dirichleta jako ułamek liczności w obu tekstach razem, jak w humanize-pl (Monroe i in., 2008).
SKALA_PRIORA = 0.01
PROG_Z = 1.96


def _c(tekst: str) -> int:
    return len(zlib.compress(tekst.encode(), 9))


def ncd(x: str, y: str) -> float:
    """Normalized compression distance (Cilibrasi i Vitányi, 2005): 0 to ten sam tekst, ok. 1 to obce."""
    cx, cy = _c(x), _c(y)
    return (_c(x + y) - min(cx, cy)) / max(cx, cy)


def kawalki(tekst: str, dlugosc: int = KAWALEK) -> list[str]:
    """Kawałki do `dlugosc` znaków cięte na spacjach; za krótką resztę pomija, chyba że jest jedyna."""
    wynik, biezacy = [], ""
    for slowo in tekst.split():
        if biezacy and len(biezacy) + 1 + len(slowo) > dlugosc:
            wynik.append(biezacy)
            biezacy = slowo
        else:
            biezacy = f"{biezacy} {slowo}" if biezacy else slowo
    if biezacy and (not wynik or len(biezacy) >= dlugosc // 2):
        wynik.append(biezacy)
    return wynik


def _ncd_srednie(a: list[str], b: list[str]) -> float | None:
    pary = [(x, y) for x in a[:LIMIT_KAWALKOW] for y in b[:LIMIT_KAWALKOW]]
    return round(statistics.mean(ncd(x, y) for x, y in pary), 3) if pary else None


def _ncd_wewnetrzne(a: list[str]) -> float | None:
    pary = list(combinations(a[:LIMIT_KAWALKOW], 2))
    return round(statistics.mean(ncd(x, y) for x, y in pary), 3) if pary else None


def liczniki(tekst: str) -> tuple[Counter, dict[str, Counter]]:
    """Rdzenie słów (bez liczb) i formy, w jakich wystąpiły."""
    rdzenie: Counter = Counter()
    formy: dict[str, Counter] = {}
    for s in slowa(re.sub(r"https?://\S+", " ", tekst)):
        if s[0].isdigit():
            continue
        r = _rdzen(s)
        rdzenie[r] += 1
        formy.setdefault(r, Counter())[s.lower()] += 1
    return rdzenie, formy


def log_odds(a: tuple[Counter, dict], b: tuple[Counter, dict], min_a: int = 3, min_razem: int = 5,
             ile: int = 15) -> list[dict]:
    """Rdzenie częstsze w A niż w B: log-odds z priorem Dirichleta (Monroe i in., 2008).

    z powyżej 1,96 to próg do sortowania, a nie test istotności: kandydatów są tysiące.
    """
    licz_a, formy_a = a
    licz_b, _ = b
    n_a, n_b = sum(licz_a.values()), sum(licz_b.values())
    if not n_a or not n_b:
        return []
    razem = licz_a + licz_b
    alfa_0 = sum(razem.values()) * SKALA_PRIORA
    wynik = []
    for rdzen, ile_razem in razem.items():
        y_a, y_b = licz_a.get(rdzen, 0), licz_b.get(rdzen, 0)
        if y_a < min_a or ile_razem < min_razem:
            continue
        alfa = ile_razem * SKALA_PRIORA
        lic_a, lic_b = y_a + alfa, y_b + alfa
        delta = math.log(lic_a / (n_a + alfa_0 - lic_a)) - math.log(lic_b / (n_b + alfa_0 - lic_b))
        z = delta / math.sqrt(1 / lic_a + 1 / lic_b)
        if z >= PROG_Z:
            wynik.append({"slowo": formy_a[rdzen].most_common(1)[0][0], "z": round(z, 2),
                          "na_1000_slow": round(1000 * y_a / n_a, 1),
                          "u_autora_na_1000_slow": round(1000 * y_b / n_b, 1)})
    return sorted(wynik, key=lambda x: -x["z"])[:ile]


def _poczatki(akapity: list[str]) -> tuple[Counter, dict]:
    """Pierwsze dwa słowa zdań jako jeden „rdzeń”, żeby log-odds wskazał powtarzane otwarcia (§7)."""
    licz: Counter = Counter()
    formy: dict[str, Counter] = {}
    for akapit in akapity:
        for z in zdania(akapit):
            s = [t.lower() for t in slowa(z)[:2]]
            if len(s) == 2 and not any(t[0].isdigit() for t in s):
                klucz = " ".join(_rdzen(t) for t in s)
                licz[klucz] += 1
                formy.setdefault(klucz, Counter())[" ".join(s)] += 1
    return licz, formy


def _pliki(sciezki: list[Path]) -> list[Path]:
    wynik = []
    for p in sciezki:
        if p.is_dir():
            wynik += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in ROZSZERZENIA)
        else:
            wynik.append(p)
    return wynik


def analizuj(teksty: list[Path], probka: list[Path], linie: bool | None = None) -> dict:
    pliki = _pliki(probka)
    akapity_probki = [a for p in pliki for a in wczytaj_akapity(p, linie=linie)]
    tekst_probki = "\n".join(akapity_probki)
    kawalki_probki = kawalki(tekst_probki)
    slowa_probki = liczniki(tekst_probki)
    poczatki_probki = _poczatki(akapity_probki)
    wynik = {
        "probka": {"pliki": len(pliki), "slowa": sum(slowa_probki[0].values()),
                   "ncd_wewnatrz": _ncd_wewnetrzne(kawalki_probki)},
        "teksty": [],
    }
    for sciezka in teksty:
        akapity = wczytaj_akapity(sciezka, linie=linie)
        tekst = "\n".join(akapity)
        slowa_tekstu = liczniki(tekst)
        wynik["teksty"].append({
            "plik": Path(sciezka).name,
            "slowa": sum(slowa_tekstu[0].values()),
            "ncd": _ncd_srednie(kawalki(tekst), kawalki_probki),
            "nadmiar": log_odds(slowa_tekstu, slowa_probki),
            "brak": log_odds(slowa_probki, slowa_tekstu, ile=10),
            "poczatki": log_odds(_poczatki(akapity), poczatki_probki, min_a=2, min_razem=3, ile=5),
        })
    return wynik


def _tematy_tekstu(tekst: str) -> Counter:
    return Counter(s.lower() for s in slowa(re.sub(r"https?://\S+", " ", tekst))
                   if len(s) >= 3 and not s[0].isdigit() and s.lower() not in _BEZ_TEMATU)


def analizuj_serie(sciezki: list[Path], linie: bool | None = None) -> dict:
    """Jak bardzo teksty jednej serii są do siebie podobne (§7, §12).

    Modele mają duży zasób słów, ale w wielu tekstach wracają do tych samych słów i otwarć
    (Matthews i Hamilton, 2026). Liczy wspólne słownictwo par tekstów (Jaccard na rdzeniach),
    udział 1% najczęstszych rdzeni w słowach treściowych, słowa obecne w co najmniej połowie
    tekstów i otwarcia zdań powtarzane w wielu tekstach.
    """
    pliki = _pliki(sciezki)
    zestawy, razem, formy, otwarcia = [], Counter(), {}, Counter()
    for p in pliki:
        akapity = wczytaj_akapity(p, linie=linie)
        slowa_tekstu = _tematy_tekstu("\n".join(akapity))
        rdzenie = Counter()
        for s, n in slowa_tekstu.items():
            rdzenie[_rdzen(s)] += n
            formy.setdefault(_rdzen(s), Counter())[s] += n
        zestawy.append(set(rdzenie))
        razem += rdzenie
        otwarcia.update({" ".join(t.lower() for t in slowa(z)[:2])
                         for a in akapity for z in zdania(a) if len(slowa(z)) >= 2})
    n = len(pliki)
    pary = [len(a & b) / len(a | b) for a, b in combinations(zestawy[:50], 2) if a | b]
    gora = max(1, round(0.01 * len(razem)))
    w_tekstach = Counter(r for z in zestawy for r in z)
    prog = max(2, math.ceil(n / 2))
    return {
        "teksty": n,
        "jaccard_srednio": round(statistics.mean(pary), 3) if pary else None,
        "skupienie_1proc": round(100 * sum(v for _, v in razem.most_common(gora)) / sum(razem.values()), 1)
        if razem else None,
        "slowa_w_polowie_tekstow": [
            {"slowo": formy[r].most_common(1)[0][0], "tekstow": k}
            for r, k in w_tekstach.most_common() if n >= 3 and k >= prog
        ][:15],
        "wspolne_otwarcia": [{"otwarcie": o, "tekstow": k} for o, k in otwarcia.most_common(5) if k >= 2],
    }


def raport_serii(w: dict) -> str:
    linie = [
        f"Seria: {w['teksty']} tekstów",
        f"  wspólne słownictwo par tekstów (Jaccard na rdzeniach): {_liczba(w['jaccard_srednio'])}",
        f"  słowa treściowe z 1% najczęstszych rdzeni: {_liczba(w['skupienie_1proc'])}%",
        "  słowa w co najmniej połowie tekstów: "
        + ("; ".join(f"{x['slowo']} ({x['tekstow']})" for x in w["slowa_w_polowie_tekstow"]) or "brak"),
        "  otwarcia zdań w wielu tekstach (§7): "
        + ("; ".join(f"{x['otwarcie']} ({x['tekstow']})" for x in w["wspolne_otwarcia"]) or "brak"),
        "",
        "Porównuj z serią tekstów tego samego gatunku napisaną przez ludzi. Słowa tematu serii zostają.",
    ]
    return "\n".join(linie)


def _liczba(x) -> str:
    return "brak" if x is None else str(x).replace(".", ",")


def _lista(pozycje: list[dict], klucz_autora: str = "u_autora_na_1000_slow") -> str:
    return "; ".join(f"{p['slowo']} (z {_liczba(p['z'])}, {_liczba(p['na_1000_slow'])} wobec "
                     f"{_liczba(p[klucz_autora])} na 1000 słów)" for p in pozycje) or "brak"


def raport(w: dict) -> str:
    pr = w["probka"]
    linie = [f"Próbka autora: {pr['pliki']} plików, {pr['slowa']} słów; NCD między jej częściami: "
             f"{_liczba(pr['ncd_wewnatrz'])}"]
    if pr["slowa"] < 2000:
        linie.append("  Próbka ma mniej niż 2000 słów, więc wyniki są mało pewne.")
    for t in w["teksty"]:
        brak = "; ".join(f"{p['slowo']} (z {_liczba(p['z'])})" for p in t["brak"]) or "brak"
        linie += [
            "",
            f"{t['plik']}: {t['slowa']} słów",
            f"  NCD do próbki: {_liczba(t['ncd'])} (niżej = bliżej stylu i tematu autora)",
            f"  słowa częstsze niż u autora: {_lista(t['nadmiar'])}",
            f"  otwarcia zdań częstsze niż u autora (§7): {_lista(t['poczatki'])}",
            f"  słowa autora, których tu brak: {brak}",
        ]
    linie += ["", "Temat zmienia oba wyniki tak samo jak styl: słowa tematu i terminy (§30) zostają. "
                  "Porównuj wersje tego samego tekstu z tą samą próbką."]
    return "\n".join(linie)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("teksty", nargs="*", type=Path)
    parser.add_argument("--probka", action="append", type=Path, default=[],
                        help="plik albo katalog autora; można podać kilka razy")
    parser.add_argument("--seria", action="append", type=Path, default=[],
                        help="pliki albo katalog z serią tekstów do porównania między sobą")
    parser.add_argument("--json", action="store_true", help="wynik jako JSON")
    parser.add_argument("--linie", action="store_true", help="każda linia to osobny akapit")
    args = parser.parse_args()
    brak = [str(p) for p in args.teksty + args.probka + args.seria if not p.exists()]
    if brak:
        parser.error("nie ma takiego pliku ani katalogu: " + ", ".join(brak))
    linie = True if args.linie else None
    if args.seria:
        if args.teksty or args.probka:
            parser.error("--seria działa osobno, bez --probka i bez tekstów")
        seria = analizuj_serie(args.seria, linie=linie)
        if seria["teksty"] < 2:
            parser.error("seria potrzebuje co najmniej dwóch plików")
        print(json.dumps(seria, ensure_ascii=False, indent=2) if args.json else raport_serii(seria))
        return 0
    if not args.probka or not args.teksty:
        parser.error("podaj --probka i co najmniej jeden tekst albo --seria")
    wynik = analizuj(args.teksty, args.probka, linie=linie)
    if not wynik["probka"]["slowa"]:
        print("Nie znaleziono prozy w próbce autora.", file=sys.stderr)
        return 1
    print(json.dumps(wynik, ensure_ascii=False, indent=2) if args.json else raport(wynik))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
