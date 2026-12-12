# Wie stark beeinflusst die Kursquelle die Einstiege?

12. Dezember 2026 · [Prüfstand](Sanierungsstand.md) · [Strategieregeln](Strategieregeln-v3.md) · [Plan](Umsetzungsplan.md)

**Entscheidung für M1 und M4**

Die bisherigen Daten bleiben für technische Tests nutzbar. Für eine Strategieabnahme reicht ihre Qualität noch nicht aus. Schon zwei Cent Unterschied beim Eröffnungshoch verschieben einen Kauf im Test um 22 Minuten. Deshalb bleiben die Datenquellen getrennt. Wir ergänzen keine Kurse aus anderen Beständen, wählen keine widersprüchliche Zeile aus und optimieren keine Parameter.

## Was in den Rohdaten fehlt

Für AAPL und QBTS wurden die fünf Monatsdateien vom 1. März bis 31. Juli 2025 inklusive Vor- und Nachbörse eingelesen. Die Prüfung zählt erwartete Minuten nur innerhalb der regulären Sitzung. Alle Zeiten sind Ortszeiten in New York. Bei 105 Handelstagen mit dem verkürzten 3. Juli ergeben sich 40.770 mögliche Minuten je Titel. Zeitstempel bezeichnen den Beginn einer Minute.

| Befund | AAPL | QBTS |
|---|---:|---:|
| Verschiedene reguläre Zeitstempel | 40.770 | 40.636 |
| Zeitstempel mit widersprüchlichen Kursen oder Volumina in der Sitzung | 15 | 0 |
| Zeitstempel mit Widersprüchen ausserhalb der Sitzung | 5 | 1 |
| Fehlende reguläre Minuten | 0 | 134 |
| Davon vollständig im bestätigten Handelsstopp | 0 | 74 |
| Davon mit positivem Volumen im zweiten Bestand | 0 | 60 |

**Handelsstopp.** Das [Handelsstopp-Archiv von Quant-Lodge](https://github.com/Quant-Lodge/ticker-reference-data/blob/c1c05ea572fa71a4903f6860c32de369425ed2c6/history/halts/2025.csv) enthält für QBTS am 12. März einen NYSE-Eintrag mit Grund T1. Von 10:35:44 bis zur Wiederaufnahme des Handels um 11:50:14 liegen 74 vollständige Minuten ohne Handel. Die Randminuten 10:35 und 11:50 bleiben im Soll. Die Vergleichsdaten enthalten im selben Zeitraum dieselbe Unterbrechung. Für offene Stopps oder eine reine Wiederaufnahme der Quotierung zieht das Prüfprogramm keine Minuten ab.

**Weitere Lücken.** An 21 anderen Tagen fehlen in der Rohquelle 60 Minuten in 56 Abschnitten. Der zweite Bestand enthält dort insgesamt 646.738 gehandelte Stück. Dazu gehören auch der 29. Juli um 13:58 und der 30. Juli um 13:23. Diese beiden Lücken betreffen den früheren Zweititelauszug. Die Auszüge mit Ende am Sonntag, 20. Juli, enden davor. Warum diese Minuten in der Rohquelle fehlen, bleibt offen.

**Widersprüche.** Alle 21 Konflikte betreffen den letzten Handelstag im März, April, Mai oder Juli. Das Muster allein erklärt die Entstehung nicht. Für keinen Fall bestätigt die zweite Quelle einen Kandidaten in allen fünf Feldern. Selbst bei den 40.755 eindeutigen regulären AAPL-Minuten stimmt das Volumen in keinem Fall exakt überein. Bei QBTS stimmen die Volumina in 40.552 von 40.636 gemeinsamen Minuten überein. Bei allen vier Preisen und dem Volumen gleichzeitig sind es nur 3.455 Minuten. Eine erneute Kopie der fünf ursprünglichen Dateien verspricht keine Korrektur. Ihre SHA-256-Prüfsummen sind mit den veröffentlichten Dateien identisch.

## Eröffnungshoch über 1, 5 und 60 Minuten

Gezählt wurden nur Tage mit einem eindeutigen Eintrag für jede reguläre Minute in beiden Quellen. Alle drei Fenster starten um 09:30. Pro Fenster zählt das erste spätere, abgeschlossene Minutenhoch, das das Eröffnungshoch strikt überschreitet. Preise werden wie im LEAN-Export auf vier Dezimalstellen gerundet. Die Prüfung erfolgt vor Auswahl, Positionsgrösse, Volumenbedingung und Aufstockungsregeln. Ein abweichender Zeitpunkt kann also auch an einem Tag ohne Kauf auftreten.

| Titel | Vollständige Tage | Fenster | Anderes Eröffnungshoch | Andere erste Überschreitung | Davon nur in einer Quelle ausgelöst |
|---|---:|---:|---:|---:|---:|
| AAPL | 101 | 1 min | 52 | 5 | 1 |
| AAPL | 101 | 5 min | 50 | 3 | 1 |
| AAPL | 101 | 60 min | 47 | 2 | 0 |
| QBTS | 83 | 1 min | 11 | 0 | 0 |
| QBTS | 83 | 5 min | 18 | 1 | 0 |
| QBTS | 83 | 60 min | 21 | 3 | 0 |

Die Zeilen überlappen sich. Die Zahlen erlauben keine Rangfolge der Fenster. Insbesondere fehlt der 7. Mai in der QBTS-Tabelle wegen einer späteren Lücke. Der Lauf mit dem tatsächlichen Bestand zeigt, warum auch solche Tage geprüft werden müssen.

## Kontrollversuch mit LEAN

Für den Anschluss an die bisherigen Referenzfälle läuft QBTS vom 1. März bis **30. Juli** 2025 über 104 Sitzungen. Die Diagnoseparameter aus `scripts/validate_reference.py` erzeugen absichtlich Käufe und Verkäufe. Beide Strategien verwenden je drei Bestände.

| Bestand | Reguläre Minuten | Zweck |
|---|---:|---|
| Bisherige Quelle | 40.246 | Früheren Lauf wiederholen |
| Syncster | 40.306 | Alle verfügbaren regulären Minuten, einschliesslich der 60 zusätzlichen Minuten |
| Syncster gekürzt | 40.246 | Gleiche Zeitstempel wie die bisherige Quelle, alle übrigen Syncster-Werte unverändert |

**Einfluss der 60 Minuten.** Bei drei fehlenden Minuten im Breakout-Lauf und 26 im Pivot-Lauf bestand zu Beginn der Minute eine offene Position. Auch bei diesen Positionen stimmen zwischen den beiden Syncster-Läufen alle geprüften Ausführungsfelder überein. Verglichen wurden Titel, Rolle, Signal-, Abgabe- und Ausführungszeit, Stückzahl, Preis, Gebühren, Slippage, Verkaufsgrund und Stop. Die Feststellung gilt nur für diesen Vergleich. Sie sagt nichts über sämtliche anderen Einstellungen oder die unbekannten Kurse im ursprünglichen Bestand aus.

**Einfluss der Quelle.** Bei exakt gleichem Minutenraster ändern sich Ausführungen in beiden Strategien. Die Anzahl alleine hätte das Problem verdeckt.

| Strategie | Ausführungen je Lauf | Davon Teilverkäufe | Zeitpunkte mit Abweichung | Gebühren bisher / Syncster in USD |
|---|---:|---:|---:|---:|
| Common Breakout | 88 | 6 | 3 | 167,685 / 160,05 |
| Episodic Pivot | 36 | 0 | 2 | 56,38 / 56,05 |

**Beispiel vom 7. Mai.** In der ersten Minute um 09:30 beträgt das QBTS-Hoch 7,12 USD beziehungsweise 7,14 USD. Um 09:33 wird das Hoch von 7,13 USD aus der um 09:32 begonnenen Minute verfügbar. Es überschreitet nur die erste Schwelle. Im bisherigen Bestand erfolgt der Kauf um 09:34 mit 1.428 Stück, im zweiten um 09:56 mit 833 Stück. Die Lücke in der ursprünglichen Datei liegt erst um 12:00. Welches Eröffnungshoch nach der beabsichtigten Handelsdefinition gilt, lässt sich aus den beiden Quellen allein nicht entscheiden.

## Was für die nächste Freigabe fehlt

1. Für die Eröffnung klären, welche Handelsplätze, Auktionsabschlüsse, ausserbörslichen Meldungen, Kleinstaufträge und Korrekturen beide Lieferanten berücksichtigen. Die Zeitstempel der Vergleichsquelle werden als Minutenbeginn interpretiert. Die Quellenbeschreibung nennt UTC, die genaue Aggregationsregel ist unbestätigt.
2. Als erste Stichprobe QBTS am 7. Mai von 09:30 bis 09:56 anhand einzelner Transaktionen mit dokumentierten Handelsbedingungen rekonstruieren. Zusätzlich einen AAPL-Konflikt am 31. März um 10:44 und eine fehlende QBTS-Minute am 29. Juli um 13:58 gegen dieselbe Definition prüfen. Quellen nur nach dokumentierten Kriterien auswählen.
3. Danach eine einheitliche Kursbasis für feste Titel festlegen und die beiden Strategien separat mit den echten Schwellen und ausreichend Vorlauf prüfen. Historische Titelauswahl, Wirtschaftlichkeit und Optimierung bleiben offen.

## Nachweis und Wiederholung

Eigene technische Gegenprüfung des Implementierers vom 12. Dezember 2026. Eine unabhängige Abnahme dieses Schritts steht aus. Stand `94ff04f`, Quellhash `6b8ef87b6a577d5d527a2627c22a78c083c36f4b6e624b8dd0cba438943ad56b`, Image `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`. Die Ergebnisse sind als `restricted` gekennzeichnet. Der Vergleich erfolgt auf Basis ausgeführter Geschäfte ohne Geld- und Briefkurse.

- Rohquelle ist der lokale Bestand `OHLCV-1m_from_2015/data` aus [OHLCV-1m](https://huggingface.co/datasets/mito0o852/OHLCV-1m/tree/main/data).
- Zweite Quelle ist [Syncster Historical Market Data](https://huggingface.co/datasets/syncster-data/historical-market-data/tree/eff0dac55d843b3b83caec819efa213021a3e3e5/data/stocks/1m). Genutzt wurden nur [AAPL.parquet](https://huggingface.co/datasets/syncster-data/historical-market-data/blob/eff0dac55d843b3b83caec819efa213021a3e3e5/data/stocks/1m/A/AAPL.parquet) und [QBTS.parquet](https://huggingface.co/datasets/syncster-data/historical-market-data/blob/eff0dac55d843b3b83caec819efa213021a3e3e5/data/stocks/1m/Q/QBTS.parquet), zusammen rund 37 MB. Beide SHA-256-Werte stimmen mit den publizierten LFS-Objekten überein. Eine gemeinsame vorgelagerte Quelle lässt sich nicht ausschliessen.
- Für die Handelsstopps genügt die [CSV des Jahres 2025](https://github.com/Quant-Lodge/ticker-reference-data/blob/c1c05ea572fa71a4903f6860c32de369425ed2c6/history/halts/2025.csv). Lokal liegen nur die Kopfzeile und die einzige zutreffende Zeile für AAPL oder QBTS vor. QBTS.WS ist ein separates Wertpapier.
- Der Bericht `outputs/validation/minute-audit-windows-2025.json` enthält Prüfsummen, Konfliktzeilen, Vergleichswerte, die einzelnen Lücken mit exklusivem Ende und die Fensterstatistik. `data_quality.json` gibt bei neuen Minutenläufen die fehlenden Minuten gegenüber dem Handelskalender insgesamt und nach Sitzung aus. Diese Zählung enthält Handelsstopps. Die Zuordnung zum Archiv erfolgt erst in der separaten Prüfung.
- Die sechs Laufordner, die beiden temporären Vergleichsbestände und die Dateien `inputs.json` und `comparison.json` liegen unter `outputs/validation/sensitivity/7cb092e4766c4cf9888280f09f3bcaa7/`. Darin stehen unter anderem die 60 entfernten Minuten, die Zeitpunkte unter offener Position, die abweichenden Ausführungszeiten sowie die Hashes der Eingangsdateien. Die bisherige Datei wird nur gelesen.
- Der Rauchtest `smoke_5m_20261212T210235277383Z_c86f3194bd` verarbeitete 66 Tagesbalken ohne Ausführungen. Die sechs QBTS-Läufe umfassen je 104 Handelstage und alle fünf Stufen. LEAN meldet fehlende Quote-Dateien und SPY-Stundendaten. In der abschliessenden Serie liessen sich alle 372 Ausführungen den 372 Aufträgen und den zugehörigen Einträgen unter 744 Orderereignissen zuordnen. Der Gebührenabgleich ergab in allen sechs Läufen keine Abweichung zwischen der Summe der Rohgebühren und der Differenz von Brutto- und Nettoergebnis.
- 248 Tests bestanden, drei Warnungen stammen aus `vbuild`. `pip check`, Ruff und Formatprüfung der sieben geänderten Python-Dateien bestanden. Der projektweite Ruff-Lauf meldet weiterhin 22 Befunde in anderen Dateien.

Die Dateien bleiben lokal. Für eine Wiederholung im bestehenden Checkout im Projektverzeichnis ausführen. Auf einem anderen Rechner zuerst die verlinkten Parquets und die CSV unter den angegebenen Namen ablegen und den [QBTS-Auszug](Sanierungsstand.md#lokal-nachvollziehen) erzeugen. Beide Programme erstellen neue Ausgaben. Das letzte Skript benötigt Docker.

```powershell
$report = "outputs/validation/minute-audit-$([guid]::NewGuid()).json"
.\.venv\Scripts\python.exe scripts/audit_selected_minutes.py --symbols AAPL QBTS --start 2025-03-01 --end 2025-07-31 --reference outputs/validation/syncster-eff0dac5 --halts outputs/validation/qbts-halts-2025.csv --output $report
.\.venv\Scripts\python.exe scripts/validate_minute_sensitivity.py --reference outputs/validation/syncster-eff0dac5/QBTS.parquet --halts outputs/validation/qbts-halts-2025.csv
```
