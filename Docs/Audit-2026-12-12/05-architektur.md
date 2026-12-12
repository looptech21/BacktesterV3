# Architektur, Oberfläche und Betriebsqualität

[Zur Entscheidung](README.md) · Perspektive `backtest-architect` und separate Gegenproben des Hauptagenten

Der Architekt hat die Verbindungen zwischen GUI, Einstellungen, Ausführung und Speicher geprüft. Die ergänzenden Beispiele stammen aus isolierten Funktionsaufrufen des Hauptagenten. Es gab keinen Schreibzugriff auf die Datenbank. Pfade beginnen bei `src/backtester/`.

## A1 · P0 · Ein technischer Erfolg reicht bis zur Rangliste

`engine/lean_ingest.py` Z. 13–22, 91–94 liefert bei einer fehlenden Datei, defektem JSON oder unerwarteter Struktur eine leere Liste. In `engine/runner.py` Z. 201–249, 440–479 sind Verstösse im Matching nur ein Detail. Der Gesamtstatus prüft Fehler der Stufen. Die drei letzten Stufen wurden im Speicher mit simuliertem Dateizugriff aufgerufen.

| Eingabe | Parse / Match / Metrics | Verstösse | Score der resultierenden Kennzahlen |
|---|---|---:|---:|
| Datei fehlt | ok / ok / ok | 0 | 15,0 |
| Abgebrochenes JSON | ok / ok / ok | 0 | 15,0 |
| Gültige leere Liste | ok / ok / ok | 0 | 15,0 |
| Verkauf ohne Einstieg | ok / ok / ok | 1 | 15,0 |

**Abnahme.** Fehlerhafte oder fehlende Pflichtergebnisse müssen eindeutig scheitern. Eine gültige leere Liste darf einen Lauf ohne Handel belegen. Der Lauf erhält keine Rangfreigabe. Bei ungeklärter Positionsdifferenz muss der Grund bis zur Oberfläche sichtbar bleiben. Die drei Stufen wurden direkt aufgerufen, ein kompletter Fehlerlauf wurde nicht erzeugt.

## A2 · P1 · Unterschiedliche Varianten können dieselbe Wirkung haben

`gui/pages/scenario_model.py` Z. 164–166 und `config.py` Z. 271–273 bieten Provision pro Stück, Mindestprovision und Slippage an. Im Enginepfad war für diese Einstellungen keine Anwendung erkennbar. `engine/algorithm/QM_MVP.py` Z. 2009–2016, 2043–2044 liest Gebühren aus dem Orderereignis und protokolliert Slippage als null. LEAN selbst weist Gebühren aus.

Beim direkten Aufruf von `expand_sweep` ergaben korrekt geschriebene Werte für `execution.slippage_bps` von 1 und 9 verschiedene Experiment-IDs. Mit dem Tippfehler `execution.slipage_bps` entstanden zwei deklarierte Varianten mit effektiv jeweils 5 und identischer ID. Siehe `sweep/grid.py` Z. 18–55 und `config.py` Z. 26. Der Tippfehler betrifft frei gelieferte Konfigurationen. Die Designseite arbeitet mit einem Feldkatalog und begrenzt die Zahl der Szenarien bereits.

**Abnahme.** Unbekannte Schlüssel ablehnen, historische Formate bewusst migrieren. Pro aktivem Kostenparameter eine kontrollierte Ausführung mit vorhersagbarer Änderung zeigen oder den Parameter vor dem Lauf sperren. Identische effektive Varianten kenntlich machen.

## A3 · P1 · Ein Teil der Varianten kann unsichtbar bleiben

`gui/services/backtest_service.py` Z. 159–199 setzt den Gesamtstatus schon bei einem Erfolg auf `ok`, zählt übersprungene Fälle als Fehler und hält Ausnahmen vor Ergebnisrückgabe nur im flüchtigen Verlauf fest. `gui/state.py` Z. 284–299 zählt gespeicherte Läufe. `tests/gui/test_backtest_service.py` Z. 156–201 simuliert eine erfolgreiche Gruppe.

**Abnahme.** Vor Beginn alle geplanten Varianten persistieren. Bei je einem Erfolg, einem übersprungenen Fall und einer Ausnahme müssen nach einem Neustart drei Fälle mit Gründen und unvollständigem Gruppenstatus sichtbar sein.

## A4 · P1 · Laden kann den Bestand oder die Basis verändern

`gui/pages/design_page.py` Z. 270–307, 541–566, 843–866 kann nach fehlgeschlagener Validierung Teile eines Szenarios mit der aktiven Basis kombinieren und trotzdem Erfolg anzeigen. Ein gespeicherter Entwurf wird beim Laden einer Basis automatisch übernommen.

`gui/services/backtest_service.py` Z. 240–266 ruft in der Ansicht `analysis/setup_decisions.py` Z. 495–516 auf. Bei existierendem Trace und unvollständigen abgeleiteten Dateien kann der Lesevorgang drei JSON-Dateien schreiben. Im Bestand erfüllten 13 Laufordner die Dateibedingung. Diese Funktion wurde für den Audit nicht aufgerufen.

**Abnahme.** Vollständig validieren, dann in einem Schritt übernehmen. Bei Fehler bleibt der bisherige Zustand erhalten. Alte Läufe trotz neuer Entwürfe exakt wiedergeben. Vor und nach blosser Ansicht müssen alle Hashes gleich sein. Rekonstruktionen separat und versioniert ablegen.

## A5 · P1 · Experiment-ID und Ausführungsstand

`experiment.py` Z. 19–30 entfernt den Runner samt Algorithmusdatei und Image aus dem Konfigurationshash. Zwei unterschiedliche Testwerte für das Docker-Image führten bei sonst gleicher QBTS-Konfiguration zur ID `8f3c75d1c214634e`. Dies kann für die Identität einer Idee sinnvoll sein. `engine/runner.py` Z. 285–321 dokumentiert jedoch keine belastbare Zuordnung von Revision, tatsächlich aufgelöstem Image und verwendeten Daten. `engine/lean_runner.py` Z. 177 löst die Titelliste erneut auf.

**Abnahme.** Die Konfigurations-ID beibehalten und einen getrennten Ausführungsnachweis mit Quellstand einschliesslich lokaler Änderungen, Image-Digest, verwendeter Konfiguration, Datenfingerprint, tatsächlicher Titelliste und Regelversionen erfassen. Einmal aufgelöste Titel für Konvertierung und LEAN verwenden. Ein geändertes Image oder eine geänderte Quelldatei muss im Vergleich erkennbar sein.

## Was gegen einen vollständigen Neustart spricht

`gui/app.py` Z. 140–168, `gui/pages/design_page.py` Z. 568–608, 688–709 und `gui/services/backtest_service.py` Z. 63–70, 171–178 zeigen einen gemeinsamen Weg für Einzel- und Gruppenläufe. Damit kann ein neuer Kern dieselben Eingaben und Ansichten bedienen. Der Plan in `BacktesterV3_ClaudePlan.odt` nennt unter „Trust & Auditability“ bereits Datenhash, Codeversion und Kostenausweis. Dort besteht eine konkrete Lücke zwischen Entwurf und Umsetzung.

Der statische Lauf von Ruff ohne Cache ergab 92 Meldungen. Die zwei F821 in `sweep/grid.py` Z. 61–62 betreffen vorwärts referenzierte Typen und beweisen keinen Absturz beim normalen Aufruf. Diese Pflegearbeiten sind gegenüber falschen Handelsereignissen nachrangig.
