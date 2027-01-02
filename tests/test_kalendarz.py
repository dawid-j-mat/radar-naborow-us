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


WYKAZ = os.path.join(KAT, "data", "programy_strategiczne.json")


def przygotuj():
    tmp = tempfile.mkdtemp()
    kal.DANE = os.path.join(tmp, "data")
    kal.STRONA = os.path.join(tmp, "docs")
    os.makedirs(kal.DANE)
    os.makedirs(kal.STRONA)
    shutil.copy(WYKAZ, os.path.join(kal.DANE, "programy_strategiczne.json"))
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
    wykaz = kal.wczytaj_strategiczne(WYKAZ)
    ue = [dict(r, filary=kal.filary_tematu(r)) for r in UE]      # bez szczegółów – filar według kodu tematu
    for r in ue + krajowe:
        if kal.strategiczny(dict(r, zrodlo="krajowe") if r in krajowe else r, wykaz):
            r["strategiczny"] = True
    lista = kal.wydarzenia(ue, krajowe, DZIS, "2028-06-01")
    tytuly = [w["tytul"] for w in lista]
    assert len(lista) == 3, tytuly                                       # dwa tematy CL2 razem, bez tematu z 2028 r.
    assert "Horyzont Europa: Culture, Creativity and Inclusive Society - 2027 – termin (2 tematy)" in tytuly, tytuly
    zwykly = dict(UE[0], nabor_tytul="Call 01 - single stage (2027)")
    zwykle = [w["tytul"] for w in kal.wydarzenia([zwykly, UE[1]], [], DZIS, "2028-06-01")]
    assert zwykle == ["Horyzont Europa: nabór HORIZON-CL2-2027-01 (Call 01 - single stage (2027)) – termin (2 tematy)"], zwykle
    assert "NCN: OPUS 33 – termin orientacyjny" in tytuly, tytuly
    strat = [w["tytul"] for w in lista if w["strategiczne"]]
    assert strat == ["Horyzont Europa: ERC Consolidator Grant – termin",
                     "Horyzont Europa: Culture, Creativity and Inclusive Society - 2027 – termin (2 tematy)"], strat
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
        teksty = {}
        for plik in ("kalendarz.ics", "kalendarz-strategiczne.ics", "kalendarz-najwazniejsze.ics"):
            teksty[plik] = open(os.path.join(kal.STRONA, plik), encoding="utf-8", newline="").read()
            assert teksty[plik].startswith("BEGIN:VCALENDAR") and "\r\n" in teksty[plik]
        # dawny adres subskrypcji pokazuje to samo co nowy
        assert teksty["kalendarz-najwazniejsze.ics"] == teksty["kalendarz-strategiczne.ics"]
        assert "X-WR-CALNAME:Radar grantowy UŚ – programy strategiczne" in teksty["kalendarz-strategiczne.ics"]
        assert 0 < meta["kalendarze"]["kalendarz-strategiczne.ics"] < meta["kalendarze"]["kalendarz.ics"]
        assert meta["strategiczne"]["ue"] == 4 and meta["strategiczne"]["krajowe"] == 0, meta["strategiczne"]
        assert "zarządzenia nr 113" in meta["strategiczne"]["podstawa_krotko"]
        assert {r["id"] for r in strona if r.get("strategiczny")} == {
            "HORIZON-CL2-2027-01-DEMO-01", "HORIZON-CL2-2027-01-DEMO-02", "ERC-2027-COG", "HORIZON-EIC-2028-X"}
    finally:
        shutil.rmtree(tmp)


def test_strategiczne():
    """Wykaz z zał. nr 11 do zarządzenia nr 113: ERC, II i III filar Horyzontu Europa, FNP: MAB i TEAM-NET."""
    tmp = przygotuj()
    try:
        os.makedirs(os.path.join(kal.DANE, "szczegoly"))
        obszary = {
            "HORIZON-MSCA-2027-PF-01": ["Horizon Europe (HORIZON)", "Excellent Science", "Marie Skłodowska-Curie Actions (MSCA)"],
            "HORIZON-WIDERA-2027-01": ["Widening Participation and Strengthening the European Research Area", "Horizon Europe (HORIZON)"],
            "HORIZON-INFRA-2027-01": ["Horizon Europe (HORIZON)", "Excellent Science", "Research infrastructures"],
            "HORIZON-HLTH-2027-01": ["Horizon Europe (HORIZON)", "Global Challenges and European Industrial Competitiveness", "Health"],
            "HORIZON-BRIDGING-2027-06-02": ["Horizon Europe (HORIZON)", "Excellent Science", "Marie Skłodowska-Curie Actions (MSCA)",
                                            "Innovative Europe", "European innovation ecosystems"],
            "HORIZON-EURATOM-2027-01": ["Foster the development of fusion energy"],
        }
        for ident, o in obszary.items():
            json.dump({"id": ident, "obszary": o}, open(os.path.join(kal.DANE, "szczegoly", ident + ".json"), "w", encoding="utf-8"))
        wykaz = kal.wczytaj_strategiczne(WYKAZ)
        wynik = {}
        for ident in obszary:
            r = {"id": ident, "program": "EURATOM2027" if "EURATOM" in ident else "HORIZON",
                 "flagi": ["MSCA"] if "MSCA" in ident else []}
            r["filary"] = kal.filary_tematu(r)
            wynik[ident] = kal.strategiczny(r, wykaz)
        assert wynik == {"HORIZON-MSCA-2027-PF-01": False, "HORIZON-WIDERA-2027-01": False, "HORIZON-INFRA-2027-01": False,
                         "HORIZON-HLTH-2027-01": True, "HORIZON-BRIDGING-2027-06-02": True,   # MSCA razem z III filarem
                         "HORIZON-EURATOM-2027-01": False}, wynik
        assert kal.filary_tematu({"id": "HORIZON-MISS-2027-01", "program": "HORIZON"}) == ["II"]   # bez szczegółów – po kodzie
        assert kal.filary_tematu({"id": "DIGITAL-2027-AI-01", "program": "DIGITAL"}) == []
        krajowe = {("FNP", "MAB FENG – nabór 1/2027"): True, ("FNP", "Międzynarodowe Agendy Badawcze – nabór Teaming"): True,
                   ("FNP", "TEAM NET FENG – nabór 1/2027"): True, ("FNP", "TEAM-NET"): True,
                   ("FNP", "FIRST TEAM – nabór 1/2027"): False, ("FNP", "PRIME – wsparcie komercjalizacji"): False,
                   ("NCN", "MAB – inny program"): False, ("NAWA", "Partnerstwa strategiczne NAWA"): False}
        for (instytucja, nazwa), oczekiwane in krajowe.items():
            r = {"zrodlo": "krajowe", "program": instytucja, "tytul": nazwa}
            assert kal.strategiczny(r, wykaz) == oczekiwane, (instytucja, nazwa)
        # nabory partnerstw europejskich II filaru prowadzone przez NCN i NCBR (ustalenie z 17.12.2026)
        assert kal.strategiczny({"zrodlo": "krajowe", "program": "NCBR", "tytul": "THCS JTC 2027", "partnerstwo": "THCS"}, wykaz)
        assert not kal.strategiczny({"zrodlo": "krajowe", "program": "NCBR", "tytul": "INNOGLOBO AI", "partnerstwo": None}, wykaz)
        assert not kal.strategiczny({"zrodlo": "krajowe", "program": "NCBR", "tytul": "THCS JTC 2027", "partnerstwo": "THCS"},
                                    {"reguly": dict(wykaz["reguly"], krajowe_partnerstwa=False)})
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


def test_dla_kogo_i_polskie_tytuly():
    """Kolumna dla_kogo, sztuki, zasięg unijny, polskie tytuły, tematy odwołane i konkursy nie dla uczelni."""
    tmp = przygotuj()
    try:
        naglowek = "id,instytucja,nazwa,opis,dziedziny,dla_kogo,status,otwarcie,terminy,etapy,godzina,budzet,link,zrodlo,sprawdzono\n"
        with open(os.path.join(kal.DANE, "krajowe.csv"), "w", encoding="utf-8") as f:
            f.write(naglowek + "FRSE-KA220,FRSE,KA220,x,H|A,K|U,otwarty,,2027-03-09,,12:00,,https://example.org/,FRSE,2026-12-01\n"
                    "NCN-A,NCN,A,x,*,M|B,otwarty,,2027-03-09,,,,https://example.org/,NCN,2026-12-01\n"
                    "NCN-ZLE,NCN,B,x,*,X,otwarty,,2027-03-09,,,,https://example.org/,NCN,2026-12-01\n")
        ue = [dict(UE[0], tytul="Democracy\u202fA", obszar="Democracy and Governance"), dict(UE[1]), dict(UE[2]),
              {"id": "HORIZON-NEB-2027-01-X-CANCELLED", "tytul": "Y", "nabor": "N", "program": "HORIZON", "status": "otwarty",
               "terminy": ["2027-02-10"], "flagi": [], "link": "https://ec.europa.eu/y"},
              {"id": "CREA-MEDIA-2027-FILMDIST", "tytul": "Films", "nabor": "F", "program": "CREA2027", "status": "otwarty",
               "terminy": ["2027-02-10"], "flagi": [], "link": "https://ec.europa.eu/f"}]
        with open(os.path.join(kal.DANE, "nabory.json"), "w", encoding="utf-8") as f:
            json.dump(ue, f)
        with open(os.path.join(kal.DANE, "tytuly_pl.json"), "w", encoding="utf-8") as f:
            json.dump({"nabory": {"HORIZON-CL2-2027-01": "Klaster 2"}, "obszary": {"Democracy and Governance": "demokracja"},
                       "tytuly": {"HORIZON-CL2-2027-01-DEMO-01": {"en": "Democracy A", "pl": "Demokracja A"},
                                  "HORIZON-CL2-2027-01-DEMO-02": {"en": "Dawny tytuł", "pl": "Nieaktualne", "nazwa": True},
                                  "CREA-MEDIA-2027-FILMDIST": {"en": "Films", "pl": "Films (filmy)", "nazwa": True, "szukaj": "dystrybucja"}}}, f)
        with open(os.path.join(kal.DANE, "nie_dla_uczelni.json"), "w", encoding="utf-8") as f:
            json.dump({"tematy": {"HORIZON-CL2-2027-01-DEMO-02": "tylko dla firm"}}, f)
        kal.main(DZIS)
        strona = {r["id"]: r for r in json.load(open(os.path.join(kal.STRONA, "nabory.json"), encoding="utf-8"))}
        assert "HORIZON-NEB-2027-01-X-CANCELLED" not in strona and "NCN-ZLE" not in strona, sorted(strona)
        assert strona["FRSE-KA220"]["zasieg"] == "unijny" and strona["FRSE-KA220"]["dla_kogo"] == ["K", "U"]
        assert strona["FRSE-KA220"]["dziedziny"] == ["H", "A"] and strona["NCN-A"]["zasieg"] == "krajowy"
        demo = strona["HORIZON-CL2-2027-01-DEMO-01"]
        assert demo["tytul"] == "Democracy A" and demo["tytul_pl"] == "Demokracja A" and demo["nabor_pl"] == "Klaster 2" and demo["obszar_pl"] == "demokracja"
        assert "tytul_pl" not in strona["HORIZON-CL2-2027-01-DEMO-02"]          # tytuł oryginalny zmieniony → tłumaczenie do poprawy
        do_tlumaczenia = [t["id"] for t in json.load(open(os.path.join(kal.DANE, "tytuly_do_tlumaczenia.json"), encoding="utf-8"))]
        assert do_tlumaczenia == ["HORIZON-CL2-2027-01-DEMO-02", "ERC-2027-COG"], do_tlumaczenia
        assert strona["CREA-MEDIA-2027-FILMDIST"].get("nie_dla_uczelni") and not demo.get("nie_dla_uczelni")
        assert strona["HORIZON-CL2-2027-01-DEMO-02"].get("nie_dla_uczelni")     # pojedynczy temat z data/nie_dla_uczelni.json
        # nazwa własna zostaje po angielsku; przy zmienionym tytule oryginalnym oznaczenie znika razem z tłumaczeniem
        assert strona["CREA-MEDIA-2027-FILMDIST"].get("nazwa_wlasna") and not demo.get("nazwa_wlasna")
        assert "nazwa_wlasna" not in strona["HORIZON-CL2-2027-01-DEMO-02"]
        assert strona["CREA-MEDIA-2027-FILMDIST"]["slowa"].startswith("dystrybucja") and "szukaj_pl" not in strona["CREA-MEDIA-2027-FILMDIST"]
        assert strona["ERC-2027-COG"]["dla_kogo"] == ["M", "B"] and demo["dla_kogo"] == ["K"]
        ics = open(os.path.join(kal.STRONA, "kalendarz.ics"), encoding="utf-8").read().replace("\r\n ", "")
        assert "Horyzont Europa: Klaster 2 – termin (2 tematy)" in ics and "Demokracja A" in ics, ics[:800]
    finally:
        shutil.rmtree(tmp)


def test_partnerzy_limity_sledzone():
    """Partnerzy i limity wniosków, nabory zapowiedziane bez daty, konkursy ERC przed publikacją w portalu i lista „Kogo śledzimy”."""
    tmp, katalog = przygotuj(), kal.KATALOG
    zapisz = lambda nazwa, obiekt: json.dump(obiekt, open(os.path.join(kal.DANE, nazwa), "w", encoding="utf-8"))
    try:
        with open(os.path.join(kal.DANE, "krajowe.csv"), "w", encoding="utf-8") as f:
            f.write("""id,instytucja,nazwa,opis,dla_kogo,status,otwarcie,terminy,link,partnerzy,limit,limit_opis,szukaj
NCN-OPUS,NCN,OPUS 33,x,M|B,otwarty,,2027-06-15,https://ncn.gov.pl/,nie,,,
NCN-OPUS-32,NCN,OPUS 32,x,M|B,otwarty,,2026-12-15,https://ncn.gov.pl/,nie,,,
NAWA-A,NAWA,Partnerstwa,x,U,otwarty,,2027-02-10,https://nawa.gov.pl/,tak,uczelnia:2,Najwyżej dwa wnioski.,sieci
VISEGRAD-A,VISEGRAD,Visegrad Grants,x,K,otwarty,,2027-02-01,https://visegradfund.org/,tak,jednostka:1,Jeden wniosek wydziału.,
FNP-A,FNP,PRIME,x,B,otwarty,,2027-02-04,https://fnp.org.pl/,nie,uczelnia,Łącznie trzy granty.,
ABM-1,ABM,Badania kliniczne,x,U,oczekiwany,,,https://abm.gov.pl/,,,,
ABM-2,ABM,Oczekiwany z datą,x,U,oczekiwany,,2027-05-01,https://abm.gov.pl/,,,,
NCN-LIMIT,NCN,Limit bez opisu,x,U,otwarty,,2027-05-01,https://ncn.gov.pl/,,uczelnia:1,,
NCN-LIMIT-0,NCN,Zły limit,x,U,otwarty,,2027-05-01,https://ncn.gov.pl/,,uczelnia:0,x,
NCN-PARTNER,NCN,Zły partner,x,U,otwarty,,2027-05-01,https://ncn.gov.pl/,może,,,
ERC-2027-COG,HORIZON,ERC Consolidator Grant,x,B,zapowiedziany,,2027-01-12,https://erc.europa.eu/,nie,,,
ERC-2027-ADG,HORIZON,ERC Advanced Grant 2027,x,B,zapowiedziany,2027-05-27,2027-08-26,https://erc.europa.eu/,nie,,,
NAWA-STARY,NAWA,Polskie Powroty 2026,x,U,otwarty,,2026-11-20,https://nawa.gov.pl/,nie,,,
NAWA-DAWNY,NAWA,SPINAKER 2024,x,U,otwarty,,2024-11-20,https://nawa.gov.pl/,nie,,,
""")
        with open(os.path.join(kal.DANE, "nabory.json"), "w", encoding="utf-8") as f:
            json.dump([dict(UE[0], dzialanie="HORIZON-RIA HORIZON Research"), dict(UE[1], dzialanie="HORIZON-CSA HORIZON Coordination"), UE[2],
                       {"id": "CERV-2027-X", "tytul": "Nowy program", "program": "CERV", "dzialanie": "CERV-LS", "status": "otwarty", "terminy": ["2027-03-01"], "link": "https://ec.europa.eu/c"},
                       {"id": "ERASMUS-JMO-COE", "tytul": "Jean Monnet", "program": "ERASMUS", "dzialanie": "ERASMUS-LS", "status": "otwarty", "terminy": ["2027-03-01"], "link": "https://ec.europa.eu/j"}], f)
        zapisz("warunki.json", {"ue": [{"wzor": "^ERASMUS-JMO-COE$", "partnerzy": "nie", "limit": "uczelnia", "limit_opis": "Jedno centrum naraz."},
                                       {"wzor": "^CERV-", "partnerzy": "czasem"}],     # błędna reguła nie może zatrzymać przebiegu
                                "osoba": [{"kod": "NCN", "instytucja": "NCN", "wzor": "^OPUS", "od_terminu": "2027-01-01", "skrot": "1 wniosek w roku", "opis": "x"}]})
        zapisz("dokumenty_ue.json", {"https://ec.europa.eu/c.pdf": {"tematy": ["CERV-2027-X"], "konsorcjum": "Proposals by a consortium.",
                                     "kilka_wnioskow": "Applicants cannot submit more than one proposal as coordinator under this call."}})
        os.makedirs(os.path.join(kal.DANE, "szczegoly"))
        zapisz(os.path.join("szczegoly", "HORIZON-CL2-2027-01-DEMO-02.json"), {"warunki": "<p>Applications must include at least three independent legal entities.</p>"})
        with open(os.path.join(kal.DANE, "sledzone.csv"), "w", encoding="utf-8") as f:
            f.write("""instytucja,program,wzor,szukaj,stan,link,sprawdzono
NCN,MINIATURA,,małe granty,W planie na 2027 r. nie ma tego konkursu.,https://ncn.gov.pl/m,2026-12-01
NCN,OPUS,,,,https://ncn.gov.pl/o,2026-12-01
NAWA,Polskie Powroty,,,,https://nawa.gov.pl/p,2026-12-01
HORIZON,ERC Consolidator Grant,^ERC-\\d{4}-COG,,,https://erc.europa.eu/,2026-12-01
DAAD,,,,Strona nie działa.,,2026-12-01
NCN,Bez adresu,,,,,2026-12-01
""")
        os.makedirs(os.path.join(tmp, "zrodla"))
        with open(os.path.join(tmp, "zrodla", "zrodla.csv"), "w", encoding="utf-8") as f:
            f.write("id,instytucja,nazwa,adres\nNCN,NCN,NCN,https://ncn.gov.pl\nNCN-2,NCN,NCN – druga strona,https://ncn.gov.pl/2\nDAAD,DAAD,DAAD,https://daad.pl\n")
        kal.KATALOG = tmp
        kal.LOG.clear()
        kal.main("2026-12-16")
        dziennik = "\n".join(kal.LOG)
        strona = {r["id"]: r for r in json.load(open(os.path.join(kal.STRONA, "nabory.json"), encoding="utf-8"))}
        for zly in ("ABM-2", "NCN-LIMIT", "NCN-LIMIT-0", "NCN-PARTNER"):
            assert zly not in strona, zly
        assert "odrzucone: 4" in dziennik and "pominięta reguła" in dziennik, dziennik
        # limity wniosków
        assert strona["NAWA-A"]["limit"] == {"dla": "uczelnia", "ile": 2, "opis": "Najwyżej dwa wnioski."} and strona["NAWA-A"]["slowa"] == "sieci"
        assert strona["VISEGRAD-A"]["limit"]["dla"] == "jednostka" and strona["FNP-A"]["limit"] == {"dla": "uczelnia", "opis": "Łącznie trzy granty."}
        assert strona["NCN-OPUS"]["limit_osoba"] == "NCN" and "limit_osoba" not in strona["NAWA-A"]
        # zapowiedziany bez daty: na liście, ale nie w kalendarzu
        assert strona["ABM-1"]["bez_daty"] and strona["ABM-1"]["status"] == "zapowiedziany" and strona["ABM-1"]["terminy"] == []
        ics = open(os.path.join(kal.STRONA, "kalendarz.ics"), encoding="utf-8").read().replace("\r\n ", "")
        assert "Badania kliniczne" not in ics and "Limit wniosków: Najwyżej dwa wnioski." in ics, ics[:900]
        # partnerzy: zasada ogólna według rodzaju działania, reguła z pliku, brak wiedzy
        assert strona["HORIZON-CL2-2027-01-DEMO-01"]["partnerzy"] == "tak" and strona["HORIZON-CL2-2027-01-DEMO-02"]["partnerzy"] == "mozna"
        assert strona["ERASMUS-JMO-COE"]["partnerzy"] == "nie" and strona["ERASMUS-JMO-COE"]["dla_kogo"] == ["U"]
        assert strona["CERV-2027-X"]["partnerzy"] is None
        do_sprawdzenia = {w["id"]: " ".join(w["powody"]) for w in json.load(open(os.path.join(kal.DANE, "warunki_do_sprawdzenia.json"), encoding="utf-8"))}
        assert set(do_sprawdzenia) == {"CERV-2027-X", "HORIZON-CL2-2027-01-DEMO-02"}, do_sprawdzenia
        assert "nie wiadomo" in do_sprawdzenia["CERV-2027-X"] and "cannot submit more than one" in do_sprawdzenia["CERV-2027-X"]
        assert "at least three independent legal entities" in do_sprawdzenia["HORIZON-CL2-2027-01-DEMO-02"]
        # konkurs ERC z pliku znika, gdy portal go opublikuje; do tego czasu jest strategiczny i unijny
        assert strona["ERC-2027-COG"]["zrodlo"] == "ue" and "pominięte, bo są już w Portalu F&T: ERC-2027-COG" in dziennik
        assert strona["ERC-2027-ADG"]["zasieg"] == "unijny" and strona["ERC-2027-ADG"]["strategiczny"]
        # kogo śledzimy
        sledzone = {w["kto"]: w for w in json.load(open(os.path.join(kal.STRONA, "meta.json"), encoding="utf-8"))["sledzone"]}
        assert sledzone["Narodowe Centrum Nauki"]["teraz"] == 1 and sledzone["Narodowe Centrum Nauki"]["link"] == "https://ncn.gov.pl"
        assert sledzone["DAAD – Niemiecka Centrala Wymiany Akademickiej"]["stan"] == "Strona nie działa."
        assert sledzone["MINIATURA"]["teraz"] == 0 and sledzone["MINIATURA"]["szukaj"] == "małe granty"
        assert sledzone["OPUS"]["teraz"] == 1 and sledzone["ERC Consolidator Grant"]["teraz"] == 1
        assert sledzone["Polskie Powroty"]["stan"] == "Ostatni nabór skończył się 20 listopada 2026 r.", sledzone["Polskie Powroty"]
        assert "Polskie Powroty 2026" not in sledzone and "SPINAKER 2024" not in sledzone and "Bez adresu" not in sledzone
    finally:
        kal.KATALOG = katalog
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_krajowe_z_csv()
    test_dziedziny()
    test_historia()
    test_wydarzenia_i_ics()
    test_strategiczne()
    test_przebieg()
    test_nabory_ciagle()
    test_nowosci_krajowe()
    test_dla_kogo_i_polskie_tytuly()
    test_partnerzy_limity_sledzone()
    print("testy kalendarza OK")
