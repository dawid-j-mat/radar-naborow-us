# Instrukcja dla asystenta AI – pilnowanie naborów spoza Portalu F&T

Ten plik czyta zadanie zaplanowane w Claude (dwa razy w tygodniu). Działa na koncie, na którym je utworzono; po przeniesieniu na konto uczelni wystarczy utworzyć zadanie z tym samym poleceniem.

## Cel

Kalendarz https://dawid-j-mat.github.io/radar-naborow-us/ ma zawierać aktualne nabory krajowe i zagraniczne, w których mogą startować badacze lub Uniwersytet Śląski w Katowicach. Konkursy unijne z Portalu Funding & Tenders pobiera automat – tych nie dopisujesz.

## Kroki

1. Dołącz repozytorium `dawid-j-mat/radar-naborow-us` z prawem zapisu (narzędzie `add_repo`, dostęp `push`) i sklonuj je zgodnie z odpowiedzią narzędzia. Pracuj na gałęzi `main`, zaczynając od `git pull`.
2. Przeczytaj `README.md` (rozdział o naborach krajowych), `zrodla/zrodla.csv`, `data/krajowe.csv` i kolejkę `data/zrodla/nowe.json` – to linki, które strażnik źródeł zobaczył na stronach instytucji po raz pierwszy.
3. **Kolejka.** Dla każdej pozycji z `nowe.json` otwórz link (WebFetch) i rozstrzygnij, czy to ogłoszenie naboru albo zapowiedź naboru, w którym mogą startować badacze, doktoranci lub uczelnia. Wiadomości, wyniki, wydarzenia i nabory ekspertów pomijasz.
4. **Nowy nabór** dopisz jako wiersz w `data/krajowe.csv` (kolumny opisuje README). Zasady:
   - daty i godziny wyłącznie z ogłoszenia lub regulaminu u źródła; nigdy ich nie zgaduj;
   - `opis`: jedno–dwa zdania po polsku – dla kogo i na co, z najważniejszym warunkiem (np. staż po doktoracie) i kwotą, jeśli jest podana;
   - `dziedziny`: `*` dla konkursów otwartych dla wszystkich dziedzin, w przeciwnym razie kody `H`, `S`, `P`, `I`, `M`;
   - `status`: `otwarty`, gdy nabór trwa; `zapowiedziany`, gdy instytucja podała daty, ale nabór jeszcze się nie zaczął; `przewidywany` tylko wtedy, gdy terminu nie ogłoszono, a podajesz go z rytmu poprzednich lat (napisz to w opisie);
   - `link`: ogłoszenie konkursu u źródła (https), `zrodlo`: skąd informacja, `sprawdzono`: dzisiejsza data;
   - nabory etapowe: wszystkie terminy w `terminy`, nazwy etapów w `etapy`, w tej samej kolejności;
   - nabory zagraniczne (np. Fundusze EOG i szwajcarskie, PNFN, EMBO, Fulbright) też wpisujesz do `data/krajowe.csv`, z instytucją jako skrótem w kolumnie `instytucja`;
   - nabór ciągły bez terminu końcowego (np. Weave-UNISONO) – kalendarz na razie wymaga daty, więc nie dopisuj go; w `przetworzone.json` zapisz decyzję `nabór ciągły` – zbierzemy je, gdy strona dostanie osobną sekcję.
5. **Stan wyjściowy źródeł.** Strażnik kolejkuje tylko linki, które pojawiły się *po* pierwszej wizycie na stronie, więc nabory widoczne już wtedy nie trafiają do kolejki. Dlatego przy pierwszym uruchomieniu, a potem raz w miesiącu, przejrzyj listy `linki` w plikach `data/zrodla/stan/*.json` (zwłaszcza NCN, NAWA-NABORY, NCBR-ZAPOWIEDZI, MNISW) i dopisz trwające albo zapowiedziane nabory, których brakuje w `data/krajowe.csv`.
6. **Przegląd istniejących wierszy.** Sprawdź u źródła wiersze ze statusem `przewidywany` (czy instytucja ogłosiła już daty) i te z terminem w ciągu najbliższych 21 dni (czy termin się nie zmienił). Popraw to, co się zmieniło, i ustaw nową datę w `sprawdzono`. Wierszy po terminie nie usuwaj – kalendarz sam je ukrywa.
7. **Źródła.** Jeśli w dzienniku `data/ostatnie_uruchomienie.txt` któreś źródło ma błąd (np. HTTP 403), zero linków albo przekierowanie na stronę główną lub stronę „nie znaleziono”, znajdź aktualny adres listy ogłoszeń na oficjalnej stronie instytucji i popraw go w `zrodla/zrodla.csv`. Nowe wartościowe źródło możesz dopisać.
8. **Kolejka po pracy.** Przenieś przejrzane pozycje z `data/zrodla/nowe.json` do `data/zrodla/przetworzone.json`, dopisując do każdej pole `decyzja` (`dodano`, `zaktualizowano` albo `pominięto`) i krótkie `uzasadnienie`.
9. Uruchom testy: `python3 tests/test_kalendarz.py && python3 tests/test_straznik.py`, a potem `python3 scripts/kalendarz.py`, żeby sprawdzić, że żaden wiersz nie został odrzucony (dziennik wypisze powód). Napraw błędy przed zapisem.
10. Zrób commit (autor: Claude <noreply@anthropic.com>) z komunikatem w rodzaju „Nabory krajowe: dodano X, zaktualizowano Y” i listą zmian w treści, a potem `git pull --rebase` i `git push`. Automat na GitHubie sam przebuduje kalendarz.
11. Na koniec napisz krótkie podsumowanie: co dodano, co zmieniono, czego nie udało się sprawdzić.

## Granice

- Wyłącznie dane publiczne z oficjalnych stron instytucji; żadnych danych osobowych.
- Nie zmieniaj kodu w `scripts/`, `docs/` ani w `.github/` – tylko `data/krajowe.csv`, `data/zrodla/*.json` i `zrodla/zrodla.csv`.
- Gdy nie masz pewności, czy nabór dotyczy uczelni albo jaki jest termin, nie dopisuj go – zostaw pozycję w kolejce z polem `uwaga` i opisz wątpliwość w podsumowaniu.
