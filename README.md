# Radar naborów UŚ

Automat, który codziennie pobiera z Portalu Funding & Tenders Komisji Europejskiej otwarte i zapowiedziane tematy konkursowe i zapisuje je w plikach JSON. Z tych danych korzystają strona z kalendarzem naborów i radar w narzędziu grantowym Uniwersytetu Śląskiego w Katowicach (prototyp Działu Nauki).

**W repozytorium są wyłącznie dane publiczne.** Nie umieszczamy tu żadnych danych osobowych pracowników UŚ – te zostają na koncie uczelni w Claude.

## Jak to działa

| Element | Co robi |
| --- | --- |
| `.github/workflows/radar.yml` | codziennie ok. 5:17 (albo ręcznie: Actions → Radar naborów → Run workflow) uruchamia testy i skrypt, a zmiany w danych zapisuje w repozytorium |
| `scripts/pobierz_nabory.py` | pyta wyszukiwarkę portalu o otwarte i zapowiedziane tematy, pobiera szczegóły każdego tematu i zapisuje je w `data/` |
| `docs/index.html` | strona z kalendarzem naborów (GitHub Pages z katalogu `docs/`) |
| `tests/` | testy bez dostępu do sieci, na zapisanym przykładzie tematu |

## Pliki z danymi

| Plik | Zawartość |
| --- | --- |
| `data/nabory.json` | lista tematów: kod, tytuł, program, obszar, status, otwarcie, terminy, budżet, liczba grantów, kwota na projekt, flagi (SSH, Widening, MSCA, ERC, FSTP, ryczałt), link do portalu |
| `data/szczegoly/<KOD>.json` | to samo oraz opis tematu, warunki, słowa kluczowe i tagi |
| `data/inne.json` | pozostałe wyniki wyszukiwarki, np. nabory finansowania kaskadowego |
| `data/meta.json` | data aktualizacji i liczby tematów |
| `data/ostatnie_uruchomienie.txt` | dziennik ostatniego uruchomienia |

## Uruchomienie lokalne

```
python3 -m venv .venv && .venv/bin/pip install requests
.venv/bin/python tests/test_pobierz_nabory.py
.venv/bin/python scripts/pobierz_nabory.py
```

## Dalej

- nabory krajowe (NCN, NAWA, FNP, NCBR) i fundacje,
- zgłoszenia „szukam partnera” oraz projekty i partnerzy z CORDIS,
- publikacje UŚ z OpenAlex (streszczenia, współautorzy).
