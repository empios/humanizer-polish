#!/usr/bin/env python3
"""Miary rytmu i frazy z list humanizer-polish dla polskiego tekstu.

Użycie: python3 scripts/metryki_pl.py PLIK [--json] [--linie]
PLIK: .txt, .md albo .docx. Wynik to wskazówka dla redaktora, nie wykrywacz AI.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import zlib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tekst_pl import slowa, wczytaj_akapity, zdania  # noqa: E402

# Frazy według numerów wzorców w SKILL.md. Wyrażenia działają na pojedynczym zdaniu,
# więc ^ oznacza początek zdania.
FRAZY: dict[int, tuple[str, list[str]]] = {
    1: ("Nie X, lecz Y", [
        r"\bnie\s+(?:tylko|jedynie|wyłącznie)\b[^.!?]{0,120}?,\s*(?:lecz|ale)\b",
        r"\bnie chodzi\s+(?:\w+\s+){0,3}?o\b[^.!?]{0,120}?,\s*(?:lecz|ale)\b",
        r"\bnie oznacza to(?:\s+jednak)?,?\s+że\b",
        r"^to nie\s+\w+[^.!?]{0,60},\s*to\b",
        r"\bcoś więcej niż\b",
        r"\bz jednej strony\b",
        r"\bnie jest to\b[^.!?]{3,80}?,\s*(?:lecz|ale)\b",
    ]),
    2: ("Puenty i dramatyczne równoważniki", [
        r"\bto zmienia wszystko\b", r"\bwniosek jest (?:prosty|jasny|oczywisty)\b",
        r"\bwłaśnie o to chodzi\b", r"\bta różnica ma znaczenie\b",
        r"\bdobitnie (?:pokazuje|świadczy)\b", r"\bpokazuje to,? jak (?:ważn|istotn)\w*",
        r"\bw praktyce oznacza to\b", r"^już z \w+ wynika\b",
    ]),
    3: ("Pozorna głębia", [
        r"\bw istocie\b", r"\bu podstaw\w*(?:\s+\w+)?\s+leży\b", r"\bsedn\w+ (?:problemu|sprawy)\b",
        r"\bprawdziwe pytanie brzmi\b", r"\btak naprawdę liczy się\b", r"\bfundamentaln\w+ kwesti\w+",
        r"\bw gruncie rzeczy\b", r"\bbezpieczn\w+ przysta\w+", r"\bcyfrow\w+ amnezj\w+",
        r"\bbibliotek\w+ aleksandryjsk\w+", r"\bpaliw\w* dla (?:algorytm|model|sztuczn|ai\b)\w*",
        r"\bgdzie\s[^,.;]{1,40}\sspotyka\w*\s+się\s+z\b",
        r"\bprzestrze\w+\s+(?:do|dla)\s+(?:rozm\w+|dialog\w*|dyskusj\w+|wymian\w+|refleksj\w+|współprac\w+)",
    ]),
    4: ("Zapowiedź zamiast treści", [
        r"\b(?:warto|należy)\s+(?:(?:również|także|przy tym|jednak)\s+)?(?:wskazać|zauważyć|podkreślić|"
        r"odnotować|zaznaczyć|nadmienić|przypomnieć|zwrócić uwagę)\b",
        r"\bnie sposób nie (?:zauważyć|wspomnieć)\b", r"\bna uwagę zasługuje\b", r"\bw tym kontekście\b",
        r"\bprzyjrzyjmy się\b", r"^spójrzmy\b", r"\bponiżej przedstawiono\b", r"^zacznijmy od\b",
    ]),
    5: ("Polemika z nikim", [
        r"\bmożna by (?:sądzić|pomyśleć|uznać)\b", r"\bkuszące (?:byłoby|jest)\b",
        r"\bnie zrozummy się źle\b", r"\bżeby było jasne\b", r"\bktoś mógłby (?:zarzucić|powiedzieć)\b",
        r"\bnie twierdzę, że\b", r"\bnie chodzi (?:tu )?o to, by\b",
    ]),
    6: ("Wymuszone trójki", [
        r"\bod\s[^,.;]{1,40},\s*(?:przez|poprzez)\s[^,.;]{1,40},?\s*(?:aż\s+)?po\b",
    ]),
    9: ("Piętrowe asekuracje", [
        r"\bmoże potencjalnie\b", r"\bpotencjalnie mógłby\w*", r"\bw pewnym (?:stopniu|sensie)\b",
        r"\bdo pewnego stopnia\b", r"\bniejako\b", r"\bponiekąd\b", r"\bmożna by przypuszczać\b",
        r"\bnie jest wykluczone\b", r"\bwydaje się, że prawdopodobnie\b",
    ]),
    11: ("Rzeczowniki zamiast czasowników", [
        r"\bdokon\w*\s+(?:analizy|zmian\w*|weryfikacji|oceny|wyboru|podziału|przeglądu|ustalenia|"
        r"rozliczenia|pomiaru|naprawy|płatności|zakupu|kontroli)\b",
        r"\bprzeprowadz\w*\s+(?:weryfikacj\w*|ocen\w*|analiz\w*|kontrol\w*|badani\w*)\b",
        r"\bsprawow\w*\s+(?:kontrol\w*|nadz[oó]r\w*)\b", r"\budziel\w*\s+odpowiedzi\b",
        r"\bw zakresie dotyczącym\b", r"\bw chwili obecnej\b",
        r"\bw celu (?:zapewnienia|realizacji|dokonania|przeprowadzenia)\b",
        r"\bma(?:ją)? miejsce\b", r"\bnastępuje (?:wzrost|spadek)\b", r"\bpodj\w+ działa\w*",
    ]),
    12: ("Słowa nadużywane przez modele", [
        r"\bkluczow\w*", r"\bkompleksow\w*", r"\bholistyczn\w*", r"\bwieloaspektow\w*",
        r"\binnowacyjn\w*", r"\bfundamentaln\w*", r"\bnieocenion\w*", r"\bbezprecedensow\w*",
        r"\bszeroko pojęt\w*", r"\bw dzisiejszych czasach\b", r"\bw obliczu\b", r"\bkrajobraz\w*",
        r"\bekosystem\w*", r"\bsynergi\w*", r"\brzuca\w* światło\b", r"\bwpisuj\w* się w\b",
        r"\botwiera\w* drogę\b", r"\bdynamiczn\w*",
    ]),
    13: ("Nadawanie wagi", [
        r"\b(?:ma|mają|miał\w*)\s+(?:bardzo\s+)?(?:istotne|kluczowe|szczególne|duże|ogromne|zasadnicze)"
        r"\s+znaczenie\b",
        r"\b(?:istotne|kluczowe|szczególne|duże|zasadnicze) znaczenie ma(?:ją)?\b",
        r"\b(?:odgrywa|odgrywają|odegrał\w*|pełni|pełnią)\s+(?:bardzo\s+)?(?:istotn|kluczow|ważn|"
        r"szczególn|znacząc|zasadnicz)\w*\s+(?:rolę|funkcję)\b",
        r"\bstanowi\w*\s+jed\w+ z (?:kluczowych|najważniejszych|podstawowych)\b",
        r"\bjedną z najważniejszych\b", r"\b(?:nie sposób|trudno) przecenić\b",
        r"\bw znacznym stopniu\b", r"\bzyskuj\w* na znaczeniu\b", r"\bkamie\w* milow\w*",
        r"\bwyznacza\w* nowy kierunek\b",
        r"\b(?:jest|są|był\w*|stanowi\w*)\s+świadectw\w*",
        # Dublety synonimów z kancelaryjnych formułek (lista z humanize-pl).
        r"\b(?:konieczn\w+ i niezbędn|jasn\w+ i oczywist|całkowit\w+ i zupełn|kompleksow\w+ i wyczerpując|"
        r"kluczow\w+ i zasadnicz)\w*",
    ]),
    14: ("Zbędne wartościowanie i banalne otwarcia", [
        r"\bw dobie\b", r"\bod zarania dziejów\b", r"\bwspółczesny świat\b",
        r"\bnie ulega wątpliwości\b", r"\bjak powszechnie wiadomo\b", r"\bunikatow\w*",
        r"\bogromn\w+ potencja\w*", r"\bniezwykle (?:ciekaw|cenn|ważn|istotn)\w*", r"\bimponując\w*",
        r"\bcenn\w+ (?:zbi\w+|źród\w+|materia\w+|wkład\w*)",
    ]),
    15: ("Mgliste powiązanie", [
        r"\bw kontekście\b", r"\bw odniesieniu do\b", r"\bw nawiązaniu do\b", r"\bw powiązaniu z\b",
        r"\bpowiązan\w+ z\b",
    ]),
    16: ("Imiesłowowe doczepki", [
        r",\s*(?:podkreślając|ukazując|odzwierciedlając|wpisując się|przyczyniając się|uwypuklając|"
        r"akcentując)\b",
        r",\s*co (?:świadczy|wskazuje|czyni|stanowi dowód|potwierdza|podkreśla|pokazuje)\b",
    ]),
    17: ("Pożyczony autorytet i puste przypisy", [
        r"\b(?:liczne |najnowsze |dotychczasowe )?badania (?:pokazują|wskazują|dowodzą|wykazują)\b",
        r"\beksperci (?:wskazują|podkreślają|zauważają)\b",
        r"\bw literaturze (?:podkreśla|wskazuje|zauważa) się\b", r"\bpowszechnie przyjmuje się\b",
        r"\bjak (?:zauważają|wskazują|podkreślają) (?:naukowcy|badacze|eksperci)\b", r"utm_source=",
    ]),
    18: ("Kalki z angielskiego", [
        r"\bw oparciu o\b", r"\badres\w+ (?:problem\w*|wyzwani\w*|kwesti\w*|potrzeb\w*)",
        r"\bzbi\w+ złot\w+", r"\bdedykowan\w*", r"\bimplement\w*", r"\baplik\w+ (?:na|o)\b",
        r"\bfinalnie\b", r"\bbazuj\w*\s+na\b", r"\brekomend\w*", r"\brobi\w* różnicę\b",
        r"\bna koniec dnia\b", r"\bpozostaje do zobaczenia\b", r"\bbycie\b", r"\bkluczow\w+ gracz\w*",
    ]),
    21: ("Formułki czatu i zastrzeżenia o wiedzy", [
        r"\boto (?:poprawiona|zredagowana|przeredagowana|zaktualizowana) wersja\b",
        r"\bmam nadzieję, że (?:to|ta|te) (?:pomoże|pomogą|okaże)", r"\bchętnie pomogę\b",
        r"\bdaj(?:cie)? znać\b", r"\bświetne pytanie\b", r"\bjako model językowy\b",
        r"\bwedług mojej wiedzy\b", r"\bnie mam dostępu do\b",
        r"^zgodnie z (?:twoją |twoim )?(?:prośbą|poleceniem)\b", r"\bunsupported markdown\b",
        r"\[(?:imię|nazwisko|wstaw|tytuł)[^\]]{0,40}\]",
    ]),
    22: ("Tekst o sobie samym", [
        r"\bw niniejsz\w+ (?:artykule|pracy|rozdziale|opracowaniu)\b",
        r"\bjak (?:wspomniano|wskazano|zaznaczono) (?:powyżej|wcześniej)\b",
        r"\bjak zostanie (?:pokazane|wykazane|omówione)\b",
        r"\bw dalszej części (?:pracy|artykułu|rozdziału)\b", r"\bponiżej omówiono\b",
        r"\bprzedmiotow\w+", r"\bpowyższ\w+", r"\bniniejsz\w+",
    ]),
    23: ("Podsumowanie po każdej sekcji", [
        r"^(?:podsumowując|reasumując|konkludując|jak widać)\b", r"\bwszystko to pokazuje\b",
        r"\bz powyższego wynika\b",
    ]),
    25: ("Ogólnik zamiast faktu", [r"\bz polskiej perspektywy\b"]),
}

LACZNIKI = [
    "więc", "zatem", "tym samym", "w konsekwencji", "co za tym idzie", "ponadto", "co więcej",
    "dodatkowo", "jednocześnie", "przy czym", "natomiast", "jednak", "również", "także", "a także",
    "oraz", "dlatego", "w rezultacie", "w efekcie", "z kolei", "tymczasem", "zaś", "mianowicie",
    # W pomiarze humanize-pl na tekstach prawniczych modele częściej piszą „ponieważ” niż „gdyż”.
    "ponieważ", "gdyż", "bowiem",
]

FUNKCYJNE = set("""
w we z ze na do od o po przez dla przy pod nad za przed między bez u ku według wobec wśród mimo
oprócz poza obok około dzięki zamiast i oraz a ale lecz jednak lub albo czy ani że żeby aby by gdy
kiedy jeśli jeżeli ponieważ bo więc zatem choć chociaż gdyż jak niż natomiast także również też zaś
czyli mianowicie ponadto dlatego toteż jednocześnie tymczasem nie się to już jeszcze tylko nawet
właśnie chyba
""".split())

# Zaimki i czasowniki posiłkowe: nie niosą tematu, więc spójność zdań (§23, §24) je pomija.
_BEZ_TEMATU = FUNKCYJNE | set("""
ten ta te tego tej tym tych temu tą tę który która które którego której których którym którzy
on ona ono oni one jego jej ich go mu im nim niej nich jest są był była było były być będzie
będą może mogą mieć ma mają można należy jako tak także bardzo
""".split())

# Rzeczowniki odczasownikowe i na -ość z końcówkami przypadków (§11). Bez lematyzatora to przybliżenie:
# łapie też „zadania”, a gubi rzadsze formy.
_RZECZOWNIK_ODCZASOWNIKOWY = re.compile(
    r"^\w{3,}(?:[aeę]ni(?:e|a|u|em|om|ami|ach)|[ęy]ci(?:e|a|u|em)|oś(?:ć|ci|cią|ciach|ciami|ciom)|"
    r"cj(?:a|i|ę|ą|e|om|ami|ach))$"
)

# Okolicznik na początku zdania, po którym polszczyzna nie stawia przecinka (§20). Przecinek
# przed zdaniem podrzędnym, imiesłowem albo wtrąceniem jest poprawny, więc wynik jest do sprawdzenia.
# Przykłady błędu podaje Mazur (2024), zob. references/zrodla.md.
_PRZECINEK_PO_OKOLICZNIKU = re.compile(
    r"^(?:w kontekście|w przypadku|w obliczu|w ramach|w dobie|w świetle|w dzisiejszych czasach|"
    r"w ostatnich latach|w trakcie|w wyniku|na podstawie|z perspektywy|przez|poprzez|dzięki|podczas|"
    r"obecnie|współcześnie|dzisiaj|dziś)\b[^,]{0,90},\s+"
    r"(?!(?:(?:w|na|o|z|do|po|dla|od|przy)\s+)?(?:któr\w*|gdy|kiedy|że|żeby|aby|jeśli|jeżeli|gdzie|co|"
    r"jak|czy|a|ale|lecz|bo|ponieważ|gdyż|więc|dlatego|choć|chociaż|by|i|oraz|lub|albo|ani|zwłaszcza|"
    r"szczególnie|czyli|np|tj|\w+ąc)\b)",
    re.IGNORECASE,
)

# Znaki niewidoczne w druku: spacje o zerowej szerokości, łącznik słów, BOM, miękki dywiz (§20).
_NIEWIDOCZNE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
# Słowo z literami łacińskimi i cyrylicą naraz, np. „mоdel” z cyrylickim „о” (§20).
_CYRYLICA_W_SLOWIE = re.compile(r"\b(?=\w*[a-zA-Ząćęłńóśźż])(?=\w*[\u0400-\u04ff])\w+\b")

_SPOJNIK_TROJKI = re.compile(r"\s(?:oraz|a także|i)\s")
_PODRZEDNE = re.compile(
    r"^(?:któr\w*|że|żeby|aby|by|gdy|gdyż|kiedy|jeśli|jeżeli|bo|ponieważ|choć|chociaż|"
    r"co|gdzie|jak|czy|a|ale|lecz)\b",
    re.IGNORECASE,
)


def cv(wartosci: list[float]) -> float | None:
    if len(wartosci) < 2 or statistics.mean(wartosci) == 0:
        return None
    return statistics.stdev(wartosci) / statistics.mean(wartosci)


def mattr(tokeny: list[str], okno: int) -> float | None:
    """Średni udział różnych tokenów w przesuwanym oknie (moving-average TTR)."""
    if len(tokeny) < okno:
        return len(set(tokeny)) / len(tokeny) if tokeny else None
    licznik = Counter(tokeny[:okno])
    suma = len(licznik)
    for i in range(okno, len(tokeny)):
        licznik[tokeny[i]] += 1
        stary = tokeny[i - okno]
        licznik[stary] -= 1
        if licznik[stary] == 0:
            del licznik[stary]
        suma += len(licznik)
    return suma / (len(tokeny) - okno + 1) / okno


def zmiennosc_lokalna(dlugosci: list[int]) -> float | None:
    """Średnia różnica długości kolejnych zdań podzielona przez średnią długość zdania."""
    if len(dlugosci) < 2 or statistics.mean(dlugosci) == 0:
        return None
    roznice = [abs(b - a) for a, b in zip(dlugosci, dlugosci[1:])]
    return statistics.mean(roznice) / statistics.mean(dlugosci)


def kompresja(tekst: str, okno: int = 2000) -> float | None:
    """Ile razy zlib zmniejsza tekst, średnio w oknach po `okno` znaków.

    Wyższy wynik znaczy więcej powtórzeń słów i konstrukcji. Wynik rośnie z długością okna,
    więc krótszy tekst liczy się w całości i porównuje się tylko teksty podobnej długości.
    """
    if not tekst:
        return None
    okna = [tekst[i:i + okno] for i in range(0, len(tekst) - okno + 1, okno)] or [tekst]
    ilorazy = [len(o.encode()) / len(zlib.compress(o.encode(), 9)) for o in okna]
    return statistics.mean(ilorazy)


def trojki(zdanie: str) -> list[str]:
    """Trzy krótkie, zrównoważone człony: „A, B i C” (stosunek długości członów ≤ 1,6)."""
    wynik = []
    for klauzula in re.split(r"[;:()]", zdanie):
        czesci = [c.strip() for c in re.split(r",(?!\d)", klauzula)]  # nie dziel „0,215”
        for i in range(1, len(czesci)):
            m = _SPOJNIK_TROJKI.search(f" {czesci[i]} ")
            if not m:
                continue
            ostatni = f" {czesci[i]} "
            b, c = ostatni[:m.start()].strip(), ostatni[m.end():].strip()
            a = czesci[i - 1]
            dlugosci = [len(slowa(x)) for x in (a, b, c)]
            if min(dlugosci) == 0 or max(dlugosci) > 5:
                continue
            if any(_PODRZEDNE.match(x) or not re.search(r"[^\W\d_]", x) for x in (a, b, c)):
                continue
            if max(dlugosci) / min(dlugosci) <= 1.6:
                wynik.append(f"{a}, {b}{m.group(0).rstrip()} {c}")
    return wynik


# Szkielet zdania (§10, §11, §16): słowo funkcyjne zostaje, inne dostaje klasę po końcówce.
# Bez tagera to przybliżenie („zmiana” bywa przymiotnikiem, „myśli” czasownikiem), ale błąd jest
# taki sam w każdym tekście, więc porównanie tekstów tego samego gatunku ma sens (Shaib i in., 2024).
_IMIESLOW = re.compile(r"^\w{2,}ąc(?:y|a|e|ych|ym|ymi|ej|ego|emu|ą)?$")
_CZASOWNIK = re.compile(r"^\w{2,}(?:ł|ła|ło|li|ły|łem|łam|liśmy|łyśmy|ać|ić|eć|yć|uje|ują|uję|ujemy|ujesz|ujecie)$")
_PRZYMIOTNIK = re.compile(r"^\w{2,}(?:[^aeiouyąęó\W]n|ow|sk|ck)(?:y|a|e|i|ych|ym|ymi|ej|ego|emu|ą)$")
_TOKEN_SZKIELETU = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*|\d+(?:[.,]\d+)*|,")


def klasa(slowo: str) -> str:
    """Klasa słowa w szkielecie: samo słowo funkcyjne albo NUM, IMIES, NABS, CZAS, PRZ, X."""
    s = slowo.lower()
    if s[0].isdigit():
        return "NUM"
    if s in FUNKCYJNE or s == ",":
        return s
    if _IMIESLOW.match(s):
        return "IMIES"
    if len(s) >= 7 and _RZECZOWNIK_ODCZASOWNIKOWY.match(s):
        return "NABS"
    if _CZASOWNIK.match(s):
        return "CZAS"
    if len(s) >= 5 and _PRZYMIOTNIK.match(s):
        return "PRZ"
    return "X"


def szkielet(zdanie: str) -> list[str]:
    return [klasa(t) for t in _TOKEN_SZKIELETU.findall(re.sub(r"https?://\S+", " ", zdanie))]


def szkielety(zdania_: list[str], liczba_slow: int) -> dict:
    """Jak często zdania mają ten sam szkielet początku i doczepkę „, imiesłów” (§16)."""
    wszystkie = [szkielet(z) for z in zdania_]
    poczatki = [" ".join(s[:3]) for s in wszystkie if len(s) >= 3]
    licznik = Counter(poczatki)
    powtorzone = sum(v for v in licznik.values() if v >= 2)
    doczepki = sum(1 for s in wszystkie for a, b in zip(s, s[1:]) if a == "," and b == "IMIES")
    return {
        "powtorzone_poczatki_proc": _proc(powtorzone, len(poczatki)),
        "przyklady": [f"{k} ({v})" for k, v in licznik.most_common(3) if v >= 2],
        "imieslow_po_przecinku_na_1000_slow": round(1000 * doczepki / max(liczba_slow, 1), 1),
        "kompresja": _r(kompresja(" . ".join(" ".join(s) for s in wszystkie if s))),
    }


def _rdzen(slowo: str) -> str:
    """Pierwsze 6 liter: bez lematyzatora tak łączymy odmiany („znaczenie”, „znaczenia”)."""
    return slowo.lower()[:6]


def powtorzenia(zdania_: list[str], n: int = 4) -> dict:
    """Ciągi n rdzeni słów, które wracają w tekście (§7, §12, §13).

    Pomija adresy, ciągi z liczbami, bo daty i kwoty powtarza się celowo (§27), oraz ciągi z mniej
    niż dwoma słowami treściowymi.
    """
    licznik: Counter = Counter()
    forma: dict[tuple, str] = {}
    for z in zdania_:
        tokeny = slowa(re.sub(r"https?://\S+|\bwww\.\S+", " ", z))
        for i in range(len(tokeny) - n + 1):
            okno = tokeny[i:i + n]
            if any(re.search(r"\d", t) for t in okno):
                continue
            if sum(t.lower() not in FUNKCYJNE for t in okno) < 2:
                continue
            klucz = tuple(_rdzen(t) for t in okno)
            licznik[klucz] += 1
            forma.setdefault(klucz, " ".join(t.lower() for t in okno))
    wszystkie = sum(licznik.values())
    powtorzone = {k: v for k, v in licznik.items() if v >= 2}
    return {
        "powtorzone_4gramy_proc": _proc(sum(powtorzone.values()), wszystkie),
        "przyklady": [forma[k] for k, _ in Counter(powtorzone).most_common(5)],
    }


def _tematy(zdanie: str) -> set[str]:
    return {_rdzen(t) for t in slowa(zdanie)
            if len(t) >= 3 and not t[0].isdigit() and t.lower() not in _BEZ_TEMATU}


def spojnosc(zdania_: list[str], prog: float = 0.5) -> dict:
    """Wspólne rdzenie słów treściowych w kolejnych zdaniach (miara Jaccarda).

    Średnia bliska zera znaczy skoki tematu (§24). „Echo” to zdanie, które powtarza treść
    wcześniejszego, niesąsiedniego zdania (podsumowanie z §23 albo puenta z §2).
    """
    tematy = [_tematy(z) for z in zdania_]
    pary = [len(a & b) / len(a | b) for a, b in zip(tematy, tematy[1:]) if a and b]
    echo = 0
    for i, t in enumerate(tematy):
        if len(t) < 4:
            continue
        if any(len(t & u) / len(t | u) >= prog for u in tematy[:max(0, i - 1)] if u):
            echo += 1
    return {"srednia": _r(statistics.mean(pary)) if pary else None, "cv": _r(cv(pary)), "echo": echo}


_SAMOGLOSKI = set("aąeęioóuy")


def sylaby(slowo: str) -> int:
    """Sylaby polskiego słowa jako samogłoski; „i” przed samogłoską tylko zmiękcza („nie”, „się”)."""
    s = slowo.lower()
    return sum(1 for i, z in enumerate(s)
               if z in _SAMOGLOSKI and not (z == "i" and i + 1 < len(s) and s[i + 1] in _SAMOGLOSKI))


def fog_pl(zdania_: list[str]) -> float | None:
    """FOG-PL (wersja Jasnopisu): 0,4 x (słowa na zdanie + odsetek słów od 4 sylab).

    Mówi, ile lat nauki potrzeba, żeby tekst zrozumieć, a nie kto go napisał. Kod za humanize-pl.
    """
    tokeny = [[t for t in slowa(z) if not t[0].isdigit()] for z in zdania_]
    tokeny = [t for t in tokeny if t]
    wszystkie = [t for z in tokeny for t in z]
    if not wszystkie:
        return None
    trudne = sum(sylaby(t) >= 4 for t in wszystkie)
    return round(0.4 * (len(wszystkie) / len(tokeny) + 100 * trudne / len(wszystkie)), 1)


def skupienie(tokeny: list[str], ile: int = 10) -> float | None:
    """Odsetek słów treściowych z `ile` najczęstszych rdzeni (§12).

    Modele mają duży zasób słów, ale wracają do kilku ulubionych (Matthews i Hamilton, 2026).
    """
    tematy = [_rdzen(t) for t in tokeny if len(t) >= 3 and not t[0].isdigit() and t not in _BEZ_TEMATU]
    if not tematy:
        return None
    return _proc(sum(v for _, v in Counter(tematy).most_common(ile)), len(tematy))


def yule_k(tokeny: list[str]) -> float | None:
    """Yule's K: im wyższy, tym bardziej tekst krąży wokół tych samych słów (§12)."""
    if not tokeny:
        return None
    n = len(tokeny)
    widma = Counter(Counter(tokeny).values())
    return 1e4 * (sum(m * m * v for m, v in widma.items()) - n) / (n * n)


def _kropki_dziesietne(tekst: str) -> int:
    """Liczby z kropką dziesiętną; pomija numery sekcji, tabel i wzorów oraz DOI."""
    n = 0
    for m in re.finditer(r"(?<![\d.§])\b\d+\.\d+\b(?![.\d/])", tekst):
        przed = tekst[max(0, m.start() - 20):m.start()].lower()
        if re.search(r"(?:sekcj|rozdzia|punkt|tabel|rys|ryc|wz[oó]r|wersj|doi|§)\S*\s*$", przed):
            continue
        n += 1
    return n


def zmierz(akapity: list[str]) -> dict:
    zd_akapitow = [zdania(a) for a in akapity]
    wszystkie = [z for zs in zd_akapitow for z in zs]
    dl_zdan = [len(slowa(z)) for z in wszystkie]
    tokeny = [s.lower() for z in wszystkie for s in slowa(z)]
    liczba_slow = len(tokeny) or 1

    poczatki = [(slowa(z) or [""])[0].lower() for z in wszystkie]
    serie, i = [], 0
    while i < len(poczatki):
        j = i
        while j + 1 < len(poczatki) and poczatki[j + 1] == poczatki[i] and poczatki[i]:
            j += 1
        if j - i + 1 >= 3:
            serie.append({"slowo": poczatki[i], "zdan": j - i + 1})
        i = j + 1

    tekst_maly = " ".join(wszystkie).lower()
    laczniki = {}
    for lacznik in LACZNIKI:
        n = len(re.findall(rf"(?<!\w){re.escape(lacznik)}(?!\w)", tekst_maly))
        if lacznik == "także":
            n -= len(re.findall(r"(?<!\w)a także(?!\w)", tekst_maly))
        if n:
            laczniki[lacznik] = n
    na_poczatku = sum(1 for z in wszystkie
                      if any(z.lower().startswith((lacznik + " ", lacznik + ",")) for lacznik in LACZNIKI))

    # Zwrot w cudzysłowie tekst omawia, a nie stosuje („Kiedy nie działać” w SKILL.md).
    bez_cytatow = [re.sub(r"„[^”]*”|\"[^\"]*\"", "„…”", z) for z in wszystkie]
    bez_cytatow = [re.sub(r"(?i)\bsłowa kluczowe\b", "", z) for z in bez_cytatow]
    frazy = {}
    for nr, (nazwa, wzory) in FRAZY.items():
        trafienia = []
        for z in bez_cytatow:
            for wzor in wzory:
                for m in re.finditer(wzor, z, re.IGNORECASE):
                    trafienia.append(m.group(0))
        if trafienia:
            frazy[nr] = {"nazwa": nazwa, "liczba": len(trafienia),
                         "na_1000_slow": round(1000 * len(trafienia) / liczba_slow, 1),
                         "przyklady": [k for k, _ in Counter(t.lower() for t in trafienia).most_common(5)]}

    znalezione_trojki = [t for z in wszystkie for t in trojki(z)]
    caly = "\n".join(akapity)
    typografia = {
        "pauza (—)": caly.count("—"),
        "podwójny łącznik (--)": len(re.findall(r"\s--\s", caly)),
        "półpauza (–)": caly.count("–"),
        "łącznik ze spacjami ( - ), czyli myślnik": len(re.findall(r"\s-\s", caly)),
        "cudzysłów prosty lub angielski": len(re.findall(r"[\"“]", caly)),
        "kropka dziesiętna (do sprawdzenia)": _kropki_dziesietne(caly),
        "przecinek przed i/oraz/lub/albo (do sprawdzenia)": len(re.findall(r",\s(?:i|oraz|lub|albo)\s", caly)),
        "podwójna spacja": len(re.findall(r"\S  +\S", caly)),
        "przecinek po okoliczniku na początku zdania (do sprawdzenia)":
            sum(1 for z in wszystkie if _PRZECINEK_PO_OKOLICZNIKU.match(z)),
        "cudzysłów po „tzw.”": len(re.findall(r"\btzw\.\s*[„\"“]", caly)),
        "znaki niewidoczne (zerowa szerokość, miękki dywiz)": len(_NIEWIDOCZNE.findall(caly)),
        "cyrylica w słowie łacińskim": len(_CYRYLICA_W_SLOWIE.findall(caly)),
    }

    dl_akap_zd = [len(zs) for zs in zd_akapitow]
    dl_akap_sl = [sum(len(slowa(z)) for z in zs) for zs in zd_akapitow]
    tokeny_funkcyjne = [t for t in tokeny if t in FUNKCYJNE]
    slowa_liter = [t for t in tokeny if not t[0].isdigit()]
    przecinki = [z.count(",") for z in bez_cytatow]
    odczasownikowe = sum(1 for t in tokeny if len(t) >= 7 and _RZECZOWNIK_ODCZASOWNIKOWY.match(t))
    return {
        "akapity": len(akapity),
        "zdania": len(wszystkie),
        "slowa": len(tokeny),
        "zdanie": {
            "srednia": round(statistics.mean(dl_zdan), 1) if dl_zdan else None,
            "mediana": statistics.median(dl_zdan) if dl_zdan else None,
            "odch_std": round(statistics.stdev(dl_zdan), 1) if len(dl_zdan) > 1 else None,
            "cv": _r(cv(dl_zdan)),
            "min": min(dl_zdan, default=None),
            "max": max(dl_zdan, default=None),
            "krotkie_do_8_proc": _proc(sum(d <= 8 for d in dl_zdan), len(dl_zdan)),
            "dlugie_od_35_proc": _proc(sum(d >= 35 for d in dl_zdan), len(dl_zdan)),
            "pasmo_10_30_proc": _proc(sum(10 <= d <= 30 for d in dl_zdan), len(dl_zdan)),
            "zmiennosc_lokalna": _r(zmiennosc_lokalna(dl_zdan)),
            "ktory_na_1000_slow": round(1000 * sum(t.startswith("któr") for t in tokeny) / liczba_slow, 1),
            "rzeczowniki_odczasownikowe_na_1000_slow": round(1000 * odczasownikowe / liczba_slow, 1),
            "przecinki_na_zdanie": round(statistics.mean(przecinki), 2) if przecinki else None,
            "przecinki_cv": _r(cv(przecinki)),
            "fog_pl": fog_pl(wszystkie),
        },
        "spojnosc": spojnosc(wszystkie),
        "powtorzenia": powtorzenia(wszystkie),
        "szkielety": szkielety(wszystkie, len(tokeny)),
        "akapit": {
            "srednia_zdan": round(statistics.mean(dl_akap_zd), 1) if dl_akap_zd else None,
            "cv_zdan": _r(cv(dl_akap_zd)),
            "srednia_slow": round(statistics.mean(dl_akap_sl), 1) if dl_akap_sl else None,
            "cv_slow": _r(cv(dl_akap_sl)),
        },
        "poczatki": {
            "rozne_pierwsze_slowa_proc": _proc(len(set(poczatki)), len(poczatki)),
            "serie_3_plus": serie,
        },
        "laczniki": {
            "na_1000_slow": round(1000 * sum(laczniki.values()) / liczba_slow, 1),
            "zdania_od_lacznika_proc": _proc(na_poczatku, len(wszystkie)),
            "liczby": dict(sorted(laczniki.items(), key=lambda kv: -kv[1])),
        },
        "roznorodnosc": {
            "mattr_slow_100": _r(mattr(tokeny, 100)),
            "mattr_funkcyjnych_50": _r(mattr(tokeny_funkcyjne, 50)),
            "kompresja_zlib": _r(kompresja(" ".join(wszystkie))),
            "yule_k_rdzeni": _r(yule_k([_rdzen(t) for t in slowa_liter])),
            "gestosc_leksykalna": _r(1 - len(tokeny_funkcyjne) / len(tokeny)) if tokeny else None,
            "skupienie_top10_proc": skupienie(tokeny),
        },
        "frazy": frazy,
        "trojki": {"liczba": len(znalezione_trojki),
                   "na_1000_slow": round(1000 * len(znalezione_trojki) / liczba_slow, 1),
                   "przyklady": znalezione_trojki[:5]},
        "typografia": {k: v for k, v in typografia.items() if v},
    }


def _r(x: float | None) -> float | None:
    return round(x, 3) if x is not None else None


def _proc(a: int, b: int) -> float | None:
    return round(100 * a / b, 1) if b else None


def _liczba(x) -> str:
    return "brak" if x is None else str(x).replace(".", ",")


def raport(nazwa: str, w: dict) -> str:
    z, a, p, lacz, r = w["zdanie"], w["akapit"], w["poczatki"], w["laczniki"], w["roznorodnosc"]
    linie = [
        f"Plik: {nazwa}",
        f"Akapity: {w['akapity']}, zdania: {w['zdania']}, słowa: {w['slowa']} (bez nagłówków i tabel)",
        "",
        "Rytm (§10)",
        f"  zdanie: średnio {_liczba(z['srednia'])} słów, mediana {_liczba(z['mediana'])}, "
        f"CV {_liczba(z['cv'])}, od {_liczba(z['min'])} do {_liczba(z['max'])}",
        f"  zdania do 8 słów: {_liczba(z['krotkie_do_8_proc'])}%, od 35 słów: {_liczba(z['dlugie_od_35_proc'])}%, "
        f"od 10 do 30 słów: {_liczba(z['pasmo_10_30_proc'])}%",
        f"  zmienność lokalna (różnica długości kolejnych zdań / średnia): {_liczba(z['zmiennosc_lokalna'])}",
        f"  zaimek „który”: {_liczba(z['ktory_na_1000_slow'])} na 1000 słów",
        f"  przecinki: średnio {_liczba(z['przecinki_na_zdanie'])} na zdanie (CV {_liczba(z['przecinki_cv'])})",
        f"  czytelność FOG-PL (lata nauki; nie komplikuj prostego tekstu): {_liczba(z['fog_pl'])}",
        f"  rzeczowniki na -anie, -enie, -ość, -cja (§11): {_liczba(z['rzeczowniki_odczasownikowe_na_1000_slow'])}"
        " na 1000 słów",
        f"  akapit: średnio {_liczba(a['srednia_zdan'])} zdań (CV {_liczba(a['cv_zdan'])}), "
        f"{_liczba(a['srednia_slow'])} słów (CV {_liczba(a['cv_slow'])})",
        "",
        "Początki i łączniki (§7)",
        f"  różne pierwsze słowa zdań: {_liczba(p['rozne_pierwsze_slowa_proc'])}%",
    ]
    for s in p["serie_3_plus"]:
        linie.append(f"  seria: {s['zdan']} zdania z rzędu od „{s['slowo']}”")
    linie.append(f"  łączniki: {_liczba(lacz['na_1000_slow'])} na 1000 słów; zdania od łącznika: "
                 f"{_liczba(lacz['zdania_od_lacznika_proc'])}%")
    if lacz["liczby"]:
        linie.append("  " + ", ".join(f"{k} {v}" for k, v in list(lacz["liczby"].items())[:10]))
    linie += [
        f"  różnorodność słów funkcyjnych (MATTR, okno 50): {_liczba(r['mattr_funkcyjnych_50'])}",
        f"  różnorodność słów (MATTR, okno 100): {_liczba(r['mattr_slow_100'])}",
        f"  powtarzalność (kompresja zlib, okno 2000 znaków): {_liczba(r['kompresja_zlib'])}",
        f"  skupienie słownictwa (Yule's K na rdzeniach): {_liczba(r['yule_k_rdzeni'])}",
        f"  gęstość leksykalna (słowa spoza listy funkcyjnych): {_liczba(r['gestosc_leksykalna'])}",
        f"  udział 10 najczęstszych rdzeni w słowach treściowych: {_liczba(r['skupienie_top10_proc'])}%",
        "",
        "Powtórzenia i spójność (§7, §12, §23, §24)",
        f"  powtarzane ciągi 4 słów (rdzenie, bez liczb; terminy i nazwy wolno powtarzać, §30): {_liczba(w['powtorzenia']['powtorzone_4gramy_proc'])}%"
        + (f" ({'; '.join(w['powtorzenia']['przyklady'])})" if w["powtorzenia"]["przyklady"] else ""),
        f"  wspólne słowa kolejnych zdań (Jaccard): średnio {_liczba(w['spojnosc']['srednia'])}, "
        f"CV {_liczba(w['spojnosc']['cv'])}; zdania-echo: {w['spojnosc']['echo']}",
        "",
        "Szkielety zdań (§10, §11, §16; klasy z końcówek, przybliżenie)",
        f"  zdania o powtarzanym szkielecie pierwszych trzech słów: "
        f"{_liczba(w['szkielety']['powtorzone_poczatki_proc'])}%"
        + (f" ({'; '.join(w['szkielety']['przyklady'])})" if w["szkielety"]["przyklady"] else ""),
        f"  „, imiesłów na -ąc”: {_liczba(w['szkielety']['imieslow_po_przecinku_na_1000_slow'])} na 1000 słów",
        f"  powtarzalność szkieletów (kompresja zlib): {_liczba(w['szkielety']['kompresja'])}",
        "",
        "Frazy z list",
    ]
    if not w["frazy"]:
        linie.append("  brak")
    for nr, f in sorted(w["frazy"].items()):
        linie.append(f"  §{nr} {f['nazwa']}: {f['liczba']}, {_liczba(f['na_1000_slow'])} na 1000 słów "
                     f"({'; '.join(f['przyklady'])})")
    linie += ["", f"Trójki (§6): {w['trojki']['liczba']}, {_liczba(w['trojki']['na_1000_slow'])} na 1000 słów"]
    linie += [f"  {t}" for t in w["trojki"]["przyklady"]]
    linie += ["", "Typografia (§8, §20)"]
    linie += [f"  {k}: {v}" for k, v in w["typografia"].items()] or ["  bez uwag"]
    linie += ["", "Porównuj z tekstami tego samego gatunku i autora. Progu uniwersalnego nie ma."]
    return "\n".join(linie)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plik")
    parser.add_argument("--json", action="store_true", help="wynik jako JSON")
    parser.add_argument("--linie", action="store_true", help="każda linia to osobny akapit")
    args = parser.parse_args()
    akapity = wczytaj_akapity(args.plik, linie=True if args.linie else None)
    if not akapity:
        print("Nie znaleziono prozy w pliku.", file=sys.stderr)
        return 1
    wynik = zmierz(akapity)
    if args.json:
        print(json.dumps(wynik, ensure_ascii=False, indent=2))
    else:
        print(raport(Path(args.plik).name, wynik))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
