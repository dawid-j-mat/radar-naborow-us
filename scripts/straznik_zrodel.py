#!/usr/bin/env python3
"""Radar naborów UŚ – strażnik źródeł spoza Portalu F&T (krajowych, zagranicznych, Interreg, COST…).

Codziennie odwiedza strony z zrodla/zrodla.csv, zapisuje listę linków (tytuł + adres) i porównuje ją
z poprzednią. Każdy nowy link – np. nowe ogłoszenie o naborze, także pod nową nazwą programu – trafia
do kolejki data/zrodla/nowe.json. Kolejkę przegląda asystent AI według agent/INSTRUKCJA.md: sprawdza
ogłoszenie u źródła i dopisuje konkurs do data/krajowe.csv.

Zapisuje wyłącznie publiczne tytuły i adresy stron. Błąd jednego źródła nie przerywa pozostałych.
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urldefrag

import requests

KATALOG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REJESTR = os.path.join(KATALOG, "zrodla", "zrodla.csv")
STAN = os.path.join(KATALOG, "data", "zrodla", "stan")
KOLEJKA = os.path.join(KATALOG, "data", "zrodla", "nowe.json")
UA = "radar-naborow-us/0.2 (prototyp Dzialu Nauki Uniwersytetu Slaskiego; https://github.com/dawid-j-mat/radar-naborow-us)"
MIN_DLUGOSC = 4         # krótkie nazwy konkursów („OPUS 33”, „GRIEG”) muszą przejść
WERSJA_REGUL = 2        # po zmianie reguł wyciągania linków źródło dostaje nowy stan wyjściowy (bez fałszywych „nowości”)
OGOLNIKI = {  # napisy linków, które nic nie mówią o treści (cel i tak trafia do stanu pod lepszym tytułem)
    "więcej", "czytaj więcej", "zobacz więcej", "dowiedz się więcej", "przeczytaj", "szczegóły", "zobacz", "pobierz",
    "dalej", "wstecz", "następna", "poprzednia", "kontakt", "english", "polski", "strona główna", "mapa strony",
    "read more", "more", "learn more", "details", "next", "previous", "home", "contact", "deutsch", "česky",
}
MAKS_LINKOW = 400
MAKS_KOLEJKA = 300
POMIJAJ = re.compile(r"(?i)^(mailto:|tel:|javascript:)|\.(jpg|jpeg|png|gif|svg|css|js)(\?|$)|(facebook|twitter|x|linkedin|instagram|youtube)\.com")
LOG = []


def log(*czesci):
    linia = " ".join(str(c) for c in czesci)
    print(linia, flush=True)
    LOG.append(linia)


class Linki(HTMLParser):
    """Zbiera odnośniki z tekstem; pomija nawigację w <nav>, <header> i <footer>."""

    def __init__(self, adres):
        super().__init__(convert_charrefs=True)
        self.adres, self.linki, self.biezacy, self.pomin = adres, [], None, 0

    def handle_starttag(self, tag, attrs):
        if tag in ("nav", "header", "footer", "script", "style"):
            self.pomin += 1
        elif tag == "a" and not self.pomin:
            href = dict(attrs).get("href")
            if href:
                self.biezacy = [href, []]

    def handle_endtag(self, tag):
        if tag in ("nav", "header", "footer", "script", "style") and self.pomin:
            self.pomin -= 1
        elif tag == "a" and self.biezacy:
            href, czesci = self.biezacy
            self.biezacy = None
            tekst = re.sub(r"\s+", " ", " ".join(czesci)).strip()
            if (len(tekst) >= MIN_DLUGOSC and tekst.lower().rstrip(" .:»›>") not in OGOLNIKI
                    and not POMIJAJ.search(href) and not href.startswith("#")):
                url = urldefrag(urljoin(self.adres, href))[0].rstrip("/")
                if url.startswith("http") and url != self.adres.rstrip("/"):
                    self.linki.append({"tekst": tekst[:240], "url": url})

    def handle_data(self, data):
        if self.biezacy and not self.pomin:
            self.biezacy[1].append(data)


def wyciagnij_linki(html, adres):
    parser = Linki(adres)
    parser.feed(html)
    widziane, wynik = set(), []
    for l in parser.linki:
        if l["url"] not in widziane:
            widziane.add(l["url"])
            wynik.append(l)
    return wynik[:MAKS_LINKOW]


def pobierz(adres):
    ostatni = None
    for proba in range(3):
        try:
            odp = requests.get(adres, headers={"User-Agent": UA, "Accept-Language": "pl,en;q=0.8"}, timeout=40)
            return odp.status_code, odp.url, odp.text if odp.ok else ""
        except requests.RequestException as blad:
            ostatni = blad
            time.sleep(2 + 3 * proba)
    raise ostatni


def wczytaj(sciezka, domyslnie):
    try:
        with open(sciezka, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return domyslnie


def zapisz(sciezka, obiekt):
    os.makedirs(os.path.dirname(sciezka), exist_ok=True)
    with open(sciezka, "w", encoding="utf-8") as f:
        json.dump(obiekt, f, ensure_ascii=False, indent=1)
        f.write("\n")


def sprawdz_zrodlo(zrodlo, dzis, pobieranie=pobierz):
    """Zwraca listę nowych linków (pusta przy pierwszym odwiedzeniu źródła) i zapisuje stan."""
    sciezka = os.path.join(STAN, re.sub(r"[^A-Za-z0-9_-]", "_", zrodlo["id"]) + ".json")
    poprzedni = wczytaj(sciezka, None)
    status, adres_koncowy, html = pobieranie(zrodlo["adres"])
    if not html:
        log(f"  {zrodlo['id']}: HTTP {status} – bez zmian w stanie")
        if poprzedni is not None:
            poprzedni.update({"ostatni_blad": f"HTTP {status}", "sprawdzono": dzis})
            zapisz(sciezka, poprzedni)
        return []
    linki = wyciagnij_linki(html, adres_koncowy)
    znane = {l["url"] for l in (poprzedni or {}).get("linki", [])} | set((poprzedni or {}).get("archiwum", []))
    # Stan wyjściowy (bez kolejki): pierwsza wizyta, zmiana adresu źródła albo zmiana reguł wyciągania linków.
    od_nowa = (poprzedni is None or poprzedni.get("adres") != zrodlo["adres"]
               or poprzedni.get("wersja_regul") != WERSJA_REGUL)
    nowe = [] if od_nowa else [l for l in linki if l["url"] not in znane]
    archiwum = sorted((znane | {l["url"] for l in linki}))[-3000:]
    zapisz(sciezka, {"id": zrodlo["id"], "adres": zrodlo["adres"], "adres_koncowy": adres_koncowy, "status": status,
                     "sprawdzono": dzis, "wersja_regul": WERSJA_REGUL, "linki": linki, "archiwum": archiwum})
    przekierowanie = f" (przekierowanie: {adres_koncowy})" if adres_koncowy.rstrip("/") != zrodlo["adres"].rstrip("/") else ""
    if poprzedni is None:
        opis = "pierwsze odwiedziny – zapisany stan wyjściowy"
    elif od_nowa:
        opis = "nowy adres lub nowe reguły – zapisany nowy stan wyjściowy"
    else:
        opis = f"nowych linków: {len(nowe)}"
    log(f"  {zrodlo['id']}: HTTP {status}, linków {len(linki)}; {opis}{przekierowanie}")
    return nowe


def main(dzis=None, pobieranie=pobierz):
    dzis = dzis or dt.date.today().isoformat()
    with open(REJESTR, encoding="utf-8", newline="") as f:
        zrodla = [w for w in csv.DictReader(f) if (w.get("adres") or "").startswith("http")]
    log(f"strażnik: {len(zrodla)} źródeł")
    kolejka = wczytaj(KOLEJKA, [])
    w_kolejce = {k["url"] for k in kolejka}
    dodane = 0
    for zrodlo in zrodla:
        try:
            for l in sprawdz_zrodlo(zrodlo, dzis, pobieranie):
                if l["url"] not in w_kolejce:
                    kolejka.append({"zrodlo": zrodlo["id"], "instytucja": zrodlo.get("instytucja"), "tekst": l["tekst"],
                                    "url": l["url"], "wykryto": dzis})
                    w_kolejce.add(l["url"])
                    dodane += 1
        except Exception as blad:  # jedno źródło nie może zatrzymać pozostałych
            log(f"  {zrodlo['id']}: BŁĄD {type(blad).__name__}: {blad}")
        time.sleep(1)
    kolejka = kolejka[-MAKS_KOLEJKA:]
    zapisz(KOLEJKA, kolejka)
    log(f"strażnik: nowe pozycje w kolejce do sprawdzenia: {dodane} (razem w kolejce: {len(kolejka)})")
    with open(os.path.join(KATALOG, "data", "ostatnie_uruchomienie.txt"), "a", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
