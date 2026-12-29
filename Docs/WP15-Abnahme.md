# WP15 · Technische Selbstprüfung für Alpha 3

29. Dezember 2026 · [Entwicklungsplan](Entwicklungsplan-WP15-WP19.md) · [Prüfbericht zu Alpha 2](https://chatgpt.com/share/6b33ba57-4b58-83eb-974d-21d7cd1c27db) · [Folgeuntersuchungen](WP16-WP19-Arbeitsstand.md)

**Entscheidung.** Die acht Gegenproben sind im Projekt abgesichert. Die Standardstrategie und das Kostenmodell von LEAN bleiben unverändert. M4 ist offen. Die historische Jahresauswahl, Lücken und die fehlende unabhängige Handelsprüfung begrenzen die Verwendung auf Diagnosen. Die Anwendung lässt diese Ergebnisse weder für Ranking noch für den Trader Score zu.

## Geprüfte Änderungen

| Bereich | Gegenprobe und Ergebnis |
|---|---|
| Herkunft | Ein umbenannter Bestand mit Build-Manifest ergibt wie das Original 199,32 USD und 100 Aktien im LEAN-Export. Widersprüchliche Rohdaten- und Build-Manifeste, eine zweite Splitbereinigung und ein unpassendes Splitarchiv sperren die Verarbeitung. Ein völlig unmarkierter Rohdatenordner ist allein am Inhalt der Kurse nicht als umbenannter Build identifizierbar. |
| Nominalkurs | Der Filter verwendet den regulären Vortagesschluss aus der Quelle vor der LEAN-Rundung. Der synthetische 5-USD-Fall bleibt bei Ende vor, zwischen und nach zwei Splits zugelassen. Die Strategie erhält den Wert der abgeschlossenen Sitzung. Die Positionseinheiten beziehen sich weiterhin auf das Laufende. |
| Stop und Kosten | Eröffnung zu 103, Tief 95, Stop 99, Signal 09:35, Verkauf 09:40 New Yorker Zeit. Die isolierte Rechnung mit der alten Slippage ergibt −11,70 USD. Mit der zum Kauf bekannten Eröffnung als Kostenbasis ergeben sich −11,991 USD. Ein später geänderter Kerzenschluss ändert die Rechnung nicht. Bei einem Schlusskauf zählt das vorangehende Tief nicht. |
| Verengung | Beide Berechnungswege vergleichen Dezimalspannen strikt. Zwei gleiche Zehn-Cent-Spannen fallen sowohl einfach als auch zehnfach skaliert durch. |
| Vorprüfung | Bei beiden Strategien trennt die Sammelprüfung Szenarien mit und ohne Wiedereinstieg. Beide Reihenfolgen liefern auf 15-Minuten-Daten dieselbe Sperre für den Wiedereinstieg. |
| Episodic Pivot | Bei `same_window` müssen die letzten 20 Börsensitzungen vollständig vertreten sein. Ein fehlender Tag oder ein fehlendes Eröffnungsvolumen führt zu `EP_WINDOW_HISTORY_MISSING` mit Datum. Ein älterer Tag kann die Lücke nicht ersetzen. |
| Journal | Zeit, Ereignisfolge und bei alten Protokollen die Reihenfolge im Archiv entscheiden. Eine spätere Einreichung ohne Ausführung ergibt `submitted_unfilled`. Frühere Ablehnungen bleiben erhalten. Endgültige Ablehnungen bleiben sichtbar. Ausgeführte Stücke haben Vorrang. |
| Compare | Fehlende oder widersprüchliche Nachweise zu Code, Daten, Image oder aufgelösten Symbolen werden ausgeschlossen. Zeitraum, tägliche Bewertungen und Qualitätsfreigabe werden weiterhin geprüft. |

## Wiederholung der Einzelstudie

Gleiche Eingabedateien und Prüfsummen, Auswahl, Zeiträume und Kostenparameter wie bei [WP14](WP14-Versuchsplan.md). Die neue Rechnung ändert die Kostenbasis für auf die Eröffnung verschobene Käufe und Verkäufe. Die vier zusätzlichen Quartale wiederholen Teile der Zeitreihe und gehen nicht doppelt in das Ergebnis von A ein.

- 105’459 Prüfzeilen, davon 15’218 mit je 57 Fenstern. Von 867’426 Fenstern ändern 192 ihre Filtermerkmale auf 110 Prüfzeilen. Die Vorauswahl bleibt gleich. Ein anderer Profilsatz bei SLB am 19.02.2021 erscheint zweimal, im Validierungsblock und in der Quartalswiederholung. Es gab dort keinen Ausbruch.
- In 15’786 Entscheidungen bleiben Status, Signal und Kaufzeit gleich. Alle sieben auf den Folgetag verschobenen Käufe wurden verglichen. Bei CRWD, MSFT, NFLX, ORCL am 07.04.2020, TSLA und WMT bleibt der Ausstiegszeitpunkt gleich. Bei ORCL am 20.04.2020 erfolgt der Verkauf um 09:40 statt um 09:50. Netto ändert sich der Fall von −19,11346 auf −22,75164 USD.
- Bei 13 Zeilen ändert sich das Nettoergebnis einschliesslich der korrigierten Kosten verschobener Verkäufe. Die Summe der 1’041 abgeschlossenen Kontrollchancen in A sinkt um 3,491295 USD auf 13’443,005916 USD. Das ist eine Summe separater Einzelpositionen. Die WP9-Differenz je Chance verschiebt sich von −0,042403 auf −0,042376 Plan-R.

Im LEAN-Portfolio für Januar bis März 2021 mit 34 Titeln stimmen Kaufzahlen, Ausführungen und Nettowerte mit dem archivierten WP14-Ergebnis überein. Die weiteren 100 alten Portfolios wurden für die Quote-Prüfung ausgelesen. Eine vollständige Neuberechnung aller 104 Varianten erfolgte nicht.

| Profil | Käufe | Ausführungen | Netto USD |
|---|---:|---:|---:|
| Kontrolle | 57 | 133 | −3’564,01 |
| WP9 | 11 | 27 | −259,53 |
| Nur Verengung | 35 | 80 | −2’270,53 |
| Kompression | 33 | 76 | −2’104,14 |

## Ausführung und Nachweise

Ausgangspunkt der Läufe war `4f2cbb956017263ef44aab10141e70821f2d8e42` mit lokalen Änderungen. Die Laufmanifeste halten die tatsächlich gemessenen Prüfsummen fest. Der vorbereitete Bestand reicht bis 31.07.2025 und blieb schreibgeschützt mit `split_adjustment_mode=none`. Für die Minutentests dienten die getrennten lokalen Referenzbestände.

- LEAN-Image für alle neuen Docker-Läufe war `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`.
- Quellcode bei WP15-Quartalsläufen, GUI und ersten Referenzfällen war `5ae0eb4e934a521803b453f0dbaf612eafe88822bd559f2443d36f8dc420c20d`.
- Nach Ergänzung der expliziten WP17-Kontrolle war der Quellcode bei erneutem Smoke-Test und Breakout, der Minuten-Gegenprobe und den acht WP17-Läufen `a38652440c864c210e7951f17c33b0cc11ed774916a5e36d2ec5603dd6ebf5b5`.

Alle fünf Pipeline-Stufen der folgenden Fälle meldeten Erfolg. In den Rohjournalen stimmen die Anzahlen der Orderabsichten und Ausführungen überein. Kein Treffer der vorbereiteten Ganztagesindikatoren und keine unlesbare Jahresdatei. Letzte Kursdaten jeweils am letzten angegebenen Handelstag bis 16 Uhr New Yorker Zeit.

| Fall und Zeitraum | Tagesbalken | Ausführungen / Orderereignisse | Beobachtung |
|---|---:|---:|---|
| AAPL, NVDA, TSLA, 01.–31.05.2024, 5 Minuten | 66 | 0 / 0 | Ingestion geprüft. Eine reguläre NVDA-Lücke, 67 erfolglose Datenanfragen, darunter kein fehlendes Trade-ZIP. |
| QBTS Breakout, 01.03.–30.07.2025 | 104 | 88 / 176 | Sechs Teilverkäufe, 167,685 USD Gebühren, keine Gebührenabweichung, +500,733253 USD netto. |
| QBTS Pivot, gleicher Zeitraum | 104 | 36 / 72 | +1’455,750003 USD netto. |
| AAPL und QBTS, 01.06.–20.07.2025 | 66 | 6 / 12 | Schlussverkauf am Freitag, 18.07., vor dem Sonntagsende. |
| Dieselben Titel und Daten ohne Glattstellung | 66 | 4 / 8 | Zwei offene Lose mit 203 Aktien. Realisiert −144,09488 USD, offen +301,45578 USD. |

Die separate GUI-Datenbank unter `outputs/validation/gui/e1cd7f21532240b29f511ec0b937b53b` enthält einen Einzellauf und eine Vierergruppe vom 01.06. bis 30.07.2025. Je zwölf Ausführungen, Referenz und Wiederholung beide −49,695855 USD. Alle drei Kostenvarianten änderten das Ergebnis. Design, Compare und Results wurden auf einer Kopie geladen. Kein Browser-JavaScript ausgeführt.

Bei der abschliessenden Kontrolle von 35 abgeschlossenen Läufen inklusive Wiederholungen und Folgeuntersuchungen lagen alle Ausführungen innerhalb der beobachteten Kursdaten. Bei `rth` wurde die tägliche Bewertung anhand des regulären Schlusses nachgerechnet. Bei `full` endet die Datei nach dem regulären Schluss. Deshalb war die Prüfung mit dem regulären Schlusskurs für diese Dateien ungeeignet. Mit dem letzten gelieferten Kurs stimmen die Tageswerte auf weniger als einen Cent überein. Im offenen Fall beträgt die Differenz zum regulären Schluss am 18.07. rund 19,82 USD. Diese Bewertungszeit ist vom regulären Strategiescan zu unterscheiden.

## Wiederholung ab Projektwurzel

Windows mit Python 3.13.12. `pip check` erfolgreich, 386 Tests bestanden, drei Veraltungswarnungen aus `vbuild`. Ruff ist für die geänderten Python-Dateien sauber. Der Gesamtlauf meldet weiterhin 21 Befunde in unveränderten Dateien. Die Laufarchive bleiben lokal. Für neue Studien jeweils einen freien Ausgabeordner verwenden.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m pip check
& $python -m pytest -q
& $python -m ruff check src tests scripts
& $python scripts/smoke_lean.py --prepare-only
& $python scripts/smoke_lean.py
foreach ($case in 'breakout','pivot','weekend','open') { & $python scripts/validate_reference.py $case }
& $python -I -B scripts/check_run_fees.py outputs/validation/runs/diagnostic_breakout_20261229T154431188651Z_871e487d91
& $python scripts/validate_gui_sweep.py
$old = Join-Path $env:TEMP 'BacktesterV3-WP14-20261227'
& $python scripts/study_filter_positions.py outputs/validation/wp15-positions $old
& $python scripts/compare_filter_positions.py outputs/validation/wp14-positions outputs/validation/wp15-positions
& $python scripts/run_filter_study.py outputs/validation/wp15-lean --quarters 2021Q1 --variants control wp9 only_tightening compression --jobs 2 --verify
```

Die Gebührenprüfung oben verweist auf den geprüften Lauf. Für neue Läufe den vom Breakout-Skript ausgegebenen Pfad einsetzen. Zum Neurechnen der Quartale einen neuen Pfad angeben und `--verify` weglassen.
