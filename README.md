# Radar naborów UŚ

Automat, który dwa razy dziennie pobiera z Portalu Funding & Tenders Komisji Europejskiej otwarte i zapowiedziane tematy konkursowe, dokłada do nich nabory krajowe (NCN, NCBR, NAWA i inne) i buduje z tego publiczny kalendarz naborów. Z tych danych korzysta też narzędzie grantowe Uniwersytetu Śląskiego w Katowicach (prototyp Działu Nauki).

**W repozytorium są wyłącznie dane publiczne.** Nie umieszczamy tu żadnych danych osobowych pracowników UŚ – te zostają w Claude i w folderze uczelni.

Kalendarz: **https://dawid-j-mat.github.io/radar-naborow-us/**

## Jak to działa

| Element | Co robi |
| --- | --- |
| `.github/workflows/radar.yml` | codziennie ok. 5:17 i 16:47 (albo ręcznie: Actions → Radar naborów → Run workflow, albo po zmianie naborów krajowych) uruchamia testy i oba skrypty, a zmiany zapisuje w repozytorium |
| `scripts/pobierz_nabory.py` | pyta wyszukiwarkę portalu KE o otwarte i zapowiedziane tematy, pobiera szczegóły każdego tematu i zapisuje je w `data/` |
| `scripts/kalendarz.py` | łączy tematy UE z naborami krajowymi z `data/krajowe.csv` i zapisuje stronę (`docs/nabory.json`, `docs/meta.json`) oraz kalendarze do subskrypcji (`docs/*.ics`) |
| `docs/index.html` | strona z kalendarzem naborów (GitHub Pages z katalogu `docs/`) |
| `tests/` | testy bez dostępu do sieci |

## Nabory krajowe – jak dopisać lub poprawić

Nabory krajowe nie mają wspólnego API, więc są w pliku `data/krajowe.csv` (jeden wiersz = jeden nabór). Plik można edytować w przeglądarce na GitHubie (ikona ołówka) albo w Excelu (zapis jako CSV UTF-8). Po zapisaniu zmian automat sam przebuduje kalendarz; błędny wiersz zostanie pominięty, a powód trafi do dziennika `data/ostatnie_uruchomienie.txt`.

| Kolumna | Co wpisać |
| --- | --- |
| `id` | stały, unikalny kod, np. `NCN-SONATA-22` |
| `instytucja` | `NCN`, `NCBR`, `NAWA`, `FNP`, `MNISW` lub `ABM` |
| `nazwa`, `opis` | nazwa naboru i jedno–dwa zdania: dla kogo i na co |
| `status` | `otwarty`, `zapowiedziany` albo `przewidywany` (termin orientacyjny, np. na podstawie rytmu z poprzednich lat) |
| `otwarcie` | data otwarcia naboru, `RRRR-MM-DD` (może być pusta) |
| `terminy` | data lub kilka dat rozdzielonych `\|`, np. `2027-01-11\|2027-06-16` |
| `etapy` | opcjonalnie nazwy etapów w tej samej kolejności co terminy, np. `wniosek wstępny\|wniosek pełny` |
| `godzina`, `budzet` | opcjonalnie, np. `14:00`, `200 mln zł` |
| `link` | adres ogłoszenia u źródła (https://) |
| `zrodlo`, `sprawdzono` | skąd pochodzi informacja i kiedy ją sprawdzono |

Nabory po terminie znikają z kalendarza same. Status `zapowiedziany` zmienia się na otwarty w dniu otwarcia.

## Kalendarze do subskrypcji (Outlook, Google, Apple)

| Adres | Zawartość |
| --- | --- |
| `https://dawid-j-mat.github.io/radar-naborow-us/kalendarz-najwazniejsze.ics` | nabory krajowe oraz ERC, MSCA i Widening |
| `https://dawid-j-mat.github.io/radar-naborow-us/kalendarz.ics` | wszystkie terminy; tematy UE jednego naboru z tym samym terminem jako jedno wydarzenie |

W Outlooku: „Dodaj kalendarz” → subskrypcja z internetu → wklejenie adresu. Kalendarz odświeża się sam.

## Pliki z danymi

| Plik | Zawartość |
| --- | --- |
| `data/nabory.json` | tematy UE: kod, tytuł, nabór, program, obszar, status, otwarcie, terminy, budżet, liczba grantów, kwota na projekt, flagi (SSH, Widening, MSCA, ERC, FSTP, ryczałt), link do portalu |
| `data/szczegoly/<KOD>.json` | to samo oraz opis tematu, warunki, słowa kluczowe i tagi |
| `data/krajowe.csv`, `data/krajowe.json` | nabory krajowe: plik do edycji i jego sprawdzona wersja |
| `data/inne.json` | pozostałe wyniki wyszukiwarki, np. nabory finansowania kaskadowego |
| `data/meta.json` | data aktualizacji i liczby tematów UE |
| `data/ostatnie_uruchomienie.txt` | dziennik ostatniego uruchomienia |
| `docs/nabory.json`, `docs/meta.json`, `docs/*.ics` | dane strony i kalendarze (tworzone automatycznie – nie edytować ręcznie) |

## Uruchomienie lokalne

```
python3 -m venv .venv && .venv/bin/pip install requests
.venv/bin/python tests/test_pobierz_nabory.py && .venv/bin/python tests/test_kalendarz.py
.venv/bin/python scripts/pobierz_nabory.py && .venv/bin/python scripts/kalendarz.py
```

## Dalej

- zgłoszenia „szukam partnera” oraz projekty i partnerzy z CORDIS,
- publikacje UŚ z OpenAlex (streszczenia, współautorzy),
- metody dopasowania (skille) do przeniesienia na konto uczelni.
