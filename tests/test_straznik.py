"""Testy bez sieci: strażnik źródeł wykrywa nowe ogłoszenia, nie myli ich z menu strony i zapisuje fiszki."""
import functools
import http.server
import importlib.util
import io
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import zipfile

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
    # lista artykułów w <header>: poza menu nie ma prawie nic, więc strażnik bierze całą stronę i zapisuje to w stanie
    bip = ('<html><body><header><h2><a href="/artykul/1/nabor">Ogłoszenie o naborze wniosków</a></h2></header><header><a href="/artykul/2/b">Zmiana regulaminu'
           '</a></header><header><a href="/artykul/3/c">Wyniki naboru</a></header><p><a href="/teleadresowa">Książka teleadresowa</a></p></body></html>')
    tmp, stan = tempfile.mkdtemp(), st.STAN
    try:
        st.STAN = tmp
        zrodlo = {"id": "BIP", "adres": "https://bip.example.org/aktualnosci"}
        json.dump({"adres": zrodlo["adres"], "wersja_regul": st.WERSJA_REGUL, "linki": [], "archiwum": []}, open(os.path.join(tmp, "BIP.json"), "w"))
        assert st.sprawdz_zrodlo(zrodlo, "2027-01-02", lambda a: (200, a, bip)) == []        # zmiana sposobu czytania – bez fałszywych nowości
        zapis = json.load(open(os.path.join(tmp, "BIP.json"), encoding="utf-8"))
        assert zapis["tryb"] == "cała strona" and len(zapis["linki"]) == 4, zapis
        nowy = bip.replace("<p>", '<header><a href="/artykul/4/d">Nowy nabór dla uczelni</a></header><p>')
        assert [l["tekst"] for l in st.sprawdz_zrodlo(zrodlo, "2027-01-03", lambda a: (200, a, nowy))] == ["Nowy nabór dla uczelni"]
    finally:
        st.STAN = stan
        shutil.rmtree(tmp)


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

        def pobieranie_pliku(adres, limit):
            return 200, adres, "text/html; charset=utf-8", OGLOSZENIE.encode("utf-8")

        st.time.sleep = lambda s: None
        pobieranie_d = pobieranie
        pobieranie = lambda adres: pobieranie_d(adres)  # noqa: E731
        st_main = st.main
        st.main = lambda dzis, p: st_main(dzis, p, pobieranie_pliku)  # noqa: E731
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
        # nowa pozycja kolejki dostała fiszkę z treścią ogłoszenia
        spis = json.load(open(os.path.join(tmp, "data", "zrodla", "fiszki", "spis.json"), encoding="utf-8"))
        assert len(spis) == 1 and spis[0]["plik"] and spis[0]["poziom"] == 0, spis
    finally:
        st.main = st_main
        st.REJESTR, st.STAN, st.KOLEJKA, st.KATALOG = stare
        shutil.rmtree(tmp)


# ---------- fiszki ----------

OGLOSZENIE = """<html><head><title>Nabór TOP200 – NAWA</title></head><body>
<header><a href="/">NAWA</a></header><nav><ul><li><a href="/kontakt">Kontakt z agencją</a></li></ul></nav>
<main><article><h1>TOP200 im. Weigla – drugi nabór</h1>
<p>Program wspiera zatrudnianie wybitnych naukowców z najlepszych uczelni świata w polskich uczelniach i instytutach.</p>
<p>""" + "Wnioski składają uczelnie i instytuty badawcze. " * 30 + """</p>
<p>Ogłoszenie nr 36/2026 z 11 grudnia 2026 r. Wnioski można składać do 1 marca 2027 r., do godz. 15:00. Budżet naboru wynosi 17 mln zł.</p>
<p>Akapit bez dat i kwot, który do wyciągu nie trafia.</p>
<ul>
<li><a href="/files/ogloszenie-top200.pdf">Ogłoszenie o naborze (PDF)</a></li>
<li><a href="/files/regulamin.docx">Regulamin programu</a></li>
<li><a href="/files/klauzula-rodo.pdf">Klauzula informacyjna RODO</a></li>
<li><a href="/pl/top200/nabor">Polska wersja ogłoszenia</a></li>
</ul></article></main>
<footer><a href="/polityka">Polityka prywatności</a></footer></body></html>"""


def maly_pdf(tekst):
    strumien = b"BT /F1 12 Tf 50 800 Td (" + tekst.encode("latin-1") + b") Tj ET"
    obiekty = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length " + str(len(strumien)).encode() + b" >>\nstream\n" + strumien + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    wynik, pozycje = b"%PDF-1.4\n", []
    for i, o in enumerate(obiekty, 1):
        pozycje.append(len(wynik))
        wynik += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(wynik)
    wynik += f"xref\n0 {len(obiekty) + 1}\n0000000000 65535 f \n".encode()
    for p in pozycje:
        wynik += f"{p:010d} 00000 n \n".encode()
    return wynik + f"trailer\n<< /Size {len(obiekty) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


def maly_docx(tekst):
    bufor = io.BytesIO()
    with zipfile.ZipFile(bufor, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>" + tekst + "</w:t></w:r></w:p></w:body></w:document>")
    return bufor.getvalue()


def test_fiszki():
    tmp = tempfile.mkdtemp()
    stare = (st.REJESTR, st.STAN, st.KOLEJKA, st.KATALOG)
    try:
        st.KATALOG = tmp
        st.REJESTR = os.path.join(tmp, "zrodla.csv")
        st.STAN = os.path.join(tmp, "data", "zrodla", "stan")
        st.KOLEJKA = os.path.join(tmp, "data", "zrodla", "nowe.json")
        os.makedirs(st.STAN)
        open(st.REJESTR, "w", encoding="utf-8").write("id,instytucja,nazwa,adres,zakres,co_sledzic\n"
                                                     "NAWA,NAWA,NAWA,https://nawa.example.org/nabory,krajowy,x\n")
        json.dump({"id": "NAWA", "adres": "https://nawa.example.org/nabory", "linki": [
            {"tekst": "TOP200 im. Weigla – drugi nabór", "url": "https://nawa.example.org/top200"}], "archiwum": []},
            open(os.path.join(st.STAN, "NAWA.json"), "w", encoding="utf-8"))
        open(os.path.join(tmp, "data", "krajowe.csv"), "w", encoding="utf-8").write(
            "id,instytucja,nazwa,opis,dziedziny,status,otwarcie,terminy,etapy,godzina,budzet,link,zrodlo,sprawdzono,ogloszono\n"
            "NCN-OPUS,NCN,OPUS,,*,otwarty,,2026-12-20,,,,https://ncn.example.org/opus,,,\n"
            "NCN-DALEKO,NCN,MAESTRO,,*,otwarty,,2027-06-15,,,,https://ncn.example.org/maestro,,,\n")
        pdf = maly_pdf("Termin skladania wnioskow: 1 marca 2027 r., godz. 15:00. Budzet naboru: 17 mln zl.")
        pliki = {
            "https://nawa.example.org/top200": ("text/html; charset=utf-8", OGLOSZENIE.encode("utf-8")),
            "https://nawa.example.org/files/ogloszenie-top200.pdf": ("application/pdf", pdf),
            "https://nawa.example.org/files/regulamin.docx": ("application/octet-stream", maly_docx("Regulamin: wnioski do 01.03.2027 r.")),
            "https://nawa.example.org/pl/top200/nabor": ("text/html", ("<html><body><main><p>Polska wersja: nabór trwa do 1 marca 2027 r., budżet 17 mln zł.</p>"
                                                          + "<p>Opis programu. </p>" * 40 + "</main></body></html>").encode("utf-8")),
            "https://ncn.example.org/opus": ("text/html", ("<html><body><main><h1>OPUS</h1>" + "<p>Termin naboru: 20 grudnia 2026 r.</p>" * 20
                                                           + "</main></body></html>").encode("utf-8")),
        }
        pobrania = []

        def pobieranie_pliku(adres, limit):
            pobrania.append(adres)
            if st.norm(adres) not in pliki:
                return 404, adres, "text/html", b""
            typ, dane = pliki[st.norm(adres)]
            return 200, adres, typ, dane

        st.time.sleep = lambda s: None
        kolejka = [{"zrodlo": "NAWA", "instytucja": "NAWA", "tekst": "TOP200 im. Weigla – drugi nabór", "url": "https://nawa.example.org/top200/"},
                   {"zrodlo": "NAWA", "instytucja": "NAWA", "tekst": "Strona spoza źródeł", "url": "https://obca.example.com/strona"}]
        spis = st.fiszki("2026-12-14", kolejka, pobieranie_pliku)
        wg = {st.norm(w["url"]): w for w in spis}
        top = wg["https://nawa.example.org/top200"]
        assert top["poziom"] == 0 and top["plik"] and top["rodzaj"] == "kolejka" and "blad" not in top, top
        tekst = open(os.path.join(tmp, top["plik"]), encoding="utf-8").read()
        assert "# TOP200 im. Weigla – drugi nabór" in tekst and "Nabór TOP200 – NAWA" in tekst, tekst[:300]
        assert "Program wspiera zatrudnianie" in tekst                          # początek treści
        assert "do 1 marca 2027 r., do godz. 15:00" in tekst                    # zdanie z datą spoza początku
        assert "Akapit bez dat i kwot" not in tekst
        assert "Kontakt z agencją" not in tekst and "Polityka prywatności" not in tekst   # menu i stopka – nie
        assert "## Dokument: Ogłoszenie o naborze (PDF)" in tekst and "## Dokument: Regulamin programu" in tekst
        assert "## Dokument: Klauzula" not in tekst                              # zbędne dokumenty nie są pobierane
        # dokument bez słów o naborze: z tej samej witryny – tak, z innej witryny – nie
        assert [d["url"] for d in st.wybierz_dokumenty([{"tekst": "lista krajów", "url": "https://ec.example.eu/lista.pdf"}],
                                                       "https://nawa.example.org/top200")] == []
        assert [d["url"] for d in st.wybierz_dokumenty([{"tekst": "Top200-2026", "url": "https://nawa.example.org/t.pdf"}],
                                                       "https://nawa.example.org/top200")] == ["https://nawa.example.org/t.pdf"]
        assert "Regulamin: wnioski do 01.03.2027 r." in tekst                   # DOCX bez dodatkowych bibliotek
        try:
            import pypdf  # noqa: F401
            assert "Termin skladania wnioskow: 1 marca 2027" in tekst and top["dokumenty"] == 2, tekst
        except ImportError:
            pass
        assert "- Polska wersja ogłoszenia – https://nawa.example.org/pl/top200/nabor" in tekst
        obca = wg["https://obca.example.com/strona"]
        assert obca["plik"] is None and "spoza" in obca["blad"], obca
        assert "https://obca.example.com/strona" not in pobrania                # adres spoza źródeł – bez pobierania
        opus = wg["https://ncn.example.org/opus"]                                 # wiersz z terminem w ciągu 30 dni
        assert opus["rodzaj"] == "wiersz" and opus["id"] == "NCN-OPUS" and opus["plik"], opus
        assert "https://ncn.example.org/maestro" not in wg                       # termin za pół roku – bez fiszki

        # ten sam dzień: drugi przebieg niczego nie pobiera ponownie
        pobrania.clear()
        st.fiszki("2026-12-14", kolejka, pobieranie_pliku)
        assert pobrania == [], pobrania

        # następny dzień: strona pomocnicza z odnośnika fiszki (poziom 1) dostaje własną fiszkę;
        # treść bez zmian – plik się nie zmienia
        kolejka.append({"zrodlo": "NAWA", "instytucja": "NAWA", "tekst": "strona pomocnicza", "url": "https://nawa.example.org/pl/top200/nabor"})
        spis = st.fiszki("2026-12-15", kolejka, pobieranie_pliku)
        wg = {st.norm(w["url"]): w for w in spis}
        pom = wg["https://nawa.example.org/pl/top200/nabor"]
        assert pom["poziom"] == 1 and pom["plik"], pom
        assert "nabór trwa do 1 marca 2027" in open(os.path.join(tmp, pom["plik"]), encoding="utf-8").read()
        assert wg["https://nawa.example.org/top200"]["zmieniono"] == "2026-12-14"

        # pozycja zniknęła z kolejki (przejrzana) – jej fiszka znika
        plik_top = os.path.join(tmp, top["plik"])
        st.fiszki("2026-12-16", [k for k in kolejka if "top200/" not in k["url"] and not k["url"].endswith("top200")], pobieranie_pliku)
        assert not os.path.exists(plik_top)
    finally:
        st.REJESTR, st.STAN, st.KOLEJKA, st.KATALOG = stare
        shutil.rmtree(tmp)


def test_szukanie_w_dokumencie():
    """Pole „szukaj” pozycji kolejki dokłada do fiszki otoczenia haseł – także z dalszych stron długiego dokumentu."""
    tekst = "Wstęp. " + "Nabór dla gmin i powiatów. " * 120 + "Działanie 17.05 Budowanie odpornego szkolnictwa wyższego – uczelnie, I kwartał 2027. " + "Drogi lokalne. " * 120
    trafienia = st.fragmenty(tekst, "uczeln|szkolnictw")
    assert len(trafienia) == 1 and "17.05" in trafienia[0] and trafienia[0].startswith("… ") and trafienia[0].endswith(" …"), trafienia
    assert st.fragmenty(tekst, "akademik") == []
    strona = "<html><head><title>Harmonogram</title></head><body><main><p>" + tekst + "</p></main></body></html>"
    pobieranie = lambda adres, limit: (200, adres, "text/html; charset=utf-8", strona.encode("utf-8"))
    tresc, _ = st.zbuduj_fiszke({"url": "https://instytucja.example.org/harmonogram", "tekst": "Harmonogram", "szukaj": "uczeln|szkolnictw"}, pobieranie)
    assert "## Fragmenty z hasłami" in tresc and "17.05" in tresc.split("## Fragmenty z hasłami")[1], tresc[:400]
    bez, _ = st.zbuduj_fiszke({"url": "https://instytucja.example.org/harmonogram", "tekst": "Harmonogram"}, pobieranie)
    assert "## Fragmenty z hasłami" not in bez
    assert st.DOKUMENT.search("https://urzad.example.org/documents/1/Harmonogram.pdf/8c83-05?t=1")   # adresy Liferay


def test_niedostepny_serwer():
    """Serwer, z którym nie ma połączenia, jest pomijany po pierwszej stronie; błąd jednej strony nie skreśla serwera."""
    proby, bledy = [], {"gov.example.org": st.requests.ConnectTimeout("limit czasu"),
                        "ssl.example.org": st.requests.exceptions.SSLError("certyfikat"),
                        "wolny.example.org": st.requests.ReadTimeout("brak odpowiedzi")}

    def get(adres, **_):
        proby.append(adres)
        raise bledy[st.serwer(adres)]
    stare = st.requests.get, st.time.sleep
    st.requests.get, st.time.sleep = get, lambda s: None
    try:
        for host in bledy:
            for strona in ("a", "b"):
                try:
                    st.pobierz(f"https://{host}/{strona}")
                    raise AssertionError("powinien być błąd")
                except st.requests.RequestException as blad:
                    assert isinstance(blad, st.BrakPolaczenia) == (host == "gov.example.org"), (host, blad)
        assert sum("gov.example.org" in p for p in proby) == 3, proby          # druga strona bez prób
        assert sum("ssl.example.org" in p for p in proby) == 6 and sum("wolny.example.org" in p for p in proby) == 6
        try:
            st.pobierz_plik("https://gov.example.org/regulamin.pdf")
            raise AssertionError("powinien być błąd")
        except st.BrakPolaczenia:
            pass
        assert list(st.NIEDOSTEPNE) == ["gov.example.org"] and len(proby) == 15, proby
    finally:
        st.requests.get, st.time.sleep = stare
        st.NIEDOSTEPNE.clear()


def test_fiszka_do_ponowienia():
    """Fiszka, której nie pobrano z braku połączenia, jest ponawiana jeszcze tego samego dnia."""
    kat, stare = tempfile.mkdtemp(), (st.KATALOG, st.STAN, st.REJESTR)
    st.KATALOG, st.STAN, st.REJESTR = kat, os.path.join(kat, "data", "zrodla", "stan"), os.path.join(kat, "zrodla.csv")
    try:
        with open(st.REJESTR, "w", encoding="utf-8") as f:
            f.write("id,adres\nX,https://instytucja.example.org/nabor\n")
        kolejka = [{"url": "https://instytucja.example.org/nabor", "tekst": "Nabór", "zrodlo": "X"}]

        def brak(adres, limit=0):
            raise st.BrakPolaczenia("brak połączenia")
        spis = st.fiszki("2026-12-24", kolejka, brak, odstep=0)
        assert spis[0]["ponowic"] and spis[0]["blad"], spis
        html = "<html><body><main><p>Nabór wniosków trwa do 31 stycznia 2027 r.</p></main></body></html>".encode("utf-8")
        spis = st.fiszki("2026-12-24", kolejka, lambda a, limit=0: (200, a, "text/html; charset=utf-8", html), odstep=0)
        assert spis[0].get("plik") and "ponowic" not in spis[0] and "blad" not in spis[0], spis
    finally:
        st.KATALOG, st.STAN, st.REJESTR = stare
        shutil.rmtree(kat)


def wystaw_certyfikaty(katalog, port_http):
    """Mały urząd certyfikacji na potrzeby testu: główny → pośredni → strona (localhost); „obcy” – spoza listy zaufanych."""
    def openssl(*argumenty):
        subprocess.run(["openssl", *argumenty], cwd=katalog, check=True, capture_output=True)
    for nazwa in ("glowny", "obcy"):
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{nazwa}.key", "-out", f"{nazwa}.pem", "-days", "2",
                "-subj", f"/CN=Urzad {nazwa}")
    for nazwa, wystawca, cechy in (
            ("posredni", "glowny", "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n"),
            ("strona", "posredni", "subjectAltName=DNS:localhost\nauthorityInfoAccess=caIssuers;URI:http://localhost:%d/posredni.cer\n" % port_http),
            ("bez-zaufania", "obcy", "subjectAltName=DNS:localhost\nauthorityInfoAccess=caIssuers;URI:http://localhost:%d/obcy.cer\n" % port_http)):
        with open(os.path.join(katalog, nazwa + ".cnf"), "w") as f:
            f.write(cechy)
        openssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{nazwa}.key", "-out", f"{nazwa}.csr", "-subj", f"/CN={nazwa}")
        openssl("x509", "-req", "-in", f"{nazwa}.csr", "-CA", f"{wystawca}.pem", "-CAkey", f"{wystawca}.key", "-CAcreateserial",
                "-days", "2", "-extfile", f"{nazwa}.cnf", "-out", f"{nazwa}.pem")
    for nazwa in ("posredni", "obcy"):
        openssl("x509", "-in", f"{nazwa}.pem", "-outform", "DER", "-out", f"{nazwa}.cer")


def test_niepelny_lancuch_certyfikatow():
    """Serwer bez certyfikatu pośredniego: strażnik dociąga go i sprawdza cały łańcuch; nieznanego urzędu nie przyjmuje."""
    if not shutil.which("openssl"):
        print("test łańcucha certyfikatów pominięty – brak programu openssl")
        return
    katalog, serwery = tempfile.mkdtemp(), []
    cicho = type("Cicho", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    stare = st.certifi.where, st.time.sleep, {k: os.environ.pop(k) for k in list(os.environ) if k.lower() in ("http_proxy", "https_proxy", "all_proxy")}
    try:
        def uruchom(certyfikat=None):
            s = http.server.ThreadingHTTPServer(("localhost", 0), functools.partial(cicho, directory=katalog))
            if certyfikat:
                k = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                k.load_cert_chain(os.path.join(katalog, certyfikat + ".pem"), os.path.join(katalog, certyfikat + ".key"))
                s.socket = k.wrap_socket(s.socket, server_side=True)
            s.handle_error = lambda *a: None                                 # zerwane połączenia są tu zamierzone
            threading.Thread(target=s.serve_forever, daemon=True).start()
            serwery.append(s)
            return s.server_address[1]
        wystaw_certyfikaty(katalog, uruchom())
        with open(os.path.join(katalog, "nabor.html"), "w", encoding="utf-8") as f:
            f.write("<p>Nabór trwa</p>")
        st.certifi.where, st.time.sleep = lambda: os.path.join(katalog, "glowny.pem"), lambda s: None
        st.LOG.clear()
        adres = f"https://localhost:{uruchom('strona')}/nabor.html"
        status, _, tresc = st.pobierz(adres)
        assert status == 200 and "Nabór trwa" in tresc, (status, tresc)
        assert any("dołączono go i sprawdzono" in l for l in st.LOG), st.LOG
        assert st.pobierz_plik(adres)[0] == 200                                # kolejne strony korzystają z tego samego łańcucha
        obcy = f"https://localhost:{uruchom('bez-zaufania')}/nabor.html"
        try:
            st.pobierz(obcy)
            raise AssertionError("certyfikat nieznanego urzędu nie może przejść")
        except st.requests.exceptions.SSLError:
            pass
        assert any("nie udało się uzupełnić" in l for l in st.LOG), st.LOG
    finally:
        st.certifi.where, st.time.sleep = stare[:2]
        os.environ.update(stare[2])
        for s in serwery:
            s.shutdown()
        st.LANCUCHY.clear()
        shutil.rmtree(katalog)


def test_kolejne_strony_listy():
    """Dalsze strony zaufanej listy (np. zakończone nabory w BIP) też wolno pobrać, a inne parametry adresu – nie."""
    lista = "https://nawa.gov.pl/bip/nabory-zakonczone"
    assert st.bez_numeru_strony(lista + "?start=230") == lista and st.bez_numeru_strony(lista + "/?page=2#gora") == lista
    for inny in (lista + "?start=x", lista + "?plik=3", lista + "?start=5&adres=https://obcy.pl"):
        assert st.bez_numeru_strony(inny) != lista, inny


def test_limit_i_partnerzy():
    """Zdania o limicie wniosków i o partnerach trafiają do fiszki, nawet gdy stoją daleko w tekście."""
    dlugi = "Wstęp bez znaczenia, " * 30 + "a Wnioskodawca może złożyć maksymalnie jeden wniosek w naborze, " + "zakończenie, " * 30
    zdania = st.o_udziale(["Nabór trwa do 8 lutego.", "Każdy wnioskodawca może złożyć maksymalnie 1 wniosek o dofinansowanie.", dlugi,
                           "Partner zagraniczny nie jest wymagany.", "Applicants cannot submit more than one proposal as coordinator.",
                           "Proposals must be submitted by a consortium of at least 2 applicants.", "Budżet: 2 mln EUR."])
    assert len(zdania) == 5 and "Nabór trwa do 8 lutego." not in zdania and "Budżet: 2 mln EUR." not in zdania, zdania
    assert any(z.startswith("…") and "jeden wniosek" in z and len(z) < 500 for z in zdania), zdania
    strona = ("https://x.pl/n", b"<html><title>N</title><body><main><p>" + "Nabór dla uczelni. ".encode() * 200 + "</p><p>Uczelnia może złożyć dwa wnioski.</p></main></body></html>".encode())
    tresc, _ = st.zbuduj_fiszke({"url": strona[0]}, lambda adres, limit: (200, adres, "text/html; charset=utf-8", strona[1]))
    assert "## Limit wniosków i partnerzy" in tresc and "- Uczelnia może złożyć dwa wnioski." in tresc, tresc[-400:]


if __name__ == "__main__":
    test_wyciaganie_linkow()
    test_przebieg()
    test_fiszki()
    test_szukanie_w_dokumencie()
    test_niedostepny_serwer()
    test_fiszka_do_ponowienia()
    test_niepelny_lancuch_certyfikatow()
    test_kolejne_strony_listy()
    test_limit_i_partnerzy()
    print("testy strażnika OK")
