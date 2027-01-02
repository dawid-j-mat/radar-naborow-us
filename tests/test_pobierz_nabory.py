"""Testy bez sieci: normalizacja szczegółów tematu i zapis plików."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

KAT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("pn", os.path.join(KAT, "scripts", "pobierz_nabory.py"))
pn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pn)

with open(os.path.join(KAT, "tests", "fixtures", "horizon-cl6-2027-01-biodiv-04.json"), encoding="utf-8") as f:
    SZCZ = json.load(f)["TopicDetails"]


def test_normalizacja():
    lekki, pelny = pn.normalizuj(SZCZ, "zapowiedziany")
    assert lekki["id"] == "HORIZON-CL6-2027-01-BIODIV-04"
    assert lekki["status"] == "zapowiedziany"
    assert lekki["otwarcie"] == "2027-04-20", lekki["otwarcie"]
    assert lekki["terminy"] == ["2027-09-22"], lekki["terminy"]
    assert lekki["budzet_eur"] == 24000000
    assert lekki["granty"] == 3
    assert lekki["kwota_max_eur"] == 8000000
    assert lekki["program"] == "HORIZON"
    assert lekki["obszar"] == "Biodiversity and Natural Resources"
    assert lekki["dzialanie"].startswith("HORIZON-RIA")
    assert "SSH" in lekki["flagi"] and "FSTP" in lekki["flagi"], lekki["flagi"]
    assert lekki["link"].endswith("/topic-details/horizon-cl6-2027-01-biodiv-04")
    assert "Expected Outcome" in pelny["opis"] and "<p" not in pelny["opis"]
    assert "Annex A & Annex E" in pelny["warunki"]


def test_budzet_bez_podwojnego_liczenia():
    szcz = {"identifier": "HORIZON-MSCA-2027-DN-01-01", "budgetOverviewJSONItem": {"budgetTopicActionMap": {"1": [
        {"action": "HORIZON-MSCA-2027-DN-01-01 - HORIZON-TMA-MSCA-DN", "deadlineDates": ["1826928000000"], "budgetYearMap": {"2027": "645993089.06"}},
        {"action": "HORIZON-MSCA-2027-DN-01-01 - HORIZON-TMA-MSCA-DN-JD", "deadlineDates": ["1826928000000"], "budgetYearMap": {"2027": "645993089.06"}},
        {"action": "HORIZON-MSCA-2027-DN-01-01 - HORIZON-TMA-MSCA-DN-ID", "deadlineDates": ["1826928000000"], "budgetYearMap": {"2027": "645993089.06"}}]}}}
    assert pn.budzet_tematu(szcz, "HORIZON-MSCA-2027-DN-01-01")["budzet_eur"] == 645993089
    dwa_terminy = {"identifier": "ERC-2027-POC", "budgetOverviewJSONItem": {"budgetTopicActionMap": {"1": [
        {"action": "ERC-2027-POC - ERC-POC", "deadlineDates": ["1804636800000"], "budgetYearMap": {"2027": "30000000"}},
        {"action": "ERC-2027-POC - ERC-POC", "deadlineDates": ["1820707200000"], "budgetYearMap": {"2027": "30000000"}}]}}}
    assert pn.budzet_tematu(dwa_terminy, "ERC-2027-POC")["budzet_eur"] == 60000000


def test_nabory_kaskadowe():
    """Do listy trafiają tylko nabory kaskadowe (typ 8) z terminem w przyszłości, z opisem oczyszczonym z HTML."""
    def wynik(termin, link):
        return {"url": link, "reference": "1COMPETITIVE_CALLen", "metadata": {
            "type": ["8"], "identifier": ["horizon-cl2-2024-heritage-eccch-01-05"], "title": ["Open call"], "status": ["31094502"],
            "deadlineDate": [termin], "descriptionByte": ["<p>For <b>universities</b></p>"], "es_SortDate": ["1"]}}
    oryginal = pn.szukaj_strona
    pn.szukaj_strona = lambda numer: {"totalResults": 2, "results": [
        wynik("2099-01-27T17:00:00.000+0000", "https://example.test/a"), wynik("2023-01-27T17:00:00.000+0000", "https://example.test/b")]}
    try:
        kaskadowe = []
        tematy, inne = pn.lista_tematow(kaskadowe)
    finally:
        pn.szukaj_strona = oryginal
    assert not tematy and len(inne) == 2
    assert [k["link"] for k in kaskadowe] == ["https://example.test/a"], kaskadowe
    assert kaskadowe[0]["termin"] == "2099-01-27" and kaskadowe[0]["pola"]["descriptionByte"] == "For universities"
    assert "es_SortDate" not in kaskadowe[0]["pola"]


DOKUMENT = """Table of contents 6. Eligibility ........ 14 Consortium composition ....... 15 Eligible activities ....... 15
2. Objectives (see “Consortium composition”). The project should demonstrate the meaningful participation of persons with disabilities.
6. Eligibility Eligible participants (eligible countries) In order to be eligible, the applicants must be legal entities. Consortium
composition Proposals must be submitted by a consortium of at least two applicants (beneficiaries; not affiliated entities), which complies
with the following conditions: minimum 2 entities from 2 different eligible countries. Eligible activities Eligible activities are the ones set
out in section 2 above. 12. Important Multiple proposals — Applicants may submit only one proposal under this call. Resubmission — Proposals may be
changed and re-submitted until the deadline for submission."""


def test_dokumenty_naborow():
    """Z dokumentu naboru UE zostają: skład konsorcjum i zasada dla kilku wniosków; każdy dokument czytamy raz."""
    dok = pn.dokumenty_naborow
    warunki = ('<p>Call document and annexes:</p><ul><li><a href="https://ec.example.eu/docs/call-fiche_cerv-2026_en.pdf?a=1&amp;b=2" '
               'target="_blank">Call document</a></li><li><a href="https://ec.example.eu/docs/mga.pdf">CERV MGA</a></li>'
               '<li><a href="https://erasmus-plus.ec.europa.eu/files/programme-guide-erasmus-27_en.pdf">Call document and Programme Guide</a></li></ul>')
    assert dok.odnosniki(warunki) == ["https://ec.example.eu/docs/call-fiche_cerv-2026_en.pdf?a=1&b=2"], dok.odnosniki(warunki)
    assert dok.odnosniki(None) == []
    agencja = '<a href="https://cybersecurity-centre.europa.eu/document/8e1d6074-95ed-4b23-8bd3-2ca42b096411_en">Call document</a>'
    assert dok.odnosniki(agencja) == ["https://cybersecurity-centre.europa.eu/document/download/8e1d6074-95ed-4b23-8bd3-2ca42b096411_en"]
    wyciag = dok.wyciag_warunkow(DOKUMENT)
    assert wyciag["konsorcjum"].startswith("Proposals must be submitted") and wyciag["konsorcjum"].endswith("2 different eligible countries"), wyciag
    assert wyciag["kilka_wnioskow"] == "Applicants may submit only one proposal under this call", wyciag
    assert dok.wyciag_warunkow("bez tych rozdziałów") == {"konsorcjum": None, "kilka_wnioskow": None}
    tmp, pobrania, oryginal = tempfile.mkdtemp(), [], dok.st.tekst_pdf
    dok.st.tekst_pdf, dok.time.sleep = lambda dane, maks: (DOKUMENT, 30), lambda s: None

    def pobieranie(adres, limit):
        pobrania.append(adres)
        return (200, adres, "application/pdf", b"%PDF") if "dobry" in adres else (503, adres, "", b"")
    try:
        sciezka = os.path.join(tmp, "dokumenty_ue.json")
        tematy = [{"id": "A", "dokumenty": ["https://ec.example.eu/dobry.pdf"]}, {"id": "B", "dokumenty": ["https://ec.example.eu/dobry.pdf"]},
                  {"id": "C", "dokumenty": ["https://ec.example.eu/zly.pdf"]}, {"id": "D", "dokumenty": []}]
        dok.uzupelnij(tematy, sciezka, "2027-01-02", pobieranie, log=lambda *a: None)
        wynik = json.load(open(sciezka, encoding="utf-8"))
        assert wynik["https://ec.example.eu/dobry.pdf"]["tematy"] == ["A", "B"] and "only one proposal" in wynik["https://ec.example.eu/dobry.pdf"]["kilka_wnioskow"]
        assert "HTTP 503" in wynik["https://ec.example.eu/zly.pdf"]["blad"]
        dok.uzupelnij(tematy, sciezka, "2027-01-02", pobieranie, log=lambda *a: None)
        assert len(pobrania) == 2, pobrania                                     # tego samego dnia niczego nie pobieramy ponownie
        dok.uzupelnij(tematy, sciezka, "2027-01-03", pobieranie, log=lambda *a: None)
        assert pobrania[2:] == ["https://ec.example.eu/zly.pdf"], pobrania       # następnego dnia tylko to, co się nie udało
    finally:
        dok.st.tekst_pdf = oryginal
        shutil.rmtree(tmp)


def test_przebieg_bez_sieci():
    tmp = tempfile.mkdtemp()
    try:
        pn.DANE = os.path.join(tmp, "data")
        pn.SZCZEGOLY = os.path.join(pn.DANE, "szczegoly")
        zamkniety = json.loads(json.dumps(SZCZ))
        zamkniety["identifier"] = "HORIZON-CL6-2024-01-STARY-01"
        zamkniety["actions"][0]["status"] = {"abbreviation": "Closed"}
        zamkniety["actions"][0]["deadlineDates"] = ["1706745600000"]

        def szczegoly(ident):
            if ident == "ZLY-1":
                raise AttributeError("nieoczekiwany format")
            return {"HORIZON-CL6-2027-01-BIODIV-04": SZCZ, "HORIZON-CL6-2024-01-STARY-01": zamkniety}.get(ident)

        pn.lista_tematow = lambda kaskadowe=None: ({"HORIZON-CL6-2027-01-BIODIV-04": "zapowiedziany", "HORIZON-CL6-2024-01-STARY-01": "otwarty",
                                     "BRAK-1": "otwarty", "ZLY-1": "otwarty"}, [{"typ": "8", "tytul": "x"}])
        pn.pobierz_szczegoly = szczegoly
        assert pn.main() == 0
        nabory = json.load(open(os.path.join(tmp, "data", "nabory.json"), encoding="utf-8"))
        meta = json.load(open(os.path.join(tmp, "data", "meta.json"), encoding="utf-8"))
        assert len(nabory) == 1 and meta["liczba_tematow"] == 1 and meta["z_flaga_ssh"] == 1
        assert os.path.exists(os.path.join(tmp, "data", "szczegoly", "HORIZON-CL6-2027-01-BIODIV-04.json"))
        dziennik = open(os.path.join(tmp, "data", "ostatnie_uruchomienie.txt"), encoding="utf-8").read()
        assert "nieaktualne (zamknięte lub po terminie): 1" in dziennik and "bez szczegółów: 1" in dziennik, dziennik
        assert "błędy: 1" in dziennik and "ZLY-1: AttributeError" in dziennik, dziennik
        assert meta["nieaktualne"] == 1 and meta["bledy"] == 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_normalizacja()
    test_budzet_bez_podwojnego_liczenia()
    test_nabory_kaskadowe()
    test_dokumenty_naborow()
    test_przebieg_bez_sieci()
    print("testy OK")
