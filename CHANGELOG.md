# Co nowego

Zmiany w AI Founder System, od najnowszych. Po aktualizacji Claude sam pokaże Ci, co doszło.

## 0.5.0: Pamięć firmy i Twoi pierwsi agenci

- Jedno miejsce na wszystko o firmie: Pamięć firmy w folderze na komputerze albo na Google Drive. Claude najpierw ją czyta i tam zapisuje wyniki, więc nie tłumaczysz firmy od nowa
- „00 Zacznij tutaj” pokazuje, co gdzie leży, a w `dziennik/` widać, co zrobili agenci i gdzie są wyniki
- Na końcu `/founder:start` dostajesz propozycję pierwszych agentów. Ustawić agenta to założyć w Claude nowy Projekt i wkleić gotową instrukcję. Agent Strategia pilnuje priorytetów, a agent Marketing reklam, e-maili i sklepu
- Masz już folder firmy? Po aktualizacji zacznij nową rozmowę i wpisz `/founder:update`: dodamy tylko to, czego brakuje, a Twoje pliki zostają bez zmian
- Nowe dashboardy i przeglądy tygodnia trafiają do `analityka/`. Starsze pliki w `raporty/` zostają tam, gdzie są
- Notion i GitHub nie są już miejscem na pamięć firmy. Jeśli tam ją masz, wybierz na aifs.app Google Drive albo folder na komputerze i skopiuj tam treść. Gdy folderu jeszcze nie ma, założy go `/founder:start`

## 0.4.0: baza wiedzy firmy tam, gdzie już pracujesz

- Wiedzę o firmie możesz trzymać w Notion, na Google Drive, w prywatnym repozytorium GitHub albo w folderze na komputerze. Wybierasz to w panelu, a każdy skill najpierw czyta z tej bazy i tam zapisuje wynik
- AI Founder System działa też w zwykłym czacie Claude i w Projektach, przez konektor: tekst do instrukcji Claude znajdziesz w panelu
- Do każdej kategorii dostajesz gotowy przepis na Projekt w Claude: instrukcja, kontekst i konektory

## 0.3.2: szybszy start

- `/founder:start` najpierw łączy Claude z Twoim kontem: dostajesz link, klikasz „Zezwól” i panel od razu widzi połączenie
- Pierwszą rozmowę zaczynasz bez wybierania folderu. Folder firmy powstaje w `AI Founder/<nazwa firmy>` w Twoim folderze domowym, a jeśli otworzysz rozmowę w pustym folderze, to właśnie w nim

## 0.3.0: 126 skilli w 14 kategoriach

- 126 skilli opartych na metodach Oskara, pogrupowanych w kategorie: strategia, diagnoza, marka, produkty, oferta, sklep, reklamy, content, e-mail, promocje, analityka, finanse, zespół, Twój czas
- Komenda na każdą kategorię, np. `/founder:finance` albo `/founder:ads`: pokazuje gotowe skille i uruchamia wybrany
- `/founder:find` znajduje skill do Twojego problemu w całym katalogu
- Nie musisz pamiętać komend: napisz zwykłym zdaniem, czego potrzebujesz
- `/founder:connect` podłącza więcej narzędzi: e-mail marketing, Base.com, Google Ads, GA4 i Search Console (przez Composio), a gdy konektora nie ma, pracuje z pliku CSV

## 0.2.0: wiedza Oskara prosto z serwera

- Claude sięga do wiedzy i playbooków Oskara przy pytaniach o Twój biznes i mówi, z którego korzysta
- Wiedza jest zawsze aktualna: nowe playbooki pojawiają się bez aktualizowania systemu
- `/founder:help` sprawdza też połączenie z wiedzą i podpowiada, jak się zalogować

## 0.1.0: wersja startowa (w budowie)

- Folder firmy budowany z adresu sklepu (`/founder:start`)
- Konektor Shoper
- Diagnoza instalacji (`/founder:help`) i aktualizacje (`/founder:update`)
