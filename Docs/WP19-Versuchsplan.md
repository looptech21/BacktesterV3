# WP19 · Prüfprotokoll für Common Breakout

Entwurf vom 29. Dezember 2026 · [Entwicklungsplan](Entwicklungsplan-WP15-WP19.md) · [WP14-Versuchsplan](WP14-Versuchsplan.md)

**Status offen.** Für eine bestätigende Auswertung fehlen eine unabhängig geprüfte historische Auswahl, ein belastbares Ausführungsmodell, die gesonderte M4-Abnahme im geprüften Umfang und eine unberührte Schlussstichprobe. Es wurde keine Optimierung gestartet. Die folgenden Festlegungen sind ein Vorschlag für die Registrierung vor einer neuen Datensichtung.

## Frage und Aufteilung

Erhöht der einzelne Impulsfilter den mittleren täglichen Nettoertrag gegenüber einer einfachen Kontrolle und einer Kontrolle mit ähnlicher Kapitalbindung? Die gesamte bisher betrachtete Historie bis einschliesslich 31.07.2025 zählt als bekannt. Das schliesst alle WP14-Quartale und ihre Wiederholungen ein.

1. Entwicklung mit den belegten Daten ab 02.07.2018 bis 31.07.2025. Die letzten 123 vollständigen regulären Sitzungen vor jedem Abschnitt dienen ausschliesslich dem Vorlauf. Fehlende Historien je Tag ausweisen.
2. Als Validierung sind die ersten zwölf vollständigen, bisher ungesichteten Kalendermonate nach Juli 2025 vorgesehen. Die nächsten zwölf bilden die Schlussprobe. Vor jedem Abruf die konkrete Zeitgrenze, Datenversion und bisherige Nutzung protokollieren. Ein schon betrachteter oder unvollständiger Zeitraum darf keine Schlussprobe sein. Bei fehlendem Nachweis bleibt die Auswertung offen.
3. Vor dem ersten Vergleich einen unveränderlichen Stand aus Regelversionen, Konfigurationen, Quellcode, Daten- und Image-Prüfsummen, Handelskalender, Identitäten und Kosten archivieren. Im zeitlich fortschreitenden Test je Quartal nur frühere Sitzungen zur Schätzung der Kapitalbindung nutzen. Positionen über Quartalsgrenzen fortführen. Validierung und Schlussprobe beginnen jeweils ohne Positionen.

## Vier Portfolios und Marktvergleich

| Gruppe | Regel bei gleichem Auslöser `high_20` |
|---|---|
| A | `control` ohne Formationsfilter |
| B | `wp9` als vollständige unveränderte Referenz aus WP14 |
| C | `only_impulse` mit der festen WP14-Verankerung und mindestens 50 % Abstand vom vorangehenden 63-Sitzungen-Tief |
| D | Kontrolle A mit vorab geschätzter Skalierung auf die Kapitalbindung von C |

Für D je Quartal die mittlere tägliche Kapitalbindung von C durch die von A in den vorherigen 252 Handelstagen teilen, auf höchstens eins begrenzen und die reguläre Stückzahl vor der Reservierung abrunden. Ohne positive Schätzbasis bleibt der Vergleich ungeklärt. Bei mehr als zwei Prozentpunkten Differenz in der tatsächlich gemessenen mittleren Kapitalbindung ist der Vergleich C gegen D nur beschreibend. Keine Anpassung an das Ergebnis desselben Quartals.

Alle Gruppen verwenden dieselbe zeitgerechte Auswahl, Ausführung frühestens in der Folgekerze, gemeinsame Kostenannahmen und die WP14-Obergrenzen für Risiko und Positionen. Jede Gruppe simuliert Orderkonkurrenz, Reservierungen und Ausstiege neu. Jeder Handelstag einschliesslich Tagen ohne Position zählt. Als Marktvergleich dient SPY mit dokumentierten Ausschüttungen über denselben Zeitraum. Bei fehlender Historie wird der Vergleich als fehlend ausgewiesen. Keine Ersatzauswahl nach Sichtung.

## Auswertung und Entscheidung

Primär werden die drei gepaarten täglichen Nettorenditedifferenzen C minus A, C minus D und B minus A gemessen. Die Impulshypothese erfordert positive Ergebnisse in den ersten beiden Vergleichen. Pro Prüfzeitraum wie in WP14 gemeinsame 20-Sitzungs-Blöcke, 10’000 Bootstrap-Ziehungen, Seed 14, simultane 95-%-Grenzen über das Maximum der absoluten zentrierten Abweichungen aller drei Vergleiche. Kein Block überschreitet eine Stichprobengrenze.

Ein positiver Befund erfordert für beide Impulsvergleiche in Validierung und Schlussprobe eine positive Untergrenze, keinen höheren maximalen Drawdown und positives Vorzeichen nach Entfernung des grössten Gewinners. Unter zehn vollständigen Zeitblöcken oder 30 betroffenen Positionen bleibt das Ergebnis explorativ. Kosten mit verdoppelter Slippage, Auslassen einzelner Titel und Marktphasen nach der vorangehenden 63-Tage-Rendite von SPY separat berichten. Das Ergebnis gilt nur für den geprüften Umfang. Die unabhängige Prüfung folgt dem [Reviewverfahren](backtest_review.md).
