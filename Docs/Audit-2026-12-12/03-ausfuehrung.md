# Ausführung und Positionsbuch

[Zur Entscheidung](README.md) · Perspektive `lean-engineer`

Der Agent hat historische LEAN-Ereignisse, Originaltags und Exporte untersucht und Ereignisfolgen im Speicher nachgestellt. Der Hauptagent hat den Abgleich auf [26 Laufordner](laufabgleich.csv) ausgedehnt. Historische Codeversionen sind nur teilweise rekonstruierbar. Zeilen beginnen bei `src/backtester/engine/`, **QM** bezeichnet `algorithm/QM_MVP.py`.

## E1 · P0 · Das lokale Positionsbuch verliert ausgeführte Mengen

QM 1414–1416, 1482–1513, 1977–2004 berücksichtigt nur den Status für vollständig gefüllte Orders, verwirft Ereignisse ohne eigene Metadaten und kann Verkäufe vor dem Export auf lokale Bestände kürzen. Der Matcher sieht danach nur noch den bereinigten Ausschnitt.

In `outputs/baseline_20260223T204518313373Z_871044a49b` stehen 361 Ausführungen in `QM_MVP-order-events.json` und 356 in `lean_fills_raw.json`. Laut `QM_MVP.json` tragen die fehlenden Verkäufe 124, 125, 167, 272 und 345 den Tag `Margin Call`. Sie umfassen 1.330 Aktien und 6,65 USD Gebühren. Das Manifest meldet null Verstösse und null offene Mengen.

| TSLA | Kumulierte LEAN-Fillmenge | Lokaler Export |
|---|---:|---:|
| Vor Order 124 | 3.262 | 3.262 |
| Nach 124 und 125 | 2.666 | 3.262 |
| Nach 126 | −596 | 0 |

Das ist eine Mengenrechnung aus Fills. Für einen historischen Depotnachweis wären auch Kapitalmassnahmen zu prüfen. Im aktuellen Ereignishandler liess sich die Auslassung nachstellen. Bei Teilfüllung 40 und Schlussfüllung 60, gefolgt von Verkauf 100, meldete der Export +60/−60 ohne Matcher-Verstoss.

**Abnahme.** Alle LEAN-Ereignisse vor der Zuordnung unverändert mit Order- und Ereignis-ID erhalten. Teilfüllungen, Zwangsverkäufe und abgewiesene Orders explizit behandeln. Kein stilles Kürzen. Alle Mengen und Kosten erklären oder den Lauf für die Auswertung sperren. Order 126 muss den Widerspruch aufdecken.

## E2 · P0 · Abgabezeit und Stop können verloren gehen

QM 1346–1365, 1369–1385, 1401–1438, 1457–1477 speichert Metadaten nach dem Aufruf von `MarketOrder`. Bei früher Rückmeldung fehlen im Ersatzpfad Stop und MA-Länge. Die Signalzeit wird zur Abgabezeit. In der Rekonstruktion mit dem Tag von Order 1 aus `baseline_20260303T162028176631Z_edb57ab8f0` wurde bei 15,73 USD der Stop 14,9435 statt geplanter 15,75 gesetzt. Der tatsächlich intern verwendete historische Stop ist nicht protokolliert. Die abweichenden Abgabezeiten sind direkt messbar.

**Abnahme.** Vollständige Absicht vor Übergabe unter stabiler Kennung sichern. Ereignis vor und nach Ticketrückgabe muss dieselben Risikodaten und tatsächlichen Abgabezeiten ergeben. Einen Fill unter dem geplanten Stop als eigenen Fall spezifizieren.

## E3 · P0 · Wartezeit beim Teilverkauf

`algorithm/exit_engine.py` Z. 49–56, 98–133, QM 1587–1592, 1932–1946 und `algorithm/order_queue.py` Z. 28–47. Eine lokale Uhrzeit ohne Zeitzone erhält direkt das UTC-Etikett. Bei QBTS am 18. Juli 2025 wurde für Order 14 aus 09:30 New Yorker Zeit 09:30 UTC. Die Queue gab damit 905 Stück beim selben Aufruf um 13:30 UTC frei. Bei fünf Minuten Verzögerung wäre frühestens 13:35 UTC zulässig. Zeitversatz und Queue-Verhalten wurden isoliert nachgestellt.

**Abnahme.** Sitzungsprüfung mit lokaler Börsenzeit, Ausführungsfristen mit tatsächlicher UTC-Zeit. Sommer, Winter, Tageswechsel und doppelte Aufrufe vor dem Fill prüfen. Jede Stufe reserviert ihre Menge genau einmal.

## E4 · P0 · Gebühren werden mehrfach verteilt

`trade_matcher.py` Z. 76–77, 133–144, 197–201 verteilt die ursprüngliche Einstiegsgebühr erneut über die Restmenge. 100 Stück mit 10 USD Einstiegskosten, Verkäufe 40 und 60 mit 4 und 6 USD Kosten zum unveränderten Kurs ergeben −24 statt −20 USD. Bei zwei Teilfüllungen des Kaufs über 40 und 60 und Verkäufen über 70 und 30 ergaben sich −23 statt −20 USD. Das Feld `num_open_lots_end` summiert offene Stücke.

**Abnahme.** Restgebühr je Kauf-Fill führen, Rundungsrest beim letzten Verkauf zuordnen. Geschlossene und noch offene Anteile erklären zusammen genau die Originalgebühr. Beide Beispiele müssen −20 ergeben. [Der Gebührencheck](../../scripts/check_run_fees.py) prüft geschlossene Summen je Symbol. Gegenläufige Einzelfehler und bereits fehlende LEAN-Ereignisse brauchen separate Tests.

**Behalten.** Explizite Lot-IDs, Queue-Reihenfolge und die Trennung zwischen Ausführung und Zuordnung. Neu zu entwerfen sind der verbindliche Ereignisexport und die Abstimmung von Positionen. Zur Barverfügbarkeit siehe [D1](01-marktdaten.md).
