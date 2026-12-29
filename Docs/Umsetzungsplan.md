# BacktesterV3 – Sanierungs- und Entwicklungsplan

Fortsetzung ab Alpha 2 · [Entwicklungsplan WP15–WP19](Entwicklungsplan-WP15-WP19.md) · [Technische Prüfung WP15](WP15-Abnahme.md)

Stand 12. Dezember 2026 · Ausgangspunkt `feature/V2.6` auf `a33c623` · [Audit](Audit-2026-12-12/README.md) · [Arbeitsstand und Nachweise](Sanierungsstand.md) · [Regelblätter v3](Strategieregeln-v3.md)

## Ziel und Entscheidung

Jede Entscheidung muss aus den zu diesem Zeitpunkt verfügbaren Daten erklärbar sein. Jedes ausgeführte Stück und jede Gebühr müssen sich vom LEAN-Ereignis bis zur Portfolioansicht verfolgen lassen. Die 21 Befunde (12 P0 und 9 P1) bestimmen die Reihenfolge. P0 sperrt die betroffene Ergebnisaussage. Offene P1-Funktionen werden sichtbar eingeschränkt.

Wir behalten zunächst LEAN, die Konfigurationsmodelle, NiceGUI und SQLite. Der erste Nachweis gilt wenigen vorab benannten Aktien. Die Machbarkeit der historischen Aktienauswahl wird parallel untersucht. Historische Läufe bleiben unverändert und gelten ohne Qualitätsnachweis als ungeprüft. Optimierung beginnt erst nach unabhängiger Freigabe.

## M0 – Referenz und Nachvollziehbarkeit

Hauptagent und Architektur · A1, A5

1. Ausgangszustand einschliesslich Audit sichern, eigenen Branch anlegen, Tests, Python, Docker und LEAN-Digest erfassen.
2. Referenzfälle vor der Korrektur formulieren und bekannte Fehler reproduzieren. Den Sollwert unabhängig von der Implementierung berechnen.
3. Für jeden Lauf Codeversion einschliesslich lokaler Änderungen, Image, Datenquellen und Prüfsummen, aufgelöste Titelliste, Regeln, Zeitraum, Abdeckung und Qualitätsgründe erfassen. Konfigurations-ID und Ausführungsnachweis getrennt führen.
4. Eine fehlende oder kaputte Pflichtdatei muss zum Fehler führen. Eine leere gültige Liste darf als Lauf ohne Handel bestehen. Beides bleibt vom Ranking ausgeschlossen.

| Referenz | Abnahme |
|---|---|
| Konstanter Preis, Kauf 100 Stück, Verkaufsanteile 40 und 60 | Einstiegskosten 10, Ausstiegskosten 4 und 6 ergeben genau −20 USD |
| Kauf in mehreren Ausführungen, mehrere Verkäufe | Jedes Stück und jede Gebühr genau einmal berücksichtigt |
| Verkauf ohne Bestand, Teilfüllung und Zwangsverkauf | Keine stille Kürzung. Nicht erklärte Differenzen sperren die Auswertung |
| QBTS am 15. Juli 2025, Order 5 | Keine zukünftigen Hochs oder Schlusskurse im Signal oder Fill |
| TSLA, historische Orders 124–126 | Verlust der beiden Zwangsverkäufe explizit erkennen |
| Kursende vor Laufende | Keine neuen Entscheidungen oder Ausführungen nach dem letzten echten Kurs |

## M1 – Datenintegrität und Zeitmodell

Marktdaten und LEAN · D1–D4, E3

- M1a. Beginn, Ende und Verfügbarkeit jedes Balkens unterscheiden. Fristen in UTC, Handelsfenster in New York. Echte Minuten für Minutenregeln verwenden. Die 5-, 15- und 60-Minuten-Intervalle erst bei Abschluss freigeben. Signal, Auftrag und Ausführung getrennt protokollieren. Spätere Rohminuten ändern und die unveränderte frühere Entscheidung beweisen. Sommer, Winter, Feiertag und verkürzte Sitzung prüfen.
- M1b. Die 127 Monatsdateien Januar 2015 bis Juli 2025 auf Abdeckung, Symbolwechsel, ausgeschiedene Titel und Kapitalmassnahmen untersuchen. Mit kleinen Ausschnitten starten. Freier Speicher auf D ist begrenzt. Erst nach Machbarkeitsnachweis eine vollständige Aufbereitung planen. Zulassung je Sitzung ausschliesslich aus bekannten Daten ableiten. Beim Entfernen der Julidaten darf die Märzliste nicht wechseln. Bis zur erfolgreichen Abnahme bleibt der universumsweite Test gesperrt.
- M1c. Abdeckung und Quelldefekte je Titel melden. Keine fortgeschriebenen Kurse für Signale oder Fills verwenden. Alte ZIPs ausschliessen und Prüfsummen verifizieren. Gleiche Handelssitzung für Indikatoren und Kurse erzwingen. Doppelbereinigung von Splits verhindern. Test mit entferntem Symbol und beschädigtem ZIP durchführen.

M1b darf parallel zu M2 und M3 weiterlaufen. Für diese Arbeiten ist nur der begrenzte Referenzbetrieb zugelassen.

## M2 – Signale, Orders und Positionen

Strategien und LEAN · S1–S5, E1, E2, E4, A2

1. Versionierte Regelblätter für Common Breakout und Episodic Pivot aus den ODTs ableiten. Je Regel Quelle, Eingaben, Parameter, Grenzfall, Zustimmung und Ablehnung festhalten. Wirtschaftlich relevante offene Fragen dem Eigentümer vorlegen. Varianten eindeutig trennen.
2. Eröffnungshoch fixieren. Erst spätere Balken prüfen. Fenster ab Eröffnung beobachten und Aufstocken kontrollieren. Ausstiege vor Aufnahmefiltern prüfen. Vorbörse, Eröffnungsvolumen und ihre Nenner getrennt behandeln. Handelssitzungen zählen. Schlussauktion bis zum Nachweis deaktivieren.
3. Vollständiges Ereignisjournal vor jeder Zuordnung aufbewahren. Absicht vor dem Orderaufruf sichern. Teilfüllungen, Zurückweisungen und Zwangsverkäufe abbilden. Offene Stücke und Lots getrennt ausweisen. Lokalen Bestand mit LEAN abstimmen.
4. Restgebühren über Teilverkäufe verteilen. Provision, Minimum und Slippage nachweislich auf Ausführungen anwenden. Unbekannte Schlüssel und wirkungslose Varianten abweisen. Brutto, Gebühren, Preisabweichung und Netto einzeln zeigen.
5. Referenz als Einzellauf und identische Sweep-Variante durchführen. Nach dem Neuladen müssen dieselben fachlichen Ereignisse sichtbar sein. Kontrollierte Kostenänderungen müssen den vorhergesagten Effekt haben.

### Architekturentscheidung nach M2

Der Architekt und der Auditor bewerten denselben Referenzfall. Bestehen Zeitmodell, Ereignisabgleich, Buchhaltung, isolierte Tests, Trennung von Strategie und Reporting sowie Lesbarkeit historischer Ergebnisse, wird die Sanierung fortgesetzt. Bei isolierten strukturellen Grenzen wird das betroffene Modul ersetzt. Ein Gesamtneubau kommt nur infrage, wenn auch die übergeordneten Schnittstellen die Abnahme verhindern und ein alternativer Prototyp denselben Fall besser löst. Migration, Revalidierung und Wartungsaufwand gehören in die Entscheidung.

## M3 – Portfolio, Vergleich und Speicherung

Quantitative Analyse und Hauptagent · Q1–Q3, A3–A4

- Datierte tägliche Portfoliowerte einschliesslich offener Positionen verwenden. Realisierte und unrealisierte Beträge, Kosten, Kapitalbindung und Umschlag getrennt ausweisen. CAGR über den tatsächlich belegten Zeitraum, Sharpe aus Tagesrenditen mit 252 Sitzungen und 0 % Zins, Drawdown aus der Portfoliokurve berechnen. Tage ohne Handel und fehlende Kurse unterscheiden.
- Bisherigen Trader Score für neue Entscheidungen deaktivieren. Vergleich über einzelne Kennzahlen. Ausführungen, Teilverkäufe, Positionen und Setups getrennt zählen. Kleine Stichproben und fehlende Verluste kennzeichnen. Gleiche Zahlungen in mehr Zeilen dürfen keine Portfoliokennzahl ändern. Einen neuen Score erst nach Sensitivitätsprüfung einführen.
- Geplante Varianten vor Start speichern. Erfolg, Fehler und Überspringen müssen nach einem Neustart einzeln sichtbar sein. Szenarien vollständig validieren und gemeinsam übernehmen. Alte Ergebnisse nur lesen. Qualität in der GUI zeigen. Tabelle und Grafik nutzen dieselben freigegebenen IDs.

## M4 – Unabhängige Gesamtvalidierung

Der Auditor erhält Originalquellen, überprüfbare Aussagen und einen getrennten Prüfauftrag. Er berechnet Sollwerte selbst. Abnahme umfasst Testsuite, echte Docker-Ausführung mit Handel, QBTS und zweites Symbol, beide Strategien mit positiven und negativen Fällen, Sommerzeit, kurze Sitzungen, Datenende, Kosten, Teilfüllungen, offene Positionen, LEAN-Abgleich, reproduzierten Lauf sowie GUI mit Gruppe und erneutem Laden.

| Stufe | Zulässiger Einsatz |
|---|---|
| 0 | Ungeprüft. Nur Diagnose |
| 1 | Technisch validierte Referenzfälle |
| 2 | Geprüfte Strategie für festgelegte Titel innerhalb belegter Abdeckung |
| 3 | Zusätzlich stichtagsgerechte historische Titelauswahl für breite Tests |

Freigabe nur im geprüften Bereich ohne offene P0. Restunsicherheit und gesperrte Optionen dokumentieren. Betroffene historische Läufe in getrennten neuen Ordnern wiederholen.

## M5 – Forschung nach Freigabe

Beide Strategien zunächst einzeln untersuchen. Vorher Hypothese, Basiskonfiguration, Entwicklungszeitraum, Validierungszeitraum, unangetastete Schlussprüfung und Anzahl der Varianten festhalten. Nachbarparameter, Kosten, einzelne Aktien und Marktphasen untersuchen. Zeitlich vorwärts rollende Prüfungen durchführen und abschliessend unabhängig kontrollieren. Bereits für die Entwicklung benutzte Daten zählen als bekannt.

## Arbeitsweise

Hauptagent koordiniert Integration und Abschluss. Fachrollen arbeiten an getrennten Bereichen mit vorher vereinbarten Schnittstellen. Der Auditor ändert keine Implementierung. Zu jedem Meilenstein werden Audit-IDs, Änderungen, Prüfungen, Restrisiken und Freigabe separat dokumentiert.
