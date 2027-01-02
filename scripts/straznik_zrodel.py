#!/usr/bin/env python3
"""Radar naborów UŚ – strażnik źródeł spoza Portalu F&T (krajowych, zagranicznych, Interreg, COST…).

Codziennie odwiedza strony z zrodla/zrodla.csv, zapisuje listę linków (tytuł + adres) i porównuje ją
z poprzednią. Każdy nowy link – np. nowe ogłoszenie o naborze, także pod nową nazwą programu – trafia
do kolejki data/zrodla/nowe.json. Kolejkę przegląda asystent AI według agent/INSTRUKCJA.md: sprawdza
ogłoszenie u źródła i dopisuje konkurs do data/krajowe.csv.

Fiszki: dla każdej pozycji z kolejki i dla wierszy data/krajowe.csv, które asystent ma sprawdzić (przewidywane
albo z terminem w ciągu 30 dni), strażnik zapisuje w data/zrodla/fiszki/ wyciąg z treści strony – razem
z dołączonym PDF-em ogłoszenia lub regulaminu. Asystent czyta fiszki z repozytorium i nie musi sam otwierać
stron, których nie ma jeszcze w wyszukiwarce (w przebiegu bez nadzoru wymagałoby to zgody).

Zapisuje wyłącznie publiczne treści stron instytucji. Błąd jednego źródła nie przerywa pozostałych.
"""
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import time
import zipfile
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urldefrag, urlparse

import certifi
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
MIN_LINKOW = 3          # gdy poza menu jest mniej linków, strażnik bierze całą stronę (np. BIP z listą artykułów w <header>)
POMIJAJ = re.compile(r"(?i)^(mailto:|tel:|javascript:)|\.(jpg|jpeg|png|gif|svg|css|js)(\?|$)|(facebook|twitter|x|linkedin|instagram|youtube)\.com"
                     r"|fias-fp\.eu/fellows/")      # sylwetki stypendystów, przy każdej wizycie inne
LOG = []


def log(*czesci):
    linia = " ".join(str(c) for c in czesci)
    print(linia, flush=True)
    LOG.append(linia)


class Linki(HTMLParser):
    """Zbiera odnośniki z tekstem; pomija nawigację w <nav>, <header> i <footer> (chyba że cala_strona)."""

    def __init__(self, adres, cala_strona=False):
        super().__init__(convert_charrefs=True)
        self.adres, self.linki, self.biezacy, self.pomin = adres, [], None, 0
        self.pomijane = ("script", "style") if cala_strona else ("nav", "header", "footer", "script", "style")

    def handle_starttag(self, tag, attrs):
        if tag in self.pomijane:
            self.pomin += 1
        elif tag == "a" and not self.pomin:
            href = dict(attrs).get("href")
            if href:
                self.biezacy = [href, []]

    def handle_endtag(self, tag):
        if tag in self.pomijane and self.pomin:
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


def wyciagnij_linki(html, adres, cala_strona=False):
    parser = Linki(adres, cala_strona)
    parser.feed(html)
    widziane, wynik = set(), []
    for l in parser.linki:
        if l["url"] not in widziane:
            widziane.add(l["url"])
            wynik.append(l)
    return wynik[:MAKS_LINKOW]


# Serwer, z którym nie dało się połączyć mimo kilku prób, jest w tym przebiegu pomijany. Bez tego jeden niedostępny
# serwis z wieloma stronami (np. www.gov.pl 23.12.2026) zabierał automatowi cały limit czasu i nic się nie zapisywało.
CZAS = (15, 40)              # sekundy: na połączenie, na odpowiedź
NIEDOSTEPNE = {}             # serwer -> opis błędu połączenia


class BrakPolaczenia(requests.ConnectionError):
    """Serwer nie przyjmuje połączeń – strona jest do ponowienia w następnym przebiegu."""


def serwer(adres):
    return re.sub(r"^https?://([^/?#]+).*$", r"\1", adres or "").lower()


# Serwery bez certyfikatu pośredniego. Niektóre instytucje (np. BIP Metropolii GZM, PAU) wysyłają sam certyfikat strony,
# bez certyfikatu urzędu pośredniego, który go podpisał. Przeglądarka dociąga go sama, z adresu zapisanego w certyfikacie
# strony; Python tego nie robi i odrzuca połączenie. Strażnik postępuje jak przeglądarka: pobiera certyfikat pośredni,
# sprawdza, że cały łańcuch kończy się na zaufanym urzędzie z listy certifi, i dopiero wtedy ponawia zapytanie.
# Weryfikacja strony (podpis, nazwa, ważność) jest przy tym zapytaniu pełna – niczego nie wyłączamy.
LANCUCHY = {}                # serwer -> plik z listą certifi uzupełnioną o brakujące certyfikaty (None: nie udało się)
MAKS_POSREDNICH = 3


def openssl(argumenty, dane=None):
    wynik = subprocess.run(["openssl", *argumenty], input=dane, capture_output=True, timeout=30, check=False)
    if wynik.returncode:
        raise ValueError("openssl: " + (wynik.stderr or wynik.stdout).decode("utf-8", "replace").strip()[:600])
    return wynik.stdout


def certyfikat_wystawcy(pem):
    """Certyfikat urzędu, który podpisał certyfikat „pem” – z adresu „CA Issuers” zapisanego w tym certyfikacie."""
    opis = openssl(["x509", "-noout", "-ext", "authorityInfoAccess"], pem).decode("utf-8", "replace")
    adres = re.search(r"CA Issuers - URI:\s*(https?://\S+)", opis)
    if not adres:
        raise ValueError("certyfikat nie podaje adresu wystawcy")
    odp = requests.get(adres.group(1), headers={"User-Agent": UA}, timeout=CZAS)
    odp.raise_for_status()
    rodzaj = "PEM" if odp.content.lstrip().startswith(b"-----BEGIN") else "DER"
    return openssl(["x509", "-inform", rodzaj, "-outform", "PEM"], odp.content)


def uzupelnij_lancuch(adres):
    """Plik z zaufanymi certyfikatami dla serwera, który nie wysyła certyfikatu pośredniego, albo None."""
    nazwa, _, port = serwer(adres).partition(":")
    with tempfile.TemporaryDirectory() as tmp:
        posrednie = os.path.join(tmp, "posrednie.pem")
        # tu czytamy sam certyfikat serwera; treści stron tym połączeniem nie pobieramy
        strona = ogniwo = ssl.get_server_certificate((nazwa, int(port or 443)), timeout=CZAS[0]).encode("ascii")
        zebrane = b""
        for _ in range(MAKS_POSREDNICH):
            ogniwo = certyfikat_wystawcy(ogniwo)
            zebrane += ogniwo
            with open(posrednie, "wb") as f:
                f.write(zebrane)
            try:
                openssl(["verify", "-CAfile", certifi.where(), "-untrusted", posrednie], strona)
                break
            except ValueError as blad:
                if "unable to get" not in str(blad):      # np. nieważny certyfikat – tego nie obchodzimy
                    raise
        else:
            raise ValueError("łańcuch nie kończy się na zaufanym urzędzie")
    plik = os.path.join(tempfile.gettempdir(), f"radar-lancuch-{re.sub(r'[^a-z0-9.-]', '_', serwer(adres))}.pem")
    with open(certifi.where(), "rb") as lista, open(plik, "wb") as f:
        f.write(lista.read().rstrip() + b"\n" + zebrane)
    return plik


def sprobuj_uzupelnic(adres, blad):
    """Czy po błędzie certyfikatu warto ponowić zapytanie z uzupełnionym łańcuchem (raz na serwer)."""
    if "unable to get local issuer certificate" not in str(blad) or serwer(adres) in LANCUCHY:
        return False
    try:
        LANCUCHY[serwer(adres)] = uzupelnij_lancuch(adres)
        log(f"  {serwer(adres)}: serwer nie wysyła certyfikatu pośredniego – dołączono go i sprawdzono cały łańcuch")
    except Exception as przyczyna:  # noqa: BLE001 – zostaje pierwotny błąd certyfikatu
        LANCUCHY[serwer(adres)] = None
        log(f"  {serwer(adres)}: nie udało się uzupełnić łańcucha certyfikatów: {przyczyna}")
    return bool(LANCUCHY[serwer(adres)])


def zapytaj(adres, **opcje):
    return requests.get(adres, headers={"User-Agent": UA, "Accept-Language": "pl,en;q=0.8"}, timeout=CZAS,
                        verify=LANCUCHY.get(serwer(adres)) or True, **opcje)


def z_ponawianiem(adres, proby, przerwa, zapytanie):
    if serwer(adres) in NIEDOSTEPNE:
        raise BrakPolaczenia(f"serwer {serwer(adres)} nie odpowiada w tym przebiegu – strona pominięta")
    ostatni = None
    for proba in range(proby):
        try:
            return zapytanie()
        except requests.RequestException as blad:
            ostatni = blad
            if isinstance(blad, requests.exceptions.SSLError) and sprobuj_uzupelnic(adres, blad):
                continue
            time.sleep(przerwa + 3 * proba)
    # Błąd certyfikatu to też ConnectionError, ale dotyczy jednej strony, a nie braku połączenia.
    if isinstance(ostatni, requests.ConnectionError) and not isinstance(ostatni, requests.exceptions.SSLError):
        NIEDOSTEPNE[serwer(adres)] = str(ostatni)[:200]
        raise BrakPolaczenia(f"brak połączenia z serwerem {serwer(adres)}: {type(ostatni).__name__}") from ostatni
    raise ostatni


def pobierz(adres):
    def zapytanie():
        odp = zapytaj(adres)
        return odp.status_code, odp.url, dekoduj(odp.content, odp.headers.get("Content-Type", "")) if odp.ok else ""
    return z_ponawianiem(adres, 3, 2, zapytanie)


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
    linki, tryb = wyciagnij_linki(html, adres_koncowy), "treść"
    if len(linki) < MIN_LINKOW:
        linki, tryb = wyciagnij_linki(html, adres_koncowy, cala_strona=True), "cała strona"
    znane = {l["url"] for l in (poprzedni or {}).get("linki", [])} | set((poprzedni or {}).get("archiwum", []))
    # Stan wyjściowy (bez kolejki): pierwsza wizyta, zmiana adresu źródła albo zmiana reguł wyciągania linków.
    od_nowa = (poprzedni is None or poprzedni.get("adres") != zrodlo["adres"]
               or poprzedni.get("wersja_regul") != WERSJA_REGUL or poprzedni.get("tryb", "treść") != tryb)
    nowe = [] if od_nowa else [l for l in linki if l["url"] not in znane]
    archiwum = sorted((znane | {l["url"] for l in linki}))[-3000:]
    zapisz(sciezka, {"id": zrodlo["id"], "adres": zrodlo["adres"], "adres_koncowy": adres_koncowy, "status": status,
                     "sprawdzono": dzis, "wersja_regul": WERSJA_REGUL, "tryb": tryb, "linki": linki, "archiwum": archiwum})
    przekierowanie = f" (przekierowanie: {adres_koncowy})" if adres_koncowy.rstrip("/") != zrodlo["adres"].rstrip("/") else ""
    if poprzedni is None:
        opis = "pierwsze odwiedziny – zapisany stan wyjściowy"
    elif od_nowa:
        opis = "nowy adres lub nowe reguły – zapisany nowy stan wyjściowy"
    else:
        opis = f"nowych linków: {len(nowe)}"
    log(f"  {zrodlo['id']}: HTTP {status}, linków {len(linki)}; {opis}{przekierowanie}")
    return nowe


# ---------- fiszki: wyciągi z ogłoszeń dla asystenta AI ----------
#
# Fiszka to wyciąg z treści strony: początek tekstu, zdania z datami, kwotami i warunkami, to samo z dołączonego
# PDF-u ogłoszenia lub regulaminu, zdania o limicie wniosków i o partnerach oraz lista odnośników. Automat pobiera tylko strony instytucji: adresy z list
# zapisanych w data/zrodla/stan/, z zrodla/zrodla.csv i z data/krajowe.csv, a także odnośniki z fiszek tych stron
# (jeden krok dalej). Nie jest więc pośrednikiem do dowolnych adresów – adres spoza tych list dostaje wpis z uwagą.

DNI_PRZEGLADU = 30           # wiersze krajowe z terminem w ciągu tylu dni dostają fiszkę (krok 6 instrukcji)
MAKS_HTML = 4_000_000        # bajtów
MAKS_DOKUMENT = 15_000_000   # bajtów (PDF, DOCX)
MAKS_STRON_PDF = 25
MAKS_STRON_SZUKANIA = 700    # gdy pozycja kolejki ma pole „szukaj”, dokument czytany jest w całości
MAKS_FRAGMENTOW = 40
OKNO_FRAGMENTU = 450         # znaków przed i po trafieniu
MAKS_DOKUMENTOW = 2
MAKS_ODNOSNIKOW = 40
POCZATEK = 1500              # znaków początku treści strony (dokumentu: połowa)
MAKS_ZDAN = 30
BLOKOWE = {"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "br", "tr", "table", "section", "article",
           "main", "dd", "dt", "dl", "blockquote", "figcaption", "td", "th", "hr", "summary", "details"}
POZA_TRESCIA = {"script", "style", "noscript", "template", "nav", "header", "footer", "form", "aside", "svg"}
TYLKO_SKRYPTY = {"script", "style", "noscript", "template", "svg"}
MIESIACE = r"stycz|lut|marc|marz|kwie|maj|czerw|lip|sierp|wrze|pa[zź]dz|listop|grud|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
DATA = re.compile(rf"(?i)\b\d{{1,2}}[./]\d{{1,2}}[./]\d{{2,4}}\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b\d{{1,2}}\s+(?:{MIESIACE})\w*\.?\s+\d{{4}}"
                  rf"|\b(?:{MIESIACE})\w*\s+\d{{1,2}},?\s+\d{{4}}")
KWOTA = re.compile(r"(?i)\d[\d\s.,]*\s*(?:zł|pln|eur\b|euro|€|chf|usd|nok|mln|mld|tys\.)|(?:€|eur)\s*\d")
SLOWA = re.compile(r"(?i)termin|nab[oó]r|wnios|og[łl]osz|bud[żz]et|kwot|finansow|uprawnion|kto mo[żz]e|godz|deadline|"
                   r"eligib|applica|budget|call for|submission|stypendi|warunk|kryteri|wynagrodz|czas trwania")
# Zdania o liczbie wniosków i o partnerach – z nich asystent wypełnia kolumny partnerzy, limit i limit_opis (krok 4 instrukcji).
LIMIT_WNIOSKOW = re.compile(
    r"(?i)\b(?:jed(?:en|nego|ną)|dw(?:a|óch)|trz(?:y|ech)|tylko|najwyżej|maksymalnie|maksymalną liczbę|więcej niż) (?:\w+ ){0,3}wnios\w*|limit\w* (?:\w+ ){0,3}wniosk\w*"
    r"|\b(?:one|two|three|single|only|maximum|more than one) (?:\w+ ){0,3}(?:application|proposal)s?\b")
PARTNERSTWO = re.compile(r"(?i)\bkonsorcj|\bpartner(?:a|em|om|ami|ów|zy|stw\w*)?\b|\bconsorti|\bpartners?\b")
DOKUMENT = re.compile(r"(?i)\.(pdf|docx)(\?|/|$)|/download\b|attachment")
DOKUMENT_WAZNY = re.compile(r"(?i)og[łl]osz|announcement|call[ _-]?for|regulamin|zasad|warunk|guide|kryteri|wytyczn|terms")
DOKUMENT_ZBEDNY = re.compile(r"(?i)rodo|klauzul|privacy|cookie|dost[eę]pno|accessib|logo|polityk|wz[oó]r umowy")


def norm(adres):
    return urldefrag((adres or "").strip())[0].rstrip("/")


def bez_numeru_strony(adres):
    """Adres listy bez numeru strony (np. ?start=230, ?page=3) – kolejne strony zaufanej listy też są zaufane."""
    return re.sub(r"[?&](start|page|strona|p)=\d+$", "", norm(adres)).rstrip("/")


def klucz_fiszki(adres):
    return hashlib.sha1(norm(adres).encode("utf-8")).hexdigest()[:12]


def pobierz_plik(adres, limit=MAKS_DOKUMENT):
    """Zwraca (status, adres końcowy, Content-Type, bajty); większe pliki przerywa."""
    def zapytanie():
        with zapytaj(adres, stream=True) as odp:
            dane = bytearray()
            for kawalek in odp.iter_content(65536):
                dane += kawalek
                if len(dane) > limit:
                    raise ValueError(f"plik większy niż {limit // 1_000_000} MB")
            return odp.status_code, odp.url, odp.headers.get("Content-Type", ""), bytes(dane)
    return z_ponawianiem(adres, 2, 3, zapytanie)


class Tresc(HTMLParser):
    """Tekst strony podzielony na akapity i odnośniki; osobno to, co w <main>/<article>."""

    def __init__(self, adres, pomijane):
        super().__init__(convert_charrefs=True)
        self.adres, self.pomijane = adres, pomijane
        self.pomin = self.glowna = 0
        self.w_tytule = False
        self.tytul, self.calosc, self.glowny, self.linki, self.biezacy = [], [], [], [], None

    def _akapit(self):
        self.calosc.append("\n")
        if self.glowna:
            self.glowny.append("\n")

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.w_tytule = True
        elif tag in self.pomijane:
            self.pomin += 1
        elif not self.pomin:
            if tag in ("main", "article"):
                self.glowna += 1
            if tag in BLOKOWE:
                self._akapit()
            if tag == "a":
                href = dict(attrs).get("href")
                self.biezacy = [href, []] if href else None

    def handle_endtag(self, tag):
        if tag == "title":
            self.w_tytule = False
        elif tag in self.pomijane:
            self.pomin = max(0, self.pomin - 1)
        elif not self.pomin:
            if tag in BLOKOWE:
                self._akapit()
            if tag in ("main", "article") and self.glowna:
                self.glowna -= 1
            if tag == "a" and self.biezacy:
                href, czesci = self.biezacy
                self.biezacy = None
                tekst = re.sub(r"\s+", " ", " ".join(czesci)).strip()
                url = urldefrag(urljoin(self.adres, href))[0]
                if url.startswith("http") and not POMIJAJ.search(href):
                    self.linki.append({"tekst": tekst[:200], "url": url, "glowny": self.glowna > 0})

    def handle_data(self, data):
        if self.w_tytule:
            self.tytul.append(data)
        elif not self.pomin:
            self.calosc.append(data)
            if self.glowna:
                self.glowny.append(data)
            if self.biezacy:
                self.biezacy[1].append(data)


def akapity(tekst):
    wynik, widziane = [], set()
    for linia in tekst.split("\n"):
        linia = re.sub(r"\s+", " ", linia).strip()
        if len(linia) >= 3 and linia not in widziane:
            widziane.add(linia)
            wynik.append(linia)
    return wynik


def czytaj_html(html, adres):
    """Tytuł, akapity treści i odnośniki. Gdy menu nie da się odciąć (np. niedomknięty <nav>), bierze całą stronę."""
    wynik = None
    for pomijane in (POZA_TRESCIA, TYLKO_SKRYPTY):
        p = Tresc(adres, pomijane)
        p.feed(html)
        p.close()
        glowny, calosc = akapity("".join(p.glowny)), akapity("".join(p.calosc))
        tylko_glowny = sum(map(len, glowny)) >= 300
        wynik = {"tytul": re.sub(r"\s+", " ", "".join(p.tytul)).strip(),
                 "akapity": glowny if tylko_glowny else calosc,
                 "linki": [l for l in p.linki if l["glowny"]] if tylko_glowny else p.linki,
                 "wszystkie_linki": p.linki}
        if sum(map(len, wynik["akapity"])) >= 200:
            break
    return wynik


def dekoduj(dane, typ):
    kody = re.findall(r"charset=[\"']?([\w-]+)", typ or "", re.I)
    kody += [k.decode("ascii", "ignore") for k in re.findall(rb"<meta[^>]+charset=[\"']?([\w-]+)", dane[:5000], re.I)]
    for kod in kody + ["utf-8"]:
        try:
            return dane.decode(kod)
        except (LookupError, UnicodeDecodeError):
            continue
    return dane.decode("cp1250", "replace")


def fragmenty(tekst, wzor):
    """Otoczenia miejsc, w których występują hasła z pola „szukaj” (np. „uczeln|szkolnictw”) – z długich dokumentów,
    w których sam wyciąg nie wystarcza, np. z harmonogramu naborów albo przewodnika po programie."""
    tekst = re.sub(r"\s+", " ", tekst)
    zakresy = []
    for t in re.finditer(wzor, tekst, re.I):
        od, do = max(0, t.start() - OKNO_FRAGMENTU), min(len(tekst), t.end() + OKNO_FRAGMENTU)
        if zakresy and od <= zakresy[-1][1]:
            zakresy[-1][1] = do
        else:
            zakresy.append([od, do])
        if len(zakresy) > MAKS_FRAGMENTOW:
            break
    return [("… " if od else "") + tekst[od:do].strip()[:2400] + (" …" if do < len(tekst) else "") for od, do in zakresy[:MAKS_FRAGMENTOW]]


def tekst_pdf(dane, maks_stron=MAKS_STRON_PDF):
    from pypdf import PdfReader  # brak biblioteki zgłasza wywołujący
    czytnik = PdfReader(io.BytesIO(dane))
    if czytnik.is_encrypted:
        czytnik.decrypt("")
    strony = []
    for strona in czytnik.pages[:maks_stron]:
        try:
            strony.append(strona.extract_text() or "")
        except Exception:  # noqa: BLE001 – jedna nieczytelna strona nie przekreśla dokumentu
            strony.append("")
    return "\n".join(strony), len(czytnik.pages)


def tekst_docx(dane):
    with zipfile.ZipFile(io.BytesIO(dane)) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    return unescape(re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", "\n", xml)))


def rodzaj_pliku(adres, typ, dane):
    typ = (typ or "").lower()
    if "pdf" in typ or dane[:5] == b"%PDF-":
        return "pdf"
    if "wordprocessingml" in typ or (dane[:2] == b"PK" and norm(adres).lower().split("?")[0].endswith(".docx")):
        return "docx"
    if "html" in typ or "xml" in typ or dane.lstrip()[:1] == b"<":
        return "html"
    return None


def zdania(akapity_tekstu):
    """Długie akapity (i ciągły tekst z PDF-u) dzieli na zdania, żeby wyciąg nie urywał dat w pół akapitu."""
    wynik = []
    for a in akapity_tekstu:
        if len(a) <= 300:
            wynik.append(a)
        else:
            wynik += [z.strip() for z in re.split(r"(?<=[.;!?])\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9§„(])", a) if z.strip()]
    return wynik


def waga(zdanie):
    return 3 * bool(DATA.search(zdanie)) + 2 * bool(KWOTA.search(zdanie)) + min(2, len(set(m.lower() for m in SLOWA.findall(zdanie))))


def wyciag(akapity_tekstu, poczatek=POCZATEK, maks_zdan=MAKS_ZDAN):
    """Początek treści i – z reszty – zdania z datami, kwotami i słowami o naborze."""
    pocz, dlugosc, i = [], 0, 0
    while i < len(akapity_tekstu) and dlugosc < poczatek:
        pocz.append(akapity_tekstu[i])
        dlugosc += len(akapity_tekstu[i]) + 1
        i += 1
    tekst = "\n".join(pocz)
    if len(tekst) > poczatek + 300:
        tekst = tekst[:poczatek].rstrip() + " […]"
    wazne = []
    for z in zdania(akapity_tekstu[i:]):
        if waga(z) >= 2:
            wazne.append(z if len(z) <= 400 else z[:400].rstrip() + " […]")
            if len(wazne) >= maks_zdan:
                break
    return tekst, wazne


def o_udziale(akapity_tekstu):
    """Zdania o limicie wniosków (do 6) i o partnerach (do 4) z całego przeczytanego tekstu, z długich – otoczenie trafienia."""
    wszystkie, widziane, wynik = zdania(akapity_tekstu), set(), []
    for wzor, ile in ((LIMIT_WNIOSKOW, 6), (PARTNERSTWO, 4)):
        trafione = [(z, wzor.search(z)) for z in wszystkie if z not in widziane and wzor.search(z)][:ile]
        for z, t in trafione:
            widziane.add(z)
            od, do = max(0, t.start() - 200), min(len(z), t.end() + 200)
            wynik.append(z if len(z) <= 400 else ("… " if od else "") + z[od:do].strip() + (" …" if do < len(z) else ""))
    return wynik


def wybierz_dokumenty(linki, adres_strony=""):
    """PDF/DOCX ogłoszenia lub regulaminu: najpierw te z „ogłoszenie”/„call” w nazwie, potem „regulamin”, „zasady”.
    Gdy żaden nie pasuje, bierze pierwszy dokument z tej samej witryny – dokumentów z innych witryn (np. ogólnych
    list krajów z Portalu F&T) bez takich słów nie pobiera."""
    kandydaci, widziane = [], set()
    for l in linki:
        opis = f"{l['tekst']} {l['url']}"
        if not DOKUMENT.search(l["url"]) or DOKUMENT_ZBEDNY.search(opis) or norm(l["url"]) in widziane:
            continue
        widziane.add(norm(l["url"]))
        ocena = 2 if re.search(r"(?i)og[łl]osz|announcement|call[ _-]?for", opis) else 1 if DOKUMENT_WAZNY.search(opis) else 0
        kandydaci.append((-ocena, len(kandydaci), l))
    kandydaci.sort(key=lambda k: k[:2])
    wazne = [k[2] for k in kandydaci if k[0] < 0][:MAKS_DOKUMENTOW]
    witryna = urlparse(adres_strony).hostname if adres_strony else None
    return wazne or [k[2] for k in kandydaci if witryna is None or urlparse(k[2]["url"]).hostname == witryna][:1]


def czytaj_dokument(adres, pobieranie_pliku, maks_stron=MAKS_STRON_PDF):
    """Zwraca (opis, akapity) dokumentu PDF/DOCX albo zgłasza wyjątek."""
    status, koncowy, typ, dane = pobieranie_pliku(adres, MAKS_DOKUMENT)
    if status != 200 or not dane:
        raise ValueError(f"HTTP {status}")
    rodzaj = rodzaj_pliku(koncowy, typ, dane)
    if rodzaj == "pdf":
        try:
            tekst, stron = tekst_pdf(dane, maks_stron)
        except ImportError:
            raise ValueError("brak biblioteki pypdf – nie odczytano PDF-u")
        opis = f"PDF, {stron} {'strona' if stron == 1 else 'strony' if 2 <= stron % 10 <= 4 and not 12 <= stron % 100 <= 14 else 'stron'}"
        if stron > maks_stron:
            opis += f" (odczytano pierwsze {maks_stron})"
    elif rodzaj == "docx":
        tekst, opis = tekst_docx(dane), "DOCX"
    else:
        raise ValueError(f"nieobsługiwany rodzaj pliku ({typ or 'brak typu'})")
    if len(tekst.strip()) < 20:
        raise ValueError(f"{opis}: brak tekstu – być może skan")
    # tekst z PDF-u ma łamanie wierszy z układu strony – łączymy go w ciągły tekst i dzielimy na zdania
    return opis, zdania([re.sub(r"\s+", " ", tekst).strip()])


def zbuduj_fiszke(cel, pobieranie_pliku):
    """Zwraca (treść fiszki bez nagłówka z datą, informacje do spisu)."""
    status, koncowy, typ, dane = pobieranie_pliku(cel["url"], MAKS_DOKUMENT)
    if status != 200 or not dane:
        raise ValueError(f"HTTP {status}")
    rodzaj = rodzaj_pliku(koncowy, typ, dane)
    sekcje, info = [], {"status": status, "dokumenty": 0}
    szukaj, maks_stron = cel.get("szukaj"), MAKS_STRON_SZUKANIA if cel.get("szukaj") else MAKS_STRON_PDF

    def dodaj_fragmenty(akapity_tekstu):
        trafienia = fragmenty(" ".join(akapity_tekstu), szukaj) if szukaj else []
        if szukaj:
            sekcje.extend(["", f"## Fragmenty z hasłami „{szukaj}”", ""] + ([f"- {t}" for t in trafienia] or ["(brak trafień)"]))

    def dodaj_udzial(zebrane):
        sekcje.extend(["", "## Limit wniosków i partnerzy", ""] + ([f"- {z}" for z in dict.fromkeys(zebrane)]
                                                                   or ["(nic w przeczytanym tekście – sprawdź w regulaminie)"]))
    przekierowanie = f" (przekierowanie: {koncowy})" if norm(koncowy) != norm(cel["url"]) else ""
    if rodzaj == "html":
        if len(dane) > MAKS_HTML:
            raise ValueError(f"strona większa niż {MAKS_HTML // 1_000_000} MB")
        strona = czytaj_html(dekoduj(dane, typ), koncowy)
        poczatek, wazne = wyciag(strona["akapity"])
        sekcje.append(f"- tytuł strony: {strona['tytul'] or '–'}{przekierowanie}")
        sekcje += ["", "## Początek treści", "", poczatek or "(strona bez tekstu – być może treść ładuje się skryptem)"]
        if wazne:
            sekcje += ["", "## Dalej: zdania z datami, kwotami i warunkami", ""] + [f"- {z}" for z in wazne]
        dodaj_fragmenty(strona["akapity"])
        udzial = o_udziale(strona["akapity"])
        for dok in wybierz_dokumenty(strona["wszystkie_linki"], koncowy):
            sekcje += ["", f"## Dokument: {dok['tekst'] or 'bez nazwy'}", "", f"- adres: {dok['url']}"]
            try:
                opis, akapity_dok = czytaj_dokument(dok["url"], pobieranie_pliku, maks_stron)
                pocz_dok, wazne_dok = wyciag(akapity_dok, POCZATEK // 2, MAKS_ZDAN // 2)
                sekcje += [f"- rodzaj: {opis}", "", pocz_dok] + ([""] + [f"- {z}" for z in wazne_dok] if wazne_dok else [])
                dodaj_fragmenty(akapity_dok)
                udzial += o_udziale(akapity_dok)
                info["dokumenty"] += 1
            except Exception as blad:  # noqa: BLE001 – fiszka strony zostaje i bez dokumentu
                sekcje.append(f"- nie odczytano: {blad}")
        dodaj_udzial(udzial)
        odnosniki, widziane = [], {norm(cel["url"]), norm(koncowy)}
        for l in strona["linki"]:
            if norm(l["url"]) not in widziane and l["tekst"]:
                widziane.add(norm(l["url"]))
                odnosniki.append(f"- {l['tekst']} – {l['url']}")
        if odnosniki:
            sekcje += ["", "## Odnośniki na stronie", ""] + odnosniki[:MAKS_ODNOSNIKOW]
    elif rodzaj in ("pdf", "docx"):
        opis, akapity_dok = czytaj_dokument(cel["url"], lambda adres, limit: (status, koncowy, typ, dane), maks_stron)
        poczatek, wazne = wyciag(akapity_dok)
        sekcje += [f"- rodzaj: {opis}{przekierowanie}", "", "## Początek treści", "", poczatek]
        if wazne:
            sekcje += ["", "## Dalej: zdania z datami, kwotami i warunkami", ""] + [f"- {z}" for z in wazne]
        dodaj_fragmenty(akapity_dok)
        dodaj_udzial(o_udziale(akapity_dok))
    else:
        raise ValueError(f"nieobsługiwany rodzaj treści ({typ or 'brak typu'})")
    return "\n".join(sekcje).strip() + "\n", info


def cele_fiszek(dzis, kolejka):
    """Pozycje kolejki i wiersze krajowe do przeglądu (przewidywane, oczekiwane albo z terminem w ciągu DNI_PRZEGLADU dni)."""
    cele, widziane = [], set()
    for k in kolejka:
        if norm(k.get("url")).startswith("http") and norm(k["url"]) not in widziane:
            widziane.add(norm(k["url"]))
            cele.append({"url": k["url"], "tekst": k.get("tekst") or k["url"], "rodzaj": "kolejka",
                         "zrodlo": k.get("zrodlo"), "instytucja": k.get("instytucja"), "szukaj": k.get("szukaj")})
    granica = (dt.date.fromisoformat(dzis) + dt.timedelta(days=DNI_PRZEGLADU)).isoformat()
    sciezka = os.path.join(KATALOG, "data", "krajowe.csv")
    if os.path.exists(sciezka):
        with open(sciezka, encoding="utf-8-sig", newline="") as f:
            for w in csv.DictReader(f):
                terminy = re.findall(r"\d{4}-\d{2}-\d{2}", w.get("terminy") or "")
                if not (w.get("status") in ("przewidywany", "oczekiwany") and (not terminy or max(terminy) >= dzis)
                        or any(dzis <= t <= granica for t in terminy)):
                    continue
                if norm(w.get("link")).startswith("http") and norm(w["link"]) not in widziane:
                    widziane.add(norm(w["link"]))
                    cele.append({"url": w["link"], "tekst": w.get("nazwa") or w["link"], "rodzaj": "wiersz",
                                 "id": w.get("id"), "instytucja": w.get("instytucja")})
    return cele


def zaufane_adresy(katalog_fiszek, stary_spis):
    """Poziom 0: strony instytucji (stan źródeł, rejestr, data/krajowe.csv, data/sledzone.csv) i dokumenty naborów UE
    z Portalu F&T (data/dokumenty_ue.json); poziom 1: odnośniki z ich fiszek."""
    poziom0 = set()
    if os.path.isdir(STAN):
        for plik in os.listdir(STAN):
            stan = wczytaj(os.path.join(STAN, plik), {}) or {}
            poziom0 |= {norm(stan.get("adres")), norm(stan.get("adres_koncowy"))}
            poziom0 |= {norm(l.get("url")) for l in stan.get("linki", [])} | {norm(u) for u in stan.get("archiwum", [])}
    poziom0 |= {norm(u) for u in wczytaj(os.path.join(KATALOG, "data", "dokumenty_ue.json"), {}) or {}}
    for sciezka, kolumna in ((REJESTR, "adres"), (os.path.join(KATALOG, "data", "krajowe.csv"), "link"),
                             (os.path.join(KATALOG, "data", "sledzone.csv"), "link")):
        if os.path.exists(sciezka):
            with open(sciezka, encoding="utf-8-sig", newline="") as f:
                poziom0 |= {norm(w.get(kolumna)) for w in csv.DictReader(f)}
    poziom1 = set()
    for wpis in stary_spis:
        if wpis.get("plik") and wpis.get("poziom") == 0:
            try:
                with open(os.path.join(KATALOG, wpis["plik"]), encoding="utf-8") as f:
                    poziom1 |= {norm(u) for u in re.findall(r"(?m)(?:– |adres: )(https?://\S+)$", f.read())}
            except OSError:
                pass
    poziom0.discard("")
    return poziom0, poziom1 - poziom0


def fiszki(dzis, kolejka, pobieranie_pliku=pobierz_plik, odstep=1):
    katalog = os.path.join(KATALOG, "data", "zrodla", "fiszki")
    sciezka_spisu = os.path.join(katalog, "spis.json")
    stary_spis = wczytaj(sciezka_spisu, []) or []
    stare = {norm(w.get("url")): w for w in stary_spis}
    poziom0, poziom1 = zaufane_adresy(katalog, stary_spis)
    nowy_spis, pobrane, bledy = [], 0, 0
    for cel in cele_fiszek(dzis, kolejka):
        u = norm(cel["url"])
        poprzedni = stare.get(u) or {}
        wpis = {k: v for k, v in cel.items() if v is not None}
        poziom = 0 if u in poziom0 or bez_numeru_strony(u) in poziom0 else 1 if u in poziom1 else None
        if poziom is None:
            wpis.update({"plik": None, "sprawdzono": dzis,
                         "blad": "adres spoza stron instytucji (stan źródeł, zrodla.csv, krajowe.csv) i odnośników "
                                 "z ich fiszek – automat go nie pobiera"})
            nowy_spis.append(wpis)
            continue
        if (poprzedni.get("sprawdzono") == dzis and (poprzedni.get("plik") or poprzedni.get("blad"))
                and not poprzedni.get("ponowic")    # brak połączenia: następny przebieg tego dnia próbuje znowu
                and poprzedni.get("szukaj") == wpis.get("szukaj")):
            nowy_spis.append(dict(poprzedni, **wpis))   # sprawdzone dziś w poprzednim przebiegu
            continue
        plik = f"data/zrodla/fiszki/{klucz_fiszki(cel['url'])}.md"
        try:
            tresc, info = zbuduj_fiszke(cel, pobieranie_pliku)
            skrot = hashlib.sha1(tresc.encode("utf-8")).hexdigest()[:16]
            zmieniono = poprzedni.get("zmieniono") if poprzedni.get("skrot") == skrot and poprzedni.get("plik") else dzis
            if zmieniono == dzis or not os.path.exists(os.path.join(KATALOG, plik)):
                naglowek = [f"# {cel['tekst']}", "", f"- adres: {cel['url']}",
                            f"- dla: {'pozycja kolejki ze źródła ' + str(cel.get('zrodlo')) if cel['rodzaj'] == 'kolejka' else 'wiersz ' + str(cel.get('id')) + ' w data/krajowe.csv'}"
                            f" ({cel.get('instytucja') or '–'})",
                            f"- treść pobrana: {zmieniono} przez automat na GitHubie; ostatnie sprawdzenie – pole „sprawdzono” w spis.json",
                            "- to wyciąg, nie pełny tekst: przed dopisaniem naboru sprawdź, czy są w nim daty, godzina, wnioskodawcy i kwoty"]
                os.makedirs(katalog, exist_ok=True)
                with open(os.path.join(KATALOG, plik), "w", encoding="utf-8") as f:
                    f.write("\n".join(naglowek) + "\n" + tresc)
            wpis.update({"plik": plik, "poziom": poziom, "sprawdzono": dzis, "zmieniono": zmieniono, "skrot": skrot,
                         "status": info["status"], "dokumenty": info["dokumenty"]})
            pobrane += 1
        except Exception as blad:  # noqa: BLE001 – stara fiszka (jeśli jest) zostaje, z opisem błędu
            stary_plik = poprzedni.get("plik") if poprzedni.get("plik") and os.path.exists(os.path.join(KATALOG, poprzedni["plik"])) else None
            wpis.update({k: poprzedni[k] for k in ("zmieniono", "skrot", "status", "dokumenty") if k in poprzedni})
            wpis.update({"plik": stary_plik, "poziom": poziom, "sprawdzono": dzis, "blad": f"{type(blad).__name__}: {blad}"[:300]})
            if isinstance(blad, BrakPolaczenia):
                wpis["ponowic"] = True
            bledy += 1
        nowy_spis.append(wpis)
        time.sleep(odstep)
    uzywane = {os.path.basename(w["plik"]) for w in nowy_spis if w.get("plik")}
    if os.path.isdir(katalog):
        for plik in os.listdir(katalog):
            if plik.endswith(".md") and plik not in uzywane:
                os.remove(os.path.join(katalog, plik))
    if nowy_spis or os.path.exists(sciezka_spisu):
        zapisz(sciezka_spisu, nowy_spis)
    log(f"fiszki: {len(nowy_spis)} adresów; pobrano teraz: {pobrane}; błędy: {bledy}; "
        f"spoza źródeł: {sum(1 for w in nowy_spis if w.get('plik') is None and 'spoza' in (w.get('blad') or ''))}")
    for w in nowy_spis:
        if w.get("blad") and w.get("sprawdzono") == dzis:
            log(f"  fiszka {w['url']}: {w['blad']}")
    return nowy_spis


def main(dzis=None, pobieranie=pobierz, pobieranie_pliku=pobierz_plik):
    dzis = dzis or dt.date.today().isoformat()
    with open(REJESTR, encoding="utf-8", newline="") as f:
        zrodla = [w for w in csv.DictReader(f) if (w.get("adres") or "").startswith("http")]
    log(f"strażnik: {len(zrodla)} źródeł")
    kolejka = wczytaj(KOLEJKA, [])
    w_kolejce = {k["url"] for k in kolejka}
    dodane = 0
    for zrodlo in zrodla:
        przed = dodane
        try:
            for l in sprawdz_zrodlo(zrodlo, dzis, pobieranie):
                if l["url"] not in w_kolejce:
                    kolejka.append({"zrodlo": zrodlo["id"], "instytucja": zrodlo.get("instytucja"), "tekst": l["tekst"],
                                    "url": l["url"], "wykryto": dzis})
                    w_kolejce.add(l["url"])
                    dodane += 1
        except Exception as blad:  # jedno źródło nie może zatrzymać pozostałych
            log(f"  {zrodlo['id']}: BŁĄD {type(blad).__name__}: {blad}")
        if dodane > przed:   # od razu, żeby przerwany przebieg nie zgubił linków zapisanych już w stanie źródła
            zapisz(KOLEJKA, kolejka[-MAKS_KOLEJKA:])
        time.sleep(1)
    kolejka = kolejka[-MAKS_KOLEJKA:]
    zapisz(KOLEJKA, kolejka)
    log(f"strażnik: nowe pozycje w kolejce do sprawdzenia: {dodane} (razem w kolejce: {len(kolejka)})")
    if NIEDOSTEPNE:
        log("strażnik: brak połączenia, ponowi następny przebieg: " + ", ".join(sorted(NIEDOSTEPNE)))
    try:
        fiszki(dzis, kolejka, pobieranie_pliku)
    except Exception as blad:  # noqa: BLE001 – kolejka jest już zapisana; fiszki dorobi następny przebieg
        log(f"fiszki: BŁĄD {type(blad).__name__}: {blad}")
    with open(os.path.join(KATALOG, "data", "ostatnie_uruchomienie.txt"), "a", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
