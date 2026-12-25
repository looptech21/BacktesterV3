# Datenlücken und Referenzfälle für Breakout und Pivot

25. Dezember 2026 · [Ausgangspunkt WP0 bis WP6](Datenpruefung-2026-12-24.md) · [Regelblatt](Strategieregeln-v3.md)

Fortsetzung mit [WP10 und der unabhängigen Prüfung der Ein- und Ausstiege](Strategieabnahme-WP10.md). Die spätere Prüfung behandelt auch die inzwischen korrigierten Grenzfälle.

**Der Bestand reicht für einzelne technische Prüfungen.** Bei HOOD lässt sich ein echter Breakout-Einstieg im vorhandenen Minutenbestand nachrechnen. Bei SMCI lässt sich die korrekte Ablehnung eines Pivot-Kandidaten nachrechnen. Der Pivot-Einstieg bei DKNG ist eine Diagnose mit einer vollständig getrennten zweiten Quelle. Für einen breiten Vergleich fehlen weiterhin belastbare Daten und die unabhängige Abnahme. Alle Uhrzeiten beziehen sich auf New York.

## WP7 · Was eine Datenlücke bedeutet

Ein Eröffnungssprung beim Pivot ist eine Kursbewegung zwischen dem gestrigen Schluss und dem heutigen ersten Preis. Bei einer **Datenlücke** fehlt dagegen eine erwartete Kerze. Bei einem **Konflikt** stehen für dieselbe Minute mehrere unterschiedliche Kerzen in der Datei. Beides kann einen Ausbruch, einen Stop oder das Volumen verändern.

Wenn keine anrechenbaren Abschlüsse stattfinden, kann eine Minute fehlen. Ein [Beispiel für die Regeln eines Datenanbieters](https://massive.com/knowledge-base/article/why-are-there-missing-aggregates-in-massives-data) beschreibt dieses Verhalten. Eine Handelsunterbrechung kann denselben Effekt haben. Weitere mögliche Gründe sind unterschiedliche Filter, Korrekturen und Ausfälle bei der Übertragung oder Verarbeitung. Die lokalen Dateien allein belegen den jeweiligen Grund meist nicht.

| Beobachtung | Befund in den Zeitebenen |
|---|---|
| QBTS, Januar bis Juli 2025 | 151 fehlende reguläre Minuten. Der [archivierte Handelsstopp](https://github.com/Quant-Lodge/ticker-reference-data/tree/c1c05ea572fa71a4903f6860c32de369425ed2c6/history/halts) vom 12. März, 10:35:44 bis 11:50:14, erklärt 74 volle Minuten. Für alle übrigen 77 meldet die zweite Quelle zusammen 889.430 Stück. Für jede davon existiert im vorbereiteten Bestand ein 5-Minuten-, 15-Minuten-, Stunden- und Tagesbalken. |
| QBTS, 29. Juli 2025, 13:58 | In der ersten Quelle fehlt die Minute. Die zweite weist 7.470 Stück aus. Ein Blick auf die Fünfminutenkerze ab 13:55 lässt den Ausfall nicht erkennen. |
| NVDA, 31. März 2025, 09:35 bis vor 09:40 | Alle fünf Minuten und der zugehörige Fünfminutenbalken fehlen. Die zweite Quelle meldet 3.819.553 Stück. Viertelstunden-, Stunden- und Tageskerze sind vorhanden. |
| 13. November 2024 | AAPL und QBTS fehlen auch im Tagesbestand. NVDA hat neun und TSLA zehn reguläre Minuten. Die zweite Quelle enthält je 390 Minuten. Der gleichzeitige Ausfall mehrerer liquider Titel deutet auf ein Datenproblem hin. |
| AAPL am 27., 29. und 30. März 2023, NVDA am 28. März | In der ersten Quelle fehlen jeweils alle 390 regulären Minuten, in der zweiten sind sie vorhanden. Bei AAPL gibt es trotzdem Tageskerzen aus dem Handel ausserhalb der regulären Sitzung. |

Eine Fünfminutenkerze kann aus nur vier Minuten entstehen. Fehlt gerade das Tageshoch, die Stop-Berührung oder hohes Volumen, kann auch der gröbere Balken falsch sein. Die Prüfung `--trace` zählt vorhandene Balken je Auflösung. Null bedeutet kein Balken, `null` eine fehlende Jahresdatei. Ein Treffer bestätigt nur die Existenz.

### Widersprüche und mögliche Ursachen

Im Vierertest von Januar bis Juli 2025 gibt es 48 Konflikte, davon 34 während der regulären Sitzung (AAPL 23, NVDA 10, TSLA 1, QBTS 0). In der erweiterten Stichprobe mit 32 Titeln liegen **alle 98 regulären Konflikte am jeweils letzten Handelstag des Monats**. Auf Januar bis Juli entfallen 17, 20, 11, 5, 13, 6 und 26 Fälle. Das spricht dafür, beim Anbieter gezielt die Monatsverarbeitung zu prüfen. Welcher Schritt fehlerhaft ist, bleibt offen.

- Bei AAPL am 31. März 2025 um 10:44 stehen 42.776 und 58.978 Stück in der Monatsdatei. Die zweite Quelle meldet 63.358. Bei TSLA am 28. Februar um 15:58 stehen Schlusskurse von 292,81 und 293,11 USD einer zweiten Quelle mit 293,14 USD gegenüber. Die zweite Quelle entscheidet keinen der Konflikte.
- Bei QBTS am 7. Mai 2025 beträgt das Hoch der ersten Minute 7,12 bzw. 7,14 USD bei identischem Volumen. Die um 09:33 bekannte Kerze erreicht 7,13 USD. Damit ist nur die erste Schwelle überschritten. Der [frühere Vergleich](Minutendaten-2025.md) zeigt die Folge für den Einstieg.

Die [monatliche Minutenquelle](https://huggingface.co/datasets/mito0o852/OHLCV-1m) und der [Syncster-Vergleichsbestand](https://huggingface.co/datasets/syncster-data/historical-market-data/tree/eff0dac55d843b3b83caec819efa213021a3e3e5/data/stocks/1m) bleiben getrennt. Ihre Unabhängigkeit und identische Aggregationsregeln sind nicht nachgewiesen. Keine Kurse wurden aufgefüllt oder ausgetauscht. Die vorbereiteten Originaldaten bleiben schreibgeschützt. Für den bereits splitbereinigten Bestand gilt `split_adjustment_mode=none`.

### Wie wir weiterarbeiten können

1. **Jetzt** vollständige zusammenhängende Abschnitte mit dem nötigen Vorlauf verwenden. Bestätigte Handelsstopps erklären nur ganze unterbrochene Minuten. Während des Stopps gibt es keine Ausführung. Ein fehlender Eröffnungsbalken bleibt für das betroffene Fenster gesperrt.
2. **Gezielt nachprüfen** mit korrigierten Einzelabschlüssen für die strittigen Zeitfenster und den Anbieterregeln für Eröffnungsauktion, Sondergeschäfte und Stornos. [NYSE Daily TAQ](https://www.nyse.com/market-data/historical/daily-taq) und die [Feldbeschreibung](https://www.nyse.com/publicdocs/nyse/data/Daily_TAQ_Client_Spec_v4.3.pdf#page=18) beschreiben dafür geeignete Handelsmeldungen. Solche Meldungen lagen hier nicht vor.
3. **Vorlauf separat prüfen** als mögliche Erweiterung. Eine verifizierte Tagesquelle für den regulären Handel könnte die 103 bzw. 63 Vortage liefern. Dazu müssten Handelsschluss, Splitbasis, Volumendefinition und Überschneidungen abgeglichen werden. Die vorhandenen Ganztageswerte enthalten auch Handel ausserhalb der regulären Sitzung. Für minutengenaue Einstiege und Stops bleiben entsprechende Intraday-Daten nötig.
4. **Vor einer breiten Auswertung** eine durchgehend konsistente Datenlieferung und ein zum jeweiligen Zeitpunkt bekanntes Aktienuniversum nachweisen. Nur lückenfreie Titel im Nachhinein auszuwählen kann das Ergebnis verzerren. Eine neue Gesamtdatenbank ist für die aktuellen Fallprüfungen entbehrlich.

## WP8 · Welche Abschnitte für Tests reichen

`--search` prüft jede reguläre Sitzung inklusive verkürzter Tage. Fehlende Sitzungen, ungeklärte Minuten, widersprüchliche Handelsstopps, Konflikte und Splits unterbrechen die Serie. Die Suche prüft die jeweilige Vorauswahl mit abgeschlossenen Vortagen und beim Pivot zusätzlich die Eröffnung und das Volumen. Aktienfilter, Ausbruch, Risiko und tatsächliche Ausführungen werden danach im Motor geprüft.

Die feste Liste mit 32 Titeln von Januar bis Juli 2025 liefert vier Titel mit mehr als 103 aufeinanderfolgenden Sitzungen und sechs mit mehr als 63. Die längsten Abschnitte umfassen SMCI 129, AMD 123, HOOD 121, TSLA 105, AVGO 78 und INTC 74 Sitzungen. IONQ hat genau 63 und damit keinen weiteren Testtag. Es bleiben 66 auswertbare Kombinationen aus Aktie und Tag für Breakout und 252 für Pivot. In beiden Regelfassungen blieb nur HOOD als Breakout-Kandidat. Nur SMCI erfüllte beim Pivot die Tagesvorauswahl und den Eröffnungssprung. Das Volumen reichte in beiden Fassungen nicht.

| Fall | Daten inklusive Vorlauf | Auswertung | Reguläre Minuten | Zweck |
|---|---|---|---:|---|
| HOOD, erste Quelle | 02.01.–27.06.2025 | 03.–27.06.2025 | 47.190 | 103 Vortage und 18 Testtage, Kauf und Verkauf |
| SMCI, erste Quelle | 12.02.–21.05.2025 | 14.–21.05.2025 | 26.910 | 63 Vortage und 6 Testtage, Ablehnung |
| DKNG, nur zweite Quelle | 16.11.2022–24.02.2023 | 17.–24.02.2023 | 26.340 | 63 Vortage und 5 Testtage, Diagnose mit verkürzter Sitzung im Vorlauf |

Bei HOOD und SMCI stimmt trotz vollständiger Zeitraster in den Auszügen kein einziges Minutenvolumen exakt mit der zweiten Quelle überein. Bei HOOD unterscheidet sich an sechs der 121 Tage der erste Ausbruch über das Hoch der ersten Minute. Am 3. Juni bleibt der Zeitpunkt trotz 70,00 gegenüber 70,01 USD gleich. Ein vollständiger Zeitstempelvergleich beantwortet die Frage nach den richtigen Preisen und Volumina nur teilweise.

Eine weitere Suche anhand von Fünfminutenwerten lieferte historische Pivot-Beispiele. Bei genauer Prüfung fehlen in der ersten Quelle mit Vorlauf für DELL zum 1. März 2024 insgesamt 228 Minuten, für BBBY zum 7. März 2022 insgesamt 252 und für VKTX zum 18. September 2018 insgesamt 1.566. Bei DKNG fehlen 49 Minuten. Die zweite Quelle weist dort zusammen 42.113 Stück aus. Daher wird DKNG ausschliesslich mit einem eigenen vollständigen Auszug im Diagnosemodus geprüft.

## WP9 · Quellen und Entscheidungen

[Qullamaggies Übersicht](https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/) beschreibt Entscheidungen mit Ermessensspielraum. Sein [ausführlicher Pivot-Beitrag](https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/) konkretisiert das Eröffnungsvolumen. Die folgenden Tests übersetzen zwei davon in überprüfbare Regeln. Die anderen Bedingungen der [technischen Referenz](Strategieregeln-v3.md) bleiben bestehen.

| Thema | Originalbeschreibung | Umsetzung und offene Punkte |
|---|---|---|
| Breakout-Vorauswahl | Sehr starke Titel über 1, 3 und 6 Monate, kräftiger Anstieg von etwa 30–100 % oder mehr, anschliessend eine geordnete, enger werdende Konsolidierung mit höheren Tiefs über etwa zwei Wochen bis zwei Monate. | Feste Liste, absolute Filter, 10–40 Handelstage. Die Lockerung für Tiefs und die Volumenkontraktion sind Modellannahmen. Ein historischer Rang der stärksten 1–2 % ist noch offen. |
| Gleitende Durchschnitte | Der Kurs folgt während der Konsolidierung steigenden 10- und 20-Tage-Linien, manchmal der 50er. Der Artikel legt keinen festen 3-%-Abstand fest. | WP9 prüft am letzten abgeschlossenen Tag, ob **beide** einfachen Durchschnitte gegenüber dem Vortag gestiegen sind. An wenigstens einem Konsolidierungstag muss das Tief kleiner oder gleich und das Hoch grösser oder gleich dem damaligen Wert **einer** Linie sein. Ein Tag Steigung und ein Kontakt sind die gewählte messbare Auslegung. |
| Pivot | Sprung um mindestens 10 %, aussergewöhnlich hohes frühes Volumen, möglichst ein Auslöser wie Quartalszahlen. Die Übersicht nennt 15–30 Minuten, der vertiefende Artikel idealerweise 15–20 Minuten oder schneller für ein Tagesvolumen. | WP9 prüft nach jeder abgeschlossenen Kerze ab 09:30 mindestens **1 ×** mittleres Volumen der 20 abgeschlossenen regulären Vortage, spätestens um 09:50. Die Wahl der 20 Vortage und die feste Schwelle sind Modellannahmen. Nachrichten und Erwartungen werden bisher nicht automatisch geprüft. |
| Einstieg | Ausbruch über ein Eröffnungshoch. Beim Breakout beschreibt der Autor die erste Kerze seines Stundencharts ausdrücklich als 09:30 bis 10:00. | Beide Testfassungen behalten die vorhandenen Fenster von 1, 5 und 60 echten Minuten. Ein eigenes 30-Minuten-Fenster ist separat zu vergleichen. Volumen allein löst keinen Kauf aus. Die auslösende Kerze muss nach dem jeweiligen Fenster liegen und dessen Hoch strikt übersteigen. |
| Stop und Ausstieg | Anfangsstop am bisherigen Tagestief, Distanz anhand der Tagesspanne begrenzen. Beim Breakout nach 3–5 Tagen ein Drittel bis die Hälfte abgeben und den Rest nachziehen. Beim Pivot die 10er oder 20er ab Übersteigen des Anfangsstops nutzen. | Das Projekt modelliert Stopps als Signale mit späterer Ausführung. Beim Breakout gelten Tag +3, rund ein Drittel, Einstand und SMA10, beim Pivot SMA20. Bei HOOD und DKNG endeten die Käufe am selben Tag. Die zusätzliche QBTS-Diagnose umfasst einen Teilverkauf nach drei Sitzungen. |

### Auswahl in Design und im Skript

`--variant wp9` setzt im Pilotskript die jeweils eingeschalteten Varianten. In **Design** sind Modus und zugehörige Werte einzeln zu setzen. Beim Laden bisheriger Konfigurationen bleiben die Referenzmodi aktiv.

| Strategie | Bisherige Referenz | Einstellungen für WP9 |
|---|---|---|
| `setups.common_breakout` | `ma_alignment_mode=minimum`, mindestens 97 % der SMA20 und SMA50 ohne Obergrenze | `require_ma_alignment=true`, `ma_alignment_mode=rising_contact`, `ma_alignment_periods=[10,20]`. Die prozentuale Toleranz ist inaktiv. |
| `setups.episodic_pivot` | `opening_volume_mode=window_end`, mindestens dreifaches Tagesvolumen nach 20 Minuten | `opening_volume_mode=by_deadline`, `min_opening_volume_ratio=1.0`, `opening_volume_window_minutes=20`, `ah_pm_mode=off`, `min_gap_pct=10` |

Bei WP9 bleibt die Pivot-Prüfung unterhalb der Schwelle bis zum Fristende offen. Späteres Volumen kann eine verpasste Schwelle nicht mehr ausgleichen. Sobald sie erfüllt ist, kann auch nach 09:50 ein gültiger Ausbruch folgen. Fehlende benötigte Eröffnungsbalken sperren die Aktivierung. Eine bereits verstrichene Gelegenheit wird nicht rückwirkend gekauft. Regelversion, Kontakt bzw. beobachtetes Volumen sind im Laufnachweis und im Entscheidungsprotokoll nachvollziehbar.

### Drei von Hand nachgerechnete Fälle

**HOOD am 3. Juni 2025.** Am 2. Juni schloss der Kurs bei 68,00 USD. SMA10, SMA20 und SMA50 lagen bei 65,0185, 60,4665 und 50,257. Der Schluss lag 12,46 % bzw. 35,30 % über SMA20 und SMA50. Das erklärt den Widerspruch zur früheren Formulierung «innerhalb 3 %». Die ursprüngliche Untergrenze erlaubte das Setup. Beide kurzen Linien stiegen. Am 30. Mai lag die SMA10 bei 64,3925 innerhalb der Spanne von 62,92 bis 66,49. Damit ist auch die WP9-Bedingung erfüllt.

Das Hoch der ersten Minute war 70,00 USD. Die ab 09:33 laufende Kerze erreichte 70,40. Beide Fassungen lieferten um 09:34 das Signal und um 09:35 die Ausführung über 1.242 Stück zu 70,33515. Das Tief von 69,47 unterschritt den Stop von 69,495. Auf das Signal um 09:39 folgte der Verkauf um 09:40 zu 69,595185. Die Gebühren betrugen 12,42 USD. Dieser Fall belegt die Ausführung, eine Überlegenheit der Variante lässt sich daraus nicht ableiten.

**SMCI am 14. Mai 2025.** Der Eröffnungssprung von 18,18 % genügte. Nach 20 Minuten war erst das 0,738-Fache eines durchschnittlichen Tagesvolumens erreicht. Beide Fassungen nahmen keinen Kauf vor.

**DKNG am 17. Februar 2023.** Am Vorabend lagen [Quartalszahlen und ein angehobener Ausblick](https://www.sec.gov/Archives/edgar/data/1883685/000188368523000010/q4pr-8kexx991x21623.htm) vor. Der Eröffnungssprung betrug 12,29 %. Die 20 Vortage ergaben durchschnittlich 5.981.241,65 Stück. Nach 15 Minuten waren es 5.866.017, nach 16 Minuten 6.035.885 und nach 20 Minuten 6.506.308 Stück. Die Referenz mit Faktor 3 blieb ohne Kauf. In WP9 war der Faktor 1 erstmals um 09:46 erfüllt. Das Hoch von 20,60 lag über dem Eröffnungshoch von 20,42. Kauf um 09:47 zu 20,47023. Die Kerze ab 12:10 fiel bis 19,28 unter den Stop von 19,62. Verkaufssignal um 12:11, Ausführung um 12:12 zu 19,980005. Das ist der simulierte Preis des Folgebalkens. Die Erholung zwischen Stop und Ausführung ist keine Garantie für einen realen Verkaufspreis.

Bei der Stückzahlberechnung trat ein gemeinsamer Rundungsfehler auf. Aus 1.000 USD geteilt durch (20,42 − 19,62) USD ergeben sich 1.250 Stück. Binäre Gleitkommarechnung führte zu 1.249. Die dezimale Berechnung ist für beide Regelfassungen korrigiert und getestete Grenzfälle decken auch die nächsthöhere Risikodistanz ab. DKNG wurde anschliessend mit 1.250 Stück und insgesamt 12,50 USD Gebühren wiederholt.

### Gegenprobe mit QBTS im Diagnosemodus

Der [vorhandene Minutenauszug](Datenpruefung-2026-12-24.md) deckt den 2. Januar bis 30. Juli 2025 ab. Ausgewertet wurden 40 Sitzungen ab 3. Juni mit 103 Tagen Vorlauf. Die 77 ungeklärten Minuten erlauben nur eine Diagnose. Bei den folgenden Grössen handelt es sich um Modellentscheidungen auf dieser Datenbasis.

| Breakout | Kandidaten im Juli | Käufe im Juli | Ausführungen inklusive Verkäufen |
|---|---|---|---:|
| Referenz | 11., 15., 16., 17. | 15., 16., 17. | 7 |
| WP9 | 16., 17. | 16., 17. | 5 |

Die SMA20 war am 10. Juli um 0,0475 und am 14. Juli um 0,0045 USD gefallen. Damit scheiterten die Kandidaten für den 11. und 15. Juli an der neuen Regel. Am 15. und 16. Juli stiegen beide Linien. An beiden Tagen lag die SMA10 innerhalb der Tagesspanne. Im WP9-Lauf wurden am 17. Juli 1.733 Stück gekauft. Am 22. Juli wurden 578 Stück an Tag +3 um 09:32 verkauft und die übrigen 1.155 nach dem Stop-Signal um 09:48. Die ganze Position ist einschliesslich aller Gebühren abgerechnet.

## Eigenprüfung und Grenzen

- Arbeitsstand auf `feature/V3.0`, Basis `v3.0.0-alpha.1` / `5e49445ca72afa5355ce3315cd1d199fbf7f8f56` plus lokale Änderungen. Quellhash der Läufe `d81650d6d026996e8c4e32188a61b99670eab195f0efadb07ddf13b8d47a9836`. Python 3.13.12, Docker 29.10.1, `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`.
- Bauhorizont des vorbereiteten Bestands 31. Juli 2025. Für die isolierten Minutenfenster ist kein eigener Bauhorizont im Vorabbericht ausgewiesen. Geprüft wurden stattdessen die Quelldateien und die letzte reguläre Kerze bis zum jeweiligen Auswertungsende. Keine unlesbaren Jahresdateien, kein Split im jeweiligen Pilotfenster.
- Lokale Konvertierungsprüfung mit `--prepare-only`. Separater Docker-Test mit AAPL, NVDA und TSLA im Mai 2024 auf Fünfminutenbasis, 66 Tagesbalken und keine Ausführung. Die Datenwarnung im Rauchtest bleibt bestehen. Für HOOD, SMCI, DKNG und QBTS jeweils ein Referenzlauf und ein WP9-Lauf auf Minutenbasis. Alle 45 Stufen der neun Docker-Läufe erfolgreich.
- In Summe 204 Tagesbalken, 160 datierte Portfoliowerte, 36 native Orderereignisse und 18 Ausführungen. Keine Verwendung der vorberechneten Ganztagesindikatoren im Schlussscan. Alle Ausführungen nach dem Signal auf echten Kursbalken. Abgleich mit den Orderjournalen, `check_run_fees.py` für alle fünf Läufe mit Käufen, keine Gebührenabweichung und keine offene Position. Der aus den Zahlungen und Gebühren berechnete Nettogewinn bzw. -verlust stimmte jeweils mit der Auswertung überein. LEAN meldete insgesamt 204 fehlgeschlagene Quote-Anfragen und neun SPY-Anfragen, keine fehlende Trade-ZIP.
- 289 Tests bestanden mit drei Warnungen von `vbuild`. `pip check`, `git diff --check`, Ruff und Formatprüfung der 15 geänderten Python-Dateien bestanden. Der gesamte Ruff-Lauf meldete 21 bestehende Befunde in anderen Dateien. Edge-Test mit isolierter Datenbank für die neuen Felder, Vorabprüfung, CSV-Export, HOOD-Bericht und einen historischen Lauf ohne Vorabbericht. Gespeicherte Einstellungen und ältere Szenarien wurden zusätzlich mit automatisierten Tests geprüft.
- Die Modusbezeichnung `acceptance` betrifft die Datenprüfung. Die Strategieabnahme ist offen. Die Beispiele lassen keine Aussage zur Rentabilität zu. `Compare` und die historische Auswahl über `mode=all` bleiben gesperrt.

## Nächste Abnahmeschritte

1. Einen Pivot mit Kauf in einem durchgehend belegten Primärbestand finden oder eine konsistente zweite Quelle einschliesslich Volumen und Eröffnungsauktion qualifizieren. Die Konflikte am Monatsende mit korrigierten Abschlüssen prüfen.
2. Einen Breakout-Fall mit unterschiedlicher Entscheidung beider Varianten und Fälle mit mehrtägiger Haltung, Teilverkauf, nachgezogenem Stop und Kurslücke beim Ausstieg auf vollständig belegten Daten ergänzen. Die QBTS-Diagnose und die synthetischen Grenzfälle reichen dafür alleine noch nicht.
3. Das 30-Minuten-Fenster, den Bruch des Konsolidierungshochs, die historische Aktienauswahl und den Nachweis eines Nachrichtenereignisses getrennt beurteilen. Danach unabhängige Prüfung der festgelegten Fälle vor einer Vergleichsfreigabe.

## Reproduktion unter Windows

Aus dem Projektverzeichnis. Die Vergleichsdateien liegen lokal unter `outputs/validation/wp7-reference/<Symbol>.parquet`. Die CSV für die 32 Titel enthält die betreffenden Einträge des verlinkten Halt-Archivs für 2025. Ohne Zweitquelle oder Halt-Datei ist der Befund entsprechend eingeschränkt. Jede Prüfung erzeugt einen neuen Ordner. Bestehende Minutenauszüge wiederverwenden oder bei Neuanlage neue Zielpfade wählen.

```powershell
$python = ".\.venv\Scripts\python.exe"
foreach ($period in @(@("2025-01-01","2025-07-31"),@("2024-11-13","2024-11-13"),@("2023-03-27","2023-03-30"))) {
 $options = @("--trace","--reference","outputs/validation/wp7-reference","--start",$period[0],"--end",$period[1])
 if ($period[0] -eq '2025-01-01') { $options += @("--opening-date","2025-05-07","--halts","outputs/validation/qbts-halts-2025.csv") }
 & $python -B scripts/audit_market_data.py --raw AAPL NVDA TSLA QBTS @options
 if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
.\.venv\Scripts\python.exe -B scripts/audit_market_data.py --raw DKNG --start 2022-11-16 --end 2023-02-24 --reference outputs/validation/wp7-reference --trace --opening-date 2023-02-17 --variant wp9 --search --pilot-start 2023-02-17
foreach ($variant in @("reference","wp9")) {
    .\.venv\Scripts\python.exe -B scripts/audit_market_data.py --raw AAPL NVDA TSLA QBTS AMD AMZN META MSFT GOOGL AVGO PLTR HOOD COIN MSTR SOFI RBLX IONQ RGTI SMCI APP ARM MARA AFRM HIMS CVNA RKLB ASTS BBAI FSLR UPST GME INTC --start 2025-01-01 --end 2025-07-31 --search --halts outputs/validation/wp7-reference/halts-32-2025.csv --reference outputs/validation/wp7-reference --variant $variant
}
```

Einmalige Anlage der zwei Auszüge aus den Monatsdateien für den Abnahmemodus.

```powershell
.\.venv\Scripts\python.exe -B scripts/prepare_selected_minutes.py --symbols HOOD --start 2025-01-02 --end 2025-06-27 --rth-only --output outputs/validation/wp8-hood-20261225
.\.venv\Scripts\python.exe -B scripts/prepare_selected_minutes.py --symbols SMCI --start 2025-02-12 --end 2025-05-21 --rth-only --output outputs/validation/wp8-smci-20261225
```

Der vollständige Vergleichsauszug für DKNG wird pro Lauf separat erzeugt. `--reference-file` ist nur für Diagnosen zulässig.

```powershell
.\.venv\Scripts\python.exe -B scripts/smoke_lean.py --prepare-only
.\.venv\Scripts\python.exe -B scripts/smoke_lean.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
foreach ($variant in @("reference","wp9")) {
    .\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol DKNG --setup pivot --reference-file outputs/validation/wp7-reference/DKNG.parquet --start 2023-02-17 --end 2023-02-24 --mode diagnostic --variant $variant
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    .\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol HOOD --setup breakout --feed outputs/validation/wp8-hood-20261225 --start 2025-06-03 --end 2025-06-27 --mode acceptance --variant $variant
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    .\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol SMCI --setup pivot --feed outputs/validation/wp8-smci-20261225 --start 2025-05-14 --end 2025-05-21 --mode acceptance --variant $variant
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
```

Für die zusätzliche Gegenprobe den QBTS-Auszug vom 24. Dezember verwenden.

```powershell
foreach ($variant in @("reference","wp9")) {
    .\.venv\Scripts\python.exe -B scripts/validate_warmup.py --symbol QBTS --feed outputs/validation/pilot-qbts-20261224 --halts outputs/validation/qbts-halts-2025.csv --setup breakout --mode diagnostic --variant $variant
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
```

### Lokale Nachweise unter `outputs/validation/`

| Prüfbericht | Verzeichnis unter `audit/` mit `raw.json` |
|---|---|
| WP7 Januar bis Juli 2025 | `5953a5e4287c4b5bb27f5d877a592bb9` |
| 13. November 2024 | `f1ee512a781844eba49339bcbaec85a2` |
| 27.–30. März 2023 | `cf155d753a4c4c56acddc609bb5ed32d` |
| 32 Titel, Referenz | `3983ab027961444e91fcd9531a056a70` |
| 32 Titel, WP9 | `b94ad4e3cbfd480d828a90f4b61cd502` |
| DKNG, beide Quellen und Vorabprüfung | `19a7e52ac4994966a69427d805b180c6` |

Die abschliessenden neun Ordner unter `runs/` tragen Zeitstempel von `20261225T145417555355Z` bis `20261225T150016476959Z`. Die Manifeste und Journale enthalten die versionsbezogenen Nachweise. `reference.json` im jeweiligen DKNG-Auszug dokumentiert die getrennte Herkunft und Dateihashes. Marktdaten und erzeugte Berichte bleiben lokal.
