/* Radar grantowy – zapis wybranych konkursów do dokumentu Word i tabeli Excel.
   Pliki powstają w przeglądarce czytelnika i nic nie jest nigdzie wysyłane. Nie ma tu zewnętrznych bibliotek:
   .docx i .xlsx to archiwa ZIP z plikami XML, więc wystarczy te pliki złożyć i spakować bez kompresji.

   ZapisRadaru.word(zestaw), ZapisRadaru.excel(zestaw) → Uint8Array z gotowym plikiem
   zestaw  = { tytul, podtytul, uwaga, adres, konkursy: [konkurs] }
   konkurs = { data (RRRR-MM-DD albo null), termin, dopiski: [tekst], godzina, etap, dalej: [tekst], tytul, oryginal, kod,
               instytucja, dlaKogo, partnerzy, limit, kwoty, stan, opis, link } */
(function (cel) {
  "use strict";

  // ---------- ZIP ----------
  var TABLICA = (function () {
    var t = [];
    for (var n = 0; n < 256; n++) { var c = n; for (var k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    return t;
  })();
  function crc32(b) { var c = 0xFFFFFFFF; for (var i = 0; i < b.length; i++) c = TABLICA[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
  function liczby(pary) {   // [wartość, liczba bajtów] – od najmłodszego bajtu
    var w = [];
    pary.forEach(function (p) { for (var i = 0; i < p[1]; i++) w.push((p[0] >>> (8 * i)) & 255); });
    return new Uint8Array(w);
  }
  function zip(pliki) {     // [[nazwa, tekst]]
    var koder = new TextEncoder(), czesci = [], spis = [], pozycja = 0, d = new Date();
    var czas = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
    var dzien = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
    pliki.forEach(function (p) {
      var nazwa = koder.encode(p[0]), tresc = koder.encode(p[1]);
      var wspolne = [[20, 2], [0, 2], [0, 2], [czas, 2], [dzien, 2], [crc32(tresc), 4], [tresc.length, 4], [tresc.length, 4], [nazwa.length, 2], [0, 2]];
      var naglowek = liczby([[0x04034b50, 4]].concat(wspolne));
      czesci.push(naglowek, nazwa, tresc);
      spis.push(liczby([[0x02014b50, 4], [20, 2]].concat(wspolne, [[0, 2], [0, 2], [0, 2], [0, 4], [pozycja, 4]])), nazwa);
      pozycja += naglowek.length + nazwa.length + tresc.length;
    });
    var dlugosc = spis.reduce(function (s, c) { return s + c.length; }, 0);
    var wszystko = czesci.concat(spis, [liczby([[0x06054b50, 4], [0, 2], [0, 2], [pliki.length, 2], [pliki.length, 2], [dlugosc, 4], [pozycja, 4], [0, 2]])]);
    var wynik = new Uint8Array(wszystko.reduce(function (s, c) { return s + c.length; }, 0)), i = 0;
    wszystko.forEach(function (c) { wynik.set(c, i); i += c.length; });
    return wynik;
  }

  // ---------- wspólne ----------
  var XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
  var OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships", PAKIET = "http://schemas.openxmlformats.org/package/2006/";
  var GRANAT = "002E5A", GRANAT_1 = "38507B", LINIA = "C6C6C6", LINK = "003C73";
  function x(s) {
    return String(s == null ? "" : s).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g, "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function adres(s) { try { return new URL(s).href; } catch (e) { return null; } }   // Word odrzuca plik z adresem ze spacją lub polską literą
  function relacje(lista) {  // [id, rodzaj, cel, zewnętrzny]
    return XML + '<Relationships xmlns="' + PAKIET + 'relationships">' + lista.map(function (r) {
      return '<Relationship Id="' + r[0] + '" Type="' + (/^http/.test(r[1]) ? r[1] : OFFICE + "/" + r[1]) + '" Target="' + x(r[2]) + '"' + (r[3] ? ' TargetMode="External"' : "") + "/>";
    }).join("") + "</Relationships>";
  }
  function typy(czesci) {
    return XML + '<Types xmlns="' + PAKIET + 'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
      '<Default Extension="xml" ContentType="application/xml"/>' + czesci.map(function (c) { return '<Override PartName="' + c[0] + '" ContentType="' + c[1] + '"/>'; }).join("") + "</Types>";
  }
  var TYPY_WLASCIWOSCI = [["/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"], ["/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml"]];
  function wlasciwosci(zestaw, program) {
    return [["docProps/core.xml", XML + '<cp:coreProperties xmlns:cp="' + PAKIET + 'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">' +
        "<dc:title>" + x(zestaw.tytul) + "</dc:title><dc:creator>Radar grantowy – Uniwersytet Śląski w Katowicach</dc:creator>" +
        '<dcterms:created xsi:type="dcterms:W3CDTF">' + new Date().toISOString().slice(0, 19) + "Z</dcterms:created></cp:coreProperties>"],
      ["docProps/app.xml", XML + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>' + program + "</Application></Properties>"],
      ["_rels/.rels", relacje([["rId1", "officeDocument", program === "Microsoft Excel" ? "xl/workbook.xml" : "word/document.xml"],
        ["rId2", PAKIET + "relationships/metadata/core-properties", "docProps/core.xml"], ["rId3", "extended-properties", "docProps/app.xml"]])]];
  }
  function niepuste(lista) { return lista.filter(Boolean); }

  // ---------- Word ----------
  var W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="' + OFFICE + '"';
  var KOLUMNY_WORD = [2150, 5238, 2250];   // termin, konkurs, notatki – razem 17 cm między marginesami A4
  // twarde spacje: „w”, „i”, „z” nie zostają na końcu wiersza, a liczba nie rozdziela się od miesiąca ani jednostki
  function lamanie(s) {
    return String(s == null ? "" : s).replace(/(^|[\s(„])([AaIiOoUuWwZz]) (?=\S)/g, "$1$2\u00a0").replace(/(\d) (?=mln|tys\.|EUR|USD|zł|dni|mies|stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|października|listopada|grudnia)/g, "$1\u00a0")
      .replace(/(mln|tys\.) (?=zł|EUR|USD)/g, "$1\u00a0");
  }
  function bieg(s, cechy) { return "<w:r>" + (cechy ? "<w:rPr>" + cechy + "</w:rPr>" : "") + '<w:t xml:space="preserve">' + x(lamanie(s)) + "</w:t></w:r>"; }
  function akapit(styl, tresc) { return "<w:p>" + (styl ? '<w:pPr><w:pStyle w:val="' + styl + '"/></w:pPr>' : "") + (tresc || "") + "</w:p>"; }
  function styl(id, nazwa, akapitu, znakow, naBazie) {
    return '<w:style w:type="paragraph" w:styleId="' + id + '"' + (/^(Title|Subtitle|Footer)$/.test(id) ? "" : ' w:customStyle="1"') + '><w:name w:val="' + nazwa + '"/><w:basedOn w:val="' + (naBazie || "Normal") + '"/><w:qFormat/>' +
      "<w:pPr>" + akapitu + "</w:pPr><w:rPr>" + znakow + "</w:rPr></w:style>";
  }
  function stylWorda() {
    var kroj = '<w:rFonts w:ascii="PT Sans" w:eastAsia="PT Sans" w:hAnsi="PT Sans" w:cs="PT Sans"/>';
    var rozmiar = function (n) { return '<w:sz w:val="' + n + '"/><w:szCs w:val="' + n + '"/>'; };
    var odstep = function (przed, po) { return '<w:spacing w:before="' + przed + '" w:after="' + po + '"/>'; };
    return XML + "<w:styles " + W + "><w:docDefaults><w:rPrDefault><w:rPr>" + kroj + '<w:color w:val="' + GRANAT + '"/>' + rozmiar(22) + '<w:lang w:val="pl-PL" w:eastAsia="pl-PL" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>' +
      '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="252" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>' +
      '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>' +
      '<w:style w:type="character" w:default="1" w:styleId="DefaultParagraphFont"><w:name w:val="Default Paragraph Font"/><w:uiPriority w:val="1"/><w:semiHidden/></w:style>' +
      '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>' +
      '<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:rPr><w:color w:val="' + LINK + '"/><w:u w:val="single"/></w:rPr></w:style>' +
      styl("Title", "Title", '<w:keepNext/>' + odstep(0, 40), "<w:b/><w:bCs/>" + rozmiar(40)) +
      styl("Subtitle", "Subtitle", odstep(0, 200), '<w:color w:val="' + GRANAT_1 + '"/>') +
      styl("Footer", "footer", '<w:tabs><w:tab w:val="right" w:pos="9638"/></w:tabs>', '<w:color w:val="' + GRANAT_1 + '"/>' + rozmiar(18)) +
      styl("Naglowek", "Nagłówek tabeli", "<w:keepNext/>", '<w:b/><w:bCs/><w:color w:val="FFFFFF"/>') +
      styl("Termin", "Termin", odstep(0, 20), "<w:b/><w:bCs/>") +
      styl("Konkurs", "Konkurs", odstep(0, 30), "<w:b/><w:bCs/>") +
      styl("Opis", "Opis konkursu", odstep(30, 30), rozmiar(21)) +
      styl("Drobny", "Drobny", odstep(0, 30), '<w:color w:val="' + GRANAT_1 + '"/>' + rozmiar(19)) +
      styl("Uwaga", "Uwaga", odstep(160, 0), '<w:color w:val="' + GRANAT_1 + '"/>' + rozmiar(20)) +
      "</w:styles>";
  }
  function komorka(szerokosc, tresc, naglowek) {
    return '<w:tc><w:tcPr><w:tcW w:w="' + szerokosc + '" w:type="dxa"/>' + (naglowek ? '<w:shd w:val="clear" w:color="auto" w:fill="' + GRANAT + '"/>' : "") + "</w:tcPr>" + tresc + "</w:tc>";
  }
  function word(zestaw) {
    var linki = [];
    var odnosnik = function (cel, tekst, cechy) {
      var a = adres(cel);
      if (!a) return bieg(tekst, cechy);
      linki.push(a);
      return '<w:hyperlink r:id="rLink' + linki.length + '" w:history="1"><w:r><w:rPr>' + (cechy || '<w:rStyle w:val="Hyperlink"/>') + '</w:rPr><w:t xml:space="preserve">' + x(cechy ? lamanie(tekst) : tekst) + "</w:t></w:r></w:hyperlink>";
    };
    var linia = function (gdzie) { return "<w:" + gdzie + ' w:val="single" w:sz="4" w:space="0" w:color="' + LINIA + '"/>'; };
    var wiersze = zestaw.konkursy.map(function (k) {
      var lewa = akapit("Termin", bieg(k.termin)) + (k.dopiski || []).map(function (d) { return akapit("Drobny", bieg(d)); }).join("") +
        (k.dalej || []).map(function (d) { return akapit("Drobny", bieg(d)); }).join("");
      var srodek = akapit("Konkurs", odnosnik(k.link, k.tytul, '<w:color w:val="' + GRANAT + '"/>')) +
        (k.oryginal ? akapit("Drobny", bieg(k.oryginal, '<w:i/><w:iCs/><w:lang w:val="en-GB"/>')) : "") +
        (k.opis ? akapit("Opis", bieg(k.opis)) : "") +
        akapit("Drobny", bieg(niepuste([k.instytucja, k.dlaKogo, k.partnerzy, k.limit, k.kwoty, k.stan, k.kod]).join(" · "))) +
        akapit("Drobny", odnosnik(k.link, k.link));
      return "<w:tr><w:trPr><w:cantSplit/></w:trPr>" + komorka(KOLUMNY_WORD[0], lewa) + komorka(KOLUMNY_WORD[1], srodek) + komorka(KOLUMNY_WORD[2], akapit("")) + "</w:tr>";
    });
    var dokument = XML + "<w:document " + W + "><w:body>" + akapit("Title", bieg(zestaw.tytul)) + akapit("Subtitle", bieg(zestaw.podtytul)) +
      '<w:tbl><w:tblPr><w:tblW w:w="9638" w:type="dxa"/><w:tblBorders>' + ["top", "left", "bottom", "right", "insideH", "insideV"].map(linia).join("") + '</w:tblBorders><w:tblLayout w:type="fixed"/>' +
      '<w:tblCellMar><w:top w:w="85" w:type="dxa"/><w:left w:w="113" w:type="dxa"/><w:bottom w:w="85" w:type="dxa"/><w:right w:w="113" w:type="dxa"/></w:tblCellMar><w:tblLook w:val="0020" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/></w:tblPr>' +
      "<w:tblGrid>" + KOLUMNY_WORD.map(function (s) { return '<w:gridCol w:w="' + s + '"/>'; }).join("") + "</w:tblGrid>" +
      "<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>" + ["Termin", "Konkurs", "Moje notatki"].map(function (n, i) { return komorka(KOLUMNY_WORD[i], akapit("Naglowek", bieg(n)), true); }).join("") + "</w:tr>" +
      wiersze.join("") + "</w:tbl>" +
      akapit("Uwaga", bieg(zestaw.uwaga + " Te same konkursy w radarze: ") + odnosnik(zestaw.adres, "otwórz listę") + bieg(".")) +
      '<w:sectPr><w:footerReference w:type="default" r:id="rStopka"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/><w:cols w:space="708"/></w:sectPr></w:body></w:document>';
    var pole = function (nazwa) { return '<w:fldSimple w:instr=" ' + nazwa + ' "><w:r><w:t>1</w:t></w:r></w:fldSimple>'; };
    var WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.";
    return zip([
      ["[Content_Types].xml", typy([["/word/document.xml", WORD + "document.main+xml"], ["/word/styles.xml", WORD + "styles+xml"], ["/word/settings.xml", WORD + "settings+xml"],
        ["/word/fontTable.xml", WORD + "fontTable+xml"], ["/word/footer1.xml", WORD + "footer+xml"]].concat(TYPY_WLASCIWOSCI))]
    ].concat(wlasciwosci(zestaw, "Microsoft Office Word"), [
      ["word/document.xml", dokument],
      ["word/_rels/document.xml.rels", relacje([["rStyle", "styles", "styles.xml"], ["rUstawienia", "settings", "settings.xml"], ["rKroje", "fontTable", "fontTable.xml"], ["rStopka", "footer", "footer1.xml"]]
        .concat(linki.map(function (a, i) { return ["rLink" + (i + 1), "hyperlink", a, true]; })))],
      ["word/styles.xml", stylWorda()],
      ["word/settings.xml", XML + "<w:settings " + W + '><w:zoom w:percent="100"/><w:defaultTabStop w:val="708"/><w:characterSpacingControl w:val="doNotCompress"/><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat><w:themeFontLang w:val="pl-PL"/><w:decimalSymbol w:val=","/><w:listSeparator w:val=";"/></w:settings>'],
      // bez kroju PT Sans na komputerze Word użyje Trebuchet MS
      ["word/fontTable.xml", XML + "<w:fonts " + W + '><w:font w:name="PT Sans"><w:altName w:val="Trebuchet MS"/><w:charset w:val="EE"/><w:family w:val="swiss"/><w:pitch w:val="variable"/></w:font></w:fonts>'],
      ["word/footer1.xml", XML + "<w:ftr " + W + ">" + akapit("Footer", bieg("Radar grantowy · Uniwersytet Śląski w Katowicach") + "<w:r><w:tab/></w:r>" + bieg("strona ") + pole("PAGE") + bieg(" z ") + pole("NUMPAGES")) + "</w:ftr>"]
    ]));
  }

  // ---------- Excel ----------
  var KOLUMNY_EXCEL = [   // nagłówek, szerokość, pole
    ["Termin", 14, "termin"], ["Godzina", 9, "godzina"], ["Konkurs", 56, "tytul"], ["Instytucja lub program", 24, "instytucja"], ["Dla kogo", 24, "dlaKogo"], ["Partnerzy", 18, "partnerzy"], ["Limit wniosków", 22, "limit"], ["Kwoty", 26, "kwoty"],
    ["Stan naboru", 20, "stan"], ["Kolejny etap", 22, "dalej"], ["Moje notatki", 32, null], ["Opis", 60, "opis"], ["Tytuł oryginalny", 40, "oryginal"], ["Kod tematu (UE)", 34, "kod"], ["Adres ogłoszenia", 44, "link"]];
  function litera(i) { return String.fromCharCode(65 + i); }
  function dzienExcela(iso) { var c = iso.split("-").map(Number); return Math.round((Date.UTC(c[0], c[1] - 1, c[2]) - Date.UTC(1899, 11, 30)) / 864e5); }
  function excel(zestaw) {
    var ARKUSZ = "Wybrane konkursy", linki = [], ostatnia = litera(KOLUMNY_EXCEL.length - 1), ile = zestaw.konkursy.length + 1, zakres = "A1:" + ostatnia + ile;
    var tekst = function (gdzie, s, wyglad) { return s ? '<c r="' + gdzie + '" s="' + wyglad + '" t="inlineStr"><is><t xml:space="preserve">' + x(s) + "</t></is></c>" : '<c r="' + gdzie + '" s="' + wyglad + '"/>'; };
    var wiersze = zestaw.konkursy.map(function (k, w) {
      return '<row r="' + (w + 2) + '">' + KOLUMNY_EXCEL.map(function (kol, i) {
        var gdzie = litera(i) + (w + 2);
        if (kol[2] === "termin" && k.data) return '<c r="' + gdzie + '" s="3"><v>' + dzienExcela(k.data) + "</v></c>";
        if (kol[2] === "tytul" || kol[2] === "link") {
          var a = adres(k.link);
          if (a) { linki.push([gdzie, a]); return tekst(gdzie, k[kol[2]], kol[2] === "tytul" ? 4 : 5); }
        }
        if (kol[2] === "stan") return tekst(gdzie, niepuste([k.stan, k.etap]).join(", etap: "), 2);
        if (kol[2] === "dalej") return tekst(gdzie, (k.dalej || []).join("; "), 2);
        return tekst(gdzie, kol[2] ? k[kol[2]] : "", kol[2] === "termin" ? 6 : 2);
      }).join("") + "</row>";
    });
    var arkusz = XML + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="' + OFFICE + '"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><dimension ref="' + zakres + '"/>' +
      '<sheetViews><sheetView tabSelected="1" workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="14.5"/>' +
      "<cols>" + KOLUMNY_EXCEL.map(function (k, i) { return '<col min="' + (i + 1) + '" max="' + (i + 1) + '" width="' + k[1] + '" customWidth="1"/>'; }).join("") + "</cols>" +
      '<sheetData><row r="1" ht="24" customHeight="1">' + KOLUMNY_EXCEL.map(function (k, i) { return tekst(litera(i) + "1", k[0], 1); }).join("") + "</row>" + wiersze.join("") + "</sheetData>" +
      '<autoFilter ref="' + zakres + '"/>' + (linki.length ? "<hyperlinks>" + linki.map(function (l, i) { return '<hyperlink ref="' + l[0] + '" r:id="rId' + (i + 1) + '"/>'; }).join("") + "</hyperlinks>" : "") +
      '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.6" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape" fitToHeight="0"/>' +
      "<headerFooter><oddFooter>&amp;L" + x(String(zestaw.podtytul).replace(/&/g, "&&")) + "&amp;R&amp;P z &amp;N</oddFooter></headerFooter></worksheet>";
    var kroj = function (cechy, kolor) { return "<font>" + cechy + '<sz val="10"/><color rgb="FF' + kolor + '"/><name val="Arial"/><family val="2"/></font>'; };
    var wyglad = function (format, krojNr, tlo, ramka, wyrownanie) {
      return '<xf numFmtId="' + format + '" fontId="' + krojNr + '" fillId="' + tlo + '" borderId="' + ramka + '" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment ' + wyrownanie + "/></xf>";
    };
    var GORA = 'vertical="top" wrapText="1"', GORA_LEWO = 'horizontal="left" vertical="top" wrapText="1"';
    var style = XML + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' +
      '<fonts count="4">' + kroj("", GRANAT) + kroj("<b/>", "FFFFFF") + kroj("<b/>", GRANAT) + kroj("<u/>", LINK) + "</fonts>" +
      '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF' + GRANAT + '"/><bgColor indexed="64"/></patternFill></fill></fills>' +
      '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left/><right/><top/><bottom style="thin"><color rgb="FF' + LINIA + '"/></bottom><diagonal/></border></borders>' +
      '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>' +
      '<cellXfs count="7"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>' + wyglad(0, 1, 2, 0, 'vertical="center" wrapText="1"') + wyglad(0, 0, 0, 1, GORA) + wyglad(14, 2, 0, 1, GORA_LEWO) +
      wyglad(0, 3, 0, 1, GORA) + wyglad(0, 3, 0, 1, GORA) + wyglad(0, 2, 0, 1, GORA_LEWO) + "</cellXfs>" +
      '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
    var EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.";
    return zip([
      ["[Content_Types].xml", typy([["/xl/workbook.xml", EXCEL + "sheet.main+xml"], ["/xl/worksheets/sheet1.xml", EXCEL + "worksheet+xml"], ["/xl/styles.xml", EXCEL + "styles+xml"]].concat(TYPY_WLASCIWOSCI))]
    ].concat(wlasciwosci(zestaw, "Microsoft Excel"), [
      ["xl/workbook.xml", XML + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="' + OFFICE + '"><sheets><sheet name="' + ARKUSZ + '" sheetId="1" r:id="rId1"/></sheets>' +
        '<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">\'' + ARKUSZ + "'!$A$1:$" + ostatnia + "$" + ile + '</definedName><definedName name="_xlnm.Print_Titles" localSheetId="0">\'' + ARKUSZ + "'!$1:$1</definedName></definedNames></workbook>"],
      ["xl/_rels/workbook.xml.rels", relacje([["rId1", "worksheet", "worksheets/sheet1.xml"], ["rId2", "styles", "styles.xml"]])],
      ["xl/worksheets/sheet1.xml", arkusz],
      ["xl/worksheets/_rels/sheet1.xml.rels", relacje(linki.map(function (l, i) { return ["rId" + (i + 1), "hyperlink", l[1], true]; }))],
      ["xl/styles.xml", style]
    ]));
  }

  cel.ZapisRadaru = {
    word: word, excel: excel,
    TYP_WORD: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    TYP_EXCEL: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
  };
})(typeof window !== "undefined" ? window : globalThis);
