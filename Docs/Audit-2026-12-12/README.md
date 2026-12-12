# BacktesterV3 · Projektprüfung vom 12. Dezember 2026

**Empfehlung.** Den bestehenden Backtester behalten und die Verbindung zwischen Marktdaten, Strategie, LEAN und Positionsbuch in einem kleinen Referenzlauf neu absichern. Die heutigen Strategieranglisten bis dahin für Entscheidungen zurückstellen. Für einen kompletten Neustart fehlt bisher ein belastbarer Grund.

Der wichtigste Gegenbeleg ist [QBTS, Order 5](06-gegenpruefung.md). Ein Signal greift auf den noch laufenden Balken zu. Der Kaufpreis um 09:36 Uhr entspricht dem erst um 09:40 Uhr feststehenden Schlusskurs. Eine nachträgliche Korrektur der Gebühren kann die dadurch veränderten Kaufentscheidungen nicht reparieren.

## Sechs getrennte Prüfungen

| Perspektive | Wichtigster Befund | Was sich erhalten lässt |
|---|---|---|
| [Marktdaten](01-marktdaten.md) | Mehrminutenkurse zu früh verfügbar. Die Jahresauswahl berücksichtigt spätere Tage. | Pfadauflösung, Split-Schutz und Teile des Konverters |
| [Strategien](02-strategien.md) | Das Eröffnungshoch kann seinen eigenen Einstieg auslösen. Aufnahmefilter überspringen Ausstiege. | Tagesadapter und Vortagsprüfung |
| [Ausführung](03-ausfuehrung.md) | LEAN-Ereignisse können verloren gehen. Zeitstempel und Gebühren sind fehlerhaft. | Lot-IDs und Reihenfolge der Warteschlange |
| [Kennzahlen](04-kennzahlen.md) | Bei identischen Zahlungen steigt der Score allein durch Aufteilung der Zeilen von 440 auf 562. | Tradeansicht und Gruppenfilter |
| [Architektur und GUI](05-architektur.md) | Fehlende Pflichtdateien, unwirksame Parameter und Teilerfolge können bis zur Auswertung gelangen. | Konfiguration, gemeinsamer Ausführungspfad und SQLite-Schnittstellen |
| [Unabhängige Gegenprüfung](06-gegenpruefung.md) | Auch der zeitlich begrenzte Dezemberlauf ist als Strategienachweis ungeeignet. | Rohdaten, LEAN-Protokolle und rekonstruierbare Einzelfälle |

[Abgleich der 26 gespeicherten Laufordner als CSV](laufabgleich.csv). Von 24 erfolgreich gemeldeten Läufen waren 16 für den internen Gebührenvergleich geeignet. Alle 16 zeigten Abweichungen. Darin stecken neun unterschiedliche Rohdateien. Diese Beobachtung beschreibt den lokalen Bestand.

## Entscheidung über den nächsten Entwicklungsschritt

**Zuerst einen vollständigen Einzelfall beweisen.** Der Fall soll den echten Weg vom Quellenbalken bis zum wieder geöffneten GUI-Ergebnis durchlaufen. Die Rohminute von Order 5 bleibt ein historisches Gegenbeispiel. Für den Solltest werden zusätzlich kleine, vollständig bekannte Eingaben benötigt. Die alte fehlerhafte Order muss sich nach Korrektur nicht wiederholen.

| Meilenstein | Arbeitspaket und Verantwortung | Abnahme vor dem nächsten Schritt |
|---|---|---|
| M0 · Referenz festlegen | Hauptagent und Architektur. Originale unverändert aufbewahren. Konfiguration, Quellstand, Daten, Titelliste und Image festhalten. Ein kontrollierter Kauf mit zwei Teilverkäufen, eine leere und eine beschädigte Eingabe. A1, A5 | Erwartete Ereignisse vorab festgelegt. Bei konstantem Preis, 10 USD Eintritt und 4 + 6 USD Austrittskosten genau −20 USD netto. Fehlende Datei unterscheidbar vom leeren Lauf. |
| M1 · Zeit und Daten | Daten und LEAN. Richtige Zeitbasis der Balken, echte Kursgrenzen und Verfügbarkeit der Aktienauswahl sicherstellen. D1–D4, E3 | Spätere Minuten ändern kein früheres Signal. Keine Ausführung nach Kursende. Sommer- und Winterzeit bestehen. Ohne belegte historische Auswahl nur ausdrücklich begrenzte Einzeltiteltests zulassen. |
| M2 · Signale und Buchhaltung | Strategie und LEAN. Eröffnungshoch, Ausstieg vor Einstiegsfilter, Orderzuordnung, Teilfüllungen, Zwangsverkäufe und Kosten. S1–S5, E1–E4, A2 | Jeder Fill erklärt. Keine ungeklärte Mengen- oder Gebührendifferenz. Kontrollierte Kostenänderung wirkt. Einzel- und Sweep-Basis liefern dieselbe Ereignisfolge, auch nach Neuladen in der GUI. |
| M3 · Portfolio und Vergleich | Quantitative Analyse und GUI. Portfoliozeitreihe, stabiler Rang, vollständige Sweep-Historie und exakte Wiederherstellung. Q1–Q3, A3–A4 | Zeilenaufteilung lässt Portfoliozahlen und Rang unverändert. Tabelle und Grafik zeigen dieselben gültigen IDs. Ein Erfolg, ein übersprungener Fall und eine Ausnahme bleiben separat sichtbar. |
| M4 · Unabhängige Freigabe | Auditor. Mit Rohminuten, LEAN-Originalereignissen, Handrechnung und einem zweiten unabhängigen Beispiel beide Strategien prüfen. | Keine offenen P0-Befunde im freizugebenden Bereich. Abdeckung und Restunsicherheit dokumentiert. Betroffene Läufe separat neu erzeugen. Erst dann Varianten auswählen und auf einem ungenutzten Zeitraum prüfen. |

**P0** sperrt die betroffene Ergebnisaussage. **P1** erfordert eine Korrektur oder eine sichtbare Einschränkung des betroffenen Modus. Die Meilensteine sind Empfehlungen. Es wurde nichts davon implementiert.

### Entscheidung nach M2

1. **Gezielt sanieren**, wenn der Referenzfall die Abnahme mit bestehenden Konfigurations-, Lauf- und GUI-Schnittstellen besteht. Das ist die aktuelle Empfehlung.
2. **Einzelne Kernmodule ersetzen**, wenn Ereignisse oder Verfügbarkeitszeiten mit den bestehenden Modellen nicht verlustfrei darstellbar sind. Zuerst Datenübergabe und Ereignisjournal austauschen. Kosten, Kompatibilität und Gegenproben jeweils gegen denselben Fall vergleichen.
3. **Gesamtneubau erst erwägen**, wenn ein kleiner alternativer Durchstich nachweislich besser abschneidet und auch die vorhandenen Grenzen zu Konfiguration, Speicherung und GUI die Abnahme verhindern. Migration bestehender Szenarien, Import alter Ergebnisse und erneute Validierung gehören in diesen Vergleich. Eine vorselektierte Datenquelle bliebe in beiden Varianten problematisch.

## Umfang und Grenzen

Grundlage war der lokale Arbeitsstand von `feature/V2.6` auf `a33c623` einschliesslich uncommitteter Projektanweisungen, Profile und Gebührenprüfung. Sechs getrennte Codex-Teilaufträge in zwei Wellen mit jeweils bis zu drei gleichzeitig aktiven Rollen. Die Agenten lasen ihre jeweiligen lokalen Profile. Die Fachbefunde wurden zentral zusammengefasst und um eigene Gegenproben ergänzt.

Geprüft wurden Datenstichproben, Regelwerke, Codepfade, vorhandene Tests, gespeicherte Laufartefakte und ausgewählte Berechnungen im Arbeitsspeicher. Kein neuer Backtest, kein Docker-Start, kein UI-Durchlauf, kein Vollscan der Kursdaten und kein neuer Lauf der gesamten Testsuite. Keine Änderung an Software, Daten, Konfiguration, gespeicherten Läufen oder Datenbank. Neu angelegt wurden nur diese Prüfunterlagen.
