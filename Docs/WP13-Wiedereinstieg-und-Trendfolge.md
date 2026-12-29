# WP13 · Wiedereinstieg, Gewinnsicherung und Trendfolge

27. Dezember 2026 · `feature/V3.0` · [WP12](WP12-Stops-und-Ausstiege.md) · [Regelblatt](Strategieregeln-v3.md) · [Einzelpositionen](../scripts/study_exits.py) · [Portfolios](../scripts/validate_formation_sample.py)

**Die Standardregeln bleiben unverändert.** Nach dem gescheiterten TSLA-Pivot vom 6. November 2024 erfasst der neue Wiedereinstieg die Bewegung am Folgetag. Ein einfacher Ausbruch über das 20-Tage-Hoch erreicht im selben Minutendatensatz exakt dieselbe Kaufminute und denselben Ausführungspreis. In vier grösseren Fünfminuten-Portfolios bringt ein zusätzlicher Wiedereinstieg neben dieser einfachen Regel keinen einzigen weiteren Kauf.

**Das grösste offene Problem liegt in der Vorauswahl.** Bei 88 der 97 Käufe der einfachen Fünfminutenregel hatte die WP9-Formation am betreffenden Tag keinen Kandidaten für diesen Titel. Ob die Vorauswahl Verluste vermeidet oder Gewinner verpasst, wechselt mit dem Zeitraum. Auch die frühe Absicherung kann erhebliche Folgeverluste auslösen. Keine Variante hat damit eine Freigabe für Renditevergleiche.

Die [Folgeuntersuchung WP14](WP14-Breakout-Filteranalyse.md) trennt die Einstiegsmarke von den zehn Formationsbedingungen und untersucht Einzelchancen und Portfolios getrennt.

## 1 · Was sich einstellen lässt

Die Schalter stehen im Szenarioentwurf, in Parameterserien und in [validate_warmup.py](../scripts/validate_warmup.py) zur Verfügung. Die früheren Vorgaben und Experiment-IDs bleiben bei unveränderten Optionen erhalten. Alle drei Varianten sind eigene technische Hypothesen.

| Versuch | Parameter und Vorgabe | Entscheidung |
|---|---|---|
| Zweiter Versuch nach einem Stop | Beide Strategien · `reentry_after_stop=false` · `--reentry-after-stop` | Nur ein am Kauftag ausgeführter Stop, der den Bestand des Titels vollständig schliesst, eröffnet am nächsten Börsentag eine Chance. Keine Kette nach einem erneuten Fehlversuch. |
| Gewinnsicherung ab 2 R | Beide Strategien · `breakeven_after_2r=false` · `--breakeven-after-2r` | 1 R je Aktie ist der tatsächliche durchschnittliche Kaufkurs abzüglich Anfangsstop. Schliesst die reguläre Sitzung mindestens 2 R über dem Kauf, steigt der Stop ab der ersten regulären Kerze der nächsten Sitzung auf den Kaufkurs. Der Schluss wirkt niemals rückwirkend auf das Tagestief. |
| Ganze Position dem Trend folgen lassen | Nur Common Breakout · `partial_exit_enabled=true` · `--no-partial` | Ohne regulären Drittelverkauf entfällt auch dessen automatischer Stop-Anstieg. Der Anfangsstop, ein etwaiges Übernachtlimit und der Ausstieg über die gleitende Linie bleiben aktiv. Beim Pivot wurde separat SMA10 gegen SMA20 geprüft. |

Der **Wiedereinstieg** verlangt nach dem abgeschlossenen Vortag weiterhin alle eingestellten Universumsfilter. Das neue Signal braucht weder eine neue Formation noch einen weiteren Pivot mit Kurssprung und Volumenbestätigung. Nach den ersten fünf vollständigen Handelsminuten muss der Schluss einer späteren Kerze strikt über dem Vortageshoch und dem Hoch dieser fünf Minuten liegen. Bei Minutendaten zählt der Minutenschluss, bei Fünfminutendaten der Fünfminutenschluss. Gröbere Daten sind für diesen Versuch gesperrt.

Der Anfangsstop entspricht dem bis zum Signal beobachteten Tagestief. Die normale Risikogrenze und die verfügbaren Plätze gelten weiterhin. Bei gleichzeitigem Signal hat der reguläre Kauf Vorrang. Ein Zusatzkauf neben einer bestehenden oder reservierten Position ist ausgeschlossen. Eine Teilveräusserung, ein Verkauf nach einem Kauf unter dem Stop, ein späterer Tagesstop und ein Testende qualifizieren sich nicht. Im Protokoll verbindet `reentry_of` den Versuch mit dem ursprünglichen Kauf. Der Zusatz `|retry` unterscheidet ihn von der normalen Fünfminutenstufe.

**Ausführung.** Die Order wird frühestens auf der nächsten echten Kerze ausgeführt. Eine Kurslücke, die Verzögerung, Gebühren und Slippage können auch bei einem Stop auf Kaufniveau zu einem Verlust führen. Alle folgenden Beträge sind Nettoergebnisse in USD nach modellierten Kosten. Die Zeitangaben gelten für New York.

## 2 · Einzelpositionen aus WP12

In jedem Vergleich ändert sich genau eine Einstellung. Die Risikogrenzen der Einzeltitel stammen aus den jeweiligen WP12-Läufen. Die Beträge gelten für den gesamten Zeitraum inklusive späterer Käufe. Ein Strich bedeutet, dass es für diese Kombination keinen Lauf gab.

| Titel und Zeitraum | Kontrolle | Wiedereinstieg | Stop ab 2 R | Ohne Drittelverkauf bzw. Pivot SMA10 |
|---|---:|---:|---:|---:|
| HOOD · 03.–27.06.2025 | −931,46 | −931,46 | – | – |
| PLTR · 30.10.–12.11.2024 | −1.507,02 | −1.507,02 | – | – |
| SMCI Pivot · 14.–21.05.2025 | −55,29 | −55,29 | – | – |
| SOXL · 02.–31.07.2025 | +1.777,24 | +1.777,24 | −1.361,77 | +1.842,36 |
| TSLA Pivot · 24.10.–12.11.2024 | −1.282,92 | +2.776,12 | −464,25 | – |
| UBER Pivot · 02.–22.08.2022 | −407,56 | – | −102,00 | +1.257,58 |

Für TSLA und SMCI galt der Volumenvergleich mit den ersten fünf Minuten der 20 vorangegangenen Sitzungen, für UBER mit den ersten 20 Minuten. Alle drei verlangten einen frischen Durchbruch beim ursprünglichen Pivot. UBER verwendete weiterhin die gelockerte Stop-Grenze von 1,5. TSLA und SMCI hatten 30 % Positions- und Übernachtlimit, SOXL 60 % und 30 %, jeweils mit Kostenreserve. SOXL ist ein gehebelter ETF. Die übrigen Einzeltitel behalten ihre WP12-Einstellungen.

**Sechs Chancen, ein Kauf.** HOOD, SMCI, SOXL und zweimal PLTR blieben laut Entscheidungsjournal ohne bestätigten Auslöser. PLTR hatte am 31. Oktober zusätzlich einen normalen Kauf. Dieser war kein Wiedereinstieg nach der neuen Regel. Bei TSLA führte der Stop vom 6. November am Folgetag zu einem neuen Signal. Um 09:42 lag der Minutenschluss von 289,98 über 289,59 vom Vortag und 289,96 aus der Eröffnung. Der Kauf von 102 Stück um 09:43 zu 289,16451 erfolgte bereits wieder unter der Schwelle. Der Stop lag bei 285,53. Nach drei Übernachtverkäufen wurden die letzten 89 Stück am Testende veräussert. Die zusätzliche Position brachte +4.059,03 USD. Die Differenz der gerundeten Gesamtbeträge kann um einen Cent abweichen.

**Warum ein früherer Stop teuer werden kann.** Beim ersten TSLA-Kauf werden aus −756,19 USD mit der 2-R-Regel +67,62 USD. Beim zweiten Kauf steigt dadurch die Stückzahl und der Verlust leicht. Bei SOXL sinkt der Gewinn der ersten Position von +2.636,84 auf +1.570,21 USD. Durch den früheren Ausstieg werden weitere Käufe möglich. Der Kauf am 8. Juli liegt bereits unter dem Stop und muss in der nächsten Minute geschlossen werden. Insgesamt entstehen sieben Positionen statt zwei. Eine isolierte Nachrechnung nur des ersten Verkaufs übersieht diese Wirkung.

### TSLA bis zum regulären Verkauf

Die separate [Syncster-Datei aus WP12](WP12-Stops-und-Ausstiege.md) dient ausschliesslich der Diagnose. Für jeden Endtermin liefen Kontrolle und Wiedereinstieg ab 24.10.2024 auf denselben Kursen. Die ausgepackten LEAN-Handelsdaten wurden je Sitzung per Prüfsumme verglichen. Alle früheren Sitzungen stimmen auch in den längeren Zeiträumen überein. Die Referenzdatei wurde separat aufbereitet. Deshalb unterscheiden sich die Pfade in den Laufmanifesten.

| Ende | Sitzungen | Ohne Wiedereinstieg | Mit Wiedereinstieg | Nur der neue Kauf | Letzte Verkaufsursache |
|---|---:|---:|---:|---:|---|
| 12.11.2024 | 14 | −1.291,91 | +2.441,02 | +3.732,93 | Testende |
| 11.12.2024 | 34 | −1.291,91 | +10.555,98 | +11.847,89 | Testende |
| 13.01.2025 | 54 | −1.291,91 | +8.357,45 | +9.649,36 | SMA20 |

In dieser Quelle kam der Kauf erst um 10:01 zu 292,02594 USD für 101 Stück zustande. Die Abweichung vom Primärbestand um 18 Minuten zeigt die Abhängigkeit von der Datenquelle. Nach dem zweiten erzwungenen Verkauf wurde die Beobachtung um weitere 20 Sitzungen verlängert. Am 31.12.2024 lag der Schluss bei 403,64 unter der SMA20 von 418,9085. Nach den Übernachtverkäufen gingen die übrigen 71 Stück am 02.01.2025 um 09:31 zu 389,375215 USD aus dem Bestand. Die drei Endtermine messen denselben Kauf. Die Verlängerung war eine nachträgliche Untersuchung.

## 3 · Welche Käufe die Formation ausschliesst

Die [feste Liste](../scripts/prepare_formation_sample.py) umfasst die 32 Titel aus WP7 und 32 weitere vor der Datenprüfung festgelegte Namen. Drei Zeiträume stammen aus WP12, dazu kommt ein vergleichbares Oktoberfenster 2023. Beide Regeln verwenden innerhalb eines Zeitraums und einer Quelle dieselben Titel und Dateien. Grundlage für die Auswahl sind vollständige reguläre Sitzungen während der 103 vorangehenden Handelstage und bis zum Ende der Auswertung. Im eigentlichen Lauf benötigt die einfache Regel nur 21 Tage Vorlauf. Die Eingabedateien sind gleich, der Hash der gesamten Aufbereitung kann dadurch abweichen.

- **WP9-Formation** prüft unter anderem Impuls, Konsolidierung, Kontakt mit steigenden SMA10/20 und Volumenrückgang. Der Kauf erfordert nach den ersten fünf Minuten einen Anstieg über deren Hoch.
- **20-Tage-Hoch** ersetzt die Formation durch das höchste Hoch der letzten 20 abgeschlossenen Sitzungen. Die spätere Kerze muss sowohl dieses Niveau als auch das Hoch der ersten fünf Minuten übertreffen. Bei beiden normalen Einstiegen genügt das Kerzenhoch. Eine Schlussbestätigung gilt hier nur für die separate Wiedereinstiegsregel.
- **Portfolio** startet je Lauf neu mit 100.000 USD, 1 % Risikobudget je Kauf, maximal zehn Positionen, 10 % je Titel bei der Stückzahlberechnung und Kostenreserve. Kein zusätzliches Übernachtlimit. Die Ausführung verwendet fünf Basispunkte Slippage und 0,005 USD Gebühr je Aktie mit einem Minimum von 1 USD pro Order.

Die Spalten «Käufe» zählen ausgeführte Einstiege. «Ohne Formation» zählt Käufe der einfachen Regel ohne WP9-Kandidaten für denselben Titel und Handelstag. «Beide» zählt gemeinsame Kauftage pro Titel unabhängig von der Uhrzeit. Es handelt sich um zwei vollständige Regelpakete. Welcher einzelne Filter den Unterschied verursacht, lässt sich daraus noch nicht ableiten.

| Quelle und Zeitraum | Titel | WP9 Käufe | WP9 netto | 20-Tage-Käufe | 20 Tage netto | Ohne Formation | Beide |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 min · 02.–22.08.2022 | 10 | 1 | −300,42 | 7 | −1.196,24 | 7 | 0 |
| 1 min · 24.10.–10.11.2023 | 4 | 0 | 0 | 2 | −126,14 | 2 | 0 |
| 1 min · 24.10.–12.11.2024 | 3 | 1 | −101,36 | 6 | +1.500,09 | 6 | 0 |
| 1 min · 02.–31.07.2025 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 5 min · 02.–22.08.2022 | 36 | 5 | −1.094,19 | 27 | +3.091,20 | 26 | 1 |
| 5 min · 24.10.–10.11.2023 | 31 | 0 | 0 | 14 | −1.452,16 | 14 | 0 |
| 5 min · 24.10.–12.11.2024 | 29 | 3 | +1.506,41 | 21 | +8.267,60 | 19 | 2 |
| 5 min · 02.–31.07.2025 | 48 | 19 | +4.116,66 | 35 | +1.849,62 | 29 | 3 |

**TSLA und NVDA.** WP9 kaufte in diesen Portfolios keinen der beiden Titel. Am 07.11.2024 kaufte die einfache Regel TSLA im Minutenportfolio um 09:43 zu 289,16451 USD, genau wie der neue Pivot-Wiedereinstieg. Die Stückzahlen und Ausstiegsregeln unterscheiden sich. In der Fünfminutenreihe kaufte sie um 09:50 zu 288,414135 USD. Im selben Fünfminutenfenster kamen von den +8.267,60 USD insgesamt +1.015,21 von TSLA und +3.614,73 von COIN. Bei NVDA erzielte die einfache Regel in den Fünfminutenfenstern 2022 und 2023 zusammen nur Verluste. In den beiden späteren Fünfminutenfenstern fiel NVDA bereits bei der Datenprüfung heraus.

**Datenabdeckung.** Je Quelle wurden 64 Titel × 4 Zeiträume geprüft. Bei den Primärminuten bestanden 18 von 256 Kombinationen mit 269 Titel-Handelstagen. 176 waren lückenhaft, 53 widersprüchlich, acht durch Splits ausgeschlossen und eine fehlte. Identische Doppelzeilen werden zusammengefasst. Für Juli 2025 blieb nur XOM. Die vorbereiteten Fünfminutendaten lieferten 144 Kombinationen mit 2.388 Titel-Handelstagen. 107 waren unvollständig und fünf fehlten. Keine der beiden Auswertungen meldete unlesbare Jahresdateien.

Vollständige Fünfminutenbalken belegen keine vollständigen Rohminuten. Der vorbereitete Bestand reicht bis 31.07.2025, ist bereits splitbereinigt und enthält eine historische Jahresvorauswahl. Die Kursbasis folgt [WP11](WP11-Historische-Aktienauswahl.md), mit `split_adjustment_mode=none`. Die Verfügbarkeit über den gesamten späteren Testzeitraum wird hier rückblickend geprüft. Das ist eine weitere Auswahlverzerrung. Das tatsächliche damalige Anlageuniversum ist nicht belegt. Beide Auflösungen bleiben getrennt.

## 4 · Getrennte Ausstiegstests im Fünfminutenportfolio

Jede Spalte ändert genau eine Einstellung der einfachen 20-Tage-Regel. Der Kontrolllauf wird pro Zeitraum einmal gezählt. Gleiche Daten- und Programmhashes, Image, Liste und Risikoeinstellungen sind Voraussetzung. Den Kontostand und spätere Kaufmöglichkeiten berechnet LEAN nach jeder Variation neu.

| Zeitraum | Kontrolle | Wiedereinstieg | Stop ab 2 R | Ohne Drittelverkauf | Käufe mit / ohne Teilverkauf |
|---|---:|---:|---:|---:|---:|
| August 2022 | +3.091,20 | +3.091,20 | +3.169,52 | +832,91 | 27 / 22 |
| Oktober 2023 | −1.452,16 | −1.452,16 | −2.436,34 | −572,37 | 14 / 13 |
| Oktober 2024 | +8.267,60 | +8.267,60 | +8.267,60 | +8.623,72 | 21 / 21 |
| Juli 2025 | +1.849,62 | +1.849,62 | +1.849,62 | +2.830,72 | 35 / 29 |

- **Wiedereinstieg.** 17 der 21 zusätzlichen Kandidaten blieben ohne bestätigten Auslöser. Drei waren bereits durch einen Kauf belegt, bei einem war das Positionslimit erreicht. Preise, Zeiten, Mengen, Gebühren und Verkaufsgründe blieben in allen vier Paaren gleich. Diese Zusatzregel hat auf der einfachen Basis bisher keinen nachgewiesenen Mehrwert.
- **Gewinnsicherung.** 16 Stopps wurden angehoben. Nur in zwei Perioden änderten sich die Ausführungen. Der grössere Effekt war eine Verschlechterung im Jahr 2023. Zusammen mit SOXL spricht das gegen eine pauschale Aktivierung.
- **Trendfolge.** In drei Fenstern liegt das Ergebnis ohne Drittelverkauf höher, im August 2022 um 2.258,29 USD tiefer. Die Regel lässt mehr Kapital gebunden. Aus 97 Käufen werden 85. Bei der Kontrolle sind 16 Verkäufe durch das Laufende erzwungen, ohne Teilverkauf 19. Eine Bewertung braucht längere Beobachtung bis zu regulären Ausstiegen.

**Nächster Versuch.** Zuerst eine getrennte, vor der Auswertung festgelegte Stichprobe mit längerer Nachbeobachtung. Bei identischem Auslöser jeweils nur einen Formationsfilter hinzufügen, Ablehnungsgrund und spätere Entwicklung getrennt protokollieren. Den Pivot-Wiedereinstieg gegen den einfachen Ausbruch am selben Tag mit gleichen Positionsgrenzen testen. Ein erneuter Erfolg nur bei TSLA wäre keine ausreichende Begründung für eine zusätzliche Regel.

## 5 · Prüfnachweis und Wiederholung

Selbstprüfung mit Python 3.13.12 und Docker auf Git-Basis `17b4eb07fa40dc5b6497cc5139466229accf07bf` mit lokalen Änderungen. Der Hash des Anwendungscodes unter `src/backtester` ist `160938870a50243f6ca454d995d7b35fb0c60c63ddc6be09f7bbc1794911fab6`. Die Skripte und Tests liegen ausserhalb dieses Hashs. Image `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`.

- Ausgewertet wurden 16 Einzeltitelläufe aus Primärminuten, sechs separate TSLA-Referenzläufe, 16 Portfolioläufe für die Formation und zwölf weitere für Ausstiege und Wiedereinstieg. Die Kontrollen wurden jeweils nur einmal gezählt. Alle 50 Läufe durchliefen Konvertierung, LEAN, Verarbeitung, Zuordnung und Kennzahlen erfolgreich. 46 Läufe sind als `restricted` und vier als `no_trades` gekennzeichnet. Die unabhängige M4-Abnahme steht aus.
- 12.921 Tagesbalken, 891 tägliche Kontowerte, 1.119 Orderabsichten, 2.238 Orderereignisse, 1.119 Ausführungen, davon 466 Käufe und 653 geschlossene Teilmengen. Der letzte reale Balken reichte jeweils bis zum Testende. Keine Ausführung auf der Signalkerze oder nach dem letzten Kurs, keine offenen Restpositionen und keine Treffer vorberechneter Ganztagesindikatoren. Die Gebühren der 46 Läufe mit Handel stimmen mit den geschlossenen Teilmengen überein. Alle Kontowerte stimmen auf einen Cent mit Bargeld plus gehaltenen Stücken zum letzten regulären Kurs überein.
- 12.921 fehlgeschlagene Quote-Anfragen und 50 SPY-Anfragen, keine fehlgeschlagene Anfrage nach Handelsbalken. Die Ausführung erfolgt mit Handelsbalken ohne historische Geld- und Briefkurse. Die Datenprüfung belegt die technische Verarbeitung. Sie kann weder reale Ausführungspreise noch historische Börsenzulassungen garantieren.
- Der separate Rauchtest mit lokaler Vorbereitung und Docker ergab 66 Tagesbalken und null Ausführungen. Die bekannte NVDA-Lücke vom Mai 2024 bleibt ausgewiesen. Beim ersten Prüflauf für August 2022 wurde der letzte Fünfminutenbalken irrtümlich um 15:55 erwartet. LEAN verwendet hier auch für aggregierte Balken die letzte Minute vor Schluss. Nach der Korrektur wurde der betroffene Versuch wiederholt. Rauchtest und doppelter Versuch sind in den 50 Läufen ausgeklammert.

### Lokale Berichte

Die Ergebnisse liegen unter `outputs/validation`. Die zwölf Portfoliovergleiche heissen `wp13-<Startdatum>-<Typ>-<Kennung>.json`. Sie führen zugelassene und ausgeschlossene Titel, Dateiprüfsummen, Parameterbelege und die genauen Laufverzeichnisse auf.

| Startdatum | 1m | 5m | management |
|---|---|---|---|
| 2022-08-02 | `224ab39d7a` | `1d77fe4ffc` | `45bcc60ee0` |
| 2023-10-24 | `8787c1ce80` | `30572c8b9e` | `21cc2e953b` |
| 2024-10-24 | `a75c0a3ca1` | `dc4c8509b4` | `01ce55cd32` |
| 2025-07-02 | `748f0877b4` | `36fe5e3e79` | `09ab56fe3d` |

`wp13-exits-final.json` enthält die 22 Einzeltitelläufe samt Käufen, Verkäufen, Daten und Verweisen auf den ursprünglichen Stop. Die Endungen der Laufverzeichnisse vom 26.12.2026 UTC stehen in der folgenden Tabelle.

| Titel | Kontrolle | Wiedereinstieg | 2 R | Trend |
|---|---|---|---|---|
| HOOD | `800d35575a` | `03ca79c7b5` | – | – |
| PLTR | `9f2c442884` | `15aaff8148` | – | – |
| SMCI | `a0c67694c3` | `0fcc645915` | – | – |
| SOXL | `ebe3ca9817` | `4c954b748f` | `2f25b1fda3` | `1aac8c3986` |
| TSLA | `5b4a68861c` | `ed8ccd98df` | `b53f7d6463` | – |
| TSLA Referenz bis 12.11. | `2267035bfb` | `ca6cbda6d3` | – | – |
| TSLA Referenz bis 11.12. | `35e95854de` | `68f41e34af` | – | – |
| TSLA Referenz bis 13.01. | `ed0dde361b` | `5e5aaac6e5` | – | – |
| UBER | `86bf2acb0e` | – | `3cd89923bf` | `45f8d44a97` |

### Befehle ab Projektwurzel

Die gespeicherten Vergleiche lassen sich ohne Docker prüfen. Die Kontenprüfung liest die lokalen LEAN-Kursdateien. Der Einzelpositionsbericht liest zusätzlich die zugrunde liegenden Minuten und prüft deren Hashes.

```powershell
$python = '.\.venv\Scripts\python.exe'
$reports = Get-ChildItem -LiteralPath outputs/validation -Filter 'wp13-20*.json' -File | Select-Object -ExpandProperty FullName
& $python -B scripts/validate_formation_sample.py --verify $reports
$pilots = Get-Content -Raw -LiteralPath outputs/validation/wp13-exits-final.json | ConvertFrom-Json
$folders = $pilots | ForEach-Object { Join-Path outputs/validation/runs $_.run }
& $python -B scripts/study_exits.py $folders --output outputs/validation/wp13-recheck.json
```

Der folgende Ausschnitt zeigt eine Wiederholung für den Herbst 2024. Neue Minutenextrakte benötigen einen freien Zielordner. Für eine neue Ausstiegsserie den vom zugehörigen Fünfminutenlauf ausgegebenen Dateinamen verwenden. Der hier gezeigte Pfad bezieht sich auf den dokumentierten Kontrolllauf.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -B scripts/prepare_formation_sample.py --start 2024-10-24 --end 2024-11-12 --output outputs/validation/wp13-repeat-2024
& $python -B scripts/validate_formation_sample.py --start 2024-10-24 --end 2024-11-12 --minutes outputs/validation/wp13-repeat-2024
& $python -B scripts/validate_formation_sample.py --start 2024-10-24 --end 2024-11-12
& $python -B scripts/validate_formation_sample.py --start 2024-10-24 --end 2024-11-12 --management-of outputs/validation/wp13-2024-10-24-5m-dc4c8509b4.json
& $python -B scripts/validate_warmup.py --variant wp9 --mode acceptance --symbol TSLA --setup pivot --feed outputs/validation/wp11-TSLA-20241024 --start 2024-10-24 --end 2024-11-12 --same-window 5 --fresh-cross --max-position 0.3 --max-overnight 0.3 --reserve-costs --reentry-after-stop
& $python -B scripts/validate_warmup.py --variant wp9 --mode diagnostic --symbol TSLA --setup pivot --reference-file outputs/validation/wp7-reference/TSLA.parquet --start 2024-10-24 --end 2025-01-13 --same-window 5 --fresh-cross --max-position 0.3 --max-overnight 0.3 --reserve-costs --reentry-after-stop
```
