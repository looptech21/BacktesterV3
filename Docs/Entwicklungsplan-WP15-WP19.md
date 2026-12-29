# BacktesterV3 – Entwicklungs- und Validierungsplan WP15–WP19

Stand 29. Dezember 2026 · Ausgangspunkt [Alpha 2](https://github.com/looptech21/BacktesterV3/tree/v3.0.0-alpha.2) auf `4f2cbb9` · [Prüfbericht und Gegenproben](https://chatgpt.com/share/6b33ba57-4b58-83eb-974d-21d7cd1c27db) · [Sanierungsplan](Umsetzungsplan.md) · [WP14](WP14-Breakout-Filteranalyse.md)

## Ziel und Reihenfolge

Eine Handelsentscheidung muss mit dem damaligen Informationsstand reproduzierbar sein. Wir prüfen zuerst Kursbasis und Zeitfolge, danach Datenqualität, Handelbarkeit und Auswahl. Erst die unabhängige Abnahme M4 erlaubt Aussagen im jeweils geprüften Bereich. Der [Arbeitsstand](WP15-Abnahme.md) trennt tatsächlich durchgeführte Prüfungen von geplanten Schritten.

| Paket | Ergebnis | Vorgesehene Version |
|---|---|---|
| WP15 | Acht technische Korrekturen und Wiederholungsprüfungen | Alpha 3 |
| WP16 | Nachvollziehbarer Vergleich von Primärdaten, Alpaca SIP und Syncster | Alpha 4 |
| WP17 | Prüfung von Modellpreisen anhand historischer Geld- und Briefkurse | Alpha 5 |
| WP18 | Zeitpunktgerechte Aktienauswahl, tägliches Archiv ab WP15 vorbereiten | Alpha 6 |
| WP19 | Vorab festgelegte Prüfung von Common Breakout | Beta 1 |

Die Versionen sind Ziele. Für jedes Paket sind Ausgangsbefund, Änderungen, Datenhorizont, Zeitraum, Code-Fingerprint, Image-Digest bei LEAN, Gegenprobe, Abweichungen und Restunsicherheit festzuhalten. Alte Ergebnisse bleiben unverändert. Rohdaten, API-Zugänge, Laufarchive und Datenbanken bleiben lokal.

## WP15 · Technische Konsolidierung

1. **Kursbasis.** Build-Manifest, Horizont und Splitarchiv für Konfiguration, Vorprüfung, Konvertierung und Charts konsistent behandeln. Unklare oder widersprüchliche Herkunft blockieren. Vorbereitete Kurse schreibgeschützt und mit `split_adjustment_mode=none` lesen. Derselbe verschobene Testbestand muss weiterhin 199,32 USD und 100 Aktien ergeben.
2. **Nominalpreise.** Schluss des regulären Vortags vor der Export-Rundung in damaligen Aktien berechnen. Für Mindest- und Höchstkurs im Vorlauf, täglichen Scan und in der Einzelstudie verwenden. Das Verschieben des Enddatums über zwei synthetische Splits darf den 5-USD-Kandidaten nicht entfernen.
3. **Stop am Morgen.** Beim Kauf zur Eröffnung das erste Tief auswerten, beim Kauf zum Schluss das vorangegangene Tief ausschliessen. Der synthetische Fall mit Kauf zu 103 und Stop 99 muss um 09:35 New Yorker Zeit auslösen und um 09:40 verkaufen. Bisherige Kosten separat nachrechnen (−11,70 USD). Die Slippage eines Eröffnungskaufs darf keinen späteren Schlusskurs verwenden. Alle sieben verschobenen WP14-Käufe einschliesslich ORCL am 20.04.2020 und die verschobenen Verkäufe nachprüfen.
4. **Verengung.** Beide Strategiebehandlungen der Konsolidierung vergleichen Dezimalspannen nach derselben Regel. Zwei Spannen von zehn Cent qualifizieren bei einfacher und zehnfacher Skalierung nicht. Alle 867’426 vorhandenen Fenster erneut prüfen.
5. **Vorprüfung.** Wiedereinstieg beider Strategien bei der Gruppierung berücksichtigen. Einzel- und Sammelprüfung müssen in beiden Reihenfolgen dieselben Ergebnisse liefern. Der Wiedereinstieg mit 15-Minuten-Balken bleibt gesperrt.
6. **Episodic Pivot.** Für `same_window` die exakt letzten 20 abgeschlossenen Börsensitzungen verlangen. Fehlende Tage und unvollständige Fenster mit Datum als `EP_WINDOW_HISTORY_MISSING` melden. Feiertage und verkürzte Handelstage prüfen.
7. **Journal.** Ereignisse zeitlich und bei Gleichstand nach Ereignisfolge beurteilen. Zwischenablehnungen aufbewahren. Spätere Einreichung ohne Fill ergibt `submitted_unfilled`, endgültige Ablehnung bleibt sichtbar, ausgeführte Stücke haben Vorrang.
8. **Compare.** Nur vollständige, kompatible Nachweise zu Code, Daten, LEAN-Image, Titeln, Zeitraum und Tagesbewertungen zulassen. Zwei fehlende Nachweise ergeben keine Vergleichsgruppe. Die M4-Sperre bleibt bestehen.

### Abnahme Alpha 3

- Die 368 bisherigen Tests erhalten, alle Gegenproben integrieren. Abhängigkeiten, Tests und Ruff mit dem Projektinterpreter ausführen. Altbefunde und ausgelassene Prüfungen getrennt ausweisen.
- Konvertierung vorbereiten, Docker-Smoke-Test mit AAPL, NVDA und TSLA ausführen. Alle fünf Stufen, Datenabdeckung, echte Tagesbalken und null Treffer der Ganztagesindikatoren nachweisen. Zusätzlich tatsächliche Käufe, Teilverkäufe, Gebühren, Wochenendende und offene Bestände prüfen.
- Einzelstudie auf denselben Eingaben wiederholen, Änderungen an Signalen, Stop-Zeiten und Ergebnis getrennt ausweisen. Betroffene LEAN-Referenzfälle in neuen Ordnern prüfen. Gespeicherte Konfigurationen, Einzel- und Gruppenläufe sowie erneutes Laden mit eigener Testdatenbank prüfen.
- Technische Version kennzeichnen. Ranking, Trader Score und marktweite Auswertung bleiben bis zur jeweiligen Abnahme gesperrt.

## WP16 · Marktdatenvalidierung

Die [Ergebnisse und offenen Prüfungen zu WP16 bis WP19](WP16-WP19-Arbeitsstand.md) enthalten Quellen, Befehle und Entscheidungskriterien. Die [getrennte Gegenprobe für QBTS und NVDA](WP16-Ursachenpruefung.md) untersucht die Ursachen der ersten Abweichungen.

Historische SIP-Minuten und Transaktionen lesend abrufen. Quelle, Feed, Abfragezeit, Zeitbereich, Regel und Prüfsummen im lokalen Archiv speichern. Handelsminute und tatsächliche Verfügbarkeit getrennt halten. Keine rückwirkende Reparatur der Primärquelle.

| Stichprobe aus dem Prüfbericht | Gegenprobe |
|---|---|
| 34 Konfliktminuten | 32 Volumengleichheiten, sieben volle OHLCV-Treffer |
| 64 eindeutige Nachbarminuten | Preis- und Volumenabweichungen getrennt von Duplikaten messen |
| 77 QBTS-Lücken | Abgleich Alpaca und Syncster nach Ausschluss der Halt-Minuten |
| Fünf NVDA-Minuten am 31.03.2025 | Herkunft des Volumenunterschieds untersuchen |
| QBTS am 07.05.2025 um 09:30 | 7,12 und 7,14 USD bei 48’521 Aktien anhand der T-Kennzeichnung erklären |

Abnahme erfordert die Klassifikation aller 181 Fälle und eine Gegenrechnung der betroffenen Auswahl-, Signal-, Stop- und Ausführungsentscheidungen. Jede unbelegte Zeitfolge bleibt offen. Eventuelle Korrekturen gehören in einen eigenen versionierten Bestand.

## WP17 · Handelbarkeit

Die 310 ausserhalb der Kerzenspanne liegenden Ausführungen aus 104 Portfolioläufen nach tatsächlichem Marktzeitpunkt, Symbol und Seite gruppieren. Grösse, Geldeinheit und Preis pro Order erhalten. Letzte zum Ausführungszeitpunkt bekannte Quote, Alter, Spread, angezeigte Stücke und Abweichung vom Modellpreis prüfen. Fehlende, veraltete oder unzureichende Quotes als ungeklärt führen. Ein Preis ausserhalb der Kerzenspanne allein beweist keinen Ausführungsfehler.

Eröffnung und Kurslücken, Stopps, kurze Sitzungen und Wiederaufnahme nach Unterbrechungen separat auswerten. Das 5-Basispunkte-Modell als Referenz behalten. Vor einer Änderung ein versioniertes Kostenmodell gegen die Referenz prüfen. Hoch- gegen Schlussbestätigung bei ansonsten gleichen Regeln vergleichen und verpasste Gewinner mitzählen.

## WP18 · Historische Aktienauswahl

**WP18a parallel zu WP15.** Die Ausgabe des StockScanners vor Börsenbeginn mit Handelstag, UTC-Erfassungszeit, Datenstand, Version, Parametern, Symbol, bekannter Identität, Kennzahlen und Aufnahme- oder Ausschlussentscheidung unveränderlich archivieren. Leere Listen und fehlgeschlagene Scans unterscheiden. Automatisierung nach Prüfung des konkreten Exports anschliessen.

**WP18b.** Börsenstatus, OTC, Delistings, Tickerwechsel und Kapitalmassnahmen mit Wirksamkeit und Veröffentlichungszeit erfassen. Die Jahresvorauswahl ersetzen. Entfernen späterer Daten darf keine frühere Zulassung ändern. Eine Lücke während einer Position darf keinen fiktiven Verkauf erzeugen. Bis zum unabhängigen Nachweis bleibt `mode=all` gesperrt.

## WP19 · Strategieprüfung

Vor Sichtung einer neuen vollständigen Stichprobe nach Juli 2025 Hypothese, Datenstand, Entwicklungs-, Validierungs- und Schlusszeitraum sowie Benchmark festschreiben. WP14 und alle bereits untersuchten Abschnitte sind bekannt. Zunächst Common Breakout mit vier Gruppen prüfen: einfache Kontrolle, unveränderte Referenz, ein vorab festgelegter Impulsfilter und eine Kontrolle mit vergleichbarer Kapitalbindung.

Alle Gruppen verwenden identische Handelskosten, Datenquellen, Risikobudgets und Ausführungsregeln. Konkurrierende Orders neu simulieren. Walk-forward-Prüfung, zeitlich gruppierte Konfidenzintervalle und Mehrfachtestkorrektur nach dem [WP14-Versuchsplan](WP14-Versuchsplan.md) festlegen. Robustheit gegenüber Kosten, Marktphasen, einzelnen Aktien und dem grössten Gewinner prüfen. M4 separat beauftragen und die zugelassene Aussage auf den geprüften Umfang begrenzen.

Weitere Strategien, grosse Parameterstudien, umfangreiche GUI-Erweiterungen und kostenpflichtige Datenkäufe bleiben bis zur Klärung der Grundlagen zurückgestellt.
