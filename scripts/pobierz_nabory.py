#!/usr/bin/env python3
"""Radar naborów UŚ – pobiera otwarte i zapowiedziane tematy z Portalu Funding & Tenders KE.

Tylko dane publiczne. Uruchamiany codziennie przez GitHub Actions (.github/workflows/radar.yml).

Wynik:
  data/nabory.json                – lista tematów (lekka: kalendarz i radar)
  data/szczegoly/<ID>.json        – opis tematu, słowa kluczowe, tagi, warunki, adresy dokumentów naboru
  data/dokumenty_ue.json          – wyciągi z dokumentów naborów: skład konsorcjum i limit wniosków (dokumenty_naborow.py)
  data/inne.json                  – pozostałe wyniki wyszukiwarki (np. finansowanie kaskadowe)
  data/kaskadowe.json             – trwające nabory kaskadowe (granty z projektów UE) z opisem, dla asystenta AI
  data/meta.json                  – data aktualizacji i liczby
  data/ostatnie_uruchomienie.txt  – dziennik ostatniego uruchomienia

Stronę z kalendarzem (docs/) składa potem scripts/kalendarz.py – dokłada nabory krajowe i pliki .ics.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

KATALOG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KATALOG, "scripts"))
import dokumenty_naborow  # noqa: E402 – moduł z tego samego katalogu

DANE = os.path.join(KATALOG, "data")
SZCZEGOLY = os.path.join(DANE, "szczegoly")

SEARCH_URL = "https://api.tech.ec.europa.eu/search-api/prod/rest/search"
DETAILS_URL = "https://ec.europa.eu/info/funding-tenders/opportunities/data/topicDetails/{}.json"
TOPIC_URL = "https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/opportunities/topic-details/{}"
STATUSY = {"31094501": "zapowiedziany", "31094502": "otwarty", "31094503": "zamknięty"}
UA = "radar-naborow-us/0.1 (prototyp Dzialu Nauki Uniwersytetu Slaskiego; github.com/dawid-j-mat/radar-naborow-us)"
ROZMIAR_STRONY = 100

LOG = []


def log(*czesci):
    linia = " ".join(str(c) for c in czesci)
    print(linia, flush=True)
    LOG.append(linia)


SESJA = requests.Session()
SESJA.headers.update({"User-Agent": UA, "Accept": "application/json"})


def pierwszy(wartosc):
    if isinstance(wartosc, list):
        return wartosc[0] if wartosc else None
    return wartosc


def zapisz_json(sciezka, obiekt):
    os.makedirs(os.path.dirname(sciezka), exist_ok=True)
    with open(sciezka, "w", encoding="utf-8") as f:
        json.dump(obiekt, f, ensure_ascii=False, indent=1)
        f.write("\n")


def wczytaj_json(sciezka, domyslnie=None):
    try:
        with open(sciezka, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return domyslnie


# ---------- wyszukiwarka portalu ----------

def szukaj_strona(numer):
    zapytanie = {"bool": {"must": [
        {"terms": {"type": ["1", "2", "8"]}},
        {"terms": {"status": ["31094501", "31094502"]}},
    ]}}
    pliki = {
        "query": ("blob", json.dumps(zapytanie), "application/json"),
        "languages": ("blob", json.dumps(["en"]), "application/json"),
        "sort": ("blob", json.dumps({"order": "DESC", "field": "startDate"}), "application/json"),
    }
    parametry = {"apiKey": "SEDIA", "text": "***", "pageSize": str(ROZMIAR_STRONY), "pageNumber": str(numer)}
    for proba in range(4):
        try:
            odp = SESJA.post(SEARCH_URL, params=parametry, files=pliki, timeout=90)
            if odp.status_code == 200:
                return odp.json()
            log(f"wyszukiwarka: strona {numer}, HTTP {odp.status_code}: {odp.text[:300]}")
        except (requests.RequestException, ValueError) as blad:
            log(f"wyszukiwarka: strona {numer}, błąd: {blad}")
        time.sleep(5 * (proba + 1))
    raise RuntimeError(f"wyszukiwarka nie odpowiedziała (strona {numer})")


def kaskadowy(wynik, metadane, ident, status):
    """Nabór kaskadowy (typ 8): projekt UE rozdziela część swojego budżetu w otwartym naborze.
    Zapisuje wszystkie krótkie pola wyszukiwarki, bo portal nie udostępnia dla nich osobnego pliku szczegółów."""
    pola = {}
    for klucz, wartosc in sorted(metadane.items()):
        tekst = " | ".join(str(w) for w in wartosc) if isinstance(wartosc, list) else str(wartosc)
        tekst = tekst_z_html(tekst)
        if tekst and not klucz.startswith("es_"):
            pola[klucz] = tekst[:4000]
    return {"id": ident or None, "tytul": pierwszy(metadane.get("title")) or wynik.get("title") or wynik.get("summary"),
            "status": status, "termin": (pierwszy(metadane.get("deadlineDate")) or "")[:10] or None,
            "link": wynik.get("url"), "odnosnik": wynik.get("reference"), "pola": pola}


def lista_tematow(kaskadowe=None):
    """Zwraca (tematy, inne): tematy to słownik ID -> status z wyszukiwarki. Do listy kaskadowe (jeśli jest podana)
    dopisuje nabory kaskadowe, których termin jeszcze nie minął."""
    tematy, inne, razem, numer = {}, [], None, 1
    dzis = dt.date.today().isoformat()
    while True:
        odp = szukaj_strona(numer)
        wyniki = odp.get("results") or []
        if razem is None:
            razem = odp.get("totalResults")
            log(f"wyszukiwarka: totalResults = {razem}")
            if wyniki:
                metadane = wyniki[0].get("metadata") or {}
                log("wyszukiwarka: klucze metadanych pierwszego wyniku: " + ", ".join(sorted(metadane)[:80]))
        for wynik in wyniki:
            metadane = wynik.get("metadata") or {}
            typ = str(pierwszy(metadane.get("type")) or "")
            ident = (pierwszy(metadane.get("identifier")) or "").strip()
            if not ident:
                trafienie = re.search(r"topic-details/([^/?#]+)", wynik.get("url") or "")
                ident = trafienie.group(1) if trafienie else ""
            ident = ident.upper()
            kod = str(pierwszy(metadane.get("status")) or "")
            status = STATUSY.get(kod, kod)
            if typ == "1" and ident:
                tematy.setdefault(ident, status)
            else:
                inne.append({
                    "typ": typ,
                    "id": ident or None,
                    "tytul": pierwszy(metadane.get("title")) or wynik.get("title") or wynik.get("summary"),
                    "status": status,
                    "termin": pierwszy(metadane.get("deadlineDate")),
                    "link": wynik.get("url"),
                })
                if typ == "8" and kaskadowe is not None:
                    k = kaskadowy(wynik, metadane, ident, status)
                    if (k["termin"] or "") >= dzis:
                        kaskadowe.append(k)
        if not wyniki or (razem and numer * ROZMIAR_STRONY >= int(razem)) or numer >= 80:
            break
        numer += 1
        time.sleep(0.5)
    return tematy, inne


# ---------- szczegóły tematu ----------

def pobierz_szczegoly(ident):
    url = DETAILS_URL.format(ident.lower())
    for proba in range(3):
        try:
            odp = SESJA.get(url, timeout=60)
            if odp.status_code == 200:
                dane = odp.json()
                return dane.get("TopicDetails") if isinstance(dane, dict) else None
            if odp.status_code == 404:
                return None
        except (requests.RequestException, ValueError):
            pass
        time.sleep(2 * (proba + 1))
    return None


def data_z_ms(wartosc):
    try:
        return dt.datetime.fromtimestamp(int(str(wartosc)) / 1000, tz=dt.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def tekst_z_html(tresc):
    if not tresc:
        return ""
    tekst = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", tresc)
    tekst = re.sub(r"(?i)<li[^>]*>", "• ", tekst)
    tekst = re.sub(r"<[^>]+>", "", tekst)
    tekst = html.unescape(tekst)
    tekst = re.sub(r"[ \t\xa0]+", " ", tekst)
    tekst = re.sub(r"\s*\n\s*", "\n", tekst)
    return tekst.strip()


def budzet_tematu(szcz, ident):
    mapa = (szcz.get("budgetOverviewJSONItem") or {}).get("budgetTopicActionMap") or {}
    suma, granty, kwota_min, kwota_max, model, jest = 0.0, None, None, None, None, False
    widziane = set()
    for pozycje in (mapa.values() if isinstance(mapa, dict) else []):
        for poz in (pozycje if isinstance(pozycje, list) else []):
            if not isinstance(poz, dict):
                continue
            if (poz.get("action") or "").split(" - ")[0].strip().upper() != ident:
                continue
            jest = True
            # Ten sam budżet bywa powtórzony dla kilku rodzajów działań jednego tematu
            # (np. MSCA DN, DN-JD, DN-ID) – liczymy go raz. Różne terminy (cut-offy) sumujemy.
            terminy_poz = tuple(poz.get("deadlineDates") or [])
            for rok, kwota in (poz.get("budgetYearMap") or {}).items():
                klucz = (terminy_poz, rok, str(kwota))
                if klucz in widziane:
                    continue
                widziane.add(klucz)
                try:
                    suma += float(kwota)
                except (TypeError, ValueError):
                    pass
            granty = granty if granty is not None else poz.get("expectedGrants")
            kwota_min = kwota_min if kwota_min is not None else poz.get("minContribution")
            kwota_max = kwota_max if kwota_max is not None else poz.get("maxContribution")
            model = model or poz.get("deadlineModel")
    if not jest:
        return {}
    return {"budzet_eur": round(suma) or None, "granty": granty,
            "kwota_min_eur": kwota_min, "kwota_max_eur": kwota_max, "model": model}


def normalizuj(szcz, status_wyszukiwarki=None):
    ident = (szcz.get("identifier") or "").strip().upper()
    akcje = [a for a in (szcz.get("actions") or []) if isinstance(a, dict)]
    statusy = {((a.get("status") or {}).get("abbreviation") or "").lower() for a in akcje}
    if "open" in statusy:
        status = "otwarty"
    elif "forthcoming" in statusy:
        status = "zapowiedziany"
    elif "closed" in statusy:
        status = "zamknięty"
    else:
        status = status_wyszukiwarki
    terminy = sorted({d for a in akcje for d in (data_z_ms(x) for x in (a.get("deadlineDates") or [])) if d})
    otwarcia = [d for d in (data_z_ms(a.get("plannedOpeningDate")) for a in akcje) if d]
    dzialania = sorted({t.get("typeOfAction") for a in akcje for t in (a.get("types") or [])
                        if isinstance(t, dict) and t.get("typeOfAction")})
    podzial = [p for p in (szcz.get("programmeDivision") or []) if isinstance(p, dict)]
    skroty = [p.get("abbreviation") or "" for p in podzial]
    program = szcz.get("frameworkProgramme") or {}
    tagi = szcz.get("tags") or []
    tagi_male = {t.lower() for t in tagi}
    opis = tekst_z_html(szcz.get("description"))
    budzet = budzet_tematu(szcz, ident)

    flagi = []
    if "ssh" in tagi_male or "social sciences and humanities" in tagi_male or re.search(r"contribution of SSH", opis):
        flagi.append("SSH")
    if any(s.startswith("HORIZON.4") for s in skroty) or "WIDERA" in ident:
        flagi.append("Widening")
    if ident.startswith("HORIZON-MSCA"):
        flagi.append("MSCA")
    if ident.startswith("ERC-"):
        flagi.append("ERC")
    if any(isinstance(m, dict) and "-LS" in (m.get("abbreviation") or "") for m in (szcz.get("topicMGAs") or [])):
        flagi.append("ryczałt")
    if re.search(r"financial support to third parties", opis, re.I):
        flagi.append("FSTP")

    lekki = {
        "id": ident,
        "tytul": (szcz.get("title") or "").strip(),
        "nabor": szcz.get("callIdentifier"),
        "nabor_tytul": szcz.get("callTitle"),
        "program": program.get("abbreviation"),
        "program_nazwa": program.get("description"),
        "obszar": podzial[-1].get("description") if podzial else None,
        "dzialanie": dzialania[0] if dzialania else None,
        "status": status,
        "otwarcie": min(otwarcia) if otwarcia else None,
        "terminy": terminy,
        "model": budzet.get("model"),
        "budzet_eur": budzet.get("budzet_eur"),
        "granty": budzet.get("granty"),
        "kwota_min_eur": budzet.get("kwota_min_eur"),
        "kwota_max_eur": budzet.get("kwota_max_eur"),
        "flagi": flagi,
        "link": TOPIC_URL.format(ident.lower()),
    }
    pelny = dict(lekki)
    pelny.update({
        "publikacja": data_z_ms(szcz.get("publicationDateLong")),
        "obszary": [p.get("description") for p in podzial],
        "dzialania": dzialania,
        "slowa_kluczowe": szcz.get("keywords") or [],
        "tagi": tagi,
        "opis": opis,
        "warunki": tekst_z_html(szcz.get("conditions")),
        "dokumenty": dokumenty_naborow.odnosniki(szcz.get("conditions")),
    })
    return lekki, pelny


def aktualny(rekord):
    """Temat otwarty lub zapowiedziany, z terminem w przyszłości (albo jeszcze bez terminu)."""
    if rekord.get("status") == "zamknięty":
        return False
    terminy = rekord.get("terminy") or []
    return not terminy or max(terminy) >= dt.date.today().isoformat()


def nazwa_pliku(ident):
    return re.sub(r"[^A-Za-z0-9._-]", "_", ident) + ".json"


def klucz_sortowania(rekord):
    dzis = dt.date.today().isoformat()
    przyszle = [t for t in rekord.get("terminy") or [] if t >= dzis]
    return (przyszle[0] if przyszle else "9999-12-31", rekord["id"])


# ---------- program główny ----------

def zapisz_dziennik():
    os.makedirs(DANE, exist_ok=True)
    with open(os.path.join(DANE, "ostatnie_uruchomienie.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")


def main():
    start = time.time()
    log(f"start: {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}")
    try:
        kaskadowe = []
        tematy, inne = lista_tematow(kaskadowe)
    except Exception as blad:  # noqa: BLE001 – dziennik ma pokazać każdy błąd
        log(f"BŁĄD: {blad}")
        zapisz_dziennik()
        return 1
    log(f"tematy do pobrania: {len(tematy)}; inne wyniki wyszukiwarki: {len(inne)}")

    lekkie, pelne, braki, nieaktualne, bledy = [], [], [], [], []
    with ThreadPoolExecutor(max_workers=6) as pula:
        zadania = {pula.submit(pobierz_szczegoly, ident): ident for ident in tematy}
        for zadanie in as_completed(zadania):
            ident = zadania[zadanie]
            try:
                szcz = zadanie.result()
                if not szcz:
                    braki.append(ident)
                    continue
                lekki, pelny = normalizuj(szcz, tematy[ident])
            except Exception as blad:  # noqa: BLE001 – jeden zły temat nie może zatrzymać całości
                bledy.append(f"{ident}: {type(blad).__name__}: {blad}")
                continue
            if not aktualny(lekki):
                nieaktualne.append(ident)
                continue
            lekkie.append(lekki)
            pelne.append({"id": lekki["id"], "dokumenty": pelny["dokumenty"]})
            zapisz_json(os.path.join(SZCZEGOLY, nazwa_pliku(lekki["id"])), pelny)
    lekkie.sort(key=klucz_sortowania)
    log(f"aktualne tematy: {len(lekkie)}; nieaktualne (zamknięte lub po terminie): {len(nieaktualne)}; "
        f"bez szczegółów: {len(braki)} {sorted(braki)[:10]}; błędy: {len(bledy)}")
    for wpis in bledy[:20]:
        log("  błąd: " + wpis)

    poprzednie = wczytaj_json(os.path.join(DANE, "nabory.json"), [])
    if len(poprzednie) > 50 and len(lekkie) < 0.5 * len(poprzednie):
        log(f"BŁĄD: tylko {len(lekkie)} tematów wobec {len(poprzednie)} poprzednio – nie nadpisuję danych")
        zapisz_dziennik()
        return 1

    aktualne = {nazwa_pliku(r["id"]) for r in lekkie}
    if os.path.isdir(SZCZEGOLY):
        for plik in os.listdir(SZCZEGOLY):
            if plik.endswith(".json") and plik not in aktualne:
                os.remove(os.path.join(SZCZEGOLY, plik))

    def policz(klucz):
        wynik = {}
        for r in lekkie:
            wynik[r.get(klucz) or "brak"] = wynik.get(r.get(klucz) or "brak", 0) + 1
        return dict(sorted(wynik.items(), key=lambda kv: -kv[1]))

    meta = {
        "aktualizacja": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "zrodlo": "Portal Funding & Tenders Komisji Europejskiej (dane publiczne)",
        "liczba_tematow": len(lekkie),
        "wg_statusu": policz("status"),
        "wg_programu": policz("program"),
        "z_flaga_ssh": sum(1 for r in lekkie if "SSH" in r["flagi"]),
        "inne_wyniki": len(inne),
        "nieaktualne": len(nieaktualne),
        "bledy": len(bledy),
        "czas_s": round(time.time() - start, 1),
    }
    zapisz_json(os.path.join(DANE, "nabory.json"), lekkie)
    zapisz_json(os.path.join(DANE, "inne.json"), inne)
    kaskadowe.sort(key=lambda k: (k["termin"], k["link"] or ""))
    zapisz_json(os.path.join(DANE, "kaskadowe.json"), kaskadowe)
    log(f"nabory kaskadowe z terminem w przyszłości: {len(kaskadowe)}")
    try:
        dokumenty_naborow.uzupelnij(pelne, os.path.join(DANE, "dokumenty_ue.json"), dt.date.today().isoformat(), log=log)
    except Exception as blad:  # noqa: BLE001 – tematy są już zapisane; wyciągi z dokumentów dorobi następny przebieg
        log(f"dokumenty naborów UE: BŁĄD {type(blad).__name__}: {blad}")
    zapisz_json(os.path.join(DANE, "meta.json"), meta)
    log("meta: " + json.dumps(meta, ensure_ascii=False))
    zapisz_dziennik()
    return 0


if __name__ == "__main__":
    try:
        KOD = main()
    except Exception:  # noqa: BLE001 – dziennik ma pokazać każdy błąd
        log("BŁĄD KRYTYCZNY:\n" + traceback.format_exc())
        zapisz_dziennik()
        KOD = 1
    sys.exit(KOD)
