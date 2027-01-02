"""Test zapisu wybranych konkursów do Worda i Excela (docs/zapis.js). Potrzebuje programu node; bez niego test się pomija.

Automat na GitHubie go nie uruchamia – błąd w wyglądzie dokumentu nie powinien wstrzymywać aktualizacji danych.
  python3 tests/test_zapis.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

KAT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZESTAW = {
    "tytul": "Wybrane konkursy grantowe", "podtytul": "Radar grantowy · R&D · stan na 23 grudnia 2026", "uwaga": "Sprawdź ogłoszenie u źródła.",
    "adres": "https://example.org/?wybrane=A,B",
    "konkursy": [
        {"data": "2027-02-01", "termin": "1 lutego 2027", "dopiski": ["do godz. 17:00"], "godzina": "17:00", "etap": "wniosek wstępny", "dalej": ["9 czerwca 2027 – wniosek pełny"],
         "tytul": "Konkurs <A> & „cudzysłów”\u0007", "oryginal": "Call A", "kod": "HORIZON-A", "instytucja": "Horyzont Europa", "dlaKogo": "dla młodych badaczy", "partnerzy": "potrzebny partner", "limit": "limit na uczelnię: 2 wnioski",
         "kwoty": "do 1,5 mln EUR na projekt", "stan": "nabór trwa", "opis": None, "link": "https://example.org/a?x=1&y=2"},
        {"data": None, "termin": "w dowolnym terminie", "dopiski": [], "godzina": None, "etap": None, "dalej": [], "tytul": "Konkurs B", "oryginal": None, "kod": None,
         "instytucja": "EMBO", "dlaKogo": None, "kwoty": "", "stan": "wnioski na bieżąco", "opis": "Opis z polską literą ż.", "link": "https://example.org/ścieżka ze spacją"},
    ],
}


def main():
    node = shutil.which("node")
    if not node:
        print("test zapisu pominięty – brak programu node")
        return
    tmp = tempfile.mkdtemp()
    try:
        skrypt = ("require(process.argv[1]); const fs = require('fs'), z = JSON.parse(process.argv[2]);"
                  "fs.writeFileSync(process.argv[3] + '/w.docx', ZapisRadaru.word(z)); fs.writeFileSync(process.argv[3] + '/e.xlsx', ZapisRadaru.excel(z));")
        subprocess.run([node, "-e", skrypt, os.path.join(KAT, "docs", "zapis.js"), json.dumps(ZESTAW), tmp], check=True)
        tresc = {}
        for plik in ("w.docx", "e.xlsx"):
            with zipfile.ZipFile(os.path.join(tmp, plik)) as z:
                assert z.testzip() is None, plik                      # sumy kontrolne CRC
                for n in z.namelist():
                    ET.fromstring(z.read(n))                          # każda część to poprawny XML
                    tresc[plik + "/" + n] = z.read(n).decode("utf-8")
        dokument, arkusz = tresc["w.docx/word/document.xml"], tresc["e.xlsx/xl/worksheets/sheet1.xml"]
        assert "limit na uczelnię: 2 wnioski" in dokument.replace("\u00a0", " ") and "limit na uczelnię: 2 wnioski" in arkusz and "potrzebny partner" in arkusz
        assert "Konkurs &lt;A&gt; &amp; „cudzysłów”" in dokument and "Call A" in dokument and "Moje notatki" in dokument
        assert '<c r="A2" s="3"><v>46419</v></c>' in arkusz, arkusz[:900]          # 1.02.2027 jako data Excela
        assert "w dowolnym terminie" in arkusz and '<autoFilter ref="A1:O3"/>' in arkusz
        assert "R&amp;&amp;D" in arkusz                                            # znak & w stopce arkusza trzeba podwoić
        adresy = tresc["w.docx/word/_rels/document.xml.rels"]
        assert "https://example.org/%C5%9Bcie%C5%BCka%20ze%20spacj%C4%85" in adresy and "?x=1&amp;y=2" in adresy
        print("test zapisu OK")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
