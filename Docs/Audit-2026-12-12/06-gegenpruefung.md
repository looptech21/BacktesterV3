# Unabhängige Gegenprüfung und Laufabgleich

[Zur Entscheidung](README.md) · Perspektive `backtest-auditor` · [Einzelwerte aller Läufe](laufabgleich.csv)

## Hypothese und Ergebnis

**Widerlegt.** Eine Begrenzung auf den letzten verfügbaren Monat und fünf erfolgreiche Pipelinestufen reichen für einen belastbaren Vergleich im untersuchten QBTS-Fall nicht aus. Der Auditor erhielt einen getrennten Prüfauftrag ohne die anderen Berichte. Der Hauptagent prüfte die Originalwerte zusätzlich.

Referenz ist `outputs/smoke/runs/horizon_qbts_20261212T182900984451Z_8f3c75d1c2`. Konfiguriert sind 1. Januar 2018 bis 31. Juli 2025. Die Tagesstatistik beginnt erst im Januar 2024. Die Konvertierungsstufe meldet 395 übersprungene Dateien bei vorhandenem Cache. Es gab 31 Ausführungen, keine nach dem gewählten Enddatum. Vorhandene Kurse und tatsächlich neu konvertierte Dateien sind getrennt zu zählen.

## Order 5 am 15. Juli 2025

Alle Zeiten sind New Yorker Ortszeit. In `D:\Backtest_data\OHLCV-1m_from_2015\data\ohlcv_2025-07.parquet` wurden die QBTS-Rohminuten ausgewählt. Die Aggregation ab 09:30 und 09:35 reproduziert jeweils alle vier Preise und das Volumen der Fünfminutenquelle sowie die beiden Zeilen in `outputs/smoke/lean_data/equity/usa/minute/qbts/20250715_trade.zip`. Das Volumen beträgt 1.873.513 bzw. 960.238 Stück.

| Zeitpunkt | Beleg | Schluss |
|---|---|---|
| 09:30–09:31 | Rohminute mit Hoch 15,92, Tief 15,81 | Der abgeschlossene erste Minutenbalken enthält kein Hoch von 16,15. |
| 09:31 | `setup_trace.json`, 2.716 Stück, Trigger 16,15, Stop 15,81 | Der Trigger entspricht bereits dem Hoch der erst beginnenden zweiten Minute. |
| 09:31–09:32 | Erstes Minutenhoch von 16,15 | Das vollständige Fünfminutenintervall endet erst 09:35. |
| 09:35 und 09:36 | Rohminuten mit Tiefs 15,77 und 15,72 | Der gemeldete Preis 15,66 liegt unter beiden Tiefs. |
| 09:36 | `QM_MVP-order-events.json`, Ereignisse `QM_MVP-5-1` und `-2`, Unix-Zeit 1752586560 | LEAN meldet Abgabe und Ausführung zu diesem Zeitpunkt. Der Export setzt die Abgabe bereits auf 09:31. |
| 09:39–09:40 | Schluss 15,66 | Der Ausführungspreis entspricht dem Schluss des noch laufenden Fünfminutenintervalls. |

**Gegenhypothese.** Ein Hoch kann schon früh im Intervall erreicht werden. Bei Order 1 am 11. Juli lag das Hoch tatsächlich in der ersten Minute. Dieser Fall allein hätte den Informationsvorsprung für den Trigger nicht bewiesen. Bei Order 5 kommen das spätere Hoch, der Preis ausserhalb der beiden Minuten und der belegte Transport vollständiger Fünfminutenbalken als Minutenzeilen zusammen. Dies belegt das Problem für die Simulation mit den vorhandenen Handelsbalken. Ein exakter historischer Tick- oder Quotenkurs wurde nicht rekonstruiert.

**Entscheidender Test.** Für eine kontrollierte Wiederholung ausschliesslich die späteren Minuten ändern. Vor deren Verfügbarkeit müssen Signale, Aufträge, Mengen und Ausführungen gleich bleiben. Den Originalbestand unverändert halten.

## Nachrechnung der Kosten

Order 5 kostet beim Einstieg 13,58 USD. Die Ausstiege 14 und 26 betreffen 905 und 1.811 Stück. In den Trades `T00000003` und `T00000015` werden 4,525 und nochmals 13,58 USD Einstiegsgebühr abgezogen. Für den Rest wären 9,055 USD korrekt.

| Rechnung über 31 Ausführungen bei Stücksaldo null | USD |
|---|---:|
| Erlöse minus Kaufwerte | 26.604,91 |
| Summe der Originalgebühren | 226,88 |
| Netto aus Ausführungen, bestätigt durch LEAN | 26.378,03 |
| Summe der 20 lokalen Tradezeilen | 26.356,52 |
| Zu viel abgezogen, neun Teilverkäufe | 21,508125 |

Das bestätigt die Abrechnung dieser Ausführungen. Ob die simulierten Ausführungen zeitlich zulässig waren, ist eine eigene Prüffrage.

## Wie die CSV entstand

Der Hauptagent hat alle am Prüftag vorhandenen `outputs/*/run_manifest.json` und `outputs/smoke/runs/*/run_manifest.json` ausgewertet. Die Tabelle enthält 26 Ordner, teils Wiederholungen. Die GUI-Datenbank zählt separat 20 Einträge. Die Dateien wurden ausschliesslich gelesen.

- 24 Statuswerte `ok`, ein Fehler und ein übersprungener Lauf. Vier erfolgreiche Läufe hatten keine Fills. Vier weitere enthielten offene Stücke. Die restlichen 16 ergaben bei der Gebührenprüfung jeweils eine Abweichung zwischen 1,71 und 96,64 USD. Neun verschiedene SHA-256-Werte der Rohdateien belegen neun verschiedene Dateiinhalte. Die Werte sind keine unabhängigen Strategiestichproben.
- In den 20 Verzeichnissen mit LEAN-Ereignissen wurden alle Ereignisse mit nicht null ausgeführter Menge als Mehrfachmenge aus Symbol, Order-ID und vorzeichenbehafteter Stückzahl mit dem Export verglichen. Bei zehn historischen Läufen fehlten Ausführungen. Keiner der drei QBTS-Testläufe im Dezember hatte diese Mengendifferenz.
- Bei allen 3.982 exportierten Ausführungen über diese 20 Ordner entsprach die exportierte Abgabezeit der Signalzeit und wich vom tatsächlich vorhandenen LEAN-Ereignis `submitted` ab. Diese Zahl enthält Wiederholungen. `LEAN_invalid` zählt Ereignisse mit Status `invalid`. Ein solches Ereignis ist separat zu erklären.
- `Matcher_Restmenge` ist die exportierte offene Stückzahl. `Differenz_USD` entspricht Brutto minus Netto aus den Trades abzüglich summierter Gebühren der lokalen Rohfills. Der Abgleich nutzt `scripts/check_run_fees.py` und verlangt vollständig geschlossene Mengen. Eine leere Zelle bedeutet fehlenden oder nicht anwendbaren Nachweis. Bei sechs der 16 Gebührenchecks fehlen zusätzlich LEAN-Ereignisse im Export. Der Gebührenvergleich belegt daher nur die interne Differenz auf der exportierten Grundlage.
- Die Quellrevision und der verwendete Image-Digest historischer Läufe bleiben offen. Die aktuellen Gegenproben und die Beobachtungen aus archivierten Ergebnissen sind unterschiedlich belastbar.
