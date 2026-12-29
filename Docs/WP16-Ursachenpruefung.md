# WP16 · Was hat den QBTS-Kauf verschoben?

29. Dezember 2026 · [Entwicklungsplan](Entwicklungsplan-WP15-WP19.md) · [Ausgangsvergleich mit 181 Minuten](WP16-WP19-Arbeitsstand.md)

**Ergebnis der Selbstprüfung.** In dieser Stichprobe erklärt die einzelne Eröffnungsminute von QBTS am 07.05.2025 die volle Nettodifferenz von +16,21716 USD beim Common Breakout. Die Differenz ist in allen vier Kombinationen der übrigen Änderungen gleich. Bei Episodic Pivot bleibt das Nettoergebnis unverändert. Beide Strategien zeigen bei NVDA eine bislang ungenau ausgewiesene Datenlücke.

## Versuchsaufbau

Die 181 bereits untersuchten Minuten bilden drei getrennte Gruppen. Jede Gruppe wird entweder auf dem Stand der Primärprobe belassen oder aus der archivierten SIP-Abfrage übernommen. Alle acht Kombinationen werden mit beiden Strategien neu simuliert. Pro Strategie ergeben sich zwölf direkte Vergleiche. Bei jedem Vergleich ändert sich genau eine Gruppe. Jeder Faktor wird damit vor vier verschiedenen Hintergründen geprüft. Diese Vergleiche verwenden dieselbe Historie und sind statistisch abhängig.

| Gruppe | Umfang | Common Breakout | Episodic Pivot |
|---|---:|---|---|
| QBTS, 07.05. um 09:30 Uhr | 1 | 1 Signalzeit und 10 Ausführungszeilen ändern sich. Gleiche Anfangsstopps. | Vier Ablehnungen verschieben sich zeitlich. Keine Ausführung ändert sich. |
| NVDA, 31.03. von 09:35 bis vor 09:40 Uhr | 5 | Die 60-Minuten-Stufe wird auswertbar. Das Positionslimit verhindert den Kauf. | Die 60-Minuten-Stufe wird auswertbar. Die Mindestlücke verhindert den Kauf. |
| 34 Konfliktminuten, 64 Nachbarminuten und 77 QBTS-Lücken | 175 | Als Gruppe keine Differenz bei Endentscheidungen, Ablehnungen, ausgeführten Signalen, Anfangsstopps oder Ausführungen. | Dieselben geprüften Grössen bleiben unverändert. |

Alle Uhrzeiten beziehen sich auf New York. Die Diagnosen verwenden den Zeitraum 01.01.–31.07.2025 mit 144 Sitzungen, AAPL, NVDA, QBTS und TSLA und die gelockerten Regeln des Ausgangsvergleichs. Die 74 vollständig unterbrochenen Minuten bleiben ausgespart. Die Primärprobe enthält hypothetische Zusammenführungen mehrdeutiger Rohzeilen. Die tatsächliche Reihenfolge und damalige Verfügbarkeit sind weiterhin unbekannt.

## QBTS · Vom ersten Ausbruch zur Order

Mit dem Hoch 7,12 USD war die erste Überschreitung um 09:33 zu sehen. Beide Plätze waren belegt. Um 09:54 erreichte die abgeschlossene Minute 7,135 USD. Das Kaufsignal führte um 09:55 zur Einreichung und Ausführung über 986 Aktien. Bei der SIP-Eröffnung von 7,14 USD genügte dieses Hoch nicht. Die folgende Minute erreichte 7,145 USD. Hier entstand das Signal um 09:55. Die Order über 863 Aktien wurde um 09:56 eingereicht und ausgeführt. Beide Stopps lagen bei 7,02 USD, beide Verkäufe erfolgten um 11:02.

Der Verlust der ersten Position sinkt von 125,30088 auf 105,3528825 USD. Dieser Unterschied von +19,9479975 USD verändert die Kapitalbasis. Vier spätere Positionen erhalten jeweils eine zusätzliche Aktie. Zusammen mindern sie die Differenz um 3,7308375 USD. Es bleiben +16,21716 USD. Die zehn abweichenden Ausführungen verteilen sich auf fünf Käufe und fünf Verkäufe. Die Auswertung vergleicht Positionen nach ihrer Kennung und fasst Teilverkäufe zusammen.

## NVDA · Unvollständige Eröffnungsfenster

Bei 55 und 60 vorhandenen Minuten beträgt das Stundenhoch jeweils 106,01 USD. Erst das vollständige Fenster lässt die Prüfung der späteren Überschreitung um 12:41 zu. In fünf zusätzlichen Wiederholungen der Auslöserlogik wurde jeweils eine der fünf Minuten entfernt. Alle fünf Fenster mit 59 Minuten blieben gesperrt. Der Volumenunterschied zwischen Syncster und SIP ist damit weiterhin ungeklärt.

Das Journal ab Schema `1.2.0` zeigt `incomplete_window` mit Grund `ENTRY_OPENING_WINDOW_INCOMPLETE` und Grundgruppe `data_quality`. Die Ergebnisansicht enthält Anzahl, Filter und die betroffenen Zeitintervalle. Grundlage ist die archivierte Vorprüfung für genau dieses Symbol, diesen Handelstag und dieses Einstiegsfenster. Lücken und bekannte Handelsunterbrechungen bleiben getrennt. Eine Ausführung, eine Einreichung oder eine ausdrückliche Ablehnung hat Vorrang. Fehlt ein Beleg für eine Lücke, bleibt die bisherige Einordnung erhalten. Ältere Journale mit verfügbaren Rohprotokollen werden beim Laden im Arbeitsspeicher neu berechnet.

## Nachweis der Journaländerung

Jede der 16 Kombinationen aus Strategie und Datenbestand lief einmal vor und einmal nach der Korrektur. Alle 32 Docker-Läufe haben die fünf Stufen erfolgreich durchlaufen. Die 144 Tagesbewertungen je Portfolio wurden aus den Ausführungen und Schlusskursen nachgerechnet. Keine Ausführung lag nach dem letzten belegten Kurs und der Scan verwendete keine vorbereiteten Ganztagesindikatoren.

Der paarweise Vergleich vor und nach der Journaländerung ergab identische 4’880 Orderabsichten, 9’760 Orderereignisse, 4’880 Ausführungen und 2’624 abgeschlossene Lose. Gebühren, Nettoergebnisse und tägliche Depotwerte stimmen überein. Die laufabhängige Experiment-ID blieb beim Vergleich der Ausführungen und Lose ausser Betracht. Nur die acht Journale ohne die fünf zusätzlichen NVDA-Minuten ändern jeweils eine Einstufung. Die acht anderen behalten sämtliche Einstufungen. Der Vergleich der historischen und der neuen Ergebnisansicht lief über eine temporäre NiceGUI-Datenbank ohne Browser-JavaScript.

| Nachweis | Vor der Korrektur | Nach der Korrektur |
|---|---|---|
| Git-Stand der Anwendung | `d40b3d4` mit lokal erweitertem Prüfskript | `60ff1ef` |
| SHA-256 des Anwendungscodes | `a38652440c864c210e7951f17c33b0cc11ed774916a5e36d2ec5603dd6ebf5b5` | `9e4f48f6446a63ada62fb4149b64e9685d05d83b8bee8755e24ae6abf3fc94e0` |
| Unterverzeichnis von `outputs/validation/sip-sensitivity` | `8fbc80959a7642d8bba264c29f228dec` | `92a0da4111594d39a3de1cece1305593` |

Beide Serien verwendeten `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`. In der ersten Serie wurde die Zeitspalte der vollständigen SIP-Variante beim Zusammenfügen in Nanosekunden statt Mikrosekunden gespeichert. Der Vergleich aller Eingabetabellen nach gemeinsamer Zeitauflösung ergab identische Zeitpunkte und Kurswerte einschliesslich Volumen. Die endgültige Version erhält das ursprüngliche Format und reproduziert beide Prüfsummenlisten der Ausgangsvarianten.

Mit Python 3.13.12 bestanden 393 Tests. Drei Veraltungswarnungen kommen aus `vbuild`. `pip check` sowie Ruff für alle geänderten Dateien bestanden. Ruff über das gesamte Projekt meldet 21 Befunde in unveränderten Dateien.

## Wiederholung und Grenzen

```powershell
$cache = 'outputs/validation/wp16-17'
$sample = Join-Path $cache 'BacktesterV3_Alpha2_Minutenabgleich.csv'
.\.venv\Scripts\python.exe -B scripts/validate_sip_sample.py $sample (Join-Path $cache 'sip.json') outputs/validation/qbts-halts-2025.csv --isolate --jobs 4
```

Ohne `--isolate` bleiben die beiden bisherigen Datenvarianten voreingestellt. `inputs.json` enthält die Zuordnung der Prüfminuten, Datenquellen und Prüfsummen. `comparison.json` enthält die Vergleiche, Laufordner und Ausführungsnachweise. `initial_stops` vergleicht die Stopphöhe je Einstieg. `stops` schliesst die Signalzeit ein. Eine verschobene Signalzeit allein kann dort bereits eine Differenz ergeben.

Die Rechnung prüft die beiden beobachteten Änderungen und die restlichen 175 Minuten zusammen. Einzelne Wirkungen innerhalb dieser Restgruppe können sich gegenseitig aufheben. Die Untersuchung belegt keine allgemeine Überlegenheit eines Kursanbieters. Die Primärdaten bleiben unverändert. M4, eine zeitgerechte Aktienauswahl und eine unabhängige Prüfung der Handelbarkeit bleiben offen.
