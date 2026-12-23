#!/usr/bin/env python3
"""Radar grantowy UŚ – składa kalendarz: tematy UE z automatu + nabory krajowe z pliku CSV.

Tylko dane publiczne. Uruchamiany po pobierz_nabory.py (GitHub Actions) i po każdej zmianie data/krajowe.csv.

Wejście:
  data/nabory.json   – tematy z Portalu F&T (wynik pobierz_nabory.py)
  data/meta.json     – meta automatu UE
  data/krajowe.csv   – nabory krajowe wpisywane ręcznie (NCN, NCBR, NAWA, FNP, MNiSW…)
  data/programy_strategiczne.json – wykaz programów strategicznych Uczelni (zał. nr 11 do zarządzenia nr 113
                                    Rektora UŚ z 14 lipca 2025 r.) zapisany jako reguły
  data/tytuly_pl.json – polskie tytuły tematów UE i krótkie nazwy naborów (tłumaczenie robocze, uzupełnia asystent AI)

Wynik:
  data/krajowe.json                – nabory krajowe po sprawdzeniu (do dopasowań)
  data/historia.json               – kiedy każdy nabór pojawił się na radarze (znacznik „nowość”)
  docs/nabory.json, docs/meta.json – dane dla strony z kalendarzem (z dziedzinami, słowami kluczowymi i znacznikiem
                                     „strategiczny”)
  docs/kalendarz-strategiczne.ics  – subskrypcja: konkursy z programów strategicznych Uczelni
  docs/kalendarz-najwazniejsze.ics – ten sam kalendarz pod dawnym adresem (dla wcześniejszych subskrypcji)
  docs/kalendarz.ics               – wszystkie terminy (nie pokazujemy go na stronie; zostaje dla dawnych subskrypcji)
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
    "VISEGRAD": "Międzynarodowy Fundusz Wyszehradzki",
    "PNFN": "Polsko-Niemiecka Fundacja na rzecz Nauki",
    "COST": "COST – Europejska Współpraca w Dziedzinie Nauki i Technologii",
    "EMBO": "EMBO – Europejska Organizacja Biologii Molekularnej",
    "DAAD": "DAAD – Niemiecka Centrala Wymiany Akademickiej",
    "FULBRIGHT": "Polsko-Amerykańska Komisja Fulbrighta",
    "HUMBOLDT": "Fundacja Alexandra von Humboldta",
    "INTERREG": "Interreg – europejska współpraca terytorialna",
    "UW": "Uniwersytet Warszawski",
    "MKIDN": "Ministerstwo Kultury i Dziedzictwa Narodowego",
    "NCK": "Narodowe Centrum Kultury",
    "FRSE": "Fundacja Rozwoju Systemu Edukacji (Erasmus+ w Polsce)",
    "FESL": "Fundusze Europejskie dla Śląskiego 2021–2027",
    "GZM": "Górnośląsko-Zagłębiowska Metropolia",
    "MIEROSZEWSKI": "Centrum Dialogu im. Juliusza Mieroszewskiego",
    "FWPN": "Fundacja Współpracy Polsko-Niemieckiej",
    "PAU": "Polska Akademia Umiejętności",
    "WFOSIGW": "Wojewódzki Fundusz Ochrony Środowiska i Gospodarki Wodnej w Katowicach",
    "LOREAL": "L’Oréal-UNESCO Dla Kobiet i Nauki",
    "THYSSEN": "Fundacja Fritza Thyssena",
    "HENKEL": "Fundacja Gerdy Henkel",
    "WENNER-GREN": "Fundacja Wenner-Gren",
    "CLARIN": "CLARIN ERIC – infrastruktura językowa",
    "HFSP": "Human Frontier Science Program",
    "ESA": "Europejska Agencja Kosmiczna",
    "KASKADOWE": "Granty z projektów UE (finansowanie kaskadowe)",
    "EIT": "Europejski Instytut Innowacji i Technologii (EIT)",
}
PROGRAMY_UE = {
    "HORIZON": "Horyzont Europa", "DIGITAL": "Cyfrowa Europa", "LIFE": "LIFE", "ERASMUS": "Erasmus+",
    "CREA": "Kreatywna Europa", "CERV": "CERV", "EU4H": "EU4Health", "EDF": "Europejski Fundusz Obronny",
    "ESC": "Europejski Korpus Solidarności", "JUST": "Sprawiedliwość", "EURATOM": "Euratom",
    "SMP": "Jednolity Rynek", "CEF": "Łącząc Europę", "EMFAF": "EFMRA", "ISF": "Fundusz Bezpieczeństwa Wewnętrznego",
}
# Instytucje zagraniczne i międzynarodowe (poza programami UE z Portalu F&T) – ich nabory też są w data/krajowe.csv,
# ale strona oznacza je jako zagraniczne.
ZAGRANICZNE = {"VISEGRAD", "PNFN", "COST", "EMBO", "DAAD", "FULBRIGHT", "HUMBOLDT", "INTERREG", "FWPN", "THYSSEN", "HENKEL",
               "WENNER-GREN", "CLARIN", "HFSP", "ESA"}
# Pieniądze UE rozdzielane poza Portalem F&T: akcje Erasmus+ prowadzone przez agencję narodową (FRSE), granty kaskadowe
# z projektów i nabory EIT – strona pokazuje je wśród unijnych.
UNIJNE = {"FRSE", "KASKADOWE", "EIT"}
STATUSY = {"otwarty", "zapowiedziany", "przewidywany", "ciągły"}  # ciągły: wnioski na bieżąco; w „terminy” najwyżej koniec naboru
# Dziedziny (wg podziału w Polsce): H – humanistyczne i teologiczne, S – społeczne, P – ścisłe i przyrodnicze,
# I – inżynieryjno-techniczne, M – medyczne i o zdrowiu, A – sztuki; „*” – konkurs otwarty dla wszystkich dziedzin.
DZIEDZINY = {"H", "S", "P", "I", "M", "A"}
# Dla kogo (filtr na stronie): D – doktoranci, M – osoby w pierwszych latach po doktoracie, B – doświadczeni badacze,
# K – zespół w konsorcjum, U – uczelnia, wydział lub instytut jako wnioskodawca.
DLA_KOGO = {"D", "M", "B", "K", "U"}
START_RADARU = "2026-11-30"  # wszystko, co było na radarze w dniu startu, nie jest „nowością”
# Filary Horyzontu Europa według opisów z Portalu F&T (programmeDivision); gdy szczegółów brak – według kodu tematu.
FILARY_OPISY = {"Excellent Science": "I", "Global Challenges and European Industrial Competitiveness": "II",
                "Innovative Europe": "III", "Widening Participation and Strengthening the European Research Area": "ERA"}
FILARY_KODY = [(re.compile(r"^HORIZON-(CL\d|HLTH|MISS|JU-|EUSPA|NEB|NATURE|CID)"), "II"),
               (re.compile(r"^HORIZON-(EIC|EIE|EIT)"), "III"), (re.compile(r"^HORIZON-(MSCA|INFRA)|^ERC-"), "I"),
               (re.compile(r"^HORIZON-WIDERA"), "ERA")]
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
                ciagly = w["status"] == "ciągły"
                if not terminy and not ciagly:
                    raise ValueError("brak terminu")
                if ciagly and len(terminy) > 1:
                    raise ValueError("nabór ciągły: w kolumnie terminy najwyżej jedna data (koniec naboru)")
                etapy = [e.strip() for e in w.get("etapy", "").split("|")] if w.get("etapy") else []
                if etapy and len(etapy) != len(terminy):
                    raise ValueError("liczba etapów różni się od liczby terminów")
                if not w["link"].startswith("https://"):
                    raise ValueError("link musi zaczynać się od https://")
                otwarcie = data_iso(w.get("otwarcie"))
                sprawdzono = data_iso(w.get("sprawdzono"))
                ogloszono = data_iso(w.get("ogloszono"))
                dziedziny = [d.strip().upper() for d in (w.get("dziedziny") or "*").split("|") if d.strip()]
                if dziedziny != ["*"] and not set(dziedziny) <= DZIEDZINY:
                    raise ValueError(f"dziedziny „{w.get('dziedziny')}” – dozwolone: * albo H, S, P, I, M, A rozdzielone |")
                dla_kogo = [d.strip().upper() for d in (w.get("dla_kogo") or "").split("|") if d.strip()]
                if not set(dla_kogo) <= DLA_KOGO:
                    raise ValueError(f"dla_kogo „{w.get('dla_kogo')}” – dozwolone: D, M, B, K, U rozdzielone |")
            except (KeyError, ValueError) as blad:
                odrzucone.append(f"wiersz {nr}: {blad}")
                continue
            pary = sorted(zip(terminy, etapy or [""] * len(terminy)))
            koniec = max(terminy) if terminy else None
            if koniec and koniec < dzis:
                po_terminie += 1
                continue
            status = w["status"]
            if ciagly:
                status = "zapowiedziany" if otwarcie and otwarcie > dzis else "otwarty"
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
                "dziedziny": dziedziny,
                "flagi": [],
                "link": w["link"],
                "zrodlo": "krajowe",
                "zasieg": "zagraniczny" if instytucja in ZAGRANICZNE else "unijny" if instytucja in UNIJNE else "krajowy",
                "zrodlo_opis": w.get("zrodlo") or None,
                "sprawdzono": sprawdzono,
                "ogloszono": ogloszono,
                "ciagly": ciagly,
                "partnerstwo": (w.get("partnerstwo") or "").strip() or None,
                "dla_kogo": dla_kogo,
            })
    log(f"krajowe: {len(wynik)} aktualnych; po terminie: {po_terminie}; odrzucone: {len(odrzucone)}")
    for wpis in odrzucone:
        log("  odrzucony " + wpis)
    return wynik


# ---------- tematy UE: dziedziny i słowa kluczowe ----------

# Programy, które nie finansują badań (np. przemysł audiowizualny, punkty informacyjne, pomoc humanitarna):
# widać je na liście, ale nie po wybraniu dziedziny.
BEZ_DZIEDZINY = ("CREA-MEDIA", "ED-", "IMREG", "IMCAP", "HUMA", "ESC", "PPPA", "NDICI")


def dziedziny_ue(r):
    """Przybliżone przypisanie dziedzin na podstawie programu i obszaru tematu (do filtra na stronie)."""
    ident = (r.get("id") or "").upper()
    if ident.startswith(BEZ_DZIEDZINY):
        return []
    program = re.sub(r"\d{4}$", "", (r.get("program") or "").upper()).rstrip("+")
    nazwa = f"{r.get('nabor_tytul') or ''} {r.get('obszar') or ''}".upper()
    flagi = set(r.get("flagi") or [])
    if (ident.startswith("ERC-") or "MSCA" in ident or "WIDERA" in ident or "HORIZON-INFRA" in ident
            or flagi & {"ERC", "MSCA", "Widening"}):
        return ["*"]
    d = set()
    reguly = [
        ("HORIZON-HLTH", "MP"), ("HORIZON-CL2", "HS"), ("HORIZON-CL3", "SIP"), ("HORIZON-CL4", "IP"),
        ("HORIZON-CL5", "IP"), ("HORIZON-CL6", "P"), ("HORIZON-NEB", "HSIA"), ("HORIZON-EIC", "IPM"),
        ("HORIZON-EIE", "IS"), ("HORIZON-EIT", "IS"), ("HORIZON-JU", "IP"), ("HORIZON-MISS", "PIS"),
        ("HORIZON-NATURE", "PS"), ("HORIZON-BRIDGING", "SIP"),
    ]
    for prefiks, kody in reguly:
        if ident.startswith(prefiks):
            d |= set(kody)
    d |= {
        "EU4H": set("M"), "DIGITAL": set("IP"), "CREA": set("HA"), "CERV": set("SH"), "JUST": set("S"),
        "EDF": set("IP"), "ISF": set("SI"), "LIFE": set("P"), "EURATOM": set("PI"), "EMFAF": set("PS"),
        "JTM": set("SI"), "SMP": set("IS"), "CEF": set("I"), "RFCS": set("IP"), "EUBA": set("PM"),
        "ERASMUS": set("S"),
    }.get(program, set())
    if "CANCER" in nazwa or "HEALTH" in nazwa:
        d.add("M")
    if "SSH" in flagi:
        d |= {"H", "S"}
    if re.match(r"HORIZON-CL2-.*HERITAGE", ident):   # dziedzictwo, sztuka, przemysły kreatywne
        d.add("A")
    return sorted(d) if d else ["*"]


# Konkursy, w których uczelnia zwykle nie może być wnioskodawcą (dla firm, państw, producentów i dystrybutorów filmów,
# organizacji pomocowych). Strona domyślnie je pomija, a pokazuje po zaznaczeniu opcji w filtrach.
# Tu są całe rodziny konkursów; pojedyncze tematy z powodem wyłączenia zbiera data/nie_dla_uczelni.json.
NIE_DLA_UCZELNI = re.compile(
    r"^(INNOVFUND|JTM|HUMA|ESC|UCPM|ED-|PPPA-SPORT|EDF-EDIP|HORIZON-EIC-\d{4}-(ACCELERATOR|STEP|DEFENCE)|DIGITAL-JU-SME"
    r"|CREA-MEDIA-\d{4}-(TVONLINE|FILMOVE|FILMDIST|FILMSALES|CINNET|DEVVGIM|DEVSLATE|DEVMINISLATE|CODEV|FEST|MARKETNET|SUBOTT|VODMOD))")
ODWOLANY = re.compile(r"(?i)\bcancelled\b")


def dla_kogo_ue(r):
    """Dla kogo jest temat UE – orientacyjnie, według rodzaju działania. Większość to konsorcja kilku instytucji."""
    ident, dzialanie = (r.get("id") or "").upper(), (r.get("dzialanie") or "").upper()
    if "MSCA-PF" in dzialanie or re.match(r"ERC-\d{4}-STG", ident) or "WIDERA-2027-03" in ident:
        return ["M"]
    if re.match(r"ERC-\d{4}-COG", ident):
        return ["M", "B"]
    if ident.startswith("ERC-") or ident.endswith(("-CHAIR", "-MODULE")):
        return ["B"]
    if "COFUND" in dzialanie and "MSCA" in dzialanie:
        return ["U"]
    if ident.startswith("ERASMUS") or "MSCA" in ident or "WIDERA" in ident:
        return ["K", "U"]
    return ["K"]


def bez_twardych_spacji(tekst):
    """Tytuły z portalu miewają spacje niełamliwe – na telefonie rozpychałyby stronę."""
    return re.sub(r"[\s\u00a0\u2000-\u200b\u202f\u205f\u3000]+", " ", tekst or "").strip()


def slowa_kluczowe(ident):
    """Słowa kluczowe i tagi tematu z pliku szczegółów – do wyszukiwarki na stronie."""
    szcz = wczytaj_json(os.path.join(DANE, "szczegoly", re.sub(r"[^A-Za-z0-9._-]", "_", ident) + ".json"), {}) or {}
    widziane, wynik = set(), []
    for s in (szcz.get("slowa_kluczowe") or []) + (szcz.get("tagi") or []):
        s = str(s).strip()[:60]
        if s and s.lower() not in widziane:
            widziane.add(s.lower())
            wynik.append(s)
    return " · ".join(wynik)[:400] or None


def historia_naborow(razem, dzis):
    """Zapamiętuje, kiedy każdy nabór pierwszy raz pojawił się na radarze."""
    sciezka = os.path.join(DANE, "historia.json")
    historia = wczytaj_json(sciezka, None)
    pierwszy_raz = historia is None
    historia = historia or {}
    for r in razem:
        historia.setdefault(r["id"], START_RADARU if pierwszy_raz else dzis)
    zapisz_json(sciezka, dict(sorted(historia.items())))
    return historia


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


SKROTY = {"MNISW": "MNiSW", "VISEGRAD": "Fundusz Wyszehradzki", "FULBRIGHT": "Fulbright", "HUMBOLDT": "Fundacja Humboldta",
          "INTERREG": "Interreg", "FRSE": "Erasmus+", "MKIDN": "MKiDN", "FESL": "FE SL", "MIEROSZEWSKI": "Centrum Mieroszewskiego", "WFOSIGW": "WFOŚiGW",
          "LOREAL": "L’Oréal-UNESCO", "THYSSEN": "Fundacja Thyssena", "HENKEL": "Fundacja Gerdy Henkel",
          "WENNER-GREN": "Fundacja Wenner-Gren", "KASKADOWE": "Grant kaskadowy"}  # zapis instytucji w tytułach wydarzeń


def nazwa_programu(r):
    if r.get("zrodlo") == "krajowe":
        return SKROTY.get(r.get("program"), r.get("program") or "krajowy")
    klucz = re.sub(r"\d{4}$", "", r.get("program") or "").rstrip("+")
    return PROGRAMY_UE.get(klucz) or (r.get("program_nazwa") or klucz or "UE").split(" (")[0]


def odmiana(n, jeden, kilka, wiele):
    if n == 1:
        return jeden
    d, s = n % 10, n % 100
    return kilka if 2 <= d <= 4 and not 12 <= s <= 14 else wiele


# ---------- programy strategiczne Uczelni ----------

def nazwa_pliku_szczegolow(ident):
    return re.sub(r"[^A-Za-z0-9._-]", "_", ident) + ".json"


def filary_tematu(r):
    """Filary Horyzontu Europa tematu UE: I, II, III albo ERA (Widening i Europejska Przestrzeń Badawcza)."""
    if r.get("program") != "HORIZON" and not r["id"].startswith(("HORIZON-", "ERC-")):
        return []
    szcz = wczytaj_json(os.path.join(DANE, "szczegoly", nazwa_pliku_szczegolow(r["id"])), {}) or {}
    filary = {FILARY_OPISY[o] for o in szcz.get("obszary") or [] if o in FILARY_OPISY}
    if not filary:
        filary = {filar for wzor, filar in FILARY_KODY if wzor.search(r["id"])}
    return sorted(filary, key=["I", "II", "III", "ERA"].index)


def wczytaj_strategiczne(sciezka):
    dane = wczytaj_json(sciezka, None)
    if not dane:
        log("strategiczne: brak pliku z wykazem – zakładka „Strategiczne” będzie pusta")
        return {"reguly": {}}
    for regula in dane.get("reguly", {}).get("krajowe", []):
        regula["wzor"] = re.compile(regula["nazwa"])
    return dane


def strategiczny(r, wykaz):
    """Czy konkurs należy do programów z wykazu Uczelni (ERC, II i III filar HE, wskazane programy FNP)."""
    reguly = wykaz.get("reguly") or {}
    if r.get("zrodlo") == "krajowe":
        if reguly.get("krajowe_partnerstwa") and r.get("partnerstwo"):
            return True   # nabór partnerstwa europejskiego II filaru HE prowadzony przez NCN lub NCBR (ustalenie z 17.12.2026)
        return any(r.get("program") == regula["instytucja"] and regula["wzor"].search(r.get("tytul") or "")
                   for regula in reguly.get("krajowe", []))
    flagi = set(r.get("flagi") or [])
    if flagi & set(reguly.get("ue_flagi", [])):
        return True
    return bool(set(r.get("filary") or []) & set(reguly.get("ue_filary", [])))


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
            tytul = f"{program}: {t.get('tytul_pl') or t.get('tytul') or t['id']} – termin{etap}"
            url = t["link"]
        else:
            ile = f"{len(tematy)} {odmiana(len(tematy), 'temat', 'tematy', 'tematów')}"
            nazwa = (tematy[0].get("nabor_pl") or tematy[0].get("nabor_tytul") or "").strip()
            if nazwa and not re.match(r"(?i)^call\s*\d", nazwa):
                tytul = f"{program}: {nazwa} – termin ({ile})"
            else:
                tytul = f"{program}: nabór {nabor}{f' ({nazwa})' if nazwa else ''} – termin ({ile})"
            url = ADRES_STRONY + "?q=" + nabor
        linie = [f"Nabór {nabor}" + (f": {tematy[0]['nabor_tytul']}" if tematy[0].get("nabor_tytul") else "")]
        linie += [f"• {t.get('tytul_pl') or t.get('tytul') or t['id']} ({t['id']})" for t in tematy[:15]]
        if len(tematy) > 15:
            linie.append(f"… i {len(tematy) - 15} innych")
        linie.append("Szczegóły: " + url)
        wynik.append({"klucz": f"{nabor}|{termin}", "data": termin, "tytul": tytul, "opis": "\n".join(linie),
                      "url": url, "strategiczne": any(t.get("strategiczny") for t in tematy)})
    for r in krajowe:
        etapy = r.get("etapy") or [""] * len(r["terminy"])
        for termin, etap in zip(r["terminy"], etapy):
            if not dzis <= termin <= granica:
                continue
            dopisek = etap or ("koniec naboru" if r.get("ciagly") else "termin")
            if r.get("orientacyjny"):
                dopisek += " orientacyjny" if dopisek == "termin" else " (termin orientacyjny)"
            godzina = f" Godzina: {r['godzina']}." if r.get("godzina") else ""
            wynik.append({"klucz": f"{r['id']}|{termin}", "data": termin,
                          "tytul": f"{SKROTY.get(r['program'], r['program'])}: {r['tytul']} – {dopisek}",
                          "opis": f"{r.get('opis') or ''}{godzina}\nSzczegóły: {r['link']}",
                          "url": r["link"], "strategiczne": bool(r.get("strategiczny"))})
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
    wykaz = wczytaj_strategiczne(os.path.join(DANE, "programy_strategiczne.json"))
    log(f"UE: {len(tematy_ue)} tematów z automatu")
    odwolane = [r["id"] for r in tematy_ue if ODWOLANY.search(f"{r['id']} {r.get('tytul') or ''}".replace("-", " "))]
    tematy_ue = [r for r in tematy_ue if r["id"] not in odwolane]
    if odwolane:
        log(f"UE: pominięte tematy odwołane: {', '.join(odwolane)}")
    polskie = wczytaj_json(os.path.join(DANE, "tytuly_pl.json"), {}) or {}
    wylaczone = (wczytaj_json(os.path.join(DANE, "nie_dla_uczelni.json"), {}) or {}).get("tematy") or {}
    bez_polskiego = []
    for r in tematy_ue:
        r["tytul"] = bez_twardych_spacji(r.get("tytul"))
        r["filary"] = filary_tematu(r)
        r["dla_kogo"] = dla_kogo_ue(r)
        if NIE_DLA_UCZELNI.match(r["id"]) or r["id"] in wylaczone:
            r["nie_dla_uczelni"] = True
        wpis = (polskie.get("tytuly") or {}).get(r["id"]) or {}
        if wpis.get("pl") and bez_twardych_spacji(wpis.get("en")) == r["tytul"]:
            r["tytul_pl"] = wpis["pl"]
            if wpis.get("nazwa"):          # nazwa własna, np. ERC Consolidator Grant: zostaje po angielsku, z dopiskiem po polsku
                r["nazwa_wlasna"] = True
            if wpis.get("szukaj"):         # polskie słowa do wyszukiwarki, których nie ma w tytule
                r["szukaj_pl"] = wpis["szukaj"]
        else:
            bez_polskiego.append(r["id"])
        if (polskie.get("nabory") or {}).get(r.get("nabor")):
            r["nabor_pl"] = polskie["nabory"][r["nabor"]]
        if (polskie.get("obszary") or {}).get(r.get("obszar")):
            r["obszar_pl"] = polskie["obszary"][r["obszar"]]
    # lista dla asystenta: tematy, którym trzeba dopisać polski tytuł (nowe albo ze zmienionym tytułem oryginalnym)
    zapisz_json(os.path.join(DANE, "tytuly_do_tlumaczenia.json"),
                [{"id": r["id"], "en": r["tytul"], "nabor": r.get("nabor"), "nabor_tytul": r.get("nabor_tytul")}
                 for r in tematy_ue if r["id"] in set(bez_polskiego)])
    if bez_polskiego:
        log(f"UE: bez polskiego tytułu: {len(bez_polskiego)} (data/tytuly_do_tlumaczenia.json)")
    for r in tematy_ue + krajowe:
        if strategiczny(r, wykaz):
            r["strategiczny"] = True

    razem = [dict(r, zrodlo="ue", dziedziny=dziedziny_ue(r), slowa=" | ".join(filter(None, [r.pop("szukaj_pl", None), slowa_kluczowe(r["id"])])))
             for r in tematy_ue] + krajowe
    razem.sort(key=lambda r: (next((t for t in r.get("terminy") or [] if t >= dzis), "9999-12-31"), r["id"]))
    historia = historia_naborow(razem, dzis)
    for r in razem:
        r["pierwsze"] = historia.get(r["id"])
        if r.get("zrodlo") == "krajowe" and r["pierwsze"]:
            # „Nowość” ma znaczyć nowy nabór, a nie nowy wpis: nabór ogłoszony lub otwarty wcześniej,
            # a dopisany dopiero przy przeglądzie, dostaje datę ogłoszenia albo otwarcia.
            wczesniej = [d for d in (r.get("ogloszono"), r.get("otwarcie")) if d and d < r["pierwsze"]]
            if wczesniej:
                r["pierwsze"] = min(wczesniej)

    lista = wydarzenia(tematy_ue, krajowe, dzis, granica)
    strategiczne = [w for w in lista if w["strategiczne"]]
    ics_strategiczne = plik_ics(strategiczne, "Radar grantowy UŚ – programy strategiczne",
                                "Konkursy z wykazu programów strategicznych Uczelni (" + (wykaz.get("podstawa_krotko") or "") +
                                "): ERC, II i III filar Horyzontu Europa, programy FNP Międzynarodowe Agendy Badawcze i TEAM-NET. "
                                + ADRES_STRONY, teraz)
    pliki = {
        "kalendarz.ics": plik_ics(lista, "Radar grantowy UŚ – wszystkie terminy",
                                  "Terminy naborów UE (tematy jednego naboru razem) i krajowych. " + ADRES_STRONY, teraz),
        "kalendarz-strategiczne.ics": ics_strategiczne,
        # dawny adres subskrypcji „najważniejsze” – po zmianie zakładki pokazuje to samo co „strategiczne”
        "kalendarz-najwazniejsze.ics": ics_strategiczne,
    }
    wg_instytucji = {}
    for r in krajowe:
        wg_instytucji[r["program"]] = wg_instytucji.get(r["program"], 0) + 1
    meta = dict(meta)
    meta["krajowe"] = {
        "liczba": len(krajowe),
        "zagraniczne": sum(1 for r in krajowe if r.get("zasieg") == "zagraniczny"),
        "wg_instytucji": wg_instytucji,
        "orientacyjne": sum(1 for r in krajowe if r["orientacyjny"]),
        "sprawdzono": max((r["sprawdzono"] for r in krajowe if r["sprawdzono"]), default=None),
    }
    meta["przeglad"] = wczytaj_json(os.path.join(DANE, "zrodla", "przeglad.json"), None)
    meta["strategiczne"] = {k: wykaz.get(k) for k in ("nazwa", "podstawa", "podstawa_krotko", "wykaz", "objasnienie", "ustalenia")}
    meta["strategiczne"].update({"ue": sum(1 for r in tematy_ue if r.get("strategiczny")),
                                 "krajowe": sum(1 for r in krajowe if r.get("strategiczny"))})
    meta["kalendarze"] = {"kalendarz.ics": len(lista), "kalendarz-strategiczne.ics": len(strategiczne)}
    meta["strona_zlozona"] = teraz.isoformat(timespec="seconds")
    meta["start_radaru"] = START_RADARU

    zapisz_json(os.path.join(DANE, "krajowe.json"), krajowe)
    with open(os.path.join(STRONA, "nabory.json"), "w", encoding="utf-8") as f:
        json.dump(razem, f, ensure_ascii=False, separators=(",", ":"))
    zapisz_json(os.path.join(STRONA, "meta.json"), meta)
    for nazwa, tresc in pliki.items():
        with open(os.path.join(STRONA, nazwa), "w", encoding="utf-8", newline="") as f:
            f.write(tresc)
    log(f"kalendarz: {len(razem)} pozycji na stronie; wydarzenia: {len(lista)} (strategiczne: {len(strategiczne)}); "
        f"konkursy strategiczne: UE {meta['strategiczne']['ue']}, krajowe {meta['strategiczne']['krajowe']}")
    with open(os.path.join(DANE, "ostatnie_uruchomienie.txt"), "a", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
