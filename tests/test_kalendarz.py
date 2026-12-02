"""Testy bez sieci: nabory krajowe z CSV, scalanie z tematami UE i pliki .ics."""
import importlib.util
import json
import os
import shutil
import tempfile

KAT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("kal", os.path.join(KAT, "scripts", "kalendarz.py"))
kal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kal)

DZIS = "2026-12-01"
CSV = """id,instytucja,nazwa,opis,status,otwarcie,terminy,etapy,godzina,budzet,link,zrodlo,sprawdzono
NCN-SONATA-22,NCN,SONATA 22,"Projekty badawcze osób ze stopniem doktora, 2–7 lat po doktoracie.",otwarty,2026-09-15,2026-12-15,,14:00,200 mln zł,https://www.ncn.gov.pl/ogloszenia/konkursy/sonata22,NCN,2026-12-01
NCN-RCH-2027,NCN,RCH Call 2027,"Dziedzictwo kulturowe; konsorcja.",otwarty,2026-11-04,2027-06-16|2027-01-11,wniosek pełny|wniosek wstępny,14:00,,https://ncn.gov.pl/ogloszenia/konkursy/rch-call-2027,NCN,2026-12-01
NCN-SONATINA-11,NCN,SONATINA 11,Młodzi doktorzy.,zapowiedziany,2026-11-30,2027-03-15,,,,https://www.ncn.gov.pl/finansowanie-nauki/konkursy/harmonogram,NCN,2026-12-01
NCN-OPUS-33,NCN,OPUS 33,Termin orientacyjny.,przewidywany,2027-03-15,2027-06-15,,,,https://www.ncn.gov.pl/finansowanie-nauki/konkursy/harmonogram,NCN,2026-12-01
NCN-STARY,NCN,OPUS 30,Po terminie.,otwarty,2025-09-15,2025-12-15,,,,https://www.ncn.gov.pl/,NCN,2026-12-01
NCN-ZLY-STATUS,NCN,Zły status,x,trwa,,2027-01-01,,,,https://www.ncn.gov.pl/,NCN,2026-12-01
NCN-ZLA-DATA,NCN,Zła data,x,otwarty,,2027-13-01,,,,https://www.ncn.gov.pl/,NCN,2026-12-01
NCN-ZLE-ETAPY,NCN,Złe etapy,x,otwarty,,2027-01-01|2027-02-01,jeden,,,https://www.ncn.gov.pl/,NCN,2026-12-01
NCN-HTTP,NCN,Zły link,x,otwarty,,2027-01-01,,,,http://www.ncn.gov.pl/,NCN,2026-12-01
"""
CSV_DZIEDZINY = """id,instytucja,nazwa,opis,dziedziny,status,otwarcie,terminy,etapy,godzina,budzet,link,zrodlo,sprawdzono
NCN-RCH,NCN,RCH,x,H|P|I,otwarty,,2027-01-11,,,,https://ncn.gov.pl/,NCN,2026-12-01
NCN-ZLE-DZ,NCN,Zła dziedzina,x,H|X,otwarty,,2027-01-11,,,,https://ncn.gov.pl/,NCN,2026-12-01
NCN-PUSTE,NCN,Bez dziedzin,x,,otwarty,,2027-01-11,,,,https://ncn.gov.pl/,NCN,2026-12-01
"""

UE = [
    {"id": "HORIZON-CL2-2027-01-DEMO-01", "tytul": "Democracy A", "nabor": "HORIZON-CL2-2027-01", "program": "HORIZON",
     "nabor_tytul": "Culture, Creativity and Inclusive Society - 2027",
     "status": "otwarty", "terminy": ["2027-02-10"], "flagi": ["SSH"], "link": "https://ec.europa.eu/a"},
    {"id": "HORIZON-CL2-2027-01-DEMO-02", "tytul": "Democracy B; with, commas", "nabor": "HORIZON-CL2-2027-01",
     "program": "HORIZON", "status": "otwarty", "terminy": ["2027-02-10"], "flagi": [], "link": "https://ec.europa.eu/b"},
    {"id": "ERC-2027-COG", "tytul": "ERC Consolidator Grant", "nabor": "ERC-2027-COG", "program": "HORIZON",
     "status": "otwarty", "terminy": ["2027-01-12"], "flagi": ["ERC"], "link": "https://ec.europa.eu/erc"},
    {"id": "HORIZON-EIC-2028-X", "tytul": "Daleko", "nabor": "HORIZON-EIC-2028", "program": "HORIZON",
     "status": "zapowiedziany", "terminy": ["2028-09-01"], "flagi": [], "link": "https://ec.europa.eu/x"},
]


def przygotuj():
    tmp = tempfile.mkdtemp()
    kal.DANE = os.path.join(tmp, "data")
    kal.STRONA = os.path.join(tmp, "docs")
    os.makedirs(kal.DANE)
    os.makedirs(kal.STRONA)
    with open(os.path.join(kal.DANE, "krajowe.csv"), "w", encoding="utf-8") as f:
        f.write(CSV)
    with open(os.path.join(kal.DANE, "nabory.json"), "w", encoding="utf-8") as f:
        json.dump(UE, f)
    with open(os.path.join(kal.DANE, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"liczba_tematow": len(UE)}, f)
    kal.LOG.clear()
    return tmp


def test_krajowe_z_csv():
    tmp = przygotuj()
    try:
        krajowe = {r["id"]: r for r in kal.wczytaj_krajowe(os.path.join(kal.DANE, "krajowe.csv"), DZIS)}
        assert set(krajowe) == {"NCN-SONATA-22", "NCN-RCH-2027", "NCN-SONATINA-11", "NCN-OPUS-33"}, sorted(krajowe)
        rch = krajowe["NCN-RCH-2027"]
        assert rch["terminy"] == ["2027-01-11", "2027-06-16"] and rch["etapy"] == ["wniosek wstępny", "wniosek pełny"]
        assert krajowe["NCN-SONATINA-11"]["status"] == "otwarty"          # otwarcie minęło → otwarty
        opus = krajowe["NCN-OPUS-33"]
        assert opus["status"] == "zapowiedziany" and opus["orientacyjny"] is True
        assert krajowe["NCN-SONATA-22"]["budzet_tekst"] == "200 mln zł" and krajowe["NCN-SONATA-22"]["godzina"] == "14:00"
        dziennik = "\n".join(kal.LOG)
        assert "po terminie: 1" in dziennik and "odrzucone: 4" in dziennik, dziennik
        assert "status „trwa”" in dziennik and "liczba etapów" in dziennik and "https://" in dziennik, dziennik
    finally:
        shutil.rmtree(tmp)


def test_dziedziny():
    assert kal.dziedziny_ue({"id": "ERC-2027-COG", "program": "HORIZON", "flagi": ["ERC"]}) == ["*"]
    assert kal.dziedziny_ue({"id": "HORIZON-CL2-2027-01-DEMO-01", "program": "HORIZON"}) == ["H", "S"]
    assert kal.dziedziny_ue({"id": "HORIZON-CL5-2027-01-X", "program": "HORIZON", "flagi": ["SSH"]}) == ["H", "I", "P", "S"]
    assert kal.dziedziny_ue({"id": "CREA-MEDIA-2027-DEVSLATE", "program": "CREA2027"}) == []
    assert kal.dziedziny_ue({"id": "EU4H-2027-PJ-01", "program": "EU4H"}) == ["M"]
    tmp = tempfile.mkdtemp()
    try:
        sciezka = os.path.join(tmp, "d.csv")
        with open(sciezka, "w", encoding="utf-8") as f:
            f.write(CSV_DZIEDZINY)
        kal.LOG.clear()
        wynik = {r["id"]: r for r in kal.wczytaj_krajowe(sciezka, DZIS)}
        assert wynik["NCN-RCH"]["dziedziny"] == ["H", "P", "I"] and wynik["NCN-PUSTE"]["dziedziny"] == ["*"]
        assert "NCN-ZLE-DZ" not in wynik and "dziedziny „H|X”" in "\n".join(kal.LOG)
    finally:
        shutil.rmtree(tmp)


def test_historia():
    tmp = przygotuj()
    try:
        h = kal.historia_naborow([{"id": "A"}, {"id": "B"}], "2026-12-01")
        assert h == {"A": kal.START_RADARU, "B": kal.START_RADARU}          # pierwsze uruchomienie – bez „nowości”
        h = kal.historia_naborow([{"id": "A"}, {"id": "C"}], "2026-12-05")
        assert h["C"] == "2026-12-05" and h["A"] == kal.START_RADARU and "B" in h
    finally:
        shutil.rmtree(tmp)


def test_wydarzenia_i_ics():
    krajowe = [{"id": "NCN-OPUS-33", "tytul": "OPUS 33", "program": "NCN", "terminy": ["2027-06-15"], "etapy": [],
                "opis": "Termin orientacyjny.", "godzina": None, "orientacyjny": True, "link": "https://www.ncn.gov.pl/"}]
    lista = kal.wydarzenia(UE, krajowe, DZIS, "2028-06-01")
    tytuly = [w["tytul"] for w in lista]
    assert len(lista) == 3, tytuly                                       # dwa tematy CL2 razem, bez tematu z 2028 r.
    assert "Horyzont Europa: Culture, Creativity and Inclusive Society - 2027 – termin (2 tematy)" in tytuly, tytuly
    zwykly = dict(UE[0], nabor_tytul="Call 01 - single stage (2027)")
    zwykle = [w["tytul"] for w in kal.wydarzenia([zwykly, UE[1]], [], DZIS, "2028-06-01")]
    assert zwykle == ["Horyzont Europa: nabór HORIZON-CL2-2027-01 (Call 01 - single stage (2027)) – termin (2 tematy)"], zwykle
    assert "NCN: OPUS 33 – termin orientacyjny" in tytuly, tytuly
    najw = [w["tytul"] for w in lista if w["najwazniejsze"]]
    assert najw == ["Horyzont Europa: ERC Consolidator Grant – termin", "NCN: OPUS 33 – termin orientacyjny"], najw
    tekst = kal.plik_ics(lista, "Test", "Opis", kal.dt.datetime(2026, 12, 1, 12, tzinfo=kal.dt.timezone.utc))
    assert tekst.startswith("BEGIN:VCALENDAR\r\n") and tekst.endswith("END:VCALENDAR\r\n")
    assert tekst.count("BEGIN:VEVENT") == 3 and "DTSTART;VALUE=DATE:20270210" in tekst
    assert "Democracy B\\; with\\, commas" in tekst.replace("\r\n ", "")
    assert all(len(l.encode("utf-8")) <= 75 for l in tekst.split("\r\n")), "linia dłuższa niż 75 bajtów"
    assert "\n" not in tekst.replace("\r\n", "")


def test_przebieg():
    tmp = przygotuj()
    try:
        assert kal.main(dzis=DZIS) == 0
        strona = json.load(open(os.path.join(kal.STRONA, "nabory.json"), encoding="utf-8"))
        meta = json.load(open(os.path.join(kal.STRONA, "meta.json"), encoding="utf-8"))
        assert len(strona) == len(UE) + 4
        assert strona[0]["id"] == "NCN-SONATA-22" and strona[0]["zrodlo"] == "krajowe"
        assert {r["zrodlo"] for r in strona} == {"ue", "krajowe"}
        assert meta["liczba_tematow"] == len(UE) and meta["krajowe"]["liczba"] == 4
        assert meta["krajowe"]["wg_instytucji"] == {"NCN": 4} and meta["krajowe"]["orientacyjne"] == 1
        assert os.path.exists(os.path.join(kal.DANE, "krajowe.json"))
        assert all("dziedziny" in r and r.get("pierwsze") for r in strona)
        assert meta["start_radaru"] == kal.START_RADARU
        for plik in ("kalendarz.ics", "kalendarz-najwazniejsze.ics"):
            tekst = open(os.path.join(kal.STRONA, plik), encoding="utf-8", newline="").read()
            assert tekst.startswith("BEGIN:VCALENDAR") and "\r\n" in tekst
        assert meta["kalendarze"]["kalendarz-najwazniejsze.ics"] < meta["kalendarze"]["kalendarz.ics"]
    finally:
        shutil.rmtree(tmp)


CSV_CIAGLE = """id,instytucja,nazwa,opis,status,otwarcie,terminy,etapy,godzina,budzet,link,zrodlo,sprawdzono,ogloszono
NCN-WEAVE-UNISONO,NCN,Weave-UNISONO,Nabór ciągły.,ciągły,,,,,,https://www.ncn.gov.pl/,NCN,2026-12-01,
NAWA-PST,NAWA,Partnerstwa,Do końca programu.,ciągły,2026-01-01,2028-09-30,,,,https://nawa.gov.pl/,NAWA,2026-12-01,
NAWA-STARY,NAWA,Stary,Zamknięty.,ciągły,,2026-01-31,,,,https://nawa.gov.pl/,NAWA,2026-12-01,
NAWA-ZLY,NAWA,Zły,Dwie daty.,ciągły,,2027-01-31|2027-03-31,,,,https://nawa.gov.pl/,NAWA,2026-12-01,
"""


def test_nabory_ciagle():
    tmp = tempfile.mkdtemp()
    try:
        sciezka = os.path.join(tmp, "c.csv")
        with open(sciezka, "w", encoding="utf-8") as f:
            f.write(CSV_CIAGLE)
        kal.LOG.clear()
        wynik = {r["id"]: r for r in kal.wczytaj_krajowe(sciezka, DZIS)}
        assert set(wynik) == {"NCN-WEAVE-UNISONO", "NAWA-PST"}, sorted(wynik)
        weave = wynik["NCN-WEAVE-UNISONO"]
        assert weave["ciagly"] is True and weave["terminy"] == [] and weave["status"] == "otwarty"   # wnioski w dowolnym terminie
        pst = wynik["NAWA-PST"]
        assert pst["ciagly"] is True and pst["terminy"] == ["2028-09-30"]                         # koniec naboru działa jak termin
        dziennik = "\n".join(kal.LOG)
        assert "po terminie: 1" in dziennik and "najwyżej jedna data" in dziennik, dziennik
        wyd = kal.wydarzenia([], list(wynik.values()), DZIS, "2028-12-01")
        assert [w["tytul"] for w in wyd] == ["NAWA: Partnerstwa – koniec naboru"], wyd
    finally:
        shutil.rmtree(tmp)


def test_nowosci_krajowe():
    tmp = przygotuj()
    try:
        assert kal.main(dzis=DZIS) == 0                                   # pierwsze uruchomienie: stan wyjściowy
        with open(os.path.join(kal.DANE, "krajowe.csv"), "a", encoding="utf-8") as f:
            f.write("NAWA-DOPISANY,NAWA,Dopisany przy przeglądzie,x,otwarty,2026-10-01,2027-02-01,,,,https://nawa.gov.pl/,NAWA,2026-12-05\n")
            f.write("NAWA-SWIEZY,NAWA,Świeżo otwarty,x,otwarty,2026-12-05,2027-03-01,,,,https://nawa.gov.pl/,NAWA,2026-12-05\n")
        assert kal.main(dzis="2026-12-05") == 0
        strona = {r["id"]: r for r in json.load(open(os.path.join(kal.STRONA, "nabory.json"), encoding="utf-8"))}
        assert strona["NAWA-DOPISANY"]["pierwsze"] == "2026-10-01", strona["NAWA-DOPISANY"]["pierwsze"]   # nie „nowość”
        assert strona["NAWA-SWIEZY"]["pierwsze"] == "2026-12-05"                                         # „nowość”
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_krajowe_z_csv()
    test_dziedziny()
    test_historia()
    test_wydarzenia_i_ics()
    test_przebieg()
    test_nabory_ciagle()
    test_nowosci_krajowe()
    print("testy kalendarza OK")
