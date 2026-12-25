# WP10 · Pivot im Primärbestand und unabhängige Prüfung der Ausstiege

25. Dezember 2026 · [Vorherige Datenprüfung](Datenpruefung-2026-12-25.md) · [Regelblatt](Strategieregeln-v3.md) · [Prüfverfahren](backtest_review.md)

**Der Pivot-Kauf bei UBER ist mit vollständigen Primärdaten als separater Kontrollfall belegt.** Die unveränderte WP9-Regel lehnt ihn wegen der Stop-Distanz ab. Für diese strengere Einstellung bleibt ein positiver Realfall offen. Der Kauf mit dem höheren Grenzwert dient dazu, den weiteren Ablauf unter bekannten Bedingungen zu prüfen. Aus den nachträglich ausgesuchten Fällen lässt sich keine Renditeerwartung ableiten. Alle Zeiten gelten für New York.

## Daten und Suche

Der schreibgeschützte Bestand umfasst 127 Monatsdateien von Januar 2015 bis Juli 2025. Die lokalen SHA-256-Werte wurden mit den LFS-Prüfsummen der [festen Quellversion](https://huggingface.co/datasets/mito0o852/OHLCV-1m/tree/55c907e5653cfa6ebe6be7644d9f75d2c2589532/data) verglichen. 126 stimmen überein. Bei `ohlcv_2015-09.parquet` ist die Volumenspalte in Zeilengruppe 7 (ab null) wegen eines Snappy-Fehlers unlesbar. Die lokale Datei hat den Hash `c50b6334d77eda39d27f1280844d6a3f42a12f74c3eb6bef942bd89c8c13091c`. Für die Suche wurde eine [separate Kopie derselben Lieferung](https://huggingface.co/datasets/mito0o852/OHLCV-1m/blob/55c907e5653cfa6ebe6be7644d9f75d2c2589532/data/ohlcv_2015-09.parquet) mit dem erwarteten Hash `70d60ba8b01fe2ee6c3176ee79c42c7b8190af4f1a345cafec11c30c2d77b5eb` verwendet. Alle 23.276.837 Zeilen der Kopie sind lesbar. Ihre Zeitstempel und Symbole stimmen mit den lesbaren Spalten der ursprünglichen Datei überein. Die beschädigte Datei bleibt im ursprünglichen Datenverzeichnis. Keiner der LEAN-Fälle benötigt diesen Monat.

`scripts/find_pivot_cases.py` arbeitet direkt auf den Monatsdateien. Es zählt zuerst die regulären Zeilen und prüft dann die einzelnen Zeitstempel. Ein Zeitfenster muss den Testtag und alle 63 Vortage vollständig abdecken. Verkürzte Sitzungen zählen mit ihrer tatsächlichen Länge. Identische Doppelzeilen werden zusammengefasst. Ein Konflikt oder eine fehlende Minute schliesst das Fenster aus, auch bei Handelsstopps. Die Suche verlangt den vollständigen Tag für die spätere Nachrechnung. Diese rückblickende Auswahl darf nicht als historischer Aktienfilter verwendet werden.

In 33.137 vollständigen Fenstern über 154 Symbole erfüllten acht Symboltage die beiden Eingangskriterien von mindestens 10 % Eröffnungssprung und mindestens einem durchschnittlichen Tagesvolumen in den ersten 20 Minuten. Die Volumenbasis sind die vorangegangenen 20 regulären Sitzungen. Die Suche liefert nur Prüfkandidaten. Vor einer tatsächlichen Ausführung folgen die feste Titelauswahl, Splitprüfung, Datenprüfung, Risikoprüfung und LEAN.

| Prüfung | Ergebnis |
|---|---|
| CTEST.A, MTEST.A | Aus der Aktienprüfung ausgeschlossen. Keine bestätigten handelbaren Aktien für diese beiden Kennungen. |
| NVDA 10.05.2017, CRM 02.03.2023, META 02.02.2024, MU 21.03.2024 | Mittlere prozentuale Tagesspanne der 21 Vortage 2,02 %, 2,34 %, 2,07 % und 2,91 %. Alle unter der unveränderten 3-%-Grenze. |
| TWTR 04.04.2022 | 21,78 % Sprung, 2,270 Tagesvolumina nach 20 Minuten. Beim Ausbruch um 12:07 beträgt der erforderliche Stop-Abstand 2,91 USD bei zulässigen 1,409524 USD. Alle drei Stufen abgelehnt. |
| UBER 02.08.2022 | 15,81 % Sprung und 1,015 Tagesvolumina. Der nachgerechnete Stop-Abstand liegt zwischen den beiden untersuchten Grenzen. |

Diese Auswahl erfasst vollständig besetzte Minutenfenster nach den Projektzeiten. Sie enthält keine Korrektur von fehlenden Kursen und keine Ersetzung durch eine zweite Kursquelle. Für die konkreten Aktien wurden nur die unten genannten Zeiträume herangezogen. Ein vollständiges Minutenraster allein belegt weder die inhaltliche Richtigkeit aller Handelsmeldungen noch die Umsetzbarkeit zu einem bestimmten Preis.

## Pivot und Ausstiege bei UBER

Die [SEC-Einreichung](https://www.sec.gov/Archives/edgar/data/1543151/000154315122000021/0001543151-22-000021-index.html) zu den [Quartalsergebnissen](https://www.sec.gov/Archives/edgar/data/1543151/000154315122000021/uberq222earningspressrelea.htm) trägt den Annahmezeitpunkt 2. August 2022 um 07:01:34. Das Ereignis war vor Handelsbeginn bekannt und wurde manuell geprüft. Eine automatische Nachrichtenauswahl ist weiterhin offen.

- Am 1. August lag der reguläre Schluss bei 24,60 USD. Die Eröffnung bei 28,49 am 2. August entsprach einem Sprung von 15,813 %. 22.343.692,15 Stück waren das mittlere Tagesvolumen der 20 Vortage.
- Um 09:49 waren 22.157.854 Stück gehandelt, um 09:50 dann 22.685.343. In der 20. Minute lag das Hoch bei 28,47 und damit unter dem Eröffnungshoch von 28,49. Erst die um 09:51 abgeschlossene Kerze erreichte 28,58. Der letzte Kurs war 28,555 und das bisherige Tagestief 27,10.
- Das Modell prüft die Distanz vom höheren Wert aus Trigger und Schluss zum Tagestief. 28,555 minus 27,10 ergibt 1,455 USD. Die kleinere von ATR14 und ADR21 betrug 1,075952 USD. **WP9 mit Faktor 1,0 lehnt den Kauf ab.** Auch die übrigen Stufen erzeugten keinen Kauf.
- [Qullamaggies Pivot-Beschreibung](https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/) nennt bis zu 1,5 Tagesspannen als äusserste Grenze. Deshalb wurde nach Sichtung der Ablehnung ein separater Kontrolllauf mit Faktor 1,5 gewählt. Das Projekt verwendet weiterhin den kleineren Wert beider Spannen. Die neue Testgrenze beträgt 1,613929 USD. Der harte Filter bleibt aktiv und der Standard unverändert.
- Bei 1.000 USD Risikobudget ergeben sich abgerundet 687 Stück. Die Kaufabsicht wurde um 09:51 eingereiht. Orderabgabe und simulierte Ausführung folgten um 09:52 zu 28,544265 USD. Der Name `entry_submitted` im Setup-Protokoll bezeichnet bereits das Einreihen. Für die tatsächliche Abgabe ist das Orderjournal massgebend.

| Kontrolllauf mit derselben Position | Beobachteter Ausstieg |
|---|---|
| Stop-Grenze 1,5, SMA20 wie bisher | Am 15. August lag die SMA20 erstmals über dem Anfangsstop. Bis 19. August blieb der Schluss über der SMA. Ende des vollständigen Testfensters am 22. August. Erzwungener Verkauf aller 687 Stück um 15:59 zu 27,9610125 USD. Kein reguläres SMA20-Verkaufssignal vor diesem Verkauf. Der 23. August hat sechs Fehlminuten und wurde ausgeschlossen. |
| Stop-Grenze 1,5, SMA10 als eigener Ausstiegstest | Am 17. August um 16:00 schloss die Aktie bei 30,71 unter der SMA10 von 31,987. Verkauf aller 687 Stück am 18. August um 09:31 zu 30,3848 USD nach der ersten abgeschlossenen Minute. |

Beide Kontrollläufe kosteten je 3,435 USD pro Order. Es gab keinen Teilverkauf. Die andere Haltedauer der SMA10-Kontrolle macht sie zu einem eigenen Ausstiegstest. Die Auswahl der Parameter nach Sichtung der Beispiele ist ungeeignet für einen Leistungsvergleich.

## Breakout über mehrere Handelstage

[SOXL ist ein gehebelter ETF](https://www.direxion.com/product/daily-semiconductor-bull-bear-3x-etfs). Der Fall prüft ausschliesslich die technische Abfolge mit vollständigen Minuten.

| Ereignis | Signal | Ausführung | Menge und Preis |
|---|---|---|---|
| Kauf | 02.07.2025 09:33 | 02.07. 09:34 | 3.225 zu 24,71235 USD |
| Teilverkauf | 08.07. 09:31 | 08.07. 09:32 | 1.075 zu 25,52723 USD |
| Ausstieg unter SMA10 | 22.07. 16:00 | 23.07. 09:31 | 2.150 zu 25,56721 USD |
| Zweiter Kauf | 29.07. 09:32 | 29.07. 09:33 | 3.020 zu 27,743865 USD |
| Stop | 29.07. 11:06 | 29.07. 11:07 | 3.020 zu 27,36631 USD |

Der verkürzte 3. Juli zählt als Tag +1, der 4. Juli ist handelsfrei. Tag +3 fällt auf den 8. Juli. Die Kaufgebühr von 16,125 USD verteilt sich auf 5,375 USD für den ersten und 10,75 USD für den zweiten Verkauf. Der letzte Schluss von 26,29 am 22. Juli lag unter der SMA10 von 27,0455. Bis zur Eröffnung bei 25,65 am folgenden Tag verringerte sich der Wert der 2.150 Stück um 1.376 USD. Bis zum ersten abgeschlossenen Minutenkurs von 25,58 kamen 150,50 USD hinzu. Die modellierte Slippage betrug weitere 27,4985 USD. `next_open` bedeutet hier die Ausführung nach der ersten vollständigen Minute.

Bei PLTR endeten beide Käufe vom 30. und 31. Oktober 2024 durch den Stop. HOOD bestätigt den früheren Ein- und Ausstieg. Die beiden QBTS-Wiederholungen bestätigen den im [vorigen Bericht](Datenpruefung-2026-12-25.md) beschriebenen Ablauf mit Teilverkauf und Stop nach Anhebung auf Einstand. Die 77 ungeklärten Minuten bei QBTS lassen weiterhin nur eine Diagnose zu.

## Was die unabhängige Prüfung umfasst

Zwei getrennte Prüfaufträge gingen an `backtest-auditor`. Die Prüfer arbeiteten lesend, ohne eigene Backtests und ohne Änderungen. Sie rechneten die Entscheidungen anhand von Kursen, Orderjournalen, Konfigurationen und der Regeln nach. Für UBER, TWTR und SOXL prüften sie auch die Rohminuten aus den 14 jeweiligen Monatsdateien. Die Ergebnisprüfung der früheren HOOD- und QBTS-Läufe setzte bei den Minutenauszügen an. PLTR, der Rauchtest und die Bestandsuche gehören zur Eigenprüfung.

| Befund | Korrektur und Gegenprobe |
|---|---|
| Kontakt am Hoch oder Tief | Der Wert 6,04 USD konnte als 6,040000000000001 über dem Tageshoch liegen. Der Vergleich mit der dezimalen Kurssumme schliesst Gleichheit ein. 6,0401 als Tief bei einem Durchschnitt von 6,04001 verfehlt die Linie. |
| Sprung um genau 10 % | Bei 5,20 auf 5,72 fiel der Gleitkommavergleich knapp unter die Schwelle. Die Eigenprüfung hat die dezimale Berechnung in Suche und regulärer Aktivierung abgeglichen. 5,7199 bleibt unter der Grenze. |
| Tagesausstieg | Ein Schluss von 6,02 USD bei einem Zehn-Tage-Mittel von exakt 6,02 löste zuvor einen Verkauf aus. Jetzt gelten strikt kleiner beim Schluss und strikt grösser bei der Aktivierung über dem Pivot-Stop. Unvollständige Mittelwerte lösen keinen Verkauf aus. |
| Stop-Distanz | Bei 27,20 Stop und exakt 1,40 USD Spanne ist ein Preis von 28,60 zulässig. Beim Faktor 1,5 ist 29,30 zulässig. Je 0,0001 USD darüber greift die Sperre. Exakte Bruchrechnung vermeidet einen Rundungsfehler an der Grenze. |
| Tag ohne Kursspanne | Ein gehandelter Tag mit unverändertem Hoch, Tief und Vortagesschluss zählt bei der ATR mit null. 13 Tage zu 1,40 und ein solcher Tag ergeben ATR14 von 1,30. Ein Risiko von 1,32 wird abgelehnt. Fehlende Tage werden weiterhin nicht ersetzt. |

Jeder Fehler wurde vor der jeweiligen Änderung in einem fehlschlagenden Test reproduziert. Das Bestehen dieser Grenzfälle ist keine Freigabe beliebiger Parameterkombinationen.

### Ausführungspreise und Grenzen

Die 5 Basispunkte Slippage werden im Preis berücksichtigt. Zwei Modellverkäufe liegen dadurch knapp unter dem Tief des Ausführungsbalkens. UBER am 22. August 2022 um 15:59 mit 27,9610125 gegenüber einem Tief von 27,97 und PLTR am 31. Oktober 2024 um 09:43 mit 42,53872 gegenüber einem Tief von 42,55. In beiden Fällen entspricht der Preis rechnerisch dem Balkenschluss mal 0,9995. Ohne historische Geld- und Briefkurse ist die tatsächliche Ausführbarkeit offen. Die Preise wurden nicht nachträglich begrenzt.

**Die konkreten Ablaufprüfungen sind technisch bestanden.** Eine allgemeine Strategieabnahme M4 und die Freigabe für `Compare` bleiben offen. Für die strengere Pivot-Vorgabe fehlt weiterhin ein vollständiger realer Kauf bei Stop-Faktor 1,0. Sinnvoll sind weitere Primärmonate oder eine qualifizierte konsistente Alternativquelle. Für den Test einer früheren Volumenaktivierung vor Minute 20 fehlt noch ein positiver Realfall mit vollständigem Primärvorlauf. Weitere offene Punkte sind die historische Aktienauswahl, die Prüfung der ausführbaren Preise und ein Abgleich der diskretionären Regeln. Es wurden weder Schwellen im Standard geändert noch Rankings freigeschaltet.

## Reproduktion und Nachweise

Der geprüfte Arbeitsbaum basiert auf `feature/V3.0`, `v3.0.0-alpha.1`, Commit `5e49445ca72afa5355ce3315cd1d199fbf7f8f56` plus lokalen Änderungen. Python 3.13.12 und Docker Engine 29.10.1 mit `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`. Der vorbereitete Bestand reicht bis 31. Juli 2025. Die gesonderten Rohdatenauszüge haben keinen eigenen Bauhorizont im Vorabbericht. Ihre letzte reguläre Kurskerze endet je Titel am letzten Testtag um 16:00. Alle Pilotfenster sind splitfrei und haben `split_adjustment_mode=none`.

| Symbol | Verwendeter Minutenauszug | Testfenster | Zeilen inkl. Vorlauf |
|---|---|---|---:|
| TWTR | 03.01.–22.04.2022 | 04.–22.04.2022 | 30.030 |
| UBER | 02.05.–22.08.2022 | 02.–22.08.2022 | 30.420 |
| PLTR | 04.06.–12.11.2024 | 30.10.–12.11.2024 | 43.890 |
| SOXL | 03.02.–31.07.2025 | 02.–31.07.2025 | 48.180 |
| HOOD | 02.01.–27.06.2025 | 03.–27.06.2025 | 47.190 |
| QBTS | 02.01.–30.07.2025 | 03.06.–30.07.2025 | 55.439 |

Die unabhängigen Detailprüfungen betrafen die Serie ab `20261225T151728853931Z` mit Quellhash `a55c68d145099f9a4e413cbcbd778a08a6663ec1dee0e1cb7e6e16c3fec469b2` und die Nachprüfung der Stop- und Ausstiegsgrenzen ab `20261225T152659979575Z` mit `588ea274d6864b7fa8daba14f30b02753f4ec7df7a5d284dcacb0b061962991e`. Die erste Gegenprobe der Breakouts bezog sich auf den im vorigen Bericht dokumentierten Stand. Der abschliessende Quellhash nach Einbeziehung der Tage mit Nullspanne ist `b241513d53854acb2b6836faaf4e7bd6dac40e451e8b0df91a8039c1558a7d06`.

Die zehn letzten Läufe liegen lokal unter `outputs/validation/runs/` von `20261225T153055826235Z` bis `20261225T153342719022Z`. Die Zahlen beziehen sich nur auf diese Serie. Der lokale Abgleich mit den vorigen Läufen steht in `outputs/validation/wp10/series-checks.json`. Der Fünfminuten-Rauchtest für AAPL, NVDA und TSLA im Mai 2024 hat eine Datenwarnung und keine Ausführung. Alle 50 Stufen der zehn Docker-Läufe erfolgreich, auch bei Wiederverwendung bereits konvertierter Kursdateien. 254 Tagesbalken, 210 datierte Portfoliowerte, 54 native Orderereignisse und 27 Ausführungen. Keine Treffer vorberechneter Ganztagesindikatoren, keine fehlenden Trade-ZIPs, 254 fehlgeschlagene Quote-Anfragen und zehn fehlgeschlagene SPY-Anfragen. Alle Ausführungen lagen nach dem Signal auf echten Kursbalken im Testzeitraum. Alle sieben Läufe mit Orders bestanden den Gebührenabgleich. Keine offenen Lots. Die Nettobeträge aus den Rohzahlungen und Gebühren stimmen mit den Berichten überein.

`pip check`, alle 296 Tests mit drei Warnungen von `vbuild`, Ruff und Formatprüfung der 17 geänderten Python-Dateien sowie `git diff --check` bestanden. Im projektweiten Ruff-Lauf bestehen 21 Befunde in anderen Dateien.

Aus dem Projektverzeichnis ausführen. Für die Inhaltssuche ist die geprüfte Monatskopie im genannten lokalen Ordner erforderlich. Bei Wiederholung einen neuen Ausgabepfad für den Bericht wählen. Die Auszüge nur einmal anlegen. Die Prüfsummen stehen im jeweiligen `manifests/selected_minutes.json` und im Suchbericht. HOOD und QBTS verwenden die in den vorherigen Berichten erzeugten Dateien.

```powershell
.\.venv\Scripts\python.exe -B scripts/find_pivot_cases.py --verified-copy outputs/validation/wp10/ohlcv_2015-09.parquet --sha256 70d60ba8b01fe2ee6c3176ee79c42c7b8190af4f1a345cafec11c30c2d77b5eb --output outputs/validation/wp10/search.json
.\.venv\Scripts\python.exe -B scripts/prepare_selected_minutes.py --symbols TWTR --start 2022-01-03 --end 2022-04-22 --rth-only --output outputs/validation/wp10/TWTR
.\.venv\Scripts\python.exe -B scripts/prepare_selected_minutes.py --symbols UBER --start 2022-05-02 --end 2022-08-22 --rth-only --output outputs/validation/wp10/UBER
.\.venv\Scripts\python.exe -B scripts/prepare_selected_minutes.py --symbols PLTR --start 2024-06-04 --end 2024-11-12 --rth-only --output outputs/validation/wp10/PLTR
.\.venv\Scripts\python.exe -B scripts/prepare_selected_minutes.py --symbols SOXL --start 2025-02-03 --end 2025-07-31 --rth-only --output outputs/validation/wp10/SOXL
```

Die Serie mit UBER fügt den beiden unveränderten Pivot-Prüfungen getrennte Kontrollen hinzu. Der erste zusätzliche Lauf ändert nur den Stop-Faktor, der zweite zusätzlich die Länge des gleitenden Durchschnitts.

```powershell
.\.venv\Scripts\python.exe -B scripts/smoke_lean.py --prepare-only
.\.venv\Scripts\python.exe -B scripts/smoke_lean.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol TWTR --setup pivot --feed outputs/validation/wp10/TWTR --start 2022-04-04 --end 2022-04-22 --mode acceptance --variant wp9
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol UBER --setup pivot --feed outputs/validation/wp10/UBER --start 2022-08-02 --end 2022-08-22 --mode acceptance --variant wp9
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol PLTR --setup breakout --feed outputs/validation/wp10/PLTR --start 2024-10-30 --end 2024-11-12 --mode acceptance --variant wp9
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol SOXL --setup breakout --feed outputs/validation/wp10/SOXL --start 2025-07-02 --end 2025-07-31 --mode acceptance --variant wp9
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol HOOD --setup breakout --feed outputs/validation/wp8-hood-20261225 --start 2025-06-03 --end 2025-06-27 --mode acceptance --variant wp9
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol UBER --setup pivot --feed outputs/validation/wp10/UBER --start 2022-08-02 --end 2022-08-22 --mode acceptance --variant wp9 --pivot-stop-multiple 1.5
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol UBER --setup pivot --feed outputs/validation/wp10/UBER --start 2022-08-02 --end 2022-08-22 --mode acceptance --variant wp9 --pivot-stop-multiple 1.5 --pivot-trailing-days 10
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
foreach ($variant in @("reference","wp9")) {
    .\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol QBTS --feed outputs/validation/pilot-qbts-20261224 --halts outputs/validation/qbts-halts-2025.csv --setup breakout --mode diagnostic --variant $variant
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
```
