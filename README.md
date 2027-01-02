# Radar grantowy UŚ

Automat, który dwa razy dziennie pobiera z Portalu Funding & Tenders Komisji Europejskiej otwarte i zapowiedziane tematy konkursowe, dokłada do nich nabory krajowe (NCN, NCBR, NAWA i inne) i buduje z tego stronę z aktualnymi konkursami dla badaczy i jednostek uczelni. Z tych danych korzysta też narzędzie grantowe Uniwersytetu Śląskiego w Katowicach (prototyp).

**W repozytorium są wyłącznie dane publiczne.** Nie umieszczamy tu żadnych danych osobowych pracowników UŚ – te zostają w Claude i w folderze uczelni.

Strona: **https://dawid-j-mat.github.io/radar-naborow-us/**

## Jak to działa

| Element | Co robi |
| --- | --- |
| `.github/workflows/radar.yml` | codziennie ok. 5:17 i 16:47 (albo ręcznie: Actions → Radar naborów → Run workflow, albo po zmianie naborów krajowych) uruchamia testy i oba skrypty, a zmiany zapisuje w repozytorium; gdy Portal F&T nie odpowiada, zostają ostatnie dane UE, a przebieg kończy się błędem (i mailem od GitHuba) dopiero, gdy są starsze niż 48 godzin |
| `scripts/pobierz_nabory.py` | pyta wyszukiwarkę portalu KE o otwarte i zapowiedziane tematy, pobiera szczegóły każdego tematu i zapisuje je w `data/` |
| `scripts/dokumenty_naborow.py` | uruchamiany przez poprzedni skrypt: czyta dokumenty naborów UE (PDF, „Call document”) i zapisuje z nich zasady składu konsorcjum i liczby wniosków |
| `scripts/straznik_zrodel.py` | codziennie sprawdza strony instytucji z `zrodla/zrodla.csv` i odkłada nowe ogłoszenia do sprawdzenia; serwer, z którym nie ma połączenia, pomija do następnego przebiegu |
| `agent/INSTRUKCJA.md` | instrukcja dla asystenta AI, który dopisuje nabory krajowe i zagraniczne |
| `scripts/kalendarz.py` | łączy tematy UE z naborami krajowymi z `data/krajowe.csv` i zapisuje stronę (`docs/nabory.json`, `docs/meta.json`) oraz kalendarze do subskrypcji (`docs/*.ics`) |
| `docs/index.html`, `docs/zapis.js` | strona z konkursami (GitHub Pages z katalogu `docs/`) i zapis wybranych konkursów do Worda i Excela – pliki powstają w przeglądarce |
| `tests/` | testy bez dostępu do sieci; `tests/sprawdz_dane.py` to kontrola danych przed zapisem (niczego nie blokuje, wypisuje uwagi) |

## Nabory krajowe i zagraniczne – jak trafiają na radar

Instytucje krajowe nie mają wspólnego API, więc działa to w trzech krokach:

1. **Strażnik źródeł** (`scripts/straznik_zrodel.py`, codziennie w automacie) odwiedza strony z `zrodla/zrodla.csv` – NCN, NCBR, NAWA, FNP, ministerstwo, Fundusz Wyszehradzki, COST, EMBO i inne – i każdy nowy link (np. ogłoszenie naboru, także pod nową nazwą programu) dopisuje do kolejki `data/zrodla/nowe.json`. Dla każdej pozycji kolejki i dla wierszy do sprawdzenia (przewidywanych albo z terminem w ciągu 30 dni) zapisuje też **fiszkę** – wyciąg z treści strony ogłoszenia: początek tekstu, zdania z datami, kwotami i warunkami, to samo z dołączonego PDF-u ogłoszenia lub regulaminu, zdania o limicie wniosków i o partnerach oraz listę odnośników (`data/zrodla/fiszki/`, spis w `spis.json`). Pobiera tylko strony instytucji – adresy z list źródeł, z `data/krajowe.csv` i odnośniki z fiszek tych stron – a fiszki przejrzanych pozycji sam usuwa.
2. **Asystent AI** (zadanie zaplanowane w Claude, dwa razy w tygodniu, według `agent/INSTRUKCJA.md`) przegląda kolejkę, czyta ogłoszenia z fiszek, dopisuje lub poprawia nabory w `data/krajowe.csv` i weryfikuje terminy orientacyjne. Dzięki fiszkom nie musi sam otwierać stron, których nie ma jeszcze w wyszukiwarce – w przebiegu bez nadzoru wymagałoby to zgody, której nikt nie udzieli.
3. **Automat** składa z tego kalendarz. Błędny wiersz pomija, a powód zapisuje w dzienniku `data/ostatnie_uruchomienie.txt`.

Plik `data/krajowe.csv` można też poprawić ręcznie – w przeglądarce na GitHubie (ikona ołówka) albo w Excelu (zapis jako CSV UTF-8).

| Kolumna | Co wpisać |
| --- | --- |
| `id` | stały, unikalny kod, np. `NCN-SONATA-22` |
| `instytucja` | skrót, np. `NCN`, `NAWA`, `FRSE`, `THYSSEN` – pełne nazwy są w `scripts/kalendarz.py` (`INSTYTUCJE`); tam też zapisano, które instytucje strona pokazuje jako zagraniczne, a które jako unijne (`FRSE`, `EIT`, `KASKADOWE`, `HORIZON`) |
| `nazwa`, `opis` | nazwa naboru i jedno–dwa zdania: dla kogo i na co |
| `dziedziny` | `*` (konkurs dla wszystkich dziedzin) albo kody rozdzielone `\|`: `H` humanistyczne i teologiczne, `S` społeczne, `P` ścisłe i przyrodnicze, `I` inżynieryjno-techniczne, `M` medyczne i o zdrowiu, `A` sztuki |
| `dla_kogo` | kto może złożyć wniosek albo być kierownikiem, kody rozdzielone `\|`: `D` doktoranci, `M` młodzi badacze (limit lat po doktoracie), `B` doświadczeni badacze, `K` zespół w konsorcjum, `U` uczelnia, wydział lub instytut |
| `status` | `otwarty`, `zapowiedziany`, `przewidywany` (termin orientacyjny, np. na podstawie rytmu z poprzednich lat), `oczekiwany` (instytucja zapowiedziała nabór, ale bez żadnej daty – `otwarcie` i `terminy` puste) albo `ciągły` (wnioski na bieżąco; w `terminy` koniec naboru lub rundy, a gdy go nie ma – samo `otwarcie`; bez obu dat tylko nabory „w dowolnym terminie”) |
| `otwarcie` | data otwarcia naboru, `RRRR-MM-DD` (może być pusta) |
| `terminy` | data lub kilka dat rozdzielonych `\|`, np. `2027-01-11\|2027-06-16` |
| `etapy` | opcjonalnie nazwy etapów w tej samej kolejności co terminy, np. `wniosek wstępny\|wniosek pełny` |
| `godzina`, `budzet` | opcjonalnie, np. `14:00`, `200 mln zł` |
| `link` | adres ogłoszenia u źródła (https://) |
| `zrodlo`, `sprawdzono` | skąd pochodzi informacja i kiedy ją sprawdzono |
| `ogloszono` | data opublikowania ogłoszenia (opcjonalnie) – dzięki niej nabór dopisany później nie udaje „nowości” |
| `partnerstwo` | nazwa partnerstwa europejskiego Horyzontu Europa, które prowadzi nabór (np. ERA4Health, THCS); puste dla pozostałych – takie nabory są strategiczne (ustalenie z 17.12.2026) |
| `partnerzy` | czy potrzebny jest partner: `tak`, `nie` albo `mozna` (nie jest wymagany, ale można go mieć); puste, gdy warunków jeszcze nie ogłoszono |
| `limit`, `limit_opis` | ile wniosków może złożyć cała uczelnia (`uczelnia:2`) albo jeden wydział lub instytut (`jednostka:1`); samo `uczelnia` – ograniczenie inne niż liczba wniosków; opis to jedno lub dwa zdania z zasadą z regulaminu |
| `szukaj` | słowa do wyszukiwarki, których nie ma w nazwie ani opisie, np. `EEA Norway Grants` |

Nabory po terminie znikają z kalendarza same. Status `zapowiedziany` zmienia się na otwarty w dniu otwarcia.

## Kalendarz na stronie i w kalendarzach osobistych

- **Dziedziny.** Tematy UE dostają dziedziny z reguł (program, klaster, oznaczenie SSH – `dziedziny_ue` w `scripts/kalendarz.py`); konkursy otwarte dla wszystkich (ERC, MSCA, NCN) pokazują się przy każdej dziedzinie. Przypisanie jest orientacyjne.
- **Dla kogo.** Nabory z `data/krajowe.csv` mają kolumnę `dla_kogo`, a tematy UE dostają ją z reguł według rodzaju działania (`dla_kogo_ue`).
- **Partnerzy.** Filtr „Partnerzy” korzysta z kolumny `partnerzy`, a w tematach UE z zasad ogólnych danego rodzaju działania (`partnerzy_ue`) i z reguł w `data/warunki.json`. Konkursu, o którym tego jeszcze nie wiadomo, filtr nie ukrywa.
- **Limity wniosków.** Granatowe oznaczenie „limit na uczelnię” albo „limit na jednostkę” pochodzi z kolumn `limit` i `limit_opis`, a w tematach UE z `data/warunki.json`. Zdanie o tym, komu dać znać na UŚ, jest w jednym miejscu: `LIMIT` w `docs/index.html` (do doprecyzowania po ustaleniu ścieżki z prorektor ds. nauki). Limit na jednego badacza (NCN od 2027 r.) jest w części `osoba` pliku `data/warunki.json`.
- **Kogo śledzimy.** Gdy ktoś szuka instytucji albo programu bez naboru, strona mówi, że go śledzimy i co o nim wiadomo. Lista powstaje z `zrodla/zrodla.csv`, `data/sledzone.csv` i naborów z `data/krajowe.csv`, które skończyły się w ostatnim roku.
- **Konkursy ERC przed publikacją w portalu.** Daty z programu prac ERC są w `data/krajowe.csv` z instytucją `HORIZON` i kodem takim jak w portalu; gdy portal opublikuje konkurs, wiersz jest pomijany.
- **Polskie tytuły.** Tematy UE mają na stronie polski tytuł (tłumaczenie robocze) i pod nim oryginalny. Nazwy własne programów i konkursów, np. ERC Consolidator Grant, zostają po angielsku z krótkim wyjaśnieniem w nawiasie (`"nazwa": true`), a pole `szukaj` zawiera polskie słowa, po których też mają się znaleźć. Źródłem jest `data/tytuly_pl.json`; gdy Komisja zmieni tytuł, strona pokaże oryginał, a temat trafi do `data/tytuly_do_tlumaczenia.json`.
- **Duże nabory.** Co najmniej 4 tematy jednego naboru UE z tym samym terminem strona zwija w jedną pozycję z polską nazwą naboru; przy wyszukiwaniu hasłem pokazuje tematy osobno.
- **Pominięte.** Tematy odwołane nie trafiają na stronę. Konkursy, w których uczelnia zwykle nie może być wnioskodawcą (np. dla firm, producentów filmów, państw – `NIE_DLA_UCZELNI` w `scripts/kalendarz.py`, a pojedyncze tematy z powodem w `data/nie_dla_uczelni.json`), są domyślnie ukryte; pokazuje je opcja w „Więcej filtrów”. Naborów, w których wniosek składa tylko partner zagraniczny, radar nie obejmuje.
- **Nowości.** `data/historia.json` zapamiętuje, kiedy konkurs pojawił się na radarze; przez 7 dni ma znacznik „nowość”.
- **Wybrane.** Gwiazdka zapisuje konkurs w pamięci przeglądarki. Okno „Zapisz lub wyślij” robi z wybranych dokument Word, tabelę Excel, PDF lub wydruk, plik .ics do kalendarza, listę do wklejenia albo link `?wybrane=KOD1,KOD2`. Gdy wybrany konkurs się skończy, zakładka „Wybrane” powie, co zniknęło.
- **Linki do widoków.** Filtry zapisują się w adresie strony (np. `?dziedzina=H&konkursy=krajowe`), więc widok można wysłać.
- **Programy strategiczne.** Zakładka „Strategiczne” pokazuje konkursy z wykazu programów wpisujących się w strategię Uczelni – załącznik nr 11 do zarządzenia nr 113 Rektora UŚ z 14 lipca 2025 r.: ERC, II i III filar Horyzontu Europa (klastry, misje, wspólne przedsięwzięcia, EIC, ekosystemy innowacji) oraz programy FNP Międzynarodowe Agendy Badawcze i TEAM-NET. Wykaz zapisany jako reguły jest w `data/programy_strategiczne.json` – po zmianie zarządzenia wystarczy poprawić ten plik. Filar tematu UE automat odczytuje z opisu programu w Portalu F&T (`obszary` w `data/szczegoly/`); nabory FNP rozpoznaje po nazwie.
- **Subskrypcja.** `https://dawid-j-mat.github.io/radar-naborow-us/kalendarz-strategiczne.ics` – konkursy z programów strategicznych; kalendarz odświeża się sam (Outlook, Google, Apple). Dawny adres `kalendarz-najwazniejsze.ics` działa dalej i pokazuje to samo. Plik `kalendarz.ics` ze wszystkimi terminami powstaje nadal, ale nie jest pokazywany na stronie.

## Pliki z danymi

| Plik | Zawartość |
| --- | --- |
| `data/nabory.json` | tematy UE: kod, tytuł, nabór, program, obszar, status, otwarcie, terminy, budżet, liczba grantów, kwota na projekt, flagi (SSH, Widening, MSCA, ERC, FSTP, ryczałt), link do portalu |
| `data/szczegoly/<KOD>.json` | to samo oraz opis tematu, warunki, słowa kluczowe i tagi |
| `data/krajowe.csv`, `data/krajowe.json` | nabory krajowe: plik do edycji i jego sprawdzona wersja |
| `data/programy_strategiczne.json` | wykaz programów strategicznych Uczelni (zał. nr 11 do zarządzenia nr 113 Rektora UŚ) zapisany jako reguły dla zakładki „Strategiczne” |
| `data/kaskadowe.json`, `data/zrodla/kaskadowe_przejrzane.json` | trwające nabory kaskadowe (małe granty z projektów UE i EIT) i decyzje, które z nich trafiły na radar |
| `data/tytuly_pl.json`, `data/tytuly_do_tlumaczenia.json` | polskie tytuły tematów UE, nazwy naborów i obszarów oraz lista tematów, którym brakuje tłumaczenia |
| `data/nie_dla_uczelni.json` | tematy UE, w których uczelnia nie może złożyć wniosku, z powodem – strona je ukrywa |
| `data/warunki.json`, `data/warunki_do_sprawdzenia.json` | reguły dla tematów UE (czy potrzebny jest partner, ile wniosków może złożyć uczelnia), limity na jednego badacza i lista tematów do rozstrzygnięcia |
| `data/dokumenty_ue.json` | wyciągi z dokumentów naborów UE: skład konsorcjum i zasada składania kilku wniosków (tworzone automatycznie) |
| `data/sledzone.csv` | programy, których szukają badacze, z informacją, co się z nimi teraz dzieje (lista „Kogo śledzimy”) |
| `data/inne.json` | pozostałe wyniki wyszukiwarki |
| `data/meta.json` | data aktualizacji i liczby tematów UE |
| `data/ostatnie_uruchomienie.txt` | dziennik ostatniego uruchomienia |
| `zrodla/zrodla.csv` | rejestr oficjalnych źródeł spoza Portalu F&T (adres listy ogłoszeń i co na niej śledzić) |
| `data/zrodla/stan/*.json`, `data/zrodla/nowe.json`, `data/zrodla/przetworzone.json` | ostatni stan każdej strony, kolejka nowych ogłoszeń do sprawdzenia i decyzje asystenta |
| `data/zrodla/fiszki/*.md`, `data/zrodla/fiszki/spis.json` | fiszki – wyciągi z ogłoszeń dla asystenta (tworzone i usuwane automatycznie) |
| `data/zrodla/pytania.json` | pytania asystenta do właściciela narzędzia (np. czy nabór jest strategiczny) i odpowiedzi, które stosuje w kolejnych przeglądach |
| `data/historia.json` | data pierwszego pojawienia się każdego konkursu na radarze |
| `docs/nabory.json`, `docs/meta.json`, `docs/*.ics` | dane strony i kalendarze (tworzone automatycznie – nie edytować ręcznie) |
| `docs/czcionki/` | krój PT Sans (licencja OFL) – strona nie łączy się z serwerami Google |
| `docs/logo-us-poziome-biale.png` | oficjalne logo UŚ (wersja pozioma, biała – na granatowe tło), zgodnie z SIW UŚ |

## Przeniesienie na konta uczelni

Przeniesienie repozytorium i asystenta AI na konta uczelni, krok po kroku, opisuje `agent/PRZENOSINY.md` (razem z treścią polecenia dla asystenta).

## Serwer uczelni i dostęp po zalogowaniu

Strona to katalog `docs/`: zwykłe pliki (HTML, JS, JSON, ICS, czcionki, logo), bez bazy danych, bez plików cookie i bez danych osobowych. Wystarczy go kopiować na serwer po każdym przebiegu automatu; wszystkie adresy w środku są względne. Adres strony wpisany jest w jednym miejscu: `ADRES_STRONY` w `scripts/kalendarz.py`.

Samo logowanie na serwerze uczelni nie zamyka dostępu, dopóki działa publiczna strona na GitHubie i publiczne jest to repozytorium. Kolejność ma znaczenie:

1. Postaw kopię `docs/` na serwerze uczelni za logowaniem i ustaw jej odświeżanie (dwa razy dziennie, po przebiegach automatu).
2. Zmień repozytorium na prywatne (Settings → General → Change repository visibility), a serwerowi uczelni daj klucz tylko do odczytu (deploy key). W darmowym planie GitHuba prywatne repozytorium nie może mieć GitHub Pages, więc publiczna strona zniknie wtedy sama; w planie płatnym trzeba ją wyłączyć w Settings → Pages.
3. Automat działa dalej: darmowy plan daje prywatnym repozytoriom 2000 minut miesięcznie, a radar zużywa kilkaset.
4. Kalendarz strategiczny do subskrypcji nie zadziała za logowaniem – Outlook i Google pobierają go same i nie potrafią się zalogować. Można zostawić publicznie same pliki `kalendarz-*.ics` albo usunąć ten sposób z instrukcji na stronie. Pobieranie terminów do kalendarza z okna „Zapisz lub wyślij” działa bez zmian.

Do tego czasu strona prosi wyszukiwarki, żeby jej nie pokazywały (`noindex` w `docs/index.html`).

## Uruchomienie lokalne

```
python3 -m venv .venv && .venv/bin/pip install requests pypdf
.venv/bin/python tests/test_pobierz_nabory.py && .venv/bin/python tests/test_kalendarz.py && .venv/bin/python tests/test_straznik.py
.venv/bin/python tests/test_zapis.py      # zapis wybranych do Worda i Excela (potrzebuje programu node)
.venv/bin/python scripts/pobierz_nabory.py && .venv/bin/python scripts/kalendarz.py
```

## Dalej

- zgłoszenia „szukam partnera” oraz projekty i partnerzy z CORDIS,
- publikacje UŚ z OpenAlex (streszczenia, współautorzy),
- metody dopasowania (skille) do przeniesienia na konto uczelni.
