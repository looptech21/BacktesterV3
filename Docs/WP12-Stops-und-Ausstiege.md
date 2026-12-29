# WP12 · Stopps, Ausstiege und verpasste Bewegungen

26. Dezember 2026 · `feature/V3.0` · [WP11](WP11-Historische-Aktienauswahl.md) · [Regelblatt](Strategieregeln-v3.md) · [Auswertung](../scripts/study_exits.py)

Die anschliessenden LEAN-Vergleiche zu Wiedereinstieg, Absicherung und Trendfolge stehen in [WP13](WP13-Wiedereinstieg-und-Trendfolge.md).

**Den Anfangsstop vorerst beibehalten.** Im TSLA-Pivot vom 6. November bestätigte der Minutenschluss den Stop. Danach fiel die Aktie noch bis 275,62 USD. Der Ausbruch am Folgetag war eine neue Chance. Der Pivot konnte sie bei nur 0,15 % Eröffnungssprung gar nicht wahrnehmen. Beim Kauf vom 24. Oktober hatte sich dagegen ein erheblicher Buchgewinn aufgelöst. Die zwei Verluste brauchen unterschiedliche Antworten.

**Entscheidung für die Weiterentwicklung.** Zuerst eine getrennte Regel für neue Ausbrüche an Folgetagen prüfen. Für bereits profitable Positionen eine frühere Absicherung als eigene Hypothese behalten. Die bisherigen Standardregeln bleiben unverändert. Die vorab bekannten Fälle eignen sich zur Fehlersuche. Für ein Renditeranking fehlt die unabhängige Prüfung.

## 1 · Welche Verluste tatsächlich entstanden

Alle sieben regulären Einminutenläufe aus WP11 wurden übernommen. Für PLTR wurde zusätzlich die ursprüngliche WP9-Regel ohne Basishoch erneut ausgeführt, damit auch die beiden ausgeschlossenen Käufe untersucht werden können. Für die folgende Tabelle zählt pro Titel eine Ausgangsvariante mit Käufen. Die beiden Läufe ohne Einstieg und alle geänderten Regeln stehen getrennt im Laufverzeichnis unten. SOXL ist ein gehebelter ETF und dient als technischer Kontrollfall. UBER hat die in WP10 gelockerte Stop-Grenze von 1,5.

Eine Position umfasst alle Verkäufe desselben Kaufs. **1 R** ist die Differenz zwischen tatsächlichem Kaufkurs und anfänglichem Stop pro Aktie. «Hoch» und «Tief» messen den grössten günstigen bzw. ungünstigen Ausschlag in R vom Kaufkurs. Die Kaufkerze bleibt ausgeklammert, die Verkaufsminute zählt bis zum Verkauf am Kerzenschluss. Bei Teilverkäufen bleibt die Bezugsgrösse pro Aktie gleich. Ein Hoch ist kein garantierter Verkaufspreis. Netto enthält die tatsächlichen Stückzahlen aller Verkäufe, Gebühren und modellierte Slippage.

| Titel und Kauf | Letzter Verkauf, New York | Grund | Hoch in R | Tief in R | Netto USD | Kurs bis Schluss D+3 |
|---|---|---|---:|---:|---:|---:|
| HOOD 03.06.2025 | 03.06. 09:40 | Stop | 0,05 | −1,05 | −931,46 | +7,62 % |
| PLTR 30.10.2024 | 30.10. 09:43 | Stop | 0,09 | −1,63 | −1.015,87 | −6,46 % |
| PLTR 31.10.2024 | 31.10. 09:43 | Stop | 0,90 | −1,36 | −491,14 | +20,24 % |
| SMCI 14.05.2025 | 14.05. 09:38 | Stop | 2,43 | −1,57 | −55,29 | −0,19 % |
| SOXL 02.07.2025 | 23.07. 09:31 | SMA10 | 14,40 | −0,66 | +2.636,84 | +5,49 % |
| SOXL 29.07.2025 | 29.07. 11:07 | Stop | 1,21 | −1,38 | −859,60 | offen |
| TSLA 24.10.2024 | 04.11. 09:34 | Stop | 3,90 | −1,19 | −756,19 | +22,87 % |
| TSLA 06.11.2024 | 06.11. 09:53 | Stop | 0,47 | −1,39 | −526,73 | +24,44 % |
| UBER 02.08.2022 | 22.08. 15:59 | Testende | 3,33 | −0,51 | −407,56 | offen |

D+3 misst den Kurs vom letzten Verkauf bis zum Schluss der dritten folgenden Börsensitzung. Keine Kosten für eine hypothetische Position eingerechnet. Das Skript berechnet zusätzlich den Verkaufstag, D+1 und D+5. Fehlende Folgetage bleiben leer. Die beiden TSLA-Verkäufe betreffen dieselbe spätere Bewegung. Eine Summe vermeintlich entgangener Gewinne wäre irreführend.

### Drei Ursachen getrennt betrachtet

- **Einstieg.** Vier der sieben gestoppten Positionen erreichten nie +1 R. PLTR am 31.10., SMCI und TSLA am 06.11. hatten schon einen Signalschluss unter dem Auslöser und wurden auch darunter gekauft. Bei SMCI lag der Auslöser bei 45,99, der Signalschluss bei 45,83 und der Kauf bei 44,972475 USD. Dadurch schrumpfte der Abstand zum Stop von geplant 787,71 auf 125,30 USD für die gesamte Position. Der hohe Ausschlag von 2,43 R ist entsprechend vorsichtig zu lesen. Innerhalb derselben Minute sind die Reihenfolge von Hoch und Tief und ein möglicher Zwischenverkauf unbekannt.
- **Stop und Ausführung.** Fünf der sieben Berührungen wurden durch einen Minutenschluss am oder unter dem Stop bestätigt, darunter beide TSLA-Fälle. Nur bei HOOD und SMCI hätte eine Schlussbestätigung das erste Signal verzögert. Die Folgekerze konnte die Verluste vergrössern oder verkleinern. Bei PLTR am 30.10. lag der Erlös 340,09 USD unter einer Abrechnung am Stop, bei HOOD 124,43 USD darüber. Der Stop ist eine Signallinie im Modell. Es liegt keine historische Stop-Marktausführung am Schwellenpreis vor.
- **Gewinnsicherung.** Der erste TSLA-Pivot erreichte +3,90 R und endete nach zwei kleineren Übernachtverkäufen mit −756,19 USD. UBER erreichte +3,33 R und wurde durch das Testende geschlossen. Bei diesen Fällen lohnt sich eine frühere Absicherung als eigene Untersuchung. Für TSLA am 06.11. hätte die gleiche Idee nie gegriffen.

## 2 · Was beim Wechsel einer einzigen Regel passiert

Bei jedem der zwölf Vergleiche für Stop und gleitende Linie stimmen Programmstand, Image, Datenhash und alle anderen Handelsparameter überein. Alle Beträge in USD nach Kosten. «Kein Kauf» darf nicht als verbesserter Ausstieg gelten.

| Titel | Ausgangslauf | Tief des Vortags als Anfangsstop | Andere Ausstiegslinie |
|---|---:|---:|---:|
| HOOD | −931,46 | Kein Kauf | SMA20 · −931,46 |
| PLTR | −1.507,02 | Ein Kauf · −1.284,21 | SMA20 · −1.507,02 |
| SMCI | −55,29 | Kein Kauf | SMA10 · −55,29 |
| SOXL | +1.777,24 | Ein Kauf · +690,16 | SMA20 · +1.784,70 |
| TSLA Pivot | −1.282,92 | Kein Kauf | SMA10 · −1.282,92 |
| UBER | −407,56 | Kein Kauf | SMA10 · +1.257,58 |

**Vortagestief.** Bei HOOD, SMCI, TSLA und UBER blockiert der maximal zulässige Stop-Abstand die Kaufversuche. Bei PLTR ist am zweiten Tag der Abstand nicht positiv. Bei SOXL sinkt die erste Stückzahl von 2.422 auf 830 und der zweite Kauf entfällt. Ein anderer Anfangsstop verändert Auswahl und Risiko gleichzeitig. Die bestehende Obergrenze bleibt aktiv.

**SMA10 gegen SMA20.** Die Kaufzeiten und Kaufpreise stimmen in allen sechs Paaren überein. UBER schloss am 17.08. bei 30,71 unter der SMA10 von 31,987. Am 18.08. um 09:31 verkaufte der Test die 687 Stück zu 30,3848 USD. Die SMA20 lag am 17.08. bei 28,3565. Erst am 22.08. lag der Schluss unter dieser Linie. Der ursprüngliche Test endete bereits an diesem Tag. Bei SOXL verschiebt die SMA20 den Verkauf um einen Tag. Dadurch ändert sich auch das verfügbare Kapital für den zweiten Kauf umgerechnet um ein Stück. Bei den übrigen vier Titeln greift der Stop zuerst.

**Teilverkauf.** Bei SOXL wurde isoliert der erste reguläre Teilverkauf von Tag +3 auf +5 verschoben. Der erste Kauf blieb bei 2.422 Stück. Am 09.07. löste das Übernachtlimit einen zusätzlichen Verkauf von sechs Stück aus. Am 10.07. wurden 390 Stück regulär verkauft. Die erste Position brachte +3.371,06 statt +2.636,84 USD. Der gesamte Lauf brachte +2.505,26 statt +1.777,24 USD. Ein Einzelfall mit veränderter Kapitalbindung für den Folgehandel.

### Frühere Absicherung bei unverändertem Kauf

Zusätzliche Gegenrechnung in Python. Nach einem abgeschlossenen regulären Tageskurs mindestens 2 R über dem Kauf wird der Stop ab der nächsten Sitzung auf den Kaufkurs angehoben. Ausführung nach der ersten Berührung zum Schluss der nächsten vorhandenen Handelsminute mit modellierter Slippage und Ordergebühr. Bereits ausgeführte Teilverkäufe bleiben erhalten. Bei einer gleichzeitigen ursprünglichen Order hat diese Vorrang. Die Gegenrechnung verwendet keinen nachträglich bekannten Stop-Füllpreis und simuliert keine weiteren Käufe.

| Geänderte Position | Aktiv nach Schluss | Verkauf des Rests | Tatsächlich netto | Gegenrechnung netto |
|---|---|---|---:|---:|
| TSLA 24.10. | 25.10. | 01.11. 12:19 · 114 Stück | −756,19 | +67,62 |
| UBER 02.08. | 04.08. | 22.08. 09:32 · 687 Stück | −407,56 | −102,00 |
| SOXL 02.07. | 02.07. | 07.07. 14:31 · 1.177 Stück | +2.636,84 | +1.570,21 |

Die übrigen sechs Ausgangspositionen erreichen die Aktivierung vor dem Verkauf nicht. Der Gewinnrückgang bei SOXL beträgt 1.066,63 USD. Auch ein Stop auf Einstand kann durch die folgende Kerze und Gebühren einen Verlust hinterlassen. Die 2-R-Schwelle ist eine einzelne Prüfhypothese. Eine Freigabe als Standard wäre verfrüht.

## 3 · Starke Bewegungen ohne Position

Als rückblickende Markierung gilt ein Anstieg von mindestens 10 % vom Kurs um 09:35 bis zum Schluss der dritten folgenden Sitzung. Gezählt wird jeder Starttag einmal, wenn an diesem Tag weder ein Kauf noch ein übernommener Bestand vorliegt. Spätere Käufe können in das Fenster fallen. Die Markierung ist kein Handelssignal. Überlappende Fenster gehören oft zu derselben Kursbewegung.

In den sechs Ausgangsläufen haben 66 Symboltage den vollständigen Nachlauf. Sieben erfüllen die Markierung. Bei PLTR sind dies 01., 04., 05. und 06.11.2024, bei TSLA 05. und 07.11.2024 und bei SOXL der 25.07.2025. Weitere 18 Starttage liegen zu nah am Datenende. Die 1-, 5- und 60-Minuten-Stufen werden nicht mehrfach gezählt.

**TSLA im Detail.** Am 06.11. lag das Eröffnungshoch der fünf Minuten bei 289,31 USD. Um 09:36 überstieg das Minutenhoch die Schwelle, der Schluss lag bei 286,23. Die Pivot-Variante kaufte um 09:37 zu 286,98342 USD. Beim Stop von 281,45 lag der Schluss um 09:52 bei 281,16. Verkauf um 09:53 zu 281,83901. Das spätere Tagestief nach Verkauf betrug 275,62. Am 07.11. eröffnete die Aktie bei 288,87 nach 288,45 USD. Der Pivot verlangt mindestens 10 % Gap und schied aus. Die ursprüngliche WP9-Formation lieferte im gesamten Zeitraum auch bei 103 vollständigen Vortagen keinen Kandidaten.

### Einfacher Ausbruch als Kontrolle

Gleiche Vergleichsregel in allen vier Fällen. Ausschliesslich die ersten fünf Minuten als Eröffnungsspanne, zusätzlich das Hoch von 20 abgeschlossenen Sitzungen, das aktuelle Minutenhoch als Auslöser, bisheriges Tagestief als Stop, Drittelverkauf an Tag +3, SMA10, 1 % geplantes Risiko und keine zusätzlichen Positionsobergrenzen. Diese Durchläufe untersuchen eine andere Einstiegsregel. Bei SOXL weichen auch die Risikoeinstellungen vom begrenzten WP11-Lauf ab.

| Titel | Positionen | Davon Stopps | Netto USD | Einordnung |
|---|---:|---:|---:|---|
| TSLA | 3 | 2 | +7.580,53 | −1.154,19 am 28.10. und −645,05 am 06.11. Der Kauf vom 07.11. verdiente +9.379,77 einschliesslich erzwungenem Restverkauf. |
| PLTR | 2 | 1 | +1.848,73 | Nach −647,75 am 07.11. brachte der Kauf am 08.11. bis zum Testende +2.496,48. |
| HOOD | 4 | 3 | −1.123,11 | Der letzte Gewinner bis zum Testende reichte für die drei Verluste davor nicht aus. |
| SOXL | 5 | 5 | −5.545,80 | Alle fünf Käufe wurden ausgestoppt. Der erste verlor allein 1.680,57 USD. |

**Einordnung.** Die späteren TSLA- und PLTR-Käufe kamen nach einem Stop am Vortag zustande. Ein neuer Einstieg nach einem Fehlsignal ist damit eine konkrete Prüfhypothese. Das 20-Tage-Hoch als alleinige Ersatzstrategie wäre anhand dieser Ergebnisse nicht begründbar. Ein höherer Formationsfilter hat ebenfalls Kosten. Bei PLTR verhindert schon das Basishoch beide ursprünglichen Verlustkäufe. Bei SOXL verhindert es den ersten Gewinner und es folgen vier gestoppte Käufe mit insgesamt −2.046,68 USD.

## 4 · Wie stark beeinflusst der letzte Testtag das Ergebnis?

Die Verlängerung um 20 Börsensitzungen ist im Primärbestand gesperrt. Am ersten zusätzlichen Tag fehlen bei UBER am 23.08.2022 sechs und bei TSLA am 13.11.2024 380 Minuten. Über die zusätzliche Zeit fehlen insgesamt 215 bzw. 799 reguläre Minuten. Keine dieser Kerzen wurde aufgefüllt.

Je Titel liefen deshalb **zwei getrennte Diagnosen auf derselben Vergleichsdatei** ab dem ursprünglichen Beginn, mit identischem Vorlauf und jeweils kurzem und langem Ende. Die Kurse beider Anbieter wurden nie gemischt. Alle Signale, Ausführungen, Stücke und Gebühren vor dem ursprünglich erzwungenen Verkauf stimmen innerhalb des jeweiligen Vergleichspaars überein. Die Vergleichsquelle kann von der Primärquelle abweichen. Ihre Unabhängigkeit ist nicht nachgewiesen.

| Vergleichsdatei | Ursprüngliches Ende | 20 Sitzungen später | Wirkung auf dieselbe Position |
|---|---|---|---|
| [UBER](https://huggingface.co/datasets/syncster-data/historical-market-data/blob/eff0dac55d843b3b83caec819efa213021a3e3e5/data/stocks/1m/U/UBER.parquet) | 22.08.2022 | 20.09.2022 | 689 Stück. Anstelle des Endverkaufs mit −405,31 USD führte der SMA20-Ausstieg am 23.08. um 09:31 zu −308,90 USD. |
| [TSLA](https://huggingface.co/datasets/syncster-data/historical-market-data/blob/eff0dac55d843b3b83caec819efa213021a3e3e5/data/stocks/1m/T/TSLA.parquet) | 12.11.2024 | 11.12.2024 | 221 Stück vom 07.11., davon 74 am 12.11. verkauft. Die übrigen 147 gingen am 29.11. um 09:31 über SMA10 aus dem Bestand. Die Position brachte +10.354,67 statt +9.420,22 USD. |

Der spätere TSLA-Kauf vom 05.12. gehört nicht zur Wirkung des verschobenen Ausstiegs. Ein Vergleich der Gesamtergebnisse beider Perioden würde diesen zusätzlichen Kauf mitrechnen. Beide Syncster-Dateien wurden gegen die veröffentlichten LFS-Prüfsummen der Version `eff0dac55d843b3b83caec819efa213021a3e3e5` geprüft. UBER `3cfa5c45f750e1988035a68e72f96c140003820d9589d005b839b0e6b1d49ad8`, TSLA `c1dbed2c65cf508b9c5790391b35f5948725c8f2a937f0d73d4f06ddf6e87394`.

## 5 · Prüfnachweis und Wiederholung

Selbstprüfung auf `feature/V3.0`, Git-Basis `17b4eb07fa40dc5b6497cc5139466229accf07bf`, Python-Stand des Backtesters `19c6c8f2af4006bfd4cbbdca2dfb5f41928facfe2e32d35f39a0bec76bc67f80`, Image `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`. Der Python-Hash erfasst den Anwendungscode unter `src/backtester`. Die neuen Auswertungen liegen unter `scripts`.

- 7 gespeicherte WP11-Minutenläufe und 26 neue LEAN-Kontrollen. Alle 33 durchliefen die fünf Stufen erfolgreich. Zusammen 518 Tagesbalken, 118 Orderabsichten, 236 Orderereignisse, 118 Ausführungen und 69 geschlossene Teile von 49 Positionen. Die mehrfach untersuchten Positionen sind keine unabhängigen Stichproben.
- Das Skript kontrolliert die Hashes der Eingaben, den Minutenkalender bis zum Testende, die Ausführungszeitpunkte, die erste Stopberührung, die erste mögliche SMA-Entscheidung und die Nettorechnung pro Kauf. Die täglichen Kontowerte aus Bargeld und gehaltenen Stücken wurden mit den gespeicherten Werten bis auf einen Cent abgeglichen. In allen 33 Fällen reichte der letzte echte Kurs bis zum Testende. Keine unlesbaren Jahresdateien, vorab berechneten Ganztagesindikatoren, offenen Reststücke oder Ausführungen auf der Signalkerze. Zusätzlich stimmten die Gebühren aller Läufe mit Verkäufen gemäss `check_run_fees.py`.
- 518 fehlgeschlagene Quote- und 33 SPY-Anfragen, keine fehlgeschlagene Trade-Dateianfrage. Das Modell führt zum Schluss der nächsten Minute mit fünf Basispunkten Slippage aus. Geld- und Briefkurse fehlen. Die Mittelfreigabe für eine spätere Order wird in der 2-R-Gegenrechnung nicht neu simuliert.
- Der gesonderte Fünfminuten-Rauchtest einschliesslich lokaler Vorbereitung und Docker war erfolgreich, 66 Tagesbalken ohne Handel. Die bekannte NVDA-Lücke im Mai 2024 bleibt ausgewiesen. Dieser Lauf zählt nicht zu den 33 Fällen. Keine unabhängige M4-Abnahme und kein Renditeranking.

### Lokale Befehle

Die Auswertung liest abgeschlossene Einzeltitelläufe. Sie akzeptiert vollständig belegte reguläre Rohminuten ohne Split sowie separat gekennzeichnete Diagnosen mit eigener Referenzdatei. Pro Auftrag wird eine vollständige Ausführung erwartet. Die Ausgabe enthält Positionen, rückblickende Tagesmarkierungen, Kosten und Parameter. Vorhandene JSON-Dateien werden nicht überschrieben.

```powershell
$lauf = Get-Item outputs/validation/runs/pilot_TSLA_pivot_acceptance_wp9_20261226T222225090680Z_5b4a68861c
.\.venv\Scripts\python.exe -B scripts/study_exits.py $lauf.FullName
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol TSLA --setup pivot --feed outputs/validation/wp11-TSLA-20241024 --start 2024-10-24 --end 2024-11-12 --mode acceptance --variant wp9 --same-window 5 --fresh-cross --max-position 0.3 --max-overnight 0.3 --reserve-costs --pivot-trailing-days 10
.\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol TSLA --setup breakout --feed outputs/validation/wp12-TSLA-breakout --start 2024-10-24 --end 2024-11-12 --mode acceptance --variant wp9 --entry-window 5 --breakout-level high_20
```

Der TSLA-Breakout-Auszug enthält reguläre Rohminuten vom 29.05. bis 12.11.2024. Für die weiteren Varianten stehen `--stop-mode dminus1_low`, `--breakout-trailing-days 20`, `--partial-day 5` und `--breakout-level base` einzeln zur Verfügung. Die beiden Kontrollpaare der zweiten Quelle verwenden `--reference-file` mit `--mode diagnostic`. Die vollständige gemeinsame Auswertung liegt lokal in `outputs/validation/wp12-study-01.json`.

### Laufverzeichnis

Jeweils unter `outputs/validation/runs`. Die Kennung ist das Ende des Ordnernamens nach `20261226T`. Den vollständigen Datenhash und die konkreten Parameter enthalten die jeweiligen Manifeste. Die Primärauszüge decken die genannten Testenden ab. Die längeren Vergleichsläufe stehen gesondert in der Tabelle.

| Titel | Testzeitraum | Variante | Kennung | Datenhash | Ausführungen |
|---|---|---|---|---|---:|
| HOOD | 2025-06-03 – 2025-06-27 | WP9 | `222108871749Z_800d35575a` | `b8b2d1c86f` | 2 |
| HOOD | 2025-06-03 – 2025-06-27 | Vortagestief | `223447004153Z_8a5839380d` | `b8b2d1c86f` | 0 |
| HOOD | 2025-06-03 – 2025-06-27 | SMA20 | `223557593297Z_0a9448692a` | `b8b2d1c86f` | 2 |
| HOOD | 2025-06-03 – 2025-06-27 | 20-Tage-Hoch | `224038125134Z_c2264f5d22` | `e814151dc9` | 9 |
| PLTR | 2024-10-30 – 2024-11-12 | Basishoch und Schluss | `222411574034Z_0292207b5f` | `285bdfdac3` | 0 |
| PLTR | 2024-10-30 – 2024-11-12 | WP9 | `223210928560Z_9f2c442884` | `285bdfdac3` | 4 |
| PLTR | 2024-10-30 – 2024-11-12 | Vortagestief | `223557747168Z_e898704243` | `285bdfdac3` | 2 |
| PLTR | 2024-10-30 – 2024-11-12 | SMA20 | `223708115729Z_45c167ffa6` | `285bdfdac3` | 4 |
| PLTR | 2024-10-30 – 2024-11-12 | Basishoch | `223750559789Z_675754ebb4` | `285bdfdac3` | 0 |
| PLTR | 2024-10-30 – 2024-11-12 | 20-Tage-Hoch | `224005601157Z_2e17eba859` | `a048684316` | 4 |
| SMCI | 2025-05-14 – 2025-05-21 | Pivot 5 min | `222150240740Z_a0c67694c3` | `074c2283b3` | 2 |
| SMCI | 2025-05-14 – 2025-05-21 | Vortagestief | `223523687548Z_7ed9ed8689` | `074c2283b3` | 0 |
| SMCI | 2025-05-14 – 2025-05-21 | SMA10 | `223633365559Z_715867e673` | `074c2283b3` | 2 |
| SOXL | 2025-07-02 – 2025-07-31 | WP9 mit Risikogrenzen | `222336399590Z_ebe3ca9817` | `3a89743c35` | 7 |
| SOXL | 2025-07-02 – 2025-07-31 | Teilverkauf +5 | `223400181027Z_948255526b` | `3a89743c35` | 8 |
| SOXL | 2025-07-02 – 2025-07-31 | SMA20 | `223406407485Z_74ef4a724d` | `3a89743c35` | 7 |
| SOXL | 2025-07-02 – 2025-07-31 | Vortagestief | `223632006976Z_4684908033` | `3a89743c35` | 3 |
| SOXL | 2025-07-02 – 2025-07-31 | Basishoch | `223711163343Z_8151933a52` | `3a89743c35` | 8 |
| SOXL | 2025-07-02 – 2025-07-31 | 20-Tage-Hoch | `224112540542Z_5887e23aca` | `6b09fe4061` | 10 |
| TSLA | 2024-10-24 – 2024-11-12 | Breakout WP9, Stufe 5 min | `223248997241Z_6d29a38243` | `ebe8e6406c` | 0 |
| TSLA | 2024-10-24 – 2024-11-12 | 20-Tage-Hoch | `223324196890Z_21c5cea51e` | `9c314ed7f1` | 7 |
| TSLA | 2024-10-24 – 2024-11-12 | Syncster 20-Tage-Hoch | `223727790587Z_7430f613b6` | `bec2568a03` | 7 |
| TSLA | 2024-10-24 – 2024-12-11 | Syncster 20-Tage-Hoch +20 Sitzungen | `223806278753Z_728fcb9ca9` | `0597b2517f` | 10 |
| TSLA | 2024-10-24 – 2024-11-12 | Pivot 5 min | `222225090680Z_5b4a68861c` | `94de9b6f22` | 6 |
| TSLA | 2024-10-24 – 2024-11-12 | Pivot WP9 | `222302229102Z_031cc24d9b` | `efa8bebb20` | 0 |
| TSLA | 2024-10-24 – 2024-11-12 | Vortagestief | `223255334190Z_e5a8a07bab` | `94de9b6f22` | 0 |
| TSLA | 2024-10-24 – 2024-11-12 | SMA10 | `223219660294Z_5add87a3eb` | `94de9b6f22` | 6 |
| UBER | 2022-08-02 – 2022-08-22 | Pivot 20 min, Grenze 1,0 | `223439350313Z_28e598884a` | `b0f3b008dc` | 0 |
| UBER | 2022-08-02 – 2022-08-22 | Pivot 20 min, Grenze 1,5 | `222444317530Z_86bf2acb0e` | `b0f3b008dc` | 2 |
| UBER | 2022-08-02 – 2022-08-22 | Vortagestief | `223516103173Z_8e85a9928f` | `b0f3b008dc` | 0 |
| UBER | 2022-08-02 – 2022-08-22 | SMA10 | `223329856798Z_45f8d44a97` | `b0f3b008dc` | 2 |
| UBER | 2022-08-02 – 2022-08-22 | Syncster Pivot 20 min | `223822640954Z_8e99230d40` | `b30af4c05d` | 2 |
| UBER | 2022-08-02 – 2022-09-20 | Syncster Pivot 20 min +20 Sitzungen | `223901482155Z_d009014cff` | `c9a2788f67` | 2 |
