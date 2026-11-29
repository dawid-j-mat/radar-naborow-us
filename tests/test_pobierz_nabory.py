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


def test_przebieg_bez_sieci():
    tmp = tempfile.mkdtemp()
    try:
        pn.DANE = os.path.join(tmp, "data")
        pn.SZCZEGOLY = os.path.join(pn.DANE, "szczegoly")
        pn.STRONA = os.path.join(tmp, "docs")
        pn.lista_tematow = lambda: ({"HORIZON-CL6-2027-01-BIODIV-04": "zapowiedziany", "BRAK-1": "otwarty"}, [{"typ": "8", "tytul": "x"}])
        pn.pobierz_szczegoly = lambda ident: SZCZ if ident.startswith("HORIZON") else None
        assert pn.main() == 0
        nabory = json.load(open(os.path.join(tmp, "docs", "nabory.json"), encoding="utf-8"))
        meta = json.load(open(os.path.join(tmp, "data", "meta.json"), encoding="utf-8"))
        assert len(nabory) == 1 and meta["liczba_tematow"] == 1 and meta["z_flaga_ssh"] == 1
        assert os.path.exists(os.path.join(tmp, "data", "szczegoly", "HORIZON-CL6-2027-01-BIODIV-04.json"))
        assert "bez szczegółów: 1" in open(os.path.join(tmp, "data", "ostatnie_uruchomienie.txt"), encoding="utf-8").read()
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_normalizacja()
    test_przebieg_bez_sieci()
    print("testy OK")
