# Sanierung und Validierung von BacktesterV3

[WP15 bis WP19](Entwicklungsplan-WP15-WP19.md) führen die Arbeit nach Alpha 2 fort. Die [technische Selbstprüfung von WP15](WP15-Abnahme.md) trennt Regressionsfälle, Wiederholung der Einzelstudie und tatsächliche LEAN-Läufe.

Die [WP14-Filterstudie](WP14-Breakout-Filteranalyse.md) ergänzt die Diagnosen zur Breakout-Formation. Sie enthält einen [vorab festgelegten Versuchsplan](WP14-Versuchsplan.md), die Wiederholungsbefehle und die Grenzen der historischen Auswahl. M4 und die Freigabe für Compare bleiben offen.

Fortsetzung vom 24. Dezember 2026 · [Datenprüfung, Strategievorlauf und Pilot auf festen Aktienlisten](Datenpruefung-2026-12-24.md)

Stand 12. Dezember 2026 · [Umsetzungsplan](Umsetzungsplan.md) · [Regelblätter](Strategieregeln-v3.md) · [Ausgangsbefunde](Audit-2026-12-12/README.md)

**Entscheidung nach M2.** Die bestehende Architektur bleibt. LEAN, die gemeinsame Pipeline für Einzel- und Gruppenläufe und SQLite konnten die technischen Referenzfälle nachvollziehbar abbilden. Ein vollständiger Neustart würde die Datenprobleme bestehen lassen und zusätzlich eine Migration alter Ergebnisse und Szenarien erfordern. Der Architekt empfiehlt die gezielte Sanierung. Der unabhängige Auditor begrenzt die Aussage auf geprüfte technische Fälle. Ein breiter historischer Test setzt zusätzliche Quellen zur Identität der Wertpapiere voraus.

**Einsatzgrenze.** Die technischen Beispiele entsprechen Stufe 1 im Plan. Alle neuen Läufe bleiben bis zur unabhängigen Strategieabnahme im Vergleich gesperrt. Die Zulassung einer Strategie für eine feste Liste (Stufe 2) und die historische Universumsauswahl (Stufe 3) sind offen. Kein hier angegebener Gewinn oder Verlust ist ein Renditenachweis. Die Testparameter erzeugen absichtlich Ausführungen.

## Was sich nachweisen lässt

Die Ausgangsrevision `a33c623` wurde auf `audit/sanierung-v3` mit den bereits vorhandenen lokalen Arbeiten als `e78a6ef` gesichert. 135 Tests bestanden vor der Sanierung. Die Gegenproben für fehlende Ergebnisdateien, wirkungslose Schlüssel, Eröffnungshoch, Handelskalender und Gebühren zeigten trotzdem Fehler. Die beiden konstanten Preistests ergaben vor der Änderung −24 und −23 USD, nachher jeweils −20 USD.

Technischer Prüfstand `7fb5df9` mit Quellhash `5b9a83d2da92…`, Python 3.13.12 und Docker Engine 29.10.1. Verwendetes Image `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`. Die vollständigen Hashes stehen in den Laufmanifesten. Die erzeugten Kurse, Protokolle, Datenbanken und Läufe bleiben lokal unter `outputs/`. Rohdaten, historische Ergebnisordner und Benutzer-Datenbank wurden nicht migriert oder bereinigt.

| Realer Docker-Lauf unter `outputs/validation/runs/` | Geprüftes Ergebnis |
|---|---|
| `smoke_5m_20261212T204053481191Z_7eac5be895` | AAPL, NVDA und TSLA im Mai 2024. 66 Tagesbalken, keine Ausführung. Die täglichen Ganztagesindikatoren dürfen zum regulären Schluss keine Treffer liefern. |
| `diagnostic_breakout_20261212T204012427133Z_871e487d91` | QBTS vom 1. März bis 30. Juli 2025. 176 native Ereignisse, 88 Ausführungen, 41 geschlossene Einstiegspositionen, 47 Zuordnungen einschliesslich sechs Teilverkäufen. 167,685 USD Gebühren, 500,7332525 USD netto. |
| `diagnostic_pivot_20261212T204033520801Z_f8592e540b` | Gleiche QBTS-Quelle, 36 Ausführungen und 18 abgeschlossene Positionen. 56,38 USD Gebühren. Gebührenprüfung für beide Strategien ohne Abweichung. |
| `diagnostic_weekend_20261212T203954845046Z_38a9468115` | AAPL und QBTS bis Sonntag, 20. Juli 2025. Am Freitag wurden beide Restpositionen verkauft. Endbestand null, 33 von 33 Sitzungen bewertet. |
| `diagnostic_open_20261212T203934865719Z_4a18209e36` | Gleiche Daten mit abgeschalteter Schlussliquidation. Zwei offene Positionen mit 203 Stück. Realisiert −144,09488 USD, offen einschliesslich Kosten +301,45578 USD, Portfolio +157,3609 USD. |

In der ersten Serie entdeckte die Gegenprüfung einen Verkauf auf dem um 09:30 endenden Vorbörsenbalken, eine ungewollte Aufstockung am Folgetag, eine unrealistische Stückzahl bei spätem Volumensignal, gemischte Sitzungen bei Tagesindikatoren und fehlende Freitagswerte vor einem Wochenende. Die Tabelle bezieht sich auf Wiederholungen nach den Korrekturen. Die auf TradeBars beruhende Simulation enthält keine Geld- und Briefkurse. LEAN meldet fehlende Quote-Dateien und eine fehlende SPY-Anfrage, keine fehlenden Trade-ZIPs im Rauchtest.

### Unabhängige Abnahme und Testumfang

Der Auditor prüfte die fünf oben genannten Fälle mit eigenen Sollwerten. Alle 25 Stufen waren erfolgreich. Alle 134 Ausführungen stimmten in Stückzahl, Preis, Gebühr, Zeit und Ereignis-ID überein. Zum offenen Bestand am Freitag ergaben 81.916,48089 USD Kasse plus 75 AAPL zu 211,28 USD und 128 QBTS zu 18,71 USD einen Endwert von 100.157,36089 USD. LEAN meldete 100.157,3609 USD. Bei aktivierter Liquidation wurden beide Orders um 15:58 Uhr New Yorker Zeit ausgelöst und um 15:59 Uhr ausgeführt. Echte Teilverkäufe liefen in Docker. Mehrere Teilausführungen derselben Order, Ablehnung und Storno wurden isoliert simuliert.

Nach den Docker-Läufen wurden die Kursansicht für optionale Sitzungsspalten und die Behandlung ungültiger Eingaben in der Designansicht korrigiert. Die Kursansicht erkennt damit auch das vorzeitige Sitzungsende ohne vorberechnete Nachbörsenmarkierung. Die drei Seiten wurden mit den realen gespeicherten Ergebnissen geladen. Die letzten GUI-Änderungen sind durch den Hauptagenten geprüft. Die unabhängige Freigabe betrifft den technischen Prüfstand.

Die abschliessende Testsuite ergab 238 bestandene Tests und drei Warnungen aus `vbuild`. `pip check`, `git diff --check` und Ruff für die geänderten Python-Dateien bestanden. Der gesamte Ruff-Lauf meldete 22 Befunde in unveränderten Dateien, ursprünglich waren es 92.

## Einzel- und Gruppenvergleich

Der GUI-Dienst nutzt für diese Prüfung eine eigene SQLite-Datenbank. Die erste unabhängig geprüfte Serie liegt in `outputs/validation/gui/dd5a9bffa4a4495799e74e276aedd696`. Die Wiederholung zum technischen Prüfstand liegt unter `outputs/validation/gui/20a564e64a704efe85d192edcad5727a`. Die Basis je Serie wird nach erneutem Öffnen mit der ersten Gruppenvariante verglichen. Bei den anderen Varianten wird jeweils genau ein Kostenparameter verändert.

| Parameter bei sonst gleicher Konfiguration | Netto in USD |
|---|---:|
| Basis und identische Variante, 0,005 USD pro Aktie, mindestens 1 USD, 5 Basispunkte | −49,695855 |
| 0,025 USD pro Aktie | −78,515855 |
| Mindestens 1,10 USD | −50,695855 |
| 6 Basispunkte | −67,603026 |

Für jede Ausführung rechnet der Prüfer Ausgangspreis, Richtung, Stückzahl, Provision und Slippage anhand der konvertierten Minute nach. Die unabhängige Prüfung verwendete zusätzlich die ursprünglichen Monatsdateien. Bei gleichem Preis und gleicher Menge ändert eine höhere Provision die Zahlungsströme direkt. Die Preisabweichung ist bereits im Ausführungspreis enthalten.

## Handelsjournal in der App

In **Results** bleibt die Qualitätsbewertung beim Wechsel zwischen Übersicht, Journal, Setup-Entscheidungen und Laufdetails sichtbar. Für einen gespeicherten Lauf lässt sich die Ausführung so nachvollziehen.

1. Unter **Setup decisions → Taken Setups** die Trade-IDs anklicken. Das Journal zeigt alle abgeschlossenen Teilpositionen des Setups. **Reset** hebt diese Eingrenzung und die übrigen Filter auf.
2. In **Trade journal** nach Symbol, Setup, Nettoergebnis oder Ausstiegsgrund filtern. Jede Zeile entspricht einer abgeschlossenen Stückzahl. Mehrere Ausstiege können dieselbe Einstiegsorder haben. Die Nettosumme gilt für alle gefilterten Zeilen über alle Tabellenseiten. Offene Stücke stehen separat unter **Open lots**.
3. Eine Zeile auswählen, um Signal, Kauf, Verkauf und Kosten zu sehen. **Price change** ist die Kursänderung vor Gebühren. **Net USD** enthält die anteiligen Gebühren. Slippage steckt bereits in den Ausführungspreisen. Fehlende Kostenangaben älterer Läufe bleiben offen.
4. Tabellen- und Detailzeiten gelten für New York. Chartachsen und **Export CSV** verwenden UTC. Der Export enthält die gefilterten Zeilen mit der gespeicherten Genauigkeit.

Die Charts können auch die lokalen Monatsdateien unter `session=…/timeframe=…` lesen. Für einen unbekannten oder fehlenden gespeicherten Pfad muss der Nutzer eine abweichende Kursquelle ausdrücklich wählen. Die Darstellung verändert weder Kursdateien noch gespeicherte Laufkennzahlen. Historische Ergebnisse bleiben ungeprüft.

Bei der Eigenprüfung auf einer Datenbankkopie liessen sich die gespeicherte Konfiguration und die erste abgeschlossene Teilposition aller 17 Läufe mit solchen Positionen laden. Für diese 17 Beispiele wurden jeweils drei Charts erzeugt. Drei weitere Läufe enthielten keine abgeschlossenen Teilpositionen. In Edge wurden unter anderem die Läufe 16 und 20, die Verknüpfung mehrerer Teilverkäufe, eine leere Filterauswahl und der CSV-Export geprüft. In drei separaten Diagnoseläufen wurden Ausführungen, offene Stücke, abgeschlossene Teilpositionen und Gebühren abgeglichen. Diese Prüfung umfasst keine neue LEAN-Ausführung und keine Freigabe der Strategie.

## Stand der 21 Befunde

| ID | Umsetzung und verbleibende Grenze |
|---|---|
| D1 | Verfügbarkeit erst bei Intervallende, getrennte Zeitstempel, keine implizite Minutenauflösung. Am 15. Juli 2025 liefert das Hoch der ersten QBTS-Minute 15,92. Das Signal folgt um 09:32, die Ausführung um 09:33 zu 16,0730325. Änderung späterer Minuten wurde isoliert gegengeprüft. |
| D2 | **Offen für das Gesamtuniversum.** `mode=all` ist blockiert. Der Märzfilter für eine feste Liste bleibt bei Änderung der Juli-Zeilen identisch. Das belegt keine vollständige Marktzugehörigkeit. |
| D3 | Prüfung der Baugrenze, Sitzungen, erster und letzter regulärer Kerze, Lücken und ZIP-Prüfsummen je Titel. Privater Feed je Lauf, keine Fortschreibung. Vollständig fehlende hintere Sitzungen führen zum Fehler, Lücken zur Einschränkung. |
| D4 | Tagesentscheidungen verwenden abgeschlossene reguläre Tageshistorie. Die vorberechneten Tageswerte einschliesslich Nachbörse bleiben aus dem regulären Scan ausgeschlossen. |
| S1 | Vollständige, fixierte Fenster mit späterer strikter Überschreitung. Berührungen und Lücken im Fenster lösen nicht aus. |
| S2 | Ausstiege werden vor Aufnahmefiltern behandelt. Die maximale Haltedauer wird in Handelstagen gezählt. |
| S3 | Gleichzeitige Beobachtung aller Stufen. Reservierte und über Nacht gehaltene Positionen sperren neue Käufe ohne explizites Aufstocken. |
| S4 | Reguläre Eröffnung und Vorbörse haben getrennte Volumenbezüge. Der letzte abgeschlossene Balken zählt mit. Die fachliche Kalibrierung bleibt offen. |
| S5 | Verkürzte Sitzungen, Feiertage und letzter Handelstag vor Wochenenden. MOC und ausserbörsliche Ausführung gesperrt. |
| E1 | Vollständiges Journal und Abgleich mit LEAN, Zuordnungen und Restbeständen. Im ursprünglichen TSLA-Lauf deckte die Wiedergabe fünf fehlende Verkäufe auf. Bei Order 126 blieben 596 Stück ungedeckt. Keine Neuschreibung alter Läufe. |
| E2 | Absicht vor Orderaufruf, getrennte Signal-, Übergabe- und Ausführungszeit, Stop und stabile IDs. Fehlende oder widersprüchliche Journale sperren das Ergebnis. |
| E3 | Fristen in UTC. Die lokalen Handelsfenster bleiben bei Sommer- und Winterzeit sowie verkürzten Sitzungen getrennt. |
| E4 | Restgebühren anteilig verteilt. Bei der isolierten Neuzuordnung von 76 alten QBTS-Ausführungen ergab sich eine Differenz von 45,793789 USD zur früheren Überbelastung. Dies korrigiert keine damaligen Signale oder Datenfehler. |
| Q1 | Tageswerte des Portfolios einschliesslich offener Positionen. CAGR über den konfigurierten Zeitraum. Sharpe aus Tagesrenditen mit 252 Sitzungen und 0 % Zins. Fehlende Werte werden ausgewiesen. |
| Q2 | Einstiegspositionen, Teilmengen, Setups und Fenster getrennt gezählt. Kleinstichprobe unter 30 geschlossenen Positionen ist ein Anzeigehinweis. Der alte Trader Score bleibt aus dem Vergleich entfernt. |
| Q3 | Tabelle und Kurve basieren auf derselben zugelassenen Sortierung. Historische, leere, unvollständige oder nicht freigegebene Läufe bleiben ausserhalb der Rangliste. |
| A1 | Pflichtdateien und Zuordnungsfehler führen zum Fehlerstatus. Gültige leere Ausführungslisten erhalten einen eigenen Qualitätsstatus. |
| A2 | Unbekannte Schlüssel, unwirksame Varianten und Duplikate werden geprüft. Stückkosten, Minimum und Slippage wurden im echten Lauf separat verändert. |
| A3 | Geplante Varianten stehen vor der ersten Ausführung in SQLite. Ein Erfolg, ein übersprungener Lauf und eine Ausnahme bleiben nach dem Neuladen mit Gründen erhalten. |
| A4 | Szenarien werden vor dem Wechsel vollständig validiert. Entwürfe werden nur auf ausdrücklichen Abruf geladen. Die Rekonstruktion alter Ansichten erfolgt im Speicher. |
| A5 | Manifest mit Codehash zu Laufbeginn und Änderungskontrolle, Git-Revision, Regelversionen, Image, einmalig aufgelösten Titeln und Datenhash. Die Experiment-ID bezeichnet weiterhin die Konfiguration. |

## M1b und die nächste Entscheidung

Die 127 Monatsdateien Januar 2015 bis Juli 2025 enthalten 3.167.391.125 Zeilen in 39.511.974.687 Bytes. Gelesen wurden die Zeitgrenzen der Parquet-Metadaten und die komplette Tickerspalte. Von 48.440 Kürzeln fehlen 27.481 im letzten Monat. 15.334 erscheinen nach mindestens einem fehlenden Monat erneut. Die separate Splitdatei enthält für diese Kürzel im betrachteten Zeitraum 3.750 Ereignisse. Die Häufigkeiten erlauben keinen Schluss über die tatsächliche Zahl der Börsenabgänge. Es fehlt eine belegte Zuordnung von dauerhafter Wertpapier-ID, Kürzel, Handelsplatz und Gültigkeitsintervall. Die sieben Rohspalten allein reichen dafür nicht aus.

Der erste gemeinsame Auszug für AAPL und QBTS über März bis Juli scheiterte an 21 widersprüchlichen Zeitstempeln. Es wurde keine Zeile willkürlich ausgewählt. Der begrenzte Bestand AAPL und QBTS vom 1. Juni bis 30. Juli umfasst 60.004 Rohminuten über 41 Sitzungen je Titel. Innerhalb der regulären Sitzung fanden sich bei AAPL keine und bei QBTS zwei Lückenfolgen. Der längere QBTS-Auszug ab dem 1. März umfasst 40.246 reguläre Minuten über 104 Sitzungen mit 57 Lückenfolgen. Ein fehlender Balken kann auch eine Minute ohne Umsatz sein. Das lässt sich aus der Datei allein nicht entscheiden.

Der [Vergleich der Minutendaten und der sechs LEAN-Läufe](Minutendaten-2025.md) erklärt 74 der 134 fehlenden QBTS-Minuten durch einen Handelsstopp. Für die übrigen 60 meldet der zweite Bestand Umsatz. Das gezielte Entfernen dieser 60 Minuten im zweiten Bestand änderte bei beiden Diagnosekonfigurationen keine Ausführung. Bei gleichem Zeitraster verschiebt die Wahl der Quelle jedoch drei Ausführungen bei Common Breakout und zwei bei Episodic Pivot. Alle 21 Widersprüche bleiben ungeklärt. Die beiden Quellen werden getrennt gehalten.

1. Zuerst das Eröffnungshoch von QBTS am 7. Mai anhand von Einzelabschlüssen und den Regeln der Kurslieferanten prüfen. Danach einen AAPL-Konflikt sowie eine fehlende QBTS-Minute rekonstruieren. Festgelegte Titel nur in belegten Zeiträumen freigeben. Historische verunreinigte Läufe in eigenen neuen Verzeichnissen wiederholen.
2. Für Stufe 2 die offenen [Strategieregeln](Strategieregeln-v3.md) bestätigen, Warm-up und Ausführung anhand unabhängiger Beispiele für beide Strategien prüfen. Offene Positionen und Kapitalbindung setzen reine Handelszahlungen ohne weitere Ein- und Auszahlungen voraus.
3. Für Stufe 3 einen historischen Wertpapierstamm und Kapitalmassnahmen beschaffen und eine tagesweise Auswahl ohne spätere Daten nachweisen. Erst danach über einen grösseren Datenneubau entscheiden.
4. M5 bleibt zurückgestellt. Vor der ersten Optimierung je Strategie Hypothese, Kostenannahmen, Variantenanzahl und zeitlich getrennte Entwicklungs-, Validierungs- und Schlusszeiträume festhalten. Alle hier verwendeten Zeiträume zählen als bekannt.


## Lokal nachvollziehen

Im Projektverzeichnis mit der vorhandenen virtuellen Umgebung arbeiten. Docker muss für die echten Läufe erreichbar sein. Die beiden Auszüge sind bereits lokal vorhanden. Nur bei einem frischen Checkout ohne diese Auszüge die beiden Befehle zur Vorbereitung verwenden. Die Vorbereitung verweigert das Überschreiben.

```powershell
.\.venv\Scripts\python.exe scripts/prepare_selected_minutes.py --symbols AAPL QBTS --start 2025-06-01 --end 2025-07-30 --output outputs/reference_minutes_clean
.\.venv\Scripts\python.exe scripts/prepare_selected_minutes.py --symbols QBTS --start 2025-03-01 --end 2025-07-30 --rth-only --output outputs/reference_minutes_rth
```

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/audit_raw_months.py
.\.venv\Scripts\python.exe scripts/smoke_lean.py --prepare-only
.\.venv\Scripts\python.exe scripts/smoke_lean.py
.\.venv\Scripts\python.exe scripts/validate_reference.py breakout
.\.venv\Scripts\python.exe scripts/validate_reference.py pivot
.\.venv\Scripts\python.exe scripts/validate_reference.py weekend
.\.venv\Scripts\python.exe scripts/validate_reference.py open
.\.venv\Scripts\python.exe scripts/validate_gui_sweep.py
```

Die folgenden Prüfungen lesen die bezeichneten lokalen Ergebnisse. Beim Laden der Seiten wird die Datenbank für die Ansichten kopiert. Der Test erfasst Aufrufe der Chartfunktion. Die tatsächliche Darstellung im Browser wurde nicht getestet.

```powershell
.\.venv\Scripts\python.exe -I -B scripts/check_run_fees.py outputs/validation/runs/diagnostic_breakout_20261212T204012427133Z_871e487d91
.\.venv\Scripts\python.exe scripts/validate_gui_sweep.py --reload outputs/validation/gui/20a564e64a704efe85d192edcad5727a
```
