#!/usr/bin/env python3
"""Radar naborów UŚ – składa kalendarz: tematy UE z automatu + nabory krajowe z pliku CSV.

Tylko dane publiczne. Uruchamiany po pobierz_nabory.py (GitHub Actions) i po każdej zmianie data/krajowe.csv.

Wejście:
  data/nabory.json   – tematy z Portalu F&T (wynik pobierz_nabory.py)
  data/meta.json     – meta automatu UE
  data/krajowe.csv   – nabory krajowe wpisywane ręcznie (NCN, NCBR, NAWA, FNP, MNiSW…)

Wynik:
  data/krajowe.json                – nabory krajowe po sprawdzeniu (do dopasowań)
  docs/nabory.json, docs/meta.json – dane dla strony z kalendarzem
  docs/kalendarz.ics               – subskrypcja: wszystkie terminy (tematy UE zgrupowane według naboru)
  docs/kalendarz-najwazniejsze.ics – subskrypcja: nabory krajowe, ERC, MSCA i Widening
"""
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys

KATALOG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DANE = os.path.join(KATALOG, "data")
STRONA = os.path.join(KATALOG, "docs")
ADRES_STRONY = "https://dawid-j-mat.github.io/radar-naborow-us/"

INSTYTUCJE = {
    "NCN": "Narodowe Centrum Nauki",
    "NCBR": "Narodowe Centrum Badań i Rozwoju",
    "NAWA": "Narodowa Agencja Wymiany Akademickiej",
    "FNP": "Fundacja na rzecz Nauki Polskiej",
    "MNISW": "Ministerstwo Nauki i Szkolnictwa Wyższego",
    "ABM": "Agencja Badań Medycznych",
}
PROGRAMY_UE = {
    "HORIZON": "Horyzont Europa", "DIGITAL": "Cyfrowa Europa", "LIFE": "LIFE", "ERASMUS": "Erasmus+",
    "CREA": "Kreatywna Europa", "CERV": "CERV", "EU4H": "EU4Health", "EDF": "Europejski Fundusz Obronny",
    "ESC": "Europejski Korpus Solidarności", "JUST": "Sprawiedliwość", "EURATOM": "Euratom",
    "SMP": "Jednolity Rynek", "CEF": "Łącząc Europę", "EMFAF": "EFMRA", "ISF": "Fundusz Bezpieczeństwa Wewnętrznego",
}
STATUSY = {"otwarty", "zapowiedziany", "przewidywany"}
NAJWAZNIEJSZE_FLAGI = {"ERC", "MSCA", "Widening"}
HORYZONT_MIESIECY = 18
LOG = []


def log(*czesci):
    linia = " ".join(str(c) for c in czesci)
    print(linia, flush=True)
    LOG.append(linia)


def wczytaj_json(sciezka, domyslnie=None):
    try:
        with open(sciezka, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return domyslnie


def zapisz_json(sciezka, obiekt):
    os.makedirs(os.path.dirname(sciezka), exist_ok=True)
    with open(sciezka, "w", encoding="utf-8") as f:
        json.dump(obiekt, f, ensure_ascii=False, indent=1)
        f.write("\n")


def data_iso(tekst):
    tekst = (tekst or "").strip()
    if not tekst:
        return None
    try:
        return dt.date.fromisoformat(tekst).isoformat()
    except ValueError:
        raise ValueError(f"zła data „{tekst}” (wymagany zapis RRRR-MM-DD)") from None


def dodaj_miesiace(data, n):
    rok, mies = divmod(data.month - 1 + n, 12)
    dzien = min(data.day, 28)
    return dt.date(data.year + rok, mies + 1, dzien)


# ---------- nabory krajowe ----------

def wczytaj_krajowe(sciezka, dzis):
    """Czyta CSV, odrzuca błędne wiersze (z wpisem w dzienniku) i nabory po terminie."""
    wynik, odrzucone, po_terminie = [], [], 0
    if not os.path.exists(sciezka):
        log(f"krajowe: brak pliku {os.path.relpath(sciezka, KATALOG)}")
        return wynik
    with open(sciezka, encoding="utf-8-sig", newline="") as f:
        for nr, w in enumerate(csv.DictReader(f), start=2):
            w = {k.strip(): (v or "").strip() for k, v in w.items() if k}
            try:
                ident = w["id"].upper()
                instytucja = w["instytucja"].upper()
                if not ident or not w["nazwa"]:
                    raise ValueError("brak id lub nazwy")
                if w["status"] not in STATUSY:
                    raise ValueError(f"status „{w['status']}” – dozwolone: {', '.join(sorted(STATUSY))}")
                terminy = [data_iso(t) for t in w["terminy"].split("|") if t.strip()]
                if not terminy:
                    raise ValueError("brak terminu")
                etapy = [e.strip() for e in w.get("etapy", "").split("|")] if w.get("etapy") else []
                if etapy and len(etapy) != len(terminy):
                    raise ValueError("liczba etapów różni się od liczby terminów")
                if not w["link"].startswith("https://"):
                    raise ValueError("link musi zaczynać się od https://")
                otwarcie = data_iso(w.get("otwarcie"))
                sprawdzono = data_iso(w.get("sprawdzono"))
            except (KeyError, ValueError) as blad:
                odrzucone.append(f"wiersz {nr}: {blad}")
                continue
            pary = sorted(zip(terminy, etapy or [""] * len(terminy)))
            if max(t for t, _ in pary) < dzis:
                po_terminie += 1
                continue
            status = w["status"]
            if status == "zapowiedziany" and otwarcie and otwarcie <= dzis:
                status = "otwarty"
            wynik.append({
                "id": ident,
                "tytul": w["nazwa"],
                "nabor": None,
                "program": instytucja,
                "program_nazwa": INSTYTUCJE.get(instytucja, instytucja),
                "obszar": None,
                "dzialanie": None,
                "status": "zapowiedziany" if status == "przewidywany" else status,
                "otwarcie": otwarcie,
                "terminy": [t for t, _ in pary],
                "etapy": [e for _, e in pary] if etapy else [],
                "godzina": w.get("godzina") or None,
                "budzet_tekst": w.get("budzet") or None,
                "opis": w.get("opis") or None,
                "orientacyjny": status == "przewidywany",
                "flagi": [],
                "link": w["link"],
                "zrodlo": "krajowe",
                "zrodlo_opis": w.get("zrodlo") or None,
                "sprawdzono": sprawdzono,
            })
    log(f"krajowe: {len(wynik)} aktualnych; po terminie: {po_terminie}; odrzucone: {len(odrzucone)}")
    for wpis in odrzucone:
        log("  odrzucony " + wpis)
    return wynik


# ---------- pliki kalendarza (iCalendar, RFC 5545) ----------

def ics_tekst(tekst):
    return (tekst or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def zawin(linia):
    """Dzieli linię na kawałki po maks. 75 bajtów (kolejne zaczynają się spacją)."""
    kawalki, biezacy, limit = [], "", 75
    for znak in linia:
        if len((biezacy + znak).encode("utf-8")) > limit:
            kawalki.append(biezacy)
            biezacy, limit = znak, 74
        else:
            biezacy += znak
    kawalki.append(biezacy)
    return "\r\n ".join(kawalki)


def nazwa_programu(r):
    if r.get("zrodlo") == "krajowe":
        return r.get("program") or "krajowy"
    klucz = re.sub(r"\d{4}$", "", r.get("program") or "").rstrip("+")
    return PROGRAMY_UE.get(klucz) or (r.get("program_nazwa") or klucz or "UE").split(" (")[0]


def odmiana(n, jeden, kilka, wiele):
    if n == 1:
        return jeden
    d, s = n % 10, n % 100
    return kilka if 2 <= d <= 4 and not 12 <= s <= 14 else wiele


def wydarzenia(tematy_ue, krajowe, dzis, granica):
    """Zwraca listę wydarzeń: tematy UE jednego naboru z tym samym terminem razem, nabory krajowe osobno."""
    grupy = {}
    for r in tematy_ue:
        for termin in r.get("terminy") or []:
            if dzis <= termin <= granica:
                grupy.setdefault((r.get("nabor") or r["id"], termin), []).append(r)
    wynik = []
    for (nabor, termin), tematy in grupy.items():
        tematy.sort(key=lambda t: t["id"])
        program = nazwa_programu(tematy[0])
        if len(tematy) == 1:
            t = tematy[0]
            etap = " (etap 1)" if len(t.get("terminy") or []) > 1 and termin == t["terminy"][0] else ""
            tytul = f"{program}: {t.get('tytul') or t['id']} – termin{etap}"
            url = t["link"]
        else:
            ile = f"{len(tematy)} {odmiana(len(tematy), 'temat', 'tematy', 'tematów')}"
            nazwa = (tematy[0].get("nabor_tytul") or "").strip()
            if nazwa and not re.match(r"(?i)^call\s*\d", nazwa):
                tytul = f"{program}: {nazwa} – termin ({ile})"
            else:
                tytul = f"{program}: nabór {nabor}{f' ({nazwa})' if nazwa else ''} – termin ({ile})"
            url = ADRES_STRONY + "?q=" + nabor
        linie = [f"Nabór {nabor}" + (f": {tematy[0]['nabor_tytul']}" if tematy[0].get("nabor_tytul") else "")]
        linie += [f"• {t.get('tytul') or t['id']} ({t['id']})" for t in tematy[:15]]
        if len(tematy) > 15:
            linie.append(f"… i {len(tematy) - 15} innych")
        linie.append("Szczegóły: " + url)
        flagi = {f for t in tematy for f in t.get("flagi") or []}
        wynik.append({"klucz": f"{nabor}|{termin}", "data": termin, "tytul": tytul, "opis": "\n".join(linie),
                      "url": url, "najwazniejsze": bool(flagi & NAJWAZNIEJSZE_FLAGI)})
    for r in krajowe:
        etapy = r.get("etapy") or [""] * len(r["terminy"])
        for termin, etap in zip(r["terminy"], etapy):
            if not dzis <= termin <= granica:
                continue
            dopisek = etap or "termin"
            if r.get("orientacyjny"):
                dopisek += " orientacyjny" if dopisek == "termin" else " (termin orientacyjny)"
            godzina = f" Godzina: {r['godzina']}." if r.get("godzina") else ""
            wynik.append({"klucz": f"{r['id']}|{termin}", "data": termin,
                          "tytul": f"{r['program']}: {r['tytul']} – {dopisek}",
                          "opis": f"{r.get('opis') or ''}{godzina}\nSzczegóły: {r['link']}",
                          "url": r["link"], "najwazniejsze": True})
    wynik.sort(key=lambda w: (w["data"], w["tytul"]))
    return wynik


def plik_ics(lista, nazwa, opis, teraz):
    stempel = teraz.strftime("%Y%m%dT%H%M%SZ")
    linie = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Uniwersytet Slaski//Radar naborow//PL", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:" + ics_tekst(nazwa), "X-WR-CALDESC:" + ics_tekst(opis),
             "X-WR-TIMEZONE:Europe/Warsaw", "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H"]
    for w in lista:
        poczatek = dt.date.fromisoformat(w["data"])
        uid = hashlib.sha1(w["klucz"].encode("utf-8")).hexdigest()[:20] + "@radar-naborow-us"
        linie += ["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + stempel,
                  "DTSTART;VALUE=DATE:" + poczatek.strftime("%Y%m%d"),
                  "DTEND;VALUE=DATE:" + (poczatek + dt.timedelta(days=1)).strftime("%Y%m%d"),
                  "SUMMARY:" + ics_tekst(w["tytul"]), "DESCRIPTION:" + ics_tekst(w["opis"]),
                  "URL:" + w["url"], "TRANSP:TRANSPARENT", "END:VEVENT"]
    linie.append("END:VCALENDAR")
    return "\r\n".join(zawin(l) for l in linie) + "\r\n"


# ---------- program główny ----------

def main(dzis=None):
    teraz = dt.datetime.now(dt.timezone.utc)
    dzis_d = dt.date.fromisoformat(dzis) if dzis else teraz.date()
    dzis = dzis_d.isoformat()
    granica = dodaj_miesiace(dzis_d, HORYZONT_MIESIECY).isoformat()

    tematy_ue = wczytaj_json(os.path.join(DANE, "nabory.json"), [])
    meta = wczytaj_json(os.path.join(DANE, "meta.json"), {}) or {}
    krajowe = wczytaj_krajowe(os.path.join(DANE, "krajowe.csv"), dzis)
    log(f"UE: {len(tematy_ue)} tematów z automatu")

    razem = [dict(r, zrodlo="ue") for r in tematy_ue] + krajowe
    razem.sort(key=lambda r: (next((t for t in r.get("terminy") or [] if t >= dzis), "9999-12-31"), r["id"]))

    lista = wydarzenia(tematy_ue, krajowe, dzis, granica)
    najwazniejsze = [w for w in lista if w["najwazniejsze"]]
    pliki = {
        "kalendarz.ics": plik_ics(lista, "Radar naborów UŚ – wszystkie terminy",
                                  "Terminy naborów UE (tematy jednego naboru razem) i krajowych. " + ADRES_STRONY, teraz),
        "kalendarz-najwazniejsze.ics": plik_ics(najwazniejsze, "Radar naborów UŚ – najważniejsze",
                                                "Nabory krajowe oraz ERC, MSCA i Widening. " + ADRES_STRONY, teraz),
    }
    wg_instytucji = {}
    for r in krajowe:
        wg_instytucji[r["program"]] = wg_instytucji.get(r["program"], 0) + 1
    meta = dict(meta)
    meta["krajowe"] = {
        "liczba": len(krajowe),
        "wg_instytucji": wg_instytucji,
        "orientacyjne": sum(1 for r in krajowe if r["orientacyjny"]),
        "sprawdzono": max((r["sprawdzono"] for r in krajowe if r["sprawdzono"]), default=None),
    }
    meta["kalendarze"] = {"kalendarz.ics": len(lista), "kalendarz-najwazniejsze.ics": len(najwazniejsze)}
    meta["strona_zlozona"] = teraz.isoformat(timespec="seconds")

    zapisz_json(os.path.join(DANE, "krajowe.json"), krajowe)
    zapisz_json(os.path.join(STRONA, "nabory.json"), razem)
    zapisz_json(os.path.join(STRONA, "meta.json"), meta)
    for nazwa, tresc in pliki.items():
        with open(os.path.join(STRONA, nazwa), "w", encoding="utf-8", newline="") as f:
            f.write(tresc)
    log(f"kalendarz: {len(razem)} pozycji na stronie; wydarzenia: {len(lista)} (najważniejsze: {len(najwazniejsze)})")
    with open(os.path.join(DANE, "ostatnie_uruchomienie.txt"), "a", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
