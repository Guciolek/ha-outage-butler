<p align="center"><img src="custom_components/outage_butler/brand/icon@2x.png" width="140" alt="Ikona Outage Butler"></p>

# Outage Butler – strażnik awarii prądu

[English](README.md) · **Polski**

[![buycoffee.to](https://img.shields.io/badge/buycoffee.to-guciolek-ffbf00?logo=buymeacoffee&logoColor=black)](https://buycoffee.to/guciolek)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-guciolek-ffdd00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/guciolek)
![Licencja: MIT](https://img.shields.io/badge/licencja-MIT-blue)

**Pilnuje domu, gdy zabraknie prądu. Dla Home Assistanta i dowolnej baterii: stacji zasilania, magazynu energii albo UPS.**

Powie, że nie ma prądu i na jak długo wystarczy bateria, wyłączy to, co wybierzesz, ostrzeże na czas i włączy wszystko
z powrotem, gdy prąd wróci. Jeśli operator zapowie wyłączenie, może wcześniej naładować baterię. Wszystko ustawiasz
w interfejsie, bez YAML.

<p>
  <img src="docs/img/card-pl.png" width="380" alt="Karta, gdy prąd jest">
  <img src="docs/img/card-outage-pl.png" width="380" alt="Karta podczas awarii">
</p>

## Wersja beta: jeszcze bez próby w prawdziwej awarii

> [!WARNING]
> Outage Butler jest nowy. Przechodzi testy automatyczne i działał w testowym Home Assistancie, ale **nikt jeszcze nie
> zgłosił, jak sprawdził się w prawdziwej awarii prądu**. Nie polegaj tylko na nim i najpierw użyj **Zrób test** na karcie.
>
> Napisz, jak poszło, dobrze czy źle: [zgłoś problem](https://github.com/Guciolek/ha-outage-butler/issues/new?template=bug_report.yml) ·
> [moja bateria działa](https://github.com/Guciolek/ha-outage-butler/issues/new?template=battery_works.yml) · [wszystkie zgłoszenia](https://github.com/Guciolek/ha-outage-butler/issues). Możesz pisać po polsku.

**Sprawdzone z**

| Co | Wynik |
|---|---|
| Testy automatyczne z udawanymi bateriami, na najstarszym obsługiwanym Home Assistancie i na aktualnym | przechodzą |
| Testowy Home Assistant: dodawanie, ustawienia, karta | działa |
| Prawdziwe stacje zasilania, magazyny energii i UPS | **brak zgłoszeń** |
| Prawdziwa awaria prądu | **brak zgłoszeń** |

Projekt powstaje z pomocą AI: dużą część kodu, testów i tekstów napisał asystent AI.

## Co potrafi

- **Dla każdej baterii, która ma czujniki w Home Assistancie**, na przykład EcoFlow, Bluetti, Anker, Victron, Huawei,
  Deye albo UPS przez NUT lub APC UPS Daemon. Kilka baterii liczy jak jedną.
- **Uczciwie liczy pozostały czas**: ze średniego poboru z ostatnich 10 minut, bez energii, którą bateria trzyma
  w rezerwie i którą traci falownik.
- **Podpowiada**, na przykład że wyłączenie telewizora da około 1 h więcej.
- **Wyłącza wybrane urządzenia** i potem włącza je z powrotem. Tylko te, które sam wyłączył, i nie te, które ktoś w tym
  czasie przełączył. Na początku lista jest pusta.
- **Zapowiedziane wyłączenia** z dowolnego kalendarza, czujnika albo adresu iCal: ostrzeżenie kilka godzin wcześniej
  i czynność do wykonania, na przykład ładowanie baterii z sieci.
- **Ostrzeżenia o niskiej baterii** i czynność na ostatnią chwilę, na przykład bezpieczne wyłączenie serwera.
- **Raport** po każdej awarii i historia ostatnich 20.
- **Przycisk testu**, który pokazuje powiadomienia i niczego nie wyłącza.
- **Pamięta awarię** także po ponownym uruchomieniu Home Assistanta.
- Godziny ciszy, przypomnienie o lodówce, język polski i angielski.

## Instalacja

[![Otwórz w HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Guciolek&repository=ha-outage-butler&category=integration)

Wymaga Home Assistanta 2025.4 lub nowszego.

**Home Assistant 2026.11 lub nowszy** (wbudowany Marketplace): **Ustawienia → Marketplace → Dodaj z linku**.

**Starszy Home Assistant** z [HACS](https://hacs.xyz): **HACS → ⋮ → Własne repozytoria**, typ **Integracja**.

Adres to `https://github.com/Guciolek/ha-outage-butler`. Zainstaluj **Outage Butler** i uruchom Home Assistanta ponownie.

**Bez HACS**: skopiuj `custom_components/outage_butler` do folderu `custom_components` w swojej konfiguracji i uruchom
Home Assistanta ponownie.

## Pierwsze ustawienie

**Ustawienia → Urządzenia i usługi → Dodaj integrację → Outage Butler.**

1. **Jak rozpoznać brak prądu.** Zobacz tabelę poniżej.
2. **Bateria**: poziom naładowania, pojemność i moc wyjściowa.
3. **Urządzenia** i **powiadomienia**. Jedno i drugie jest opcjonalne.

Kolejne baterie, które zasilają te same urządzenia, dodasz przyciskiem **Dodaj baterię** na stronie integracji. Dla
baterii, która zasila coś innego, na przykład UPS tylko dla routera, dodaj integrację jeszcze raz.

### Jak rozpoznać brak prądu

| Masz | Wybierz |
|---|---|
| stację zasilania z czujnikiem typu *AC podłączone* | encja włączona albo wyłączona |
| napięcie na wejściu AC | moc albo napięcie, najniższa wartość około 100 |
| tylko moc na wejściu AC | moc albo napięcie, najniższa wartość około 5. **Najpierw sprawdź, czy nigdy nie spada do 0, gdy prąd jest**: pełna bateria często nic nie pobiera |
| UPS | stan UPS (`OL`, `OB`, `ONBATT` i podobne) |
| inteligentne gniazdko poza baterią | gniazdko i opcję **Niedostępna encja też oznacza brak prądu** |

Utrata łączności z baterią nigdy nie jest brana za brak prądu, chyba że włączysz tę ostatnią opcję.

### Przykłady baterii

| Bateria | Moc wyjściowa | Uwagi |
|---|---|---|
| EcoFlow, Bluetti, Anker | łączna moc wyjściowa | poziom, przy którym się wyłącza, to limit rozładowania z aplikacji |
| Victron, Huawei, Deye | moc baterii | jeśli Twoja integracja tak pokazuje, włącz *Rozładowanie jest pokazywane jako liczba ujemna* |
| UPS (NUT) | zostaw puste, jeśli nie ma czujnika | pobór jest liczony z tempa rozładowania, więc pozostały czas pojawi się po kilku minutach |

**Część energii, która dociera do urządzeń** ma duże znaczenie. Stacje zasilania mają około 85% przy dużym obciążeniu, ale
często tylko 60-70% poniżej 200 W. Jeśli bateria kończy się wcześniej, niż zapowiada karta, zmniejsz tę wartość.

### Dodaj kartę

Otwórz pulpit, wybierz ołówek → **Dodaj kartę** → **Outage Butler**. Nie trzeba niczego wypełniać.

## Ustawienia

**Ustawienia → Urządzenia i usługi → Outage Butler → ⚙** albo **Ustawienia** na dole karty.

![Menu ustawień](docs/img/settings-pl.png)

| Menu | Co można zmienić |
|---|---|
| Zapowiedziane wyłączenia | kalendarze i czujniki, jak wcześnie ostrzegać, jak przygotować baterię |
| Ostrzeżenia i lodówka | poziomy ostrzeżeń, czynność przy prawie pustej baterii, przypomnienie o lodówce |
| Urządzenia | mierniki mocy, najważniejsze urządzenia, co wyłączać |
| Powiadomienia | kto je dostaje, godziny ciszy |
| Dodatkowe dane powiadomień | dane dla każdego odbiorcy, na przykład `priority: high` |
| Jak rozpoznać brak prądu | encja i czasy oczekiwania |

## Zapowiedziane wyłączenia

Outage Butler sam nie pyta operatorów sieci. Korzysta z tego, co wie już inna integracja:

- **kalendarz** z wyłączeniami,
- **czujnik**, który ma początek i koniec w stanie albo w atrybutach,
- **adres iCal** (ICS).

W Polsce możesz użyć na przykład:

| Integracja | Operator | Wybierz |
|---|---|---|
| [Power Outages Poland](https://github.com/maciejparol/ha-poland-power-outages) | PGE, TAURON, Energa, Enea, Stoen | kalendarz |
| [Tauron Dystrybucja](https://github.com/Eales/tauron-dystrybucja) | TAURON | kalendarz |
| [Tauron Power Outages](https://github.com/bglowacki/tauron-outages) | TAURON | kalendarz |
| [Energa Outages](https://github.com/vincentto13/hass-energa-outages) | Energa | czujnik |

Integracje z innych krajów są w [angielskiej wersji](README.md#announced-outages). Formaty pochodzą z dokumentacji i kodu
tych projektów. Jeśli któryś u Ciebie nie działa, zgłoś to i dołącz atrybuty encji.

Zwykły kalendarz z innymi wydarzeniami też się nada: wpisz na przykład `prąd, wyłączenie` w polu **Tylko wydarzenia
z tymi słowami**.

**Jak się przygotować** to dowolna akcja, na przykład „ustaw największą moc ładowania AC” albo „włącz ładowanie z sieci”.
**Zrób to, gdy będzie po wszystkim** przywraca zwykłe ustawienia.

## W automatyzacjach

| Encja | Co pokazuje |
|---|---|
| `binary_sensor` Brak prądu | włączony w prawdziwej awarii, nigdy w teście |
| `sensor` Stan | `grid`, `outage`, `test` albo `no_data` |
| `sensor` Bateria, Bateria wystarczy na, Średni pobór | wszystkie baterie razem |
| `sensor` Czas trwania awarii, Energia zużyta w awarii | trwająca awaria |
| `sensor` Największy odbiornik | cała lista w `consumers` |
| `sensor` Najbliższe zapowiedziane wyłączenie | z atrybutami `end` i `summary` |
| `sensor` Ostatnia awaria | 20 ostatnich raportów w `history` |
| `event` Zdarzenia | `outage_started`, `outage_ended`, `low_battery`, `critical_battery`, `fridge_reminder`, `outage_announced`, `return_expected`, `test_started`, `test_ended` |

Akcje: `outage_butler.start_test`, `outage_butler.end_test`, `outage_butler.restore_now`.

## Warto wiedzieć

- **Home Assistant i router muszą być zasilane z baterii.** Bez prądu dla Home Assistanta nic nie zadziała, a bez
  internetu powiadomienia nie dotrą na telefon.
- Jeśli Home Assistant straci zasilanie, po uruchomieniu poprawnie zakończy awarię, ale w raporcie będzie „około”.
- Pozostały czas to szacunek. Nie opieraj na nim sprzętu medycznego ani niczego, od czego zależy bezpieczeństwo.
- Urządzenia po powrocie prądu często zgłaszają się z opóźnieniem. Outage Butler czeka na nie do 30 minut.

## Gdy coś nie działa

**Fałszywe awarie.** Encja pewnie na chwilę zmienia stan. Zwiększ **Odczekaj, zanim zgłosisz brak prądu**.

**Nie widać pozostałego czasu.** Pobór jest mniejszy niż 1 W albo nieznany. Sprawdź moc wyjściową baterii.

**Karty nie ma na liście.** Odśwież stronę. W aplikacji mobilnej wyczyść pamięć podręczną interfejsu w ustawieniach
aplikacji (Rozwiązywanie problemów).

## Wsparcie

Outage Butler jest darmowy. Jeśli pomógł Ci przetrwać awarię, możesz postawić mi kawę:

- [buycoffee.to/guciolek](https://buycoffee.to/guciolek)
- [buymeacoffee.com/guciolek](https://buymeacoffee.com/guciolek)

Błędy i pomysły: [zgłoszenia na GitHubie](https://github.com/Guciolek/ha-outage-butler/issues).

## Licencja

[MIT](LICENSE)
