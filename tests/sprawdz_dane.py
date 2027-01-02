"""Kontrola danych przed zapisem – dla asystenta i osób, które poprawiają pliki ręcznie.

Nie blokuje automatu (błędny wiersz automat po prostu pomija), tylko wypisuje, co poprawić:
  python3 tests/sprawdz_dane.py
"""
import csv
import datetime as dt
import importlib.util
import json
import os
import re
import sys

KAT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("kal", os.path.join(KAT, "scripts", "kalendarz.py"))
kal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kal)


DNI_SLEDZONYCH = 45      # co tyle dni trzeba potwierdzić u źródła, że program nadal nie ma naboru
LIMIT_W_OPISIE = re.compile(r"(?i)(?:najwyżej|maksymalnie|tylko) (?:\w+ ){0,2}wnios\w+ (?:od|na|jednej|z) |limit\w* wniosk")


def main():
    uwagi, dzis = [], dt.date.today().isoformat()
    kal.wczytaj_krajowe(os.path.join(KAT, "data", "krajowe.csv"), "2020-01-01")
    uwagi += [w.strip() for w in kal.LOG if "odrzucony" in w]
    with open(os.path.join(KAT, "data", "krajowe.csv"), encoding="utf-8-sig", newline="") as f:
        wiersze = list(csv.DictReader(f))
    widziane = set()
    for w in wiersze:
        if w["id"] in widziane:
            uwagi.append(f"{w['id']}: powtórzone id")
        widziane.add(w["id"])
        if not w.get("dla_kogo"):
            uwagi.append(f"{w['id']}: pusta kolumna dla_kogo")
        if w["instytucja"].upper() not in kal.INSTYTUCJE:
            uwagi.append(f"{w['id']}: instytucja „{w['instytucja']}” bez pełnej nazwy w scripts/kalendarz.py – strona pokaże skrót")
        if "—" in "".join(v or "" for v in w.values()):
            uwagi.append(f"{w['id']}: pauza (—) zamiast półpauzy (–)")
        if max(re.findall(r"\d{4}-\d{2}-\d{2}", w.get("terminy") or "") or ["9999"]) < dzis:
            continue                                   # po terminie: reszta kontroli dotyczy tylko aktualnych naborów
        # przy naborze, który dopiero ruszy, regulaminu zwykle jeszcze nie ma
        rusza = (w.get("otwarcie") or dzis) <= dzis and w["status"] != "oczekiwany"
        if not w.get("partnerzy") and rusza:
            uwagi.append(f"{w['id']}: pusta kolumna partnerzy (tak, nie, mozna) – sprawdź w ogłoszeniu, czy potrzebny jest partner")
        if LIMIT_W_OPISIE.search(w.get("opis") or "") and not w.get("limit"):
            uwagi.append(f"{w['id']}: opis mówi o limicie wniosków, a kolumna limit jest pusta")
    sledzone = kal.wczytaj_csv(os.path.join(KAT, "data", "sledzone.csv"))
    granica = (dt.date.today() - dt.timedelta(days=DNI_SLEDZONYCH)).isoformat()
    for w in sledzone:
        nazwa = f"sledzone.csv: {w.get('program') or w.get('instytucja')}"
        if w.get("instytucja", "").upper() not in kal.INSTYTUCJE and w.get("instytucja", "").upper() not in kal.PROGRAMY_UE:
            uwagi.append(f"{nazwa} – nieznana instytucja „{w.get('instytucja')}”")
        if (w.get("sprawdzono") or "") < granica:
            uwagi.append(f"{nazwa} – informacja sprawdzona ponad {DNI_SLEDZONYCH} dni temu, potwierdź ją u źródła")
        if "—" in "".join(v or "" for v in w.values()):
            uwagi.append(f"{nazwa} – pauza (—) zamiast półpauzy (–)")
    kal.LOG.clear()
    warunki = kal.wczytaj_warunki(os.path.join(KAT, "data", "warunki.json"))
    uwagi += [w.strip() for w in kal.LOG]
    uwagi += [f"warunki.json: {w['wzor'].pattern} bez źródła (pole zrodlo)" for w in warunki["ue"] + warunki["osoba"] if not w.get("zrodlo")]
    do_sprawdzenia = kal.wczytaj_json(os.path.join(KAT, "data", "warunki_do_sprawdzenia.json"), []) or []
    if do_sprawdzenia:
        uwagi.append(f"tematy UE z niesprawdzonym wymogiem partnera lub limitem wniosków: {len(do_sprawdzenia)} (data/warunki_do_sprawdzenia.json)")
    with open(os.path.join(KAT, "data", "tytuly_pl.json"), encoding="utf-8") as f:
        polskie = json.load(f)
    uwagi += [f"tytuly_pl.json: {i} bez pola en albo pl" for i, t in polskie["tytuly"].items() if not (t.get("en") and t.get("pl"))]
    uwagi += [f"tytuly_pl.json: {i} – nazwa własna bez wyjaśnienia po polsku w nawiasie" for i, t in polskie["tytuly"].items()
              if t.get("nazwa") and not re.search(r" \([^)]+\)", t.get("pl") or "")]
    uwagi += [f"tytuly_pl.json: {i} – pauza (—) zamiast półpauzy (–)" for i, t in polskie["tytuly"].items() if "—" in (t.get("pl") or "")]
    wylaczone = (kal.wczytaj_json(os.path.join(KAT, "data", "nie_dla_uczelni.json"), {}) or {}).get("tematy") or {}
    uwagi += [f"nie_dla_uczelni.json: {i} bez powodu" for i, powod in wylaczone.items() if not powod]
    do_tlumaczenia = kal.wczytaj_json(os.path.join(KAT, "data", "tytuly_do_tlumaczenia.json"), []) or []
    if do_tlumaczenia:
        uwagi.append(f"tematy UE bez aktualnego polskiego tytułu: {len(do_tlumaczenia)} (data/tytuly_do_tlumaczenia.json)")
    przejrzane = kal.wczytaj_json(os.path.join(KAT, "data", "zrodla", "kaskadowe_przejrzane.json"), {}) or {}
    kaskadowe = kal.wczytaj_json(os.path.join(KAT, "data", "kaskadowe.json"), []) or []
    numer = lambda k: re.match(r"\d*", k.get("odnosnik") or "").group(0)     # np. „17041COMPETITIVE_CALLen” → 17041
    nowe = [numer(k) for k in kaskadowe if numer(k) not in przejrzane]
    if nowe:
        uwagi.append(f"nabory kaskadowe do przejrzenia: {', '.join(nowe)} (data/kaskadowe.json)")
    print("\n".join(uwagi) if uwagi else "dane w porządku")
    return 1 if uwagi else 0


if __name__ == "__main__":
    sys.exit(main())
