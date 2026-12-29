# Arbeitsstand WP16 bis WP19

29. Dezember 2026 · [Plan](Entwicklungsplan-WP15-WP19.md) · [Alpha 3 und Laufumgebung](WP15-Abnahme.md) · [WP17-Versuchsplan](WP17-Versuchsplan.md) · [WP19-Entwurf](WP19-Versuchsplan.md)

Die folgenden Gegenproben sind technisch reproduzierbare Diagnosen. Die Versionsziele ab Alpha 4 bleiben offen. Die Skripte schreiben unabhängig von den Quelldaten in lokale Prüfverzeichnisse. Die Notierungen und die Rohdaten der Anbieter sind vom Git-Stand ausgeschlossen.

## WP16 · Eine Quellenwahl ändert einen Einstieg

Die anschliessende [Ursachenprüfung mit getrennten Eingriffen](WP16-Ursachenpruefung.md) ordnet die Nettodifferenz der einzelnen QBTS-Eröffnungsminute zu. Sie erklärt auch die Wirkung der fehlenden NVDA-Minuten auf das Journal. Die folgenden Zahlen dokumentieren weiterhin den ursprünglichen gemeinsamen Eingriff.

Der Abruf über die verbundene Alpaca-Paper-Trading-Datenquelle am 29.12.2026 zwischen 15:35 und 15:38 UTC umfasste 42 Symbol-Tage mit unbereinigten SIP-Minuten, 325 QBTS-Einzelabschlüsse und 44 historische Quotes. Alle 181 erneut abgerufenen SIP-Kerzen vom 07.01. bis 31.07.2025 stimmen bei vier Preisnachkommastellen und Volumen mit dem [Bericht](https://chatgpt.com/share/6b33ba57-4b58-83eb-974d-21d7cd1c27db) überein. Die Vergleichsspalten der Primärprobe und von Syncster stammen aus dessen CSV. Die Primärprobe wurde zusätzlich gegen die sieben lokalen Monatsdateien geprüft.

| Fälle | Vergleich mit SIP | Volumen gleich | OHLCV gleich |
|---|---|---:|---:|
| 34 Konfliktminuten | Primärprobe | 32 | 7 |
| 64 eindeutige Nachbarminuten | Primärprobe | 61 | 13 |
| 77 fehlende QBTS-Minuten | Syncster | 77 | 77 |
| 5 fehlende NVDA-Minuten am 31.03. | Syncster | 0 | 0 |
| 1 QBTS-Eröffnung am 07.05. | Primärprobe | 1 | 0 |

Die fünf NVDA-Minuten enthalten bei SIP insgesamt 8’501’264 Aktien, bei Syncster 3’819’553. Die Ursache ist offen. Für QBTS um 09:30 New Yorker Zeit ergibt die Rekonstruktion mit T-gekennzeichneten Preisen eine Eröffnung und ein Hoch von 7,14 USD, ohne diese Preise 7,12 USD. Tief 7,05, Schluss 7,06 und Volumen 48’521 bleiben gleich. Das Rechenbeispiel ist auf die angetroffenen Kennzeichnungen von Tape A beschränkt. Es beweist weder die Regeln beider Lieferanten noch den damaligen Empfangszeitpunkt. Siehe [Alpaca zur Kerzenbildung](https://docs.alpaca.markets/us/docs/market-data-faq#how-are-bars-aggregated).

### Getrennte LEAN-Gegenproben

**Erste Prüfung.** Die 60 zusätzlichen QBTS-Minuten im Zeitraum 01.03.–30.07.2025 wurden in einer Kopie der Syncster-Referenz entfernt. In sechs Läufen waren die Ausführungen mit und ohne diese 60 Minuten auf derselben Quelle identisch. Auf dem gemeinsamen Zeitraster ergibt der Quellenwechsel von den lokalen Primärminuten zu Syncster beim Breakout 500,73 gegenüber 462,36 USD netto, beim Pivot 1’455,75 gegenüber 1’470,34 USD. Das Archiv liegt unter `outputs/validation/sensitivity/b57b8034ccf440dd94382f1d667a3efa`.

**Zweite Prüfung.** Die vier Portfolios vom 01.01. bis 31.07.2025 umfassen je 144 Sitzungen in AAPL, NVDA, QBTS und TSLA. Ausgangspunkt ist die Primärprobe des Berichts. Bei Konflikten wurden Hoch, Tief, Gesamtvolumen und das Vorkommen von Eröffnung und Schluss in den Quellzeilen geprüft. Deren Zeitfolge bleibt hypothetisch. Im zweiten Bestand wurden ausschliesslich die 181 Prüfstellen mit SIP belegt. Die 74 vollständig unterbrochenen Minuten blieben in beiden Beständen ausgespart. Für jede Variante wurden die fünf Stufen, Orderzeiten, Gebühren, Tagesbewertungen, Kursabdeckung und Indikatorzugriffe geprüft. Beide Strategien verwenden die gelockerten Diagnoseregeln aus `validate_reference.py` mit zwei Plätzen und ohne Kurs-, Liquiditäts- oder ADR-Schwellen.

| Strategie | Käufe / Ausführungen je Bestand | Netto Primärprobe USD | Netto SIP-Probe USD | Abweichende Ausführungen |
|---|---:|---:|---:|---:|
| Common Breakout | 173 / 392 | 5’530,97 | 5’547,19 | 10 |
| Episodic Pivot | 109 / 218 | 1’549,49 | 1’549,49 | 0 |

- Am 07.05. verschiebt sich das QBTS-Kaufsignal von 09:54 auf 09:55 und die Ausführung von 09:55 auf 09:56. Die Stückzahl sinkt von 986 auf 863. Der Stop von 7,02 USD und die Verkaufszeit 11:02 bleiben gleich. Bei vier späteren Positionen weicht die Stückzahl jeweils um eine Aktie ab.
- Am 31.03. wechselt bei NVDA die 60-Minuten-Entscheidung in beiden Strategien von `ENTRY_NOT_TRIGGERED` zu einer Ablehnung. Beim Breakout greift das Positionslimit, beim Pivot die Mindestlücke. Es entsteht kein weiterer Kauf.
- Das Ergebnis misst den gemeinsamen Eingriff in die 181 Prüfstellen. Der Einfluss jeder Minute für sich, die historische Zulassung von Aktien und die tatsächliche Verfügbarkeit der Preise bleiben offen. Es gab keine automatische Korrektur des Marktbestands.

Das zweite Archiv liegt unter `outputs/validation/sip-sensitivity/fd66c0495b1540f0976c04fe2aef0b61`. In beiden Archiven stehen Quellen und Prüfsummen in `inputs.json`, Ergebnisse und Nachweise in `comparison.json`. Es gilt der zweite Quellcode-Stand aus der [WP15-Selbstprüfung](WP15-Abnahme.md).

## WP17 · Welche Preise lassen sich einordnen?

Für die 104 archivierten WP14-Portfolios wurde jede Ausführung gegen die zugehörige Kerzenspanne geprüft. 310 auffällige Ausführungen entsprechen 44 unterschiedlichen Kombinationen aus Symbol, Zeitpunkt und Seite. Wiederholungen in mehreren Varianten sind keine unabhängigen Beobachtungen. Der Vergleich verwendet Nominalstückzahlen und Nominalpreise, zum Kauf den Briefkurs, zum Verkauf den Geldkurs. Die letzte Quote im vorangehenden Minutenfenster darf zeitlich höchstens bis zur Ausführung reichen.

| Befund | Marktzeitpunkte mit Symbol und Seite | Ausführungen |
|---|---:|---:|
| Quote höchstens eine Sekunde alt und angezeigte Grösse ausreichend | 35 | 257 |
| Quote älter als eine Sekunde | 3 | 20 |
| Angezeigte Grösse zu klein | 6 | 33 |

Eine Sekunde und 100 Aktien je Round Lot sind Diagnoseannahmen. [Alpaca beschreibt die Quote-Felder](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data#quotes). Bei sechs der 257 zuordenbaren Fälle war das Modell günstiger als die Quote. 53 Fälle bleiben ungeklärt. Von den 142 Stop-Verkäufen weisen neun veraltete und zwei zu kleine Quotes auf. Die Kennzeichnungen der Quotes, Latenz, Ausführungstiefe, Auktionen, verkürzte Sitzungen und Wiederaufnahme nach Pausen sind noch gesondert zu prüfen. Das 5-Basispunkte-Modell bleibt unverändert.

### Hoch oder Schlusskurs

Acht neue Portfolios mit identisch ausgewählten Titeln und identischen Kosten. Links steht jeweils das Hoch, rechts die Schlussbestätigung. Drawdown und mittlere tägliche Kapitalbindung sind Prozentwerte. Die [vorab festgelegte Bedingung](WP17-Versuchsplan.md) wird in beiden Validierungsquartalen verfehlt.

| Quartal | Käufe | Netto USD | Maximaler Drawdown | Bindung | Später / entfallen / neu |
|---|---:|---:|---:|---:|---:|
| 2019 Q4 | 11 / 11 | 318,21 / −1’200,91 | 1,605 / 2,483 | 5,48 / 5,11 | 4 / 0 / 0 |
| 2021 Q1 | 57 / 52 | −3’564,01 / −4’119,15 | 6,624 / 6,626 | 21,41 / 19,95 | 21 / 8 / 3 |
| 2022 Q2 | 13 / 12 | −2’412,64 / −2’679,58 | 2,843 / 3,140 | 3,59 / 3,37 | 6 / 1 / 0 |
| 2024 Q1 | 20 / 13 | 1’200,63 / 2’667,93 | 3,303 / 2,785 | 7,41 / 7,24 | 3 / 7 / 0 |

Die Schlussbestätigung verpasst 16 Käufe, darunter zwei Nettogewinner nach Zusammenfassung der Teilverkäufe. Das betrifft KSS am 11.01. und M am 12.01.2021. Hinzu kommen drei andere Käufe. Die vollständigen Listen nach Symbol und Signaltag stehen in `outputs/validation/wp17-lean/confirmation.json`. Das bessere letzte Quartal reicht für einen Regelwechsel nicht aus.

## Lokale Wiederholung

Die Eingaben sind unter `outputs/validation/wp16-17` archiviert. SHA-256 der lokalen CSV ist `e079f6c55d7e5442c5f0fa4ae44a2ab39d6b9ca7badfe8d1b79e69b61503299a`. Die Prüfsummen der beiden Antwortarchive stehen in `report/evidence.json`. Das Skript kann mit `--cache` ohne Netzwerk wiederholen. Der optionale Abruf mit `--fetch` verwendet die Umgebungsvariablen `APCA_API_KEY_ID` und `APCA_API_SECRET_KEY`. Diese direkte HTTP-Variante wurde mit simulierten Antworten getestet. Der echte Abruf erfolgte über die verbundene Datenquelle.

```powershell
$python = '.\.venv\Scripts\python.exe'
$cache = 'outputs/validation/wp16-17'
$sample = Join-Path $cache 'BacktesterV3_Alpha2_Minutenabgleich.csv'
$old = Join-Path $env:TEMP 'BacktesterV3-WP14-20261227'
& $python scripts/audit_sip.py outputs/validation/wp16-replay --minutes $sample --cache $cache --runs outputs/validation/wp14-final/B-runs.csv --archive $old
& $python scripts/validate_minute_sensitivity.py --reference outputs/validation/syncster-eff0dac5/QBTS.parquet --halts outputs/validation/qbts-halts-2025.csv
& $python scripts/validate_sip_sample.py $sample (Join-Path $cache 'sip.json') outputs/validation/qbts-halts-2025.csv
& $python scripts/run_filter_study.py outputs/validation/wp17-repeat --variants control control_close --jobs 1
& $python scripts/report_confirmation.py outputs/validation/wp17-repeat
```

## WP18 · Archiv und historische Zulassung

Für den [StockScanner](https://github.com/looptech21/StockScanner/blob/6af96ec19f683693b881bbe905df913246fd844c/src/ace_suite/signal_contract.py) ist ein Signalformat vorhanden. Ein täglich ausführbarer Export mit Aufnahme- und Ausschlussentscheidungen fehlt. Das folgende Beispiel zeigt die zusätzlich erwartete Hülle. Keine Zugangsdaten in die Parameter aufnehmen.

```json
{
  "session": "2025-05-07",
  "scanner_version": "synthetic",
  "parameters": {"min_price": 5},
  "data_asof_utc": "2025-05-07T12:00:00Z",
  "status": "ok",
  "signals": [{
    "entity_type": "ticker", "entity_id": "ABC", "security_id": "1",
    "signal_type": "breakout", "horizon": "daily_swing",
    "asof_ts": "2025-05-07T12:01:00Z", "decision": "include",
    "features_json": {"close": 12.1}, "score": 70, "confidence": 0.5
  }]
}
```

`archive_watchlist.py` nimmt die tatsächliche UTC-Erfassungszeit. Ein Archiv gilt nur am vorgesehenen Handelstag vor 09:30 New Yorker Zeit als rechtzeitig. Historische Beispiele bleiben verspätet. Leere Listen werden als `empty` erfasst. Bei `failed` muss der Export eine Fehlermeldung und eine leere Liste liefern. Dateien werden mit Zeit und Inhaltsprüfsumme exklusiv neu angelegt. Das schützt vor Überschreiben durch das Skript. Eine externe unveränderliche Aufbewahrung wurde nicht eingerichtet.

`reconstruct_listings.py` verwendet eine Ereignisdatei mit `security_id,symbol,effective_date,known_at_utc,status`. Erlaubt sind `listed`, `otc` und `delisted`. Für die historische Auswahl gilt der vorherige reguläre Börsenschluss als Informationsgrenze. Die Archivierung kann dieselbe Datei optional zur Identitätsprüfung zum Erfassungszeitpunkt einlesen.

```powershell
& $python scripts/archive_watchlist.py scanner.json outputs/watchlists --session 2025-05-07 --listings events.csv
& $python scripts/reconstruct_listings.py events.csv outputs/validation/listings-example --start 2025-01-02 --end 2025-07-31
```

Geprüft wurden synthetisch die verkürzte Sitzung am 03.07.2025, der Feiertag, verspätete Meldungen, spätere Datenentfernung, Symbolwechsel, OTC, Wiederverwendung und Delisting. `alias_retired` kennzeichnet die Deaktivierung des alten Kürzels. Die Ausgabe erzeugt keine Verkaufserlöse. Die historische Jahresauswahl bleibt bis zu einem belegten vollständigen Ereignisbestand einschliesslich Kapitalmassnahmen und bis zur unabhängigen Prüfung gesperrt für `mode=all`. Ein automatischer täglicher Scan wurde nicht eingerichtet.

## WP19 · Nächste Entscheidung

Der [Entwurf für Common Breakout](WP19-Versuchsplan.md) legt vier Gruppen, Zeitgrenzen, Marktvergleich und Entscheidungskriterien fest. Vor einer bestätigenden Auswertung fehlen das geprüfte Universum, eine unabhängige M4-Abnahme und der Nachweis einer ungesichteten Stichprobe nach Juli 2025.
