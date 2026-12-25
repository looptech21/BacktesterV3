# Datenprüfung und Strategievorlauf für feste Aktienlisten

24. Dezember 2026 · [Bisheriger Prüfstand](Sanierungsstand.md) · [Minutenvergleich](Minutendaten-2025.md) · [Strategieregeln](Strategieregeln-v3.md)

Fortsetzung am 25. Dezember mit [Quellenvergleich, Referenzfällen und den beiden Strategievarianten aus WP7 bis WP9](Datenpruefung-2026-12-25.md).

## Entscheidung

Von zwölf untersuchten Kombinationen aus Aktie und Strategie erfüllte nur TSLA mit Episodic Pivot die Datenanforderungen für den Pilotzeitraum. Der Lauf erzeugte 40 Setups und keine Ausführung. Die Datenübernahme und der Scan sind damit belegt. Für eine Strategieabnahme fehlen ausführbare Referenzfälle mit belastbaren Kursen und eine unabhängige Prüfung. Die Vergleichssperre bleibt bestehen.

## Bedienung und Grenzen

1. In **Design** eine feste Aktienliste, Datenquelle und den Auswertungszeitraum wählen. Mit **Check Data Quality** lassen sich Einzel- und Gruppenläufe vorab prüfen. **Run** prüft automatisch. Varianten mit identischen Datenanforderungen teilen sich die Vorschau. Die Pipeline prüft die tatsächlichen Dateien vor jedem Lauf. Eine gesperrte Variante erreicht LEAN nicht, die übrigen Varianten können weiterlaufen.
2. `data.quality_mode` ist standardmässig `diagnostic`. Bei ungeklärten Lücken, widersprüchlichen Handelsstopps oder zu kurzem Vorlauf erscheint eine Warnung. `acceptance` erzwingt den Vorlauf und sperrt diese Fälle. Unlesbare oder mehrdeutige Kursdaten, fehlende Auswertungsjahre, ein überschrittener Datenhorizont und eine letzte Sitzung ohne regulären Kurs sperren beide Modi.
3. `period.warmup` ist für bisherige Diagnosen standardmässig aus. Bei aktivem Vorlauf ermittelt die Prüfung den längsten Bedarf der eingeschalteten Strategien. Optional verweist `data.halts_file` auf eine lokale CSV mit den Spalten `symbol,halt_date,halt_time,resume_date,resume_trade_time,reason_code`. Nur ganze Minuten zwischen Beginn und Wiederaufnahme des Handels erklären fehlende Kurse.
4. **Results → Data Quality** zeigt den gespeicherten Befund, betroffene Tage, Order-IDs der Ausführungen an diesen Tagen und seitdem bis zum Laufende offene Stücke. Die zeitliche Überschneidung allein belegt keine Auswirkung auf eine Order. JSON enthält den Prüfbericht, CSV die Sitzungen. Alte Läufe ohne Bericht bleiben als ungeprüft lesbar. Die Details liegen in `data_quality.json` unter `preflight`, die Zusammenfassung in `run_manifest.json` unter `data_check`.

Die Prüfung bezieht sich auf die gewählte Auflösung. Ein vorhandener Fünfminutenbalken kann einzelne fehlende oder widersprüchliche Minuten verdecken. Für eine Minutenstrategie ist die Minutenquelle separat zu prüfen. Vor- und Nachbörse ersetzen keine reguläre Sitzung. Der Bericht weist die Eröffnungsfenster von 1, 5, 20, 30 und 60 Minuten aus. Ein leeres Feld bedeutet, dass die Auflösung das Fenster nicht abbildet. Alle Uhrzeiten sind Ortszeiten in New York, soweit keine andere Zeitzone angegeben ist.

Die vorbereiteten Bestände sind bereits splitbereinigt und bleiben schreibgeschützt mit `split_adjustment_mode=none`. Die Jahresvorauswahl kann spätere Informationen enthalten. Deshalb bleibt die historische Auswahl über `mode=all` gesperrt. `ready` gilt ausschliesslich für die geprüfte Datenkonfiguration. Ergebnisse bleiben in Compare gesperrt.

## WP1 und WP2 · Lokale Quellen

Der Bauhorizont und das Ende des letzten regulären Balkens stimmen bei allen vier Titeln am 31. Juli 2025 um 20:00 UTC überein. Die Tabelle zählt Tage mit ungeklärten Lücken oder Konflikten im vorbereiteten Fünfminutenbestand. Vollständige Ausfälle sind darin enthalten.

| Titel | Beginn | Sollsitzungen | Betroffene Tage | Davon vollständig fehlende reguläre Sitzungen |
|---|---|---:|---:|---|
| AAPL | 2018 | 1.905 | 29 | 27., 29. und 30. März 2023 sowie 13. November 2024 |
| NVDA | 2018 | 1.905 | 29 | 28. März 2023 |
| TSLA | 2018 | 1.905 | 30 | keine |
| QBTS | 2024 | 396 | 154 | 13. November 2024 |

Die Minutenquelle bestätigt die fehlenden regulären Sitzungen im März 2023. Am 13. November 2024 enthält sie für AAPL und QBTS jeweils null, für NVDA neun und für TSLA zehn reguläre Minuten. Der lokale Syncster-Bestand enthält an allen vier AAPL-Ausfalltagen und am QBTS-Ausfalltag jeweils 390 Minuten. Die Ursache bleibt offen.

Vom 1. Januar bis 31. Juli 2025 enthielten die Monatsdateien 48 widersprüchliche Zeitstempel über alle Sitzungsarten. Von den regulären Fünfminutengruppen liessen sich 44.663 aus je fünf eindeutigen Rohminuten bilden. Alle stimmten bei vier Preisnachkommastellen und Volumen mit dem vorbereiteten Bestand überein. 121 unvollständige oder mehrdeutige Gruppen blieben vom Vergleich ausgeschlossen.

| Titel | Konflikte regulär / ausserhalb | Fehlende reguläre Minuten | Davon erklärt | Vergleichbare Fünfminutengruppen |
|---|---:|---:|---:|---:|
| AAPL | 23 / 6 | 0 | 0 | 11.174 |
| NVDA | 10 / 6 | 5 | 0 | 11.186 |
| TSLA | 1 / 1 | 0 | 0 | 11.195 |
| QBTS | 0 / 1 | 151 | 74 | 11.108 |

Für März bis Juli 2025 bestätigt die Wiederholung die [frühere Untersuchung zu AAPL und QBTS](Minutendaten-2025.md). Es bleiben 21 Konflikte und 134 fehlende QBTS-Minuten. Der Handelsstopp am 12. März erklärt 74 davon. Für die übrigen 60 meldet die zweite Quelle Handel. Mit dem längeren Vorlauf ab Januar steigt die ungeklärte Zahl auf 77. Keine Zeile wurde aus der zweiten Quelle übernommen.

### Welche Nachweise fehlen

- Für AAPL am 31. März 2025 um 10:44 stehen 42.776 und 58.978 Stück im ersten Bestand sowie 63.358 im zweiten. Für TSLA betrifft der Konflikt am 28. Februar um 15:58 den langen Vorlauf. Zur Entscheidung braucht es korrigierte Einzelabschlüsse mit Handelsplatz, Meldebedingungen, Stornos, Korrekturen und den Aggregationsregeln des Anbieters.
- Bei QBTS am 7. Mai 2025 um 09:30 unterscheiden sich die Hochs mit 7,12 und 7,14 USD. Der Balken ab 09:32 erreicht 7,13 USD und ist um 09:33 verfügbar. Die frühere Gegenprobe zeigte unterschiedliche Einstiege. Für diesen Fall und die fehlenden Minuten, etwa am 29. Juli um 13:58, sind unabhängige Handelsmeldungen und die Filter für Eröffnungsauktion und Sondergeschäfte erforderlich.
- Für NVDA am 31. März 2025 von 09:35 bis vor 09:40 und die ganzen Ausfalltage 2023/24 fehlen bestätigte Handels- oder Unterbrechungsnachweise und Angaben zu Lieferausfällen. Die Zeitfenster und Quelldatei-Hashes stehen in den lokalen Berichten. Eine automatische Auswahl eines Konfliktkandidaten oder das Auffüllen von Lücken würde die Befunde verdecken.

## WP3 bis WP5 · Vorlauf und Datenfreigabe

Die Auswertung umfasst den 3. Juni bis 30. Juli 2025 mit 40 Sitzungen. Bei den unveränderten Standardeinstellungen benötigt Common Breakout 103 abgeschlossene Sitzungen ab 2. Januar, Episodic Pivot 63 ab 4. März. Gemeinsam gilt der längere Zeitraum. Die Tageswerte entstehen aus regulären Balken derselben Quelle in der Präzision der LEAN-Konvertierung. Nur der letzte abgeschlossene Handelstag vor dem Start erzeugt Kandidaten für den ersten Testtag. Der reguläre Schluss steht im Journal als `scan_available_utc`. Handel, Bestände und Wertentwicklung beginnen mit dem Auswertungszeitraum.

| Titel | Common Breakout | Episodic Pivot | Beide Strategien |
|---|---|---|---|
| AAPL | 20 Konflikte | 12 Konflikte | 20 Konflikte |
| NVDA | 5 Konflikte und 5 Fehlminuten | 3 Konflikte und 5 Fehlminuten | 5 Konflikte und 5 Fehlminuten |
| TSLA | 1 Konflikt | Datenprüfung bestanden | 1 Konflikt |
| QBTS | 77 ungeklärte Minuten | 60 ungeklärte Minuten | 77 ungeklärte Minuten |

Die Matrix berücksichtigt nur den jeweils benötigten regulären Zeitraum. Acht Kombinationen haben mehrdeutige Rohkurse. Für QBTS sind drei Diagnosen möglich. Der kombinierte Abnahmeversuch wurde vor Konvertierung und Docker-Start gesperrt. Die 74 durch Handelsstopp erklärten Minuten sind in der Zeile QBTS bereits abgezogen.

## WP0 und WP6 · Eigenprüfung

Lokaler Ausgangspunkt ist das Tag `wp0-20261224-baseline` auf `067d9786317645e373311aa21a8aa6fc6e09b718`. Vor der Änderung bestanden 255 Tests. Der Fünfminutentest und der technische QBTS-Ausbruch liefen mit 0 bzw. 88 Ausführungen. Der anschliessend geprüfte Arbeitsstand umfasst die lokalen Änderungen mit Quellhash `ca6fd0083d0b9374b09351ab09d7dfa97c4549e42ad760334d402094534e4a69`. Verwendet wurden Python 3.13.12, Docker Engine 29.10.1 und `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`.

| Prüfung auf dem geänderten Stand | Läufe | Ergebnis |
|---|---:|---|
| AAPL, NVDA und TSLA im Mai 2024, 5 Minuten | 1 | 66 Tagesbalken, 0 Ausführungen |
| QBTS technisch, 1. März bis 30. Juli 2025 | 2 | Breakout 88 und Pivot 36 Ausführungen mit den bisherigen Testschwellen |
| AAPL und QBTS technisch, 1. Juni bis 20. Juli 2025 | 2 | 6 Ausführungen mit Freitagsliquidation, 4 ohne Liquidation und 203 offene Stücke |
| QBTS im Pilotzeitraum, Diagnose | 4 | Breakout 4 Setups und 7 Ausführungen, Pivot 13 und 0, gemeinsam zweimal 17 und 7 mit je einem Teilverkauf |
| TSLA im Pilotzeitraum, Abnahmemodus | 1 | Pivot 40 Setups und 0 Ausführungen |
| Einzel- und Gruppenlauf mit Kostenvarianten, 1. Juni bis 30. Juli 2025 | 5 | Je 12 Ausführungen, identische Basis nach Neuladen und drei abweichende Kostenvarianten |

Alle 75 Stufen in 15 Docker-Läufen erfolgreich. Insgesamt wurden 430 native Orderereignisse, 215 Ausführungen und 701 datierte Portfoliowerte über die Läufe hinweg geprüft. Alle Ausführungen lagen nach dem Signal auf echten Kursbalken im Auswertungszeitraum. Die Journale, Gebühren, geschlossenen Zuordnungen, offenen Stückzahlen und Endwerte wurden abgeglichen. Der kombinierte QBTS-Lauf reproduzierte Setup-Entscheidungen, Ausführungen, Trades, Restbestände, Kennzahlen und Ausführungsnachweis exakt. Kein Treffer der vorberechneten Ganztagesindikatoren im regulären Schlussscan. Keine fehlenden Trade-ZIPs. LEAN meldete fehlende Quote-Dateien und eine SPY-Anfrage.

Beim technischen Lauf mit offenem Bestand stammt die letzte Bewertung des Ganztagesfeeds vom Freitag, 18. Juli, um **20:00**. 81.916,48089 USD Kasse, 75 AAPL zu 211,28 USD und 128 QBTS zu 18,71 USD ergeben 100.157,36089 USD. Eine Bewertung zum regulären Schluss um 16:00 ergäbe 19,82 USD mehr. Der Pilot verwendet ausschliesslich reguläre Kurse.

276 Tests bestanden mit drei Warnungen aus `vbuild`. `pip check`, Ruff einschliesslich Formatprüfung der 14 geänderten Python-Dateien und `git diff --check` bestanden. Der gesamte Ruff-Lauf meldete 21 Befunde in unveränderten Dateien. Im Edge-Browser wurden Vorschau, gespeicherter Bericht, Tagesdetails, beide Downloads und ein historischer Lauf ohne Prüfbericht mit einer isolierten Datenbank geprüft. Die Benutzerdatenbank blieb unverändert. Die unabhängige Strategieprüfung und die Freigabe für Vergleiche stehen aus.

## Reproduktion unter Windows

Aus dem Projektverzeichnis mit dem lokalen Datenbestand starten. Ohne `--output` schreibt jede Datenprüfung in ein neues Verzeichnis unter `outputs/validation/audit/`. Ein Einzelbericht über `--config` akzeptiert YAML oder JSON. Der Rückgabewert ist 2 bei gesperrter Konfiguration und 0 bei bestandener Prüfung oder Warnung. Die Referenzserie liefert Befunde je Fall und benötigt kein Docker.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python scripts/audit_market_data.py --reference-suite
& $python scripts/audit_market_data.py --config outputs/validation/runs/pilot_TSLA_pivot_acceptance_20261224T204144286053Z_720af6da7e/run_config.json
& $python scripts/audit_market_data.py --raw AAPL QBTS --start 2025-03-01 --end 2025-07-31 --halts outputs/validation/qbts-halts-2025.csv --reference outputs/validation/syncster-eff0dac5
```

Die Referenzserie nutzt das lokale Halt-Archiv und die Syncster-Dateien, sofern vorhanden. Ohne sie fallen die Erklärungen für Fehlminuten und der Quellenvergleich entsprechend unvollständig aus. Die Auszüge nur einmal in neue Verzeichnisse schreiben. Für die folgenden Befehle wurden 55.439 QBTS- und 39.990 TSLA-Zeilen erzeugt.

```powershell
& $python scripts/prepare_selected_minutes.py --symbols QBTS --start 2025-01-02 --end 2025-07-30 --rth-only --output outputs/validation/pilot-qbts-20261224
& $python scripts/prepare_selected_minutes.py --symbols TSLA --start 2025-03-04 --end 2025-07-30 --rth-only --output outputs/validation/pilot-tsla-20261224
```

Für die Piloten Docker starten. Bei QBTS auch `--setup breakout` und `--setup pivot` einzeln ausführen. Die letzte Zeile ist die erwartete Gegenprobe mit Sperre.

```powershell
& $python scripts/smoke_lean.py --prepare-only
& $python scripts/smoke_lean.py
& $python scripts/validate_warmup.py --symbol TSLA --feed outputs/validation/pilot-tsla-20261224 --setup pivot --mode acceptance
& $python scripts/validate_warmup.py --symbol QBTS --feed outputs/validation/pilot-qbts-20261224 --halts outputs/validation/qbts-halts-2025.csv --setup both
& $python scripts/validate_warmup.py --symbol QBTS --feed outputs/validation/pilot-qbts-20261224 --halts outputs/validation/qbts-halts-2025.csv --setup both --mode acceptance
```

Die [technischen Referenzbefehle](Sanierungsstand.md) verwenden die bestehenden Auszüge. Die lokalen Nachweise vom 24. Dezember liegen unter `outputs/validation/`.

- `audit/wp2-20261224/` enthält `prepared_*` und `raw_*` als JSON und CSV sowie die Matrix `pilot_coverage.json`. Separat liegt dort `run_checks.json` aus dem abschliessenden Laufabgleich mit Pfaden, Datenhashes und Ausführungs-IDs.
- `runs/` enthält die Laufordner mit den jeweiligen Konfigurationen, Prüfberichten, Manifesten und Journalen.
- `gui/afa7005d762644ecb7f47edbc29ec3f9/` enthält die isolierte Einzel- und Gruppenserie.

Die erzeugten Dateien und das lokale Tag wurden nicht veröffentlicht.
