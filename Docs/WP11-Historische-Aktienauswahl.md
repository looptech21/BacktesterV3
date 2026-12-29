# WP11 · Historische Aktienauswahl und Folgetests

26. Dezember 2026 · `feature/V3.0` · [Ausgangsbefund](Strategiekritik-01.md) · [Bisherige Strategieregeln](Strategieregeln-v3.md) · Zeiten in New York

Die Folgeuntersuchung zu den Verlusten und verpassten Einstiegen steht in [WP12 · Stopps und Ausstiege](WP12-Stops-und-Ausstiege.md).

**Einzeltitel lassen sich genauer prüfen. Die Freigabe für eine marktweite Renditeauswertung bleibt offen.** Am 25.10.2018 besteht NVDA den 5-USD-Filter mit dem damaligen Schluss von 199,32 USD. Der Ausbruch über das Hoch der letzten 20 Sitzungen bei 292,76 USD bleibt aus. Die früher gefundenen 237 Unterschiede am Preisfilter lassen keinen Schluss auf die Zahl entgangener Käufe zu.

## WP11 · Was der Scanner wissen darf

### Stücke, Preise und Gebühren

Der vorbereitete Bestand ist auf den 31.07.2025 bereinigt. Bei NVDA enthält ein Kurs von 2018 bereits die beiden späteren Splits 4 zu 1 und 10 zu 1. Im [Prüfcode](../src/backtester/engine/historical.py) bestimmt das Build-Manifest, welche Ereignisse bereits eingerechnet sind. Die Quellen bleiben schreibgeschützt, `split_adjustment_mode=none` bleibt Pflicht.

1. Auf einer Arbeitskopie werden die Auswirkungen von Splits **nach dem Testende bis einschliesslich zum Build-Horizont** entfernt. Preis mal Faktor, Volumen geteilt durch Faktor. Das passiert vor der Rundung für LEAN und gilt für Vorlauf, Konvertierung, Cache und die Wiedergabe neuer Läufe im Chart. Im Beispiel ergeben 4,983 × 40 genau 199,32 USD. Die Dollarumsätze bleiben vor der Rundung gleich.
2. Innerhalb des Tests behalten Bestand, Kursreihe und Gewinnrechnung eine gemeinsame Stückeinheit zum Testende. Der Preisfilter rechnet den abgeschlossenen Vortag in die damals gültigen Stücke um. Bei einem Split am Handelstag selbst kann der Vortagsfaktor daher vom Faktor für den Kauf abweichen. Kursverhältnisse bleiben auf einer durchgehenden Basis.
3. Käufe und Teilverkäufe müssen ganze damalige Aktien ergeben. Gebühren richten sich nach den tatsächlich handelbaren Stücken. `lean_fills_raw.json` enthält dafür `nominal_qty`, `nominal_price` und `share_factor`. Im synthetischen Test kosten 4.000 Recheneinheiten vor dem Faktor 40 für 100 Aktien 1 USD, nach beiden Splits für 4.000 Aktien 20 USD. Der Lauf prüft die Gebühren nochmals aus den Ereignisdaten.

Das ursprüngliche Manifest enthält für das Splitarchiv nur Dateimetadaten. Für diesen Build ist die geprüfte lokale Fassung mit SHA-256 `abd0d4e907dcfa0332d3e7c96c4a74d5eb30c516ba9fe0d29a675140bead81f8` im Code hinterlegt. Das sichert die Wiederholbarkeit der lokalen Prüfung. Für andere Builds braucht das Manifest `split_events_sha256`. Ein unbekanntes Archiv, doppelte Ereignisse am selben Tag, eine Überschreitung des Horizonts oder ein unbereinigter Split im Rohdatenfenster sperren die Auswertung. Bei laufendem Handel sind nur ganzzahlige Vorwärtssplits unterstützt. Für Reverse Splits und Bruchteile fehlt die Abrechnung eines möglichen Barausgleichs.

### Börsenstatus und verfügbare Titel

Der optionale Pfad `data.listing_history_file` bzw. `--listing-history` erwartet eine CSV mit Statusänderungen. Dieses Beispiel verwendet fiktive Daten.

```csv
symbol,effective_date,known_at_utc,status
ABC,2024-01-02,2023-12-29T14:00:00Z,listed
ABC,2024-04-01,2024-04-01T20:01:00Z,otc
ABC,2024-04-04,2024-04-02T15:00:00Z,delisted
```

Entscheidend sind zwei Zeitpunkte. Die Änderung muss am geplanten Handelstag wirksam sein und spätestens zum regulären Schluss des Vortags veröffentlicht worden sein. Das gilt auch bei frühem Schluss. Bei mehreren Meldungen zählt die jüngste wirksame Änderung und dann die letzte bereits bekannte Veröffentlichung. Die OTC-Meldung vom 01.04. kommt eine Minute nach Schluss und kann den Scan für den 02.04. nicht verändern.

Mit Datei sperren fehlende Nachweise und Delisting neue Käufe. OTC sperrt bei `exclude_otc=true`. Der bestehende Ausstieg bleibt aktiv. Ohne Datei weist die Oberfläche `unverified_fixed_list` aus. Eine jährliche Vorauswahl kann spätere Informationen enthalten. Lokal fehlt eine vollständige, historisch datierte Liste einschliesslich verschwundener Titel und Instrumentenwechsel. Deshalb bleibt `mode=all` gesperrt. Eine nachgereichte CSV für wenige Titel behebt die Auswahlverzerrung des Gesamtbestands nicht.

### Vier marktweite Unterbrechungen

Der [NYSE-Bericht, S. 5–6](https://www.nyse.com/publicdocs/nyse/markets/nyse/Report_of_the_Market-Wide_Circuit_Breaker_Working_Group.pdf) dokumentiert die 15-minütigen Stopps im März 2020. Die [Minutenprüfung](../src/backtester/analysis/minute_audit.py) und die [Sitzungsprüfung](../src/backtester/analysis/market_data.py) berücksichtigen sie automatisch.

| Tag im März 2020 | Beginn der Pause | Vollständig ausgefallene Minuten, jeweils einschliesslich |
|---|---|---|
| 09.03. | 09:34:13 | 09:35–09:48 |
| 12.03. | 09:35:44 | 09:36–09:49 |
| 16.03. | 09:30:01 | 09:31–09:44 |
| 18.03. | 12:56:17 | 12:57–13:10 |

Die Rohminuten aus der Strategiekritik bestätigen bei TSLA und NVDA je viermal 14 fehlende volle Minuten. Damit sind 112 fehlende Symbolminuten erklärt. Die teilweise gehandelten Randminuten bleiben prüfpflichtig. Eine zusätzliche Lücke oder ein Handel mitten in der Pause sperrt weiterhin den strengen Lauf. Es entstehen keine künstlichen Kerzen. Für weitere belegte marktweite Ereignisse akzeptiert die bisherige Halt-Datei als Symbol auch `*`.

## Optionale Risikoregeln

Die alten Szenarien behalten ihre Kennungen, wenn alle neuen Schalter auf ihren Vorgaben bleiben. Die Kennung allein belegt keine identische Ausführung. Dafür sind zusätzlich Code, Eingaben und LEAN-Image massgeblich. Alle folgenden Schalter sind im Szenarioeditor für Einzeltests und Varianten verfügbar.

| Einstellung | Wirkung |
|---|---|
| `execution.max_position_fraction` | Anteil am Kontowert pro Titel bei der Kaufplanung. Bereits gehaltene Stücke aller Teilpositionen zählen mit. Gleichzeitige Reservierungen für denselben Titel können das Budget nur einmal verwenden. |
| `execution.reserve_trading_costs` | Innerhalb des Stop-Budgets Kosten für Kauf und einen Stop-Verkauf einschliesslich Mindestgebühren und modellierter Slippage vorsehen. Weitere Teilverkäufe oder Kurssprünge können mehr kosten. |
| `execution.max_overnight_fraction` | Zwei Quellkerzen vor regulärem Schluss wird der abzubauende Überhang aus dem dann bekannten Kurs bestimmt. Ausstehende Verkäufe werden abgezogen. Die Ausführung erfolgt frühestens auf der Folgekerze. |

Die Grenzen sind Planwerte. Spätere Kurse können sie überschreiten. `lean_runtime_debug.json` enthält Spitzen- und Schlussgewichte pro Titel. Die Laufkennzahlen enthalten `peak_position_fraction` und die gemessenen Abweichungen `overnight_limit_breaches`. Ein Überschreiten des Übernachtziels wird als Qualitätsgrund ausgewiesen. Die Spitze beruht auf beobachteten Kerzenschlüssen und erfasst keine Bewegung innerhalb der Kerze.

## Optionale Strategieregeln

**Common Breakout.** Die Schwelle 100 auf 140 gilt jetzt als genau 40 %. Die Wahl `setups.common_breakout.breakout_level_mode` trennt drei Verfahren. `opening` behält die bisherige Eröffnungsspanne. `base` verlangt zusätzlich das Überschreiten des Hochs der erkannten Konsolidierung. `high_20` ersetzt die Formation durch das höchste Hoch der letzten 20 abgeschlossenen Sitzungen. Auch dann muss das Eröffnungshoch überwunden werden. Mit `confirm_close=true` muss der Schluss der aktuellen Quellkerze strikt über der Schwelle liegen. Auf einem Minutenfeed ist das ein Minutenschluss, auch bei einer längeren Eröffnungsspanne.

**Episodic Pivot.** Bei `setups.episodic_pivot.opening_volume_basis=daily` bleibt die bisherige Bezugsgrösse bestehen. `same_window` vergleicht die ersten N vollständigen regulären Minuten mit dem Durchschnitt desselben Fensters der vorherigen 20 Sitzungen. Fehlende Beobachtungen sperren die Bestätigung. Diese Variante benötigt `window_end` und ist mit `ah_pm_mode=full` unvereinbar. Bei `require_fresh_cross=true` muss der Schluss der unmittelbar vorangegangenen Kerze höchstens am Eröffnungshoch liegen und das aktuelle Hoch darüber. Ein bereits weit über der Schwelle laufender Kurs genügt damit allein nicht.

Die Varianten sind technische Hypothesen. Ein nachweisbarer Informationsvorsprung, eine historisch korrekte Rangliste relativer Marktführer und eine zeitlich belegte Nachrichtenüberraschung bleiben offen. Die ursprünglichen WP9-Varianten bleiben als Kontrollen verfügbar.

## Zehn Kontrollläufe

Alle Beträge sind USD nach Gebühren und modellierter Slippage. Die Spalte «Ausführungen» umfasst Käufe und Verkäufe. Die Zahlen erlauben keinen Vergleich der Ertragskraft. Die Auswahl der Fälle war bekannt, die Zeiträume überlappen sich und teils wurden mehrere Regeln gemeinsam geändert.

| Fall | Zeitraum | Einstellung | Ausführungen | Netto | Laufende ab `20261226T` | Datenhash, gekürzt |
|---|---|---|---:|---:|---|---|
| NVDA | 25.–29.10.2018 | Hoch von 20 Sitzungen, 5 min | 0 | – | `222152762290Z_2e7e60d8f3` | `ff4d1cdd5e` |
| NVDA | 03.–12.06.2024 | wie oben, Split im Test, nur Diagnose | 3 | +2.872,37 | `222226153291Z_7c80daefdc` | `bb622aa47a` |
| AAPL, NVDA, TSLA | 01.–31.05.2024 | Rauchtest, 5 min | 0 | – | `222116025331Z_e7001631ab` | `15e678c0c3` |
| HOOD | 03.–27.06.2025 | Breakout WP9 | 2 | −931,46 | `222108871749Z_800d35575a` | `b8b2d1c86f` |
| PLTR | 30.10.–12.11.2024 | Breakout WP9, Basishoch und Schluss | 0 | – | `222411574034Z_0292207b5f` | `285bdfdac3` |
| SOXL | 02.–31.07.2025 | Breakout WP9, 60 % beim Kauf, 30 % über Nacht, Kostenreserve | 7 | +1.777,24 | `222336399590Z_ebe3ca9817` | `3a89743c35` |
| TSLA | 24.10.–12.11.2024 | Pivot WP9, 1× Tagesvolumen bis Minute 20 | 0 | – | `222302229102Z_031cc24d9b` | `efa8bebb20` |
| TSLA | 24.10.–12.11.2024 | Pivot mit gleichem Zeitfenster von 5 min, erneutes Kreuzen, 30 % / 30 %, Kostenreserve | 6 | −1.282,92 | `222225090680Z_5b4a68861c` | `94de9b6f22` |
| SMCI | 14.–21.05.2025 | wie TSLA mit 5 min | 2 | −55,29 | `222150240740Z_a0c67694c3` | `074c2283b3` |
| UBER | 02.–22.08.2022 | Pivot mit gleichem Zeitfenster von 20 min, erneutes Kreuzen, Stop-Multiplikator 1,5 | 2 | −407,56 | `222444317530Z_86bf2acb0e` | `b0f3b008dc` |

### Was sich aus den Einzelfällen lernen lässt

- **NVDA.** LEAN kaufte am 04.06.2024 nominal 44 Aktien und verkaufte am 07.06. davon 15. Die verbleibenden 29 wurden am 10.06. durch den Split zu 290 und am 12.06. verkauft. Gebühren 1,00 + 1,00 + 1,45 USD. Der Vorlauf am 16.05. und der 12.06. haben jeweils zehn ungeklärte Minuten. Der strenge Modus sperrt den Fall. Der Diagnoselauf prüft nur die Abrechnung. Die Lücke vom 16.05. betrifft auch den Rauchtest.
- **HOOD.** Die Spitzenbelegung lag bei 87,36 % trotz leerem Schlussbestand. Am 03.06. um 09:47 und 10:46 überschritten die 5- und 60-Minuten-Stufen ihr Hoch. Der Tageskauf war bereits verbraucht. Im Journal steht zweimal `ENTRY_ALREADY_USED`. Zum Vergleich blieben bei PLTR alle sechs Stufen der beiden Kandidatentage ohne den erforderlichen Ausbruch über 45,14 USD.
- **SOXL.** Der Kauf um 09:34 am 02.07. umfasste 2.422 Aktien. 1.234 gingen um 15:59, weitere elf am verkürzten 03.07. um 12:59 aus dem Bestand. Die Spitze lag bei 61,40 %, die gemessenen Schlussgewichte bei 30,0050 % und 30,0216 %. Beide Abweichungen sind im Bericht vermerkt. Am 08.07. folgte der reguläre Teilverkauf von 392 Aktien, am 23.07. der Verkauf der übrigen 785 Aktien.
- **TSLA.** Am 24.10. und 06.11. waren nach 20 Minuten nur 0,588 bzw. 0,437 durchschnittliche Tagesvolumina erreicht. Die ersten fünf Minuten erreichten dagegen das 3,566- bzw. 2,969-Fache der üblichen ersten fünf Minuten. Die Variante kaufte am 24.10. um 09:36 und am 06.11. um 09:37. Die erste Position verlor einschliesslich zweier Reduktionen 756,19 USD, die zweite 526,73 USD. Der erste Restbestand war am 04.11. verkauft, der zweite Kauf am 06.11. um 09:53 ausgestoppt. Mehr erkannte Einstiege garantieren keine Teilnahme an der späteren Rally. Die Dateihashes des TSLA-Bestands sind identisch. Der Datenhash im Manifest schliesst zusätzlich die für die Variante berechnete Volumenhistorie ein.
- **SMCI und UBER.** Trotz 5,66-fachem Volumen im Fünfminutenvergleich wurde SMCI nach dem Kauf um 09:36 bereits um 09:38 ausgestoppt. UBER dient mit bewusst gelockerter Stop-Grenze als technische Kontrolle. Der Multiplikator 1,5 wird nicht zum Standard.

## Wiederholung und Prüfnachweis

Die Rohminuten aus dem Primärbestand liegen getrennt vom vorbereiteten Fünfminutenbestand. Die folgenden Befehle gelten ab dem Projektordner. Die Extraktion ist bei schon vorhandener, geprüfter Kopie entbehrlich.

```powershell
.\.venv\Scripts\python.exe -B scripts/prepare_selected_minutes.py --symbols TSLA --start 2024-07-26 --end 2024-11-12 --rth-only --output outputs/validation/wp11-TSLA-20241024
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol TSLA --setup pivot --feed outputs/validation/wp11-TSLA-20241024 --start 2024-10-24 --end 2024-11-12 --mode acceptance --variant wp9
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol TSLA --setup pivot --feed outputs/validation/wp11-TSLA-20241024 --start 2024-10-24 --end 2024-11-12 --mode acceptance --variant wp9 --same-window 5 --fresh-cross --max-position 0.3 --max-overnight 0.3 --reserve-costs
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol PLTR --setup breakout --feed outputs/validation/wp10/PLTR --start 2024-10-30 --end 2024-11-12 --mode acceptance --variant wp9 --breakout-level base --confirm-close
```

Für beide NVDA-Läufe wurden im Szenarioeditor verfügbare Einstellungen direkt an `run_pipeline` übergeben. Feste Liste NVDA, vorbereitete `bars/5m`, nur reguläre Handelszeit, Vorlauf aktiv, Pivot aus, `breakout_level_mode=high_20`, `entry_ladder_minutes=[5]`, sonst Standardwerte. 2018 mit `quality_mode=acceptance`, 2024 mit `diagnostic`. Alle Einzelkonfigurationen samt Eingangsnachweisen stehen lokal unter `outputs/validation/runs` im jeweiligen Laufordner. Git-Basis der zehn Läufe ist `17b4eb07fa40dc5b6497cc5139466229accf07bf`, Python-Stand `19c6c8f2af4006bfd4cbbdca2dfb5f41928facfe2e32d35f39a0bec76bc67f80` und Image `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`.

**Selbstprüfung.** Lokale Konvertierung mit `smoke_lean.py --prepare-only` und Docker-Rauchtest getrennt erfolgreich. Alle zehn Läufe absolvierten Konvertierung, LEAN, Einlesen, Zuordnung und Kennzahlen. Geprüft wurden 175 Tagesbalken, 22 Orderabsichten, 44 Orderereignisse, 22 Ausführungen und 14 geschlossene Teilpositionen. Keine offenen Reststücke, keine vorab berechneten Ganztagesindikatoren, keine unlesbaren Jahresscheiben. In allen Fällen reicht der letzte echte Kurs bis zum Testendtag. Jede Ausführung erfolgte nach dem Signal und spätestens beim letzten Kurs. Zahlungsströme aus Rohdaten, Gebühren, geschlossene Positionsteile und Nettokennzahlen stimmten überein. `check_run_fees.py` fand bei NVDA, SOXL und TSLA keine Abweichung. 175 fehlgeschlagene Quote- und zehn SPY-Anfragen, keine fehlgeschlagene Trade-Dateianfrage. Die Ausführungen basieren auf gehandelten Kerzen. Historische Geld- und Briefkurse sind unbestätigt.

317 Tests bestanden, drei Warnungen aus `vbuild`. Abhängigkeiten, geänderte Python-Dateien und `git diff --check` geprüft. Der projektweite Ruff-Lauf meldete 21 Befunde ausserhalb der Änderung. Browserprüfung mit temporärer Datenbank für Szenariofelder, Datenprüfung, CSV und historische Ergebnisse. Keine breit angelegte Parametersuche oder unabhängige M4-Abnahme.

**Nächster belastbarer Vergleich.** Historische Instrumenten- und Börsenlisten einschliesslich Delistings beschaffen und gegen die reale Tagesabdeckung prüfen. Die Kandidatenliste vor Kenntnis des Handelstages festhalten und spätere Ausfälle gesondert ausweisen. Danach Kostenannahmen mit Quotes prüfen, je Versuch nur eine Regel ändern und die festgelegten Varianten in bisher ungenutzten Zeiträumen gegen das einfache 20-Tage-Hoch bzw. den unveränderten Pivot testen.
