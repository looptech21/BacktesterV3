# Subagenten für BacktesterV3

Nenne im Auftrag den Profilnamen, die konkrete Frage und die Datenbasis.
Bei einem gespeicherten Lauf gehört der genaue Ordner dazu. Für eine
Umsetzung benenne auch die gewünschte Änderung und den erwarteten Test.
Die Profile sind für den gezielten Einsatz auf Zuruf eingerichtet.

| Frage | Profil | Erwartetes Ergebnis |
|---|---|---|
| Wie wirkt sich eine Änderung auf mehrere Module aus? | `backtest-architect` | Betroffene Schnittstellen, Risiken für gespeicherte Szenarien, Reihenfolge und Abnahmetests |
| Waren die Kurse und Indikatoren zum Entscheidungszeitpunkt verfügbar? | `market-data-engineer` | Datenabdeckung pro Symbol, Lücken und frühester verwendbarer Zeitpunkt |
| Durfte die Strategie dieses Signal erzeugen? | `strategy-specialist` | Vergleich von Regel, Konfiguration und Entscheidung samt Grenzfall |
| Wie wurde aus dem Signal ein abgerechneter Trade? | `lean-engineer` | Zeitfolge von Order und Ausführungen, Mengen und Gebühren pro Position |
| Ist der Vergleich zwischen Läufen belastbar? | `quant-analyst` | Beispielrechnung, Einfluss von Zeitraum und Stichprobe auf Kennzahl und Rang |
| Hält eine konkrete Behauptung einer Gegenprüfung stand? | `backtest-auditor` | Eigenständige Nachrechnung mit Urteil und überprüfbaren Belegen |

## Aufträge zum Kopieren

### Datenabdeckung

> Nutze `market-data-engineer`. Prüfe für QBTS im Juli 2025 die tatsächliche
> Abdeckung der 5-Minuten-Daten und der Tagesindikatoren. Für welche Tage
> fehlen Daten oder wurden sie erst später verfügbar? Nur untersuchen.

### Strategie

> Nutze `strategy-specialist`. Gleiche die Episodic-Pivot-Regeln aus dem
> ODT-Dokument in Docs mit der Volumenbestätigung in QM_MVP.py ab. Zeige
> je einen Fall knapp unter, genau auf und knapp über der Schwelle.

### Ausführung

> Nutze `lean-engineer`. Reproduziere die Zuordnung der Einstiegsgebühr
> bei zwei Teilverkäufen im FIFO-Matcher. Ergänze einen Regressionstest
> und korrigiere die Zuordnung. Beschränke Änderungen auf Matcher und Tests.

### Kennzahlen

> Nutze `quant-analyst`. Vergleiche für dieselben Trades die annualisierte
> Rendite über die gesamte Laufzeit und über die aktive Handelszeit.
> Erläutere getrennt, welche Werte in den Trader Score eingehen.

### Architektur

> Nutze `backtest-architect`. Plane einen neuen Strategieparameter von
> RunConfig über den Szenarioeditor und Sweeps bis LEAN. Zeige, wie alte
> Szenarien weiter geladen werden können. Liefere einen Plan mit Tests.

### Unabhängige Prüfung

> Nutze `backtest-auditor`. Prüfe die aktuelle Änderung am FIFO-Matcher
> mit einem eigenen Beispiel aus drei ungleich grossen Teilverkäufen.
> Lässt sich jede Gebühr genau einmal zuordnen? Belege die Antwort.

## So bleiben die Ergebnisse überprüfbar

- Für Analyseaufträge bleiben Dateien unverändert. Daten, Strategie,
  Ausführung und Kennzahlen können bei einem Umsetzungsauftrag Code und
  Tests in ihrem Bereich ändern. Architektur und Audit bleiben lesend.
- Für die Gegenprüfung des Gebührenfehlers zuerst den korrigierten Matcher
  auf die gespeicherten Ausführungen anwenden und neue Ergebnisse getrennt
  ablegen. Die ursprünglichen `trades.json` zeigen weiterhin den alten Stand.
  Dem Auditor die Rohdaten, den neuen Stand und die zu prüfende Aussage geben.
- Eine zweite Meinung setzt einen tatsächlich ausgeführten, getrennten
  Prüfauftrag voraus. Der [Prüfablauf](backtest_review.md) gilt auch dann,
  wenn der Hauptagent eine Selbstprüfung ausdrücklich als solche ausweist.

## Einrichtung

Die Profile liegen in [`.codex/agents`](../.codex/agents/) und
[`.claude/agents`](../.claude/agents/). Bei [Codex](https://learn.chatgpt.com/docs/agent-configuration/subagents)
erben sie die Berechtigungen der Hauptsitzung. Lesender Zugriff ist dort eine
Arbeitsanweisung. In [Claude Code](https://code.claude.com/docs/en/sub-agents)
kannst du die Rolle auch mit `@` auswählen. Architektur und Audit haben dort
nur `Read`, `Grep` und `Glob`. Die vier übrigen Profile haben zusätzlich
`Edit`, `Write` und `Bash`. Persönliche Freigaben bleiben unverändert.
