"""Testy bez sieci: strażnik źródeł wykrywa nowe ogłoszenia i nie myli ich z menu strony."""
import importlib.util
import json
import os
import shutil
import tempfile

KAT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("st", os.path.join(KAT, "scripts", "straznik_zrodel.py"))
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)

STRONA_1 = """<html><body><nav><a href="/kontakt-i-dane-instytucji">Kontakt i dane instytucji</a></nav>
<main><h1>Aktualności</h1>
<a href="/aktualnosci/nabor-opus-33">Nabór OPUS 33 – ogłoszenie konkursu</a>
<a href="/aktualnosci/wyniki">Wyniki</a>
<a href="/ogloszenia/konkursy/opus33">OPUS 33</a>
<a href="/ogloszenia/konkursy/opus33">Więcej</a>
<a href="/aktualnosci/inne">Czytaj więcej »</a>
<a href="mailto:biuro@example.org">Napisz do nas w sprawie naboru</a>
<a href="https://instytucja.example.org/aktualnosci/dzien-informacyjny#szczegoly">Dzień informacyjny o konkursach</a>
</main><footer><a href="/polityka-prywatnosci-strony">Polityka prywatności strony</a></footer></body></html>"""
STRONA_2 = STRONA_1.replace("</main>", '<a href="/aktualnosci/nowy-program-nauka-dla-spoleczenstwa">Nowy program: Nauka dla Społeczeństwa III</a></main>')


def test_wyciaganie_linkow():
    linki = st.wyciagnij_linki(STRONA_1, "https://instytucja.example.org/aktualnosci")
    adresy = [l["url"] for l in linki]
    assert adresy == ["https://instytucja.example.org/aktualnosci/nabor-opus-33",
                      "https://instytucja.example.org/aktualnosci/wyniki",
                      "https://instytucja.example.org/ogloszenia/konkursy/opus33",   # krótka nazwa konkursu zostaje
                      "https://instytucja.example.org/aktualnosci/dzien-informacyjny"], adresy  # „Więcej” i menu – nie


def test_przebieg():
    tmp = tempfile.mkdtemp()
    stare = (st.REJESTR, st.STAN, st.KOLEJKA, st.KATALOG)
    try:
        st.KATALOG = tmp
        st.REJESTR = os.path.join(tmp, "zrodla.csv")
        st.STAN = os.path.join(tmp, "data", "zrodla", "stan")
        st.KOLEJKA = os.path.join(tmp, "data", "zrodla", "nowe.json")
        os.makedirs(os.path.join(tmp, "data"))
        with open(st.REJESTR, "w", encoding="utf-8") as f:
            f.write("id,instytucja,nazwa,adres,zakres,co_sledzic\n"
                    "MNISW,MNISW,Ministerstwo,https://instytucja.example.org/aktualnosci,krajowy,programy\n"
                    "ZEPSUTE,X,Źródło z błędem,https://zepsute.example.org/,krajowy,x\n")
        strony = {"https://instytucja.example.org/aktualnosci": STRONA_1}

        def pobieranie(adres):
            if "zepsute" in adres:
                raise OSError("brak połączenia")
            return 200, adres, strony[adres]

        st.time.sleep = lambda s: None
        assert st.main("2026-12-01", pobieranie) == 0
        assert json.load(open(st.KOLEJKA, encoding="utf-8")) == []          # pierwsze odwiedziny – stan wyjściowy
        strony["https://instytucja.example.org/aktualnosci"] = STRONA_2
        st.LOG.clear()
        st.main("2026-12-02", pobieranie)
        kolejka = json.load(open(st.KOLEJKA, encoding="utf-8"))
        assert [k["tekst"] for k in kolejka] == ["Nowy program: Nauka dla Społeczeństwa III"], kolejka
        assert kolejka[0]["zrodlo"] == "MNISW" and kolejka[0]["wykryto"] == "2026-12-02"
        assert any("ZEPSUTE: BŁĄD" in l for l in st.LOG), st.LOG
        st.main("2026-12-03", pobieranie)                                    # ten sam link nie wraca do kolejki
        assert len(json.load(open(st.KOLEJKA, encoding="utf-8"))) == 1
        # zmiana reguł wyciągania linków: nowy stan wyjściowy, bez fałszywych „nowości”
        sciezka = os.path.join(st.STAN, "MNISW.json")
        stan = json.load(open(sciezka, encoding="utf-8"))
        stan.update({"wersja_regul": 1, "linki": [], "archiwum": []})
        json.dump(stan, open(sciezka, "w", encoding="utf-8"))
        st.LOG.clear()
        st.main("2026-12-04", pobieranie)
        assert len(json.load(open(st.KOLEJKA, encoding="utf-8"))) == 1, "po zmianie reguł nic nie trafia do kolejki"
        assert any("nowy stan wyjściowy" in l for l in st.LOG), st.LOG
    finally:
        st.REJESTR, st.STAN, st.KOLEJKA, st.KATALOG = stare
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_wyciaganie_linkow()
    test_przebieg()
    print("testy strażnika OK")
