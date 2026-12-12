# Marktdaten und zeitliche Verfügbarkeit

[Zur Entscheidung](README.md) · Perspektive `market-data-engineer`

Der Agent hat den Konverter, die Quellenauswahl und sechs Symbole anhand von sieben Jahresdateien für fünf Minuten untersucht. Der LEAN-Agent und der Hauptagent haben die Zeitstempel separat geprüft. Datenbasis ist `D:\Backtest_data\processed_splitadjusted_OHLCV_1m5m15m1h1d`. Codepfade beginnen bei `src/backtester/`. Aussagen über den Gesamtbestand lassen sich aus der Stichprobe nur für die dokumentierten Auswahlregeln ableiten.

## D1 · P0 · Fünfminutenkurse werden zu früh sichtbar

**Sehr stark belegt.** Der Konverter schreibt den kompletten Balken mit unverändertem Zeitstempel als Minutenzeile. Die Strategie abonniert Minuten und verwendet Hoch und Tief sofort. Die spätere Verzögerung der Order verschiebt keine bereits getroffene Entscheidung. Siehe `engine/data_converter.py` Z. 114–145, 311–327, 382–389 und `engine/algorithm/QM_MVP.py` Z. 196–200, 311–328, 1684–1729, 1881–1889.

QBTS am 11. Juli 2025, New Yorker Zeit, im Dezemberlauf `horizon_qbts_20261212T182900984451Z_8f3c75d1c2` unter `outputs/smoke/runs/`

| Quelle | Beobachtung |
|---|---|
| Parquet und `20250711_trade.zip` | Im Intervall 09:30–09:35 liegen Hoch 16,05 und Tief 15,75. Das nächste Intervall endet 09:40 mit Schluss 15,73. |
| `setup_trace.json` | Die Kaufabsicht enthält um 09:31 bereits Trigger 16,05 und Stop 15,75. |
| LEAN-Ereignisse und lokaler Export | Order 1 wird um 09:36 zu 15,73 ausgeführt. |

Eine Aggregation von jeweils drei Fünfminutenintervallen traf im Jahr 2025 alle 9.192 QBTS-Viertelstundenbalken bei links beschrifteten, links geschlossenen Intervallen. Die rechts beschriftete Gegenprobe traf nur zwei. Im konkreten Intervall ab 09:30 summiert sich das Volumen auf 2.418.050. Das stützt die Interpretation als Intervallbeginn. Kritisch ist die vorzeitige Bereitstellung des vollständigen Balkens.

Die [Gegenprüfung anhand der Rohminuten](06-gegenpruefung.md) grenzt die Aussage ein. Bei Order 1 lag das Hoch bereits in der ersten Minute. Für Order 5 vom 15. Juli lässt sich der Vorgriff auf spätere Daten konkret zeigen.

**Abnahme.** Beginn, Ende und Verfügbarkeit getrennt abbilden. Die Änderung eines späteren Teilintervalls darf keine frühere Entscheidung ändern. Für 5, 15 und 60 Minuten jeweils die erste zulässige Entscheidung und Ausführung testen. Eine Einminutenregel bei ausschliesslich gröberer Quelle als unprüfbar markieren oder als eigene Variante definieren.

## D2 · P0 · Die Aktienauswahl hängt von späteren Monaten ab

**Auf Datenebene belegt.** `manifests/build_manifest.json` Z. 47 und `manifests/universe/eligibility_summary.json` Z. 2–3, 65–69 dokumentieren eine Vorauswahl im selben Jahr mit 100 aktiven Tagen und Jahresmedianen. FFAI ist in `eligibility_year=2025.parquet` mit genau 100 Tagen zugelassen. Die Kurse beginnen am 10. März. Ohne 31. Juli verbleiben 99 Tage. Die spätere Aktivität entscheidet somit mit, welche Märzkurse überhaupt im Bestand stehen. Ein konkreter FFAI-Trade wurde nicht nachgewiesen.

`config.py` Z. 31–59, 349–367 kann nur vorhandene Symboljahre auflösen. Prüfen, ob eine ungefilterte Quelle inklusive ausgeschiedener Titel wiederherstellbar ist. Bis dahin historische Tests einer vorher festgelegten Titelliste als eingeschränkt kennzeichnen.

**Abnahme.** Auswahl je Handelstag aus bis dahin verfügbaren Daten rekonstruieren. Wird der Juli vollständig entfernt oder verändert, bleiben Bestand und Signale im März identisch. Ein Datenneubau kann unabhängig von einer Software-Neuentwicklung nötig sein.

## D3 · P0 · Kursende, Lücken und veraltete ZIPs

**Historisch belegt.** Der Märzlauf `outputs/baseline_20260303T162028176631Z_edb57ab8f0` endet am 31. Dezember 2025. Die QBTS-Quelle endet am 31. Juli um 19:55 mit 17,28 USD. Vom 4. bis 21. August liegen 45 von 76 Ausführungen, davon 21 Käufe und 24 Verkäufe, alle zu 17,28. Siehe `lean_fills_raw.json` Z. 784–1884 und `failed-data-requests-20260303162033787.txt` Z. 3524–3537. Fortschreibung ist plausibel. Die interne Entstehung wurde nicht erneut ausgeführt.

Die GUI begrenzt inzwischen Vorgaben auf den Bauhorizont (`gui/services/config_service.py` Z. 242–273). `config.py` Z. 133–141 prüft die Datumsreihenfolge. Gespeicherte Konfigurationen und das letzte Kursdatum pro Titel brauchen eine eigene Prüfung. Die beiden Dezemberläufe mit Enddatum Juli haben diesen Augustbefund nicht.

**Statisches Risiko.** Für komplett weggefallene Tage wird keine neue Cache-Signatur berechnet. Der gemeinsame ZIP-Ordner kann alte Daten enthalten. Siehe `engine/data_converter.py` Z. 66–91, 292–303, 355–406, `engine/lean_runner.py` Z. 74–81, 238–240 und `engine/runner.py` Z. 125–145.

**Abnahme.** Den tatsächlich nutzbaren Zeitraum pro Titel ausweisen. Nach dem letzten echten Kurs keine neuen Signale oder Ausführungen zulassen. Offene Mengen sichtbar halten. Nach Wegfall eines Titels aus einer zweiten Konvertierung darf dessen altes ZIP für den zweiten Lauf nicht mehr verfügbar sein. Ein beschädigtes ZIP mit intakter Metadatei muss auffallen.

## D4 · P1 · Sitzung von Indikator und Kurs kann abweichen

Für QBTS am 25. Februar 2025 betrug der reguläre Schluss 5,92. Der vorberechnete SMA20 von 6,1225 ergibt bei 3 % Toleranz die Grenze 5,938825. Reguläre Schlusskurse ergeben 6,10125 und die Grenze 5,9182125. Damit wechselt die einzelne Filterentscheidung. Die weiteren Setup-Bedingungen wurden nicht unterstellt. Der untersuchte Märzlauf verwendete den vollen Feed.

**Abnahme.** Zeitfenster, Handelssitzung und Herkunft der Merkmale festhalten. Vorberechnete und laufend erzeugte Indikatoren müssen bei derselben Sitzung und Historie denselben Filterausgang liefern. Siehe `engine/data_converter.py` Z. 329–337, `engine/algorithm/QM_MVP.py` Z. 359–368, 1159–1181 und `engine/strategies/common_breakout.py` Z. 54–68, 131–149.

## Umfang und Erhaltenswertes

| Symbol | Untersuchte Tage | Auffälligkeit |
|---|---:|---|
| QBTS | 395 in 2024–2025 | Keine Jahresdateien 2018–2023. Am 12.03.2025 Abstand von 10:35 bis 11:50. |
| AAPL, NVDA, TSLA | je 144 in 2025 | Ein Abstand über fünf Minuten bei NVDA innerhalb der regulären Sitzung. |
| FFAI, AZUL | je 100 in 2025 | Viele Abstände, unterschiedliche Anfangs- und Enddaten. |

Alle sieben Dateien waren lesbar und ohne doppelte Zeitstempel. Lücken allein belegen keinen Fehler. Handelsunterbrechungen und fehlende Umsätze sind mögliche Ursachen. Pfadauflösung, Split-Sperren in `config.py` Z. 340–347 und `engine/data_converter.py` Z. 249–259 sowie die vorhandenen Signaturen sind erhaltenswert. Die ursprünglichen Splitfaktoren wurden nicht unabhängig geprüft.
