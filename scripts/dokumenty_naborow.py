"""Radar grantowy UŚ – warunki z dokumentów naborów UE (call documents).

W programach takich jak CERV, EU4Health, Kreatywna Europa czy Cyfrowa Europa Portal F&T odsyła po warunki udziału do
dokumentu naboru: „Other eligibility conditions – described in section 6 of the call document”. Ten moduł czyta te
dokumenty (PDF) i zapisuje w data/dokumenty_ue.json dwa fragmenty każdego z nich:
  konsorcjum       – rozdział „Consortium composition”: ilu partnerów potrzeba i z ilu krajów,
  kilka_wnioskow   – „Multiple proposals”: czy jedna instytucja może złożyć więcej niż jeden wniosek.
Na tej podstawie asystent AI uzupełnia data/warunki.json (krok 5d w agent/INSTRUKCJA.md).

Uruchamia go pobierz_nabory.py po zapisaniu tematów. Dokument jest czytany raz na 30 dni; błąd jednego nie przerywa reszty.
"""
import datetime as dt
import json
import os
import re
import time

import straznik_zrodel as st

KATALOG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAZNE_DNI = 30
MAKS_NA_PRZEBIEG = 60
WERSJA_REGUL = 3             # po zmianie sposobu wyciągania dokumenty są czytane od nowa
KONIEC_KONSORCJUM = re.compile(r"Eligible activities|Geographic location|Project budget|Duration\b|EU restrictive measures|Ethics\b|Security\b"
                               r"|Financial support to third parties|7\. Financial and operational")
KONIEC_KILKU = re.compile(r"Resubmission|Rejection\b|Cancellation|Language\b|Transparency")


KOD_TEMATU = re.compile(r"\b[A-Z][A-Z0-9]+-\d{4}-[A-Z0-9-]+")
POCZATEK_ZASADY = re.compile(r"(?i)^\W*(the )?(proposals?|applications?|applicants?|only|both|single|for|consorti|topic|a consortium)\b")
# Przewodniki programów (Erasmus+, Europejski Korpus Solidarności) i komunikaty w Dzienniku Urzędowym to nie dokumenty naboru.
POZA_NABOREM = re.compile(r"(?i)programme-guide|corps_guide|eur-lex\.europa\.eu")


def odnosniki(warunki_html):
    """Adresy dokumentów naboru („Call document”, PDF) z warunków tematu, w kolejności występowania."""
    wynik = []
    for adres, tekst in re.findall(r'(?is)<a\b[^>]*?href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', warunki_html or ""):
        tekst = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", tekst)).strip()
        adres = adres.replace("&amp;", "&").strip()
        if not (re.match(r"(?i)call (document|fiche)", tekst) or "call-fiche" in adres.lower()) or POZA_NABOREM.search(adres):
            continue
        # agencje UE podają stronę dokumentu; sam plik jest pod adresem z „download”
        adres = re.sub(r"(europa\.eu/document/)(?=[0-9a-f-]{36}_)", r"\1download/", adres)
        if adres.startswith("https://") and (".pdf" in adres.lower() or "/document/download/" in adres) and adres not in wynik:
            wynik.append(adres)
    return wynik


def rozdzial(tekst, naglowek, koniec, maks):
    """Tekst po nagłówku aż do następnego rozdziału. Pomija spis treści (kropki, numer strony), a z kilku miejsc,
    w których pada ta nazwa, wybiera to, po którym zaczyna się zasada („Proposals must be submitted by…”)."""
    zapas = None
    for t in re.finditer(naglowek, tekst):
        reszta = tekst[t.end():t.end() + maks]
        granica = koniec.search(reszta)
        fragment = (reszta[:granica.start()] if granica else reszta).strip(" .–—-:")
        if len(fragment) >= 25 and fragment.count("...") < 2:
            if POCZATEK_ZASADY.search(fragment):
                return fragment
            zapas = zapas or fragment
    return zapas


def wyciag_warunkow(tekst):
    tekst = re.sub(r"\s+", " ", tekst)
    konsorcjum = rozdzial(tekst, r"Consortium composition", KONIEC_KONSORCJUM, 7000)
    if konsorcjum and len(set(KOD_TEMATU.findall(konsorcjum))) < 3:   # przy wielu tematach każdy ma własną zasadę – wtedy zostaje całość
        konsorcjum = konsorcjum[:1800]
    return {"konsorcjum": konsorcjum,
            "kilka_wnioskow": rozdzial(tekst, r"Multiple proposals", KONIEC_KILKU, 900)}


def uzupelnij(szczegoly, sciezka, dzis, pobieranie_pliku=st.pobierz_plik, log=print):
    """Czyta dokumenty naborów tematów z listy „szczegoly” (pola id i dokumenty) i zapisuje wyciągi."""
    poprzednie = st.wczytaj(sciezka, {}) or {}
    tematy = {}
    for s in szczegoly:
        for adres in s.get("dokumenty") or []:
            tematy.setdefault(adres, []).append(s["id"])
    stare = (dt.date.fromisoformat(dzis) - dt.timedelta(days=WAZNE_DNI)).isoformat()
    wynik, pobrane, bledy = {}, 0, 0
    for adres, lista in sorted(tematy.items()):
        wpis = dict(poprzednie.get(adres) or {})
        aktualny = (wpis.get("wersja") == WERSJA_REGUL and wpis.get("sprawdzono", "") > stare
                    and not (wpis.get("blad") and wpis["sprawdzono"] < dzis))
        if not aktualny and pobrane + bledy < MAKS_NA_PRZEBIEG:
            try:
                status, _, _, dane = pobieranie_pliku(adres, st.MAKS_DOKUMENT)
                if status != 200 or not dane:
                    raise ValueError(f"HTTP {status}")
                tekst, stron = st.tekst_pdf(dane, 120)
                wpis = {"stron": stron, **wyciag_warunkow(tekst)}
                pobrane += 1
            except Exception as blad:  # noqa: BLE001 – dokument do ponowienia następnego dnia
                wpis["blad"] = f"{type(blad).__name__}: {blad}"[:200]
                bledy += 1
            wpis.update({"sprawdzono": dzis, "wersja": WERSJA_REGUL})
            time.sleep(0.5)
        wpis["tematy"] = sorted(lista)
        wynik[adres] = wpis
    st.zapisz(sciezka, wynik)
    log(f"dokumenty naborów UE: {len(wynik)}; pobrano teraz: {pobrane}; błędy: {bledy}")
    return wynik


if __name__ == "__main__":
    SZCZEGOLY = os.path.join(KATALOG, "data", "szczegoly")
    uzupelnij([json.load(open(os.path.join(SZCZEGOLY, p), encoding="utf-8")) for p in sorted(os.listdir(SZCZEGOLY))],
              os.path.join(KATALOG, "data", "dokumenty_ue.json"), dt.date.today().isoformat())
