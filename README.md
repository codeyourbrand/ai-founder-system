# AI Founder System

System AI dla founderów e-commerce, instalowany w Twoim Claude.

Podajesz adres sklepu, a system buduje folder Twojej firmy: profil, ofertę, klientów i liczby. Potem pomaga Ci pisać strategię, codziennie podejmować decyzje i wykonywać konkretne zadania w 5 obszarach firmy: **Produkt, Marketing, Zespół, Analityka, Finanse**. Pracuje na Twoich prawdziwych danych ze sklepu i reklam.

> System działa na Twojej subskrypcji Claude. Dane Twojego sklepu zostają na Twoim komputerze i w Twoim koncie Claude.

---

## Czego potrzebujesz

- **Claude Pro** (minimum) albo **Claude Max** (rekomendowany przy codziennej pracy z danymi)
- Aplikacji **Claude Desktop** na macOS albo Windows
- Darmowego konta **GitHub** z dostępem do tego repozytorium (zaproszenie dostajesz po zakupie)

## Instalacja

1. Otwórz Claude Desktop i przejdź do zakładki **Code**.
2. Wklej zdanie z wiadomości powitalnej. Claude przeprowadzi Cię przez instalację krok po kroku.
3. Gdy instalacja się skończy, wpisz:

```
/founder:start
```

i podaj adres swojego sklepu.

Przy pierwszym użyciu wiedzy Oskara Claude poprosi Cię o zalogowanie się do AI Founder System (tym samym mailem, którym kupiłeś). Robisz to raz. Jeśli Claude napisze, że nie ma połączenia z wiedzą, wpisz `/mcp`, wybierz `plugin:founder:aif` i zaloguj się.

Szczegóły i wideo krok po kroku znajdziesz w module **0 · Start** w programie.

## Co potrafi

| Komenda | Co robi |
|---|---|
| `/founder:start` | Buduje Pamięć firmy na podstawie strony sklepu i krótkiego wywiadu. Podpina sklep i reklamy i proponuje pierwszych agentów: Strategia i Marketing. Ustawić agenta to założyć w Claude nowy Projekt i wkleić gotową instrukcję. |
| `/founder:strategy` | **Architekt Strategii**: wywiad i spisana strategia sklepu z priorytetami na tydzień. |
| `/founder:dashboard` | Dashboard foundera: sprzedaż, ruch, reklamy, produkty i marża oraz 3 rzeczy do zrobienia w tym tygodniu. |
| `/founder:connect` | Podpięcie sklepu (Shoper, Shopify), Meta Ads, Google Ads i GA4. |
| `/founder:help` | Coś nie działa? Diagnoza i naprawa, albo gotowy opis problemu dla społeczności. |
| `/founder:update` | Sprawdza i instaluje nową wersję systemu. |

Do tego **Cofounder AI**: każda rozmowa w folderze firmy zaczyna się od kontekstu Twojej firmy, czyli celów, priorytetów i ostatnich decyzji.

Gdy pytasz o ceny, reklamy, produkt, zespół czy finanse, Claude najpierw sięga do wiedzy i playbooków Oskara i mówi, z którego korzysta („Biorę playbook: …”). Wiedza jest na serwerze AI Founder System, nie w tym repozytorium, więc zawsze masz jej aktualną wersję.

Nie musisz pamiętać komend. Możesz po prostu napisać, czego potrzebujesz, np. „zrób mi audyt kampanii na Meta”, a Claude sam dobierze właściwe narzędzie.

## Pamięć firmy

`/founder:start` tworzy folder `AI Founder/<Twoja firma>` w Twoim katalogu domowym. To Pamięć firmy: Twoje dokumenty, po polsku. Możesz ją też trzymać na Google Drive, wtedy Claude zapisuje w tamtym folderze.

```
AI Founder/Twoja firma/
├── 00 Zacznij tutaj.md  mapa: co gdzie jest, zasady zapisu, agenci
├── CLAUDE.md            kontekst firmy, który Claude czyta na początku każdej rozmowy
├── firma/               profil, oferta, klienci, liczby
├── strategia/           strategia i priorytety
├── decyzje.md           log decyzji
├── dziennik/            co zrobili agenci i gdzie są wyniki
├── historia-zmian.md    każda zmiana w sklepie lub reklamach, którą zatwierdziłeś
├── analityka/           dashboardy, raporty i przeglądy tygodnia
└── produkt/ marketing/ zespol/ finanse/
```

Aktualizacje systemu **nigdy nie nadpisują** Twoich plików. `/founder:update` dodaje tylko to, czego brakuje.

## Bezpieczeństwo

- **Zmiany tylko za Twoją zgodą.** Zanim Claude zmieni coś w sklepie albo w reklamach, pokazuje podgląd przed i po i czeka na Twoje „TAK”. Każda zmiana trafia do `historia-zmian.md`.
- **Klucze poza zasięgiem.** Dane dostępowe do sklepu i reklam leżą w osobnym pliku na Twoim komputerze. Claude nie ma prawa go czytać.
- **Liczby zamiast danych osobowych.** System domyślnie pracuje na danych zbiorczych (sprzedaż, produkty, kanały), a nie na danych Twoich klientów.

## Aktualizacje

Nowe use case'y, playbooki i konektory dodajemy na bieżąco. Na początku rozmowy Claude sam powie, że jest nowa wersja. Możesz też wpisać `/founder:update`. Co się zmieniło, sprawdzisz w [CHANGELOG.md](CHANGELOG.md).

## Pomoc

1. Wpisz `/founder:help`. Claude sprawdzi instalację, połączenia i folder firmy.
2. Jeśli problem zostanie, wklej raport z `/founder:help` na kanale pomocy w społeczności.

## Licencja

Możesz używać AI Founder System we własnej firmie. Nie możesz go odsprzedawać, udostępniać ani publikować. Szczegóły: [LICENSE](LICENSE).
