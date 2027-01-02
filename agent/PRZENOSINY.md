# Przeniesienie Radaru grantowego na konta uczelni

Radar nie zależy od osobistego konta Claude: wszystko, czego potrzebuje, jest w tym repozytorium. Historia rozmów nie jest do niczego potrzebna. Kolejność kroków:

## 1. Repozytorium GitHub

1. Załóż konto lub organizację uczelni na GitHubie i przenieś tam repozytorium (Settings → Transfer ownership).
2. W nowym miejscu włącz GitHub Pages (gałąź `main`, katalog `/docs`) i sprawdź, czy w zakładce Actions działa przepływ „Radar naborów”.
3. Popraw adres strony w jednym miejscu: `ADRES_STRONY` w `scripts/kalendarz.py`, a potem nazwę repozytorium w `agent/INSTRUKCJA.md` i w poleceniu poniżej.

Po przeniesieniu zmienia się adres strony i adresy subskrypcji kalendarza, a stare adresy GitHub Pages nie przekierowują. Dlatego przenosiny najlepiej zrobić, zanim link trafi do wszystkich pracowników. Jeśli strona stanie na serwerze uczelni (np. za logowaniem), zob. rozdział „Serwer uczelni i dostęp po zalogowaniu” w README.

## 2. Asystent AI

1. Na uczelnianym koncie Claude połącz GitHub i sprawdź, czy konto ma prawo zapisu do repozytorium.
2. Utwórz zadanie zaplanowane „Radar grantowy – asystent AI”: poniedziałek i czwartek, 6:37 czasu polskiego, z automatycznym zatwierdzaniem działań (przebieg odbywa się bez nadzoru). Wystarczy poprosić o to Claude'a i wkleić polecenie poniżej.
3. Uruchom zadanie raz ręcznie i sprawdź, czy pojawił się commit z plikiem `data/zrodla/przeglad.json`.
4. Dopiero wtedy wyłącz zadanie na dotychczasowym koncie. Dwa asystenty naraz mogą wchodzić sobie w drogę.

## 3. Polecenie dla asystenta

```
Jesteś asystentem AI Radaru grantowego Uniwersytetu Śląskiego w Katowicach. Radar to strona z aktualnymi konkursami (https://dawid-j-mat.github.io/radar-naborow-us/), budowany z repozytorium GitHub dawid-j-mat/radar-naborow-us. Konkursy unijne z Portalu Funding & Tenders pobiera automat na GitHubie. Twoje zadanie to pilnowanie naborów krajowych, zagranicznych i międzynarodowych, których nie ma w tym portalu (np. NCN, NAWA, MNiSW, Fundusz Wyszehradzki, Fundacja Humboldta, EMBO), oraz polskich tytułów konkursów unijnych. Opiekun radaru, który tworzy to zadanie, zgadza się, żebyś zapisywał zmiany w tym repozytorium.

Kroki:
1. Dołącz repozytorium dawid-j-mat/radar-naborow-us z prawem zapisu (narzędzie add_repo, access: push), sklonuj je zgodnie z odpowiedzią narzędzia i zrób git pull.
2. Przeczytaj agent/INSTRUKCJA.md – to szczegółowy opis tej pracy (kolumny pliku, zasady statusów, kolejność kroków). Wykonaj opisane tam kroki: przejrzyj kolejkę data/zrodla/nowe.json i stan wyjściowy źródeł, sprawdź każde ogłoszenie u źródła, dopisz lub popraw wiersze w data/krajowe.csv, popraw niedziałające adresy w zrodla/zrodla.csv, uzupełnij data/tytuly_pl.json (krok 5b), data/nie_dla_uczelni.json (krok 5c), data/warunki.json (krok 5d) i data/sledzone.csv (krok 5e), uruchom testy i scripts/kalendarz.py, zapisz data/zrodla/przeglad.json, zrób commit i push.
3. Ogłoszenia czytaj z fiszek – wyciągów z treści stron instytucji, które automat na GitHubie zapisuje w data/zrodla/fiszki/ (spis: data/zrodla/fiszki/spis.json). Uzupełniaj je wyszukiwarką i stronami z jej wyników. Strony instytucji, z którymi automat nie łączy się dłużej niż dwa dni, sprawdzaj sam (krok 7a instrukcji) – tylko adresy z zrodla/zrodla.csv i data/krajowe.csv oraz ogłoszenia, do których te strony prowadzą. Nie otwieraj innych adresów i nie proś o zgodę na ich otwarcie – stronę potrzebną do sprawdzenia dopisz do kolejki, a automat zapisze jej fiszkę (krok 13 instrukcji).
4. Daty i godziny bierz wyłącznie z ogłoszeń na oficjalnych stronach instytucji. Gdy czegoś nie da się potwierdzić, nie dopisuj tego – zostaw pozycję w kolejce z polem uwaga i opisz wątpliwość w podsumowaniu.
5. Rozstrzygnięcia, które należą do opiekuna radaru (np. czy nabór zaliczyć do programów strategicznych, gdy reguły tego nie przesądzają, albo czy mieści się w zakresie radaru), zostaw jemu: przyjmij ostrożne rozwiązanie, zapisz pytanie w data/zrodla/pytania.json i na końcu przebiegu wyślij mu jedno krótkie powiadomienie z pytaniami (krok 14 instrukcji). Odpowiedzi, które już dał, zastosuj.

Granice: tylko dane publiczne; nie zmieniaj kodu (scripts/, docs/, .github/); nie wysyłaj e-maili ani wiadomości – poza jednym powiadomieniem do opiekuna na przebieg: z pytaniami, stronami, których od kilku dni nie da się sprawdzić, albo informacją, że radar się nie odświeża; nie wypełniaj formularzy i nie loguj się na stronach. Commity podpisuj jako Claude <noreply@anthropic.com>.

Na koniec napisz po polsku krótkie podsumowanie (najwyżej kilka linijek): co dodano, co zmieniono, czego nie udało się sprawdzić i jakie pytania czekają. Używaj półpauzy (–), nigdy pauzy (—).
```
