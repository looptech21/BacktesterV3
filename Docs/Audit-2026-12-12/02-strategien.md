# Strategieprüfung

[Zur Entscheidung](README.md) · Perspektive `strategy-specialist`

Beide ODT-Regelwerke in `Docs/` wurden aus `content.xml` gelesen und mit der aktuellen Implementierung verglichen. Die Beispiele stammen aus isolierten Funktionsaufrufen im Arbeitsspeicher. Sie belegen Entscheidungen bis zur Orderabsicht. Ob eine Order ausgeführt wurde, muss über LEAN-Ereignisse nachgewiesen werden.

Die Zeilen zu **QM** beziehen sich auf `src/backtester/engine/algorithm/QM_MVP.py`, **Exit** auf `exit_engine.py` im gleichen Ordner, **Config** auf `src/backtester/config.py`.

## S1 · P0 · Der letzte Balken kann sein eigenes Eröffnungshoch auslösen

Common Breakout §2 und Episodic Pivot §2. QM 1648–1653, 1712–1729, 1881–1912 aktualisiert das Hoch vor dem Vergleich und führt es auch nach Fensterende weiter. Bei einminütigen Schlusszeiten 09:31 bis 09:35 und Hochs 101 bis 105 entstand bereits um 09:35 eine Kaufabsicht mit Trigger 105. In der ersten Einminutenstufe genügte bei beiden Strategien der erste Balken. Die Warteschlange gab die Absicht erst beim Folgetakt frei.

**Abnahme.** Das Eröffnungsfenster exakt abschliessen, das Hoch festhalten und spätere Balken getrennt prüfen. Nach 105 darf 104 keinen Kauf auslösen, 106 genau einen. Vorab klären, ob eine spätere Berührung von 105 genügt. Diese Tests mit gültigen Zeitstempeln aus D1 wiederholen.

## S2 · P0 · Ein Filter für neue Einstiege kann Ausstiege unterdrücken

Common Breakout §5 und Episodic Pivot §4. QM 1184–1210 kehrt bei abgelehnter Aktienauswahl vor der Prüfung offener Positionen in Z. 1263–1330 zurück. Im isolierten Fall mit offenem Bestand, Stop 4,50 und bisherigen Schlusskursen 6 erzeugte die gleitende Durchschnittsregel bei 4,99 und 5,00 jeweils einen Verkauf. Der Tagesablauf erzeugte bei 4,99 wegen `UNIVERSE_MIN_PRICE_UNDER` keinen, bei 5,00 einen. Das betrifft auch die maximale Haltedauer. Intraday-Stops laufen über einen separaten Pfad.

**Abnahme.** Offene Bestände unabhängig vom Einstiegsscan verwalten. Jeden Aufnahmefilter einmal absichtlich scheitern lassen. Bei erfüllten Ausstiegskriterien müssen Verkäufe weiterhin entstehen und neue Käufe gesperrt sein.

## S3 · P1 · Staffelung und Aufstocken

Episodic Pivot §2.2 und Common Breakout §§2, 6. Config 167–193, 203–231 und QM 571–585, 1221–1248, 1693–1719. Mit offenem EP-Bestand aus Stufe 1 entstand trotz `allow_scale_in=False` um 09:55 eine weitere Kaufabsicht. Ohne offenen Bestand fehlt der späteren Stufe die frühe Historie. Bei gültiger Staffel ergaben `orh_window_minutes` von 5 und 30 dieselben Stufen 1, 5 und 60.

**Abnahme.** Beobachtung der Fenster und Erlaubnis zum Kauf getrennt führen. Bei untersagtem Aufstocken höchstens ein Einstieg je Symbol, Setup und Tag. Den Vorrang der Staffel definieren und inaktive Parameter bei Variantenvergleichen ausschliessen.

## S4 · P1 · Vorbörse und Eröffnungsvolumen

Episodic Pivot §§1, 5. Config 199–206 und QM 774–804, 837–848, 872–924, 941–968. Mit `ah_pm_mode=off` nutzte der Standardpfad `precomputed_preferred` Vorbörsenwerte. 10 % Gap und relatives Vorbörsenvolumen 3,0 bestanden, 9,99 % oder 2,99 scheiterten. Der Ersatzpfad teilt das Eröffnungsvolumen durch durchschnittliches Tagesvolumen. Bei 20 Balken mit Schlusszeiten 09:31–09:50 à 150.000 Stück und 1 Mio. Tagesvolumen ergab er 2,85, da die Summe der Indizes 0–19 den letzten Balken ausliess.

**Abnahme.** Quelle und Bezugsgrösse pro Modus festlegen, Ausweichpfade sichtbar machen. Im beschriebenen Fall 20 Balken und Verhältnis 3,0 nachweisen. Exakte LEAN-Zeitkonvention separat bestätigen.

## S5 · P1 · Handelskalender und Schlussauktion

Common Breakout §§4–5 und Episodic Pivot §4. Exit 112–132, 165–179 und QM 1280–1289, 1346–1348. Ein Einstieg am Freitag, 7. Juni 2024, führte bei Tag +3 bereits am Montag zum Teilverkauf von 30 aus 90 Stück. Gezählt werden Kalendertage. Bei `moc` ergibt 20:58 UTC im Sommer 16:58 Uhr in New York. Es folgt eine verzögerte gewöhnliche Market-Order. Damit belegt der Modus keine Ausführung in der Schlussauktion.

**Abnahme.** Zählbeginn und Sitzungen festlegen. Tag +3 nach Freitag ohne Feiertag wäre bei Handelstagen Mittwoch. Für Sommer, Winter und verkürzte Sitzungen einen fachlich zulässigen Auktionsauftrag mit vorab bekannten Informationen nachweisen oder die Option deaktivieren.

## Offene fachliche Entscheidungen

Relative Marktführer oder absolute Schwellen, Dauer der ersten „60m“-Kerze, Bedeutung des Konsolidierungshochs zusätzlich zum Eröffnungshoch und Volumenfaktor für EP als explizite Varianten dokumentieren. Die ODTs bestimmen diese Regeln nicht in jedem Detail. Die Ergebnisse eines Sweeps dürfen keine rückwirkende Regeldefinition liefern.

**Behalten.** Beide Tagesadapter akzeptierten geeignete Vortagsdaten und wiesen einen in der Historie enthaltenen Signaltag ab. Siehe `engine/strategies/common_breakout.py` Z. 77–91 und `episodic_pivot.py` Z. 46–53. Ein einzelner Testmonat ohne vorgeladene Historie reicht bei mindestens 45 bzw. 30 benötigten Tagesbalken nicht als Nachweis für einen Einstieg.
