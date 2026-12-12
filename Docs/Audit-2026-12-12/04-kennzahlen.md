# Kennzahlen und Vergleich

[Zur Entscheidung](README.md) · Perspektive `quant-analyst`

Der Agent hat die Läufe `verify_qbts_…6089b80457` und `horizon_qbts_…8f3c75d1c2` mit den gespeicherten LEAN-Berichten verglichen. Zusätzlich wurde die lokale SQLite-Datenbank ausschliesslich lesend geöffnet. Der Hauptagent hat die Werte für die Zeilenaufteilung und die Auswahl der Grafik nachgerechnet. Alle Pfade beziehen sich auf `src/backtester/`.

## Q1 · P0 · Das aktive Zeitfenster bestimmt das Ranking

In beiden Fällen beträgt das Startkapital 100.000 USD. Alle abgeschlossenen Trades liegen zwischen 11. und 29. Juli 2025. `engine/runner.py` Z. 267 übergibt der Kennzahlenfunktion nur Trades und Startkapital. `analysis/metrics.py` Z. 58–82, 126–182 annualisiert über die aktive Zeit und führt die Gewinnkurve über abgeschlossene Tradezeilen.

| Quelle | Zeitraum der Berechnung | CAGR | Sharpe | Maximaler Drawdown |
|---|---|---:|---:|---:|
| Lokaler Bericht beider Läufe | knapp 18 Tage | 11.436,21 % | 10,96 | 7,65 % |
| LEAN, Lauf bis Juli | Januar 2018 bis Juli 2025 | 3,134 % | −0,05 | 11,40 % |
| LEAN, Lauf bis Dezember | Januar 2018 bis Dezember 2025 | 2,968 % | −0,082 | 11,40 % |

`metrics_summary.json` enthält für CAGR den Dezimalwert 114,3621. Allein der Einsatz der gesamten konfigurierten Zeit bis Juli bei gleichem lokalen Nettogewinn ergibt rechnerisch rund 3,13 %. Das illustriert den Einfluss der Zeitbasis. Auch die LEAN-Zahlen sind wegen lückenhafter Abdeckung, unterschiedlicher Methodik und D1 keine verlässliche Referenz für die Strategie. CAGR fliesst aktuell nicht direkt in den Score ein. Sharpe und Drawdown tun es.

**Abnahme.** Datierte Portfoliowerte inklusive offener Positionen über den belegten Zeitraum verwenden. Inaktive Handelstage, fehlende Kurse, Zinsannahme und Bewertungszeitpunkt sichtbar unterscheiden. Für eine tägliche Referenzreihe mit Verlust, Erholung und Inaktivität müssen die von Hand berechneten Werte stimmen.

## Q2 · P0 · Andere Zeilenaufteilung verändert den Rang

`engine/trade_matcher.py` Z. 133–182, `analysis/metrics.py` Z. 111–124, 168–179 und `analysis/comparison.py` Z. 8–25. Bei QBTS ergeben 11 Einstiege 20 abgeschlossene Teilmengen. 15 von 20 Teilmengen sind positiv, nach Einstiegsorder 9 von 11. Im Setup-Index wird umgekehrt nur der erste Trade je Einstieg referenziert, siehe `analysis/setup_decisions.py` Z. 336–348, 402–424.

**Reproduziertes Gegenbeispiel.** Jede der 20 Tradezeilen wurde im Speicher auf zwei ganzzahlige Teilmengen mit anteiligem Gewinn bei gleichen Zeitpunkten aufgeteilt.

| Darstellung | Netto USD | Sharpe | Trader Score |
|---|---:|---:|---:|
| 20 Zeilen | 26.356,52 | 10,96 | 440,0 |
| 40 Zeilen | 26.356,52 | 15,71 | 562,0 |

**Abnahme.** Ausführungen, abgeschlossene Teilmengen, Positionen und Setups getrennt zählen und vollständig verknüpfen. Bei identischen Zahlungsströmen müssen Portfolio-Kennzahlen und ein darauf basierender Rang gegenüber rein technischer Zeilenaufteilung stabil bleiben.

## Q3 · P1 · Tabelle und Grafik zeigen verschiedene Spitzenreiter

`gui/pages/compare_page.py` Z. 22–41, 117–151 sortiert die Tabelle nach Score. Das Diagramm nimmt die ersten fünf erfolgreichen Läufe aus der Datenbankreihenfolge. `gui/state.py` Z. 244–250, 405–408 sortiert nach Datum. In der lokalen Datenbank liegen 18 erfolgreiche Läufe, elf unterschiedliche entsprechende Experiment-IDs und keine gespeicherte Sweep-Gruppe. Für „alle Läufe“ ergibt der Code folgende Auswahl.

| Auswahl | Lauf-IDs |
|---|---|
| Diagramm | 20, 19, 18, 17, 16 |
| Beste fünf erfolgreiche Läufe nach Score | 20, 16, 15, 12, 17 |

Ohne Kennzahlen entsteht dennoch ein Score von 15,0. Bei fehlenden Verlusten übernimmt der Profitfaktor den Gewinnbetrag. Ein einzelner Gewinn von 0,50 bzw. 100 USD ergab 50,3 bzw. 185,3 Punkte. Die Skalierung verzerrt kleine Stichproben.

**Abnahme.** Eine gemeinsame geprüfte Auswahlliste für Grafik und Tabelle verwenden. Fehlerhafte, übersprungene, leere und methodisch nicht vergleichbare Läufe sichtbar kennzeichnen und vom Rang ausschliessen. Fälle ohne Verluste explizit behandeln. Die Testdaten müssen Rangfolge und Zeitfolge bewusst gegeneinander vertauschen.

**Grenze.** Aus dieser Datenbank lässt sich die Robustheit eines tatsächlichen Parametersweeps nicht ableiten. Vor einer späteren Optimierung Auswahl- und Prüfzeitraum trennen, Zahl der Varianten und Nachbarparameter dokumentieren. Tradeansicht und Gruppenfilter sind wiederverwendbar.
