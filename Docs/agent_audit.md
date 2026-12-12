# Agenten im BacktesterV3 am 12. Dezember 2026

Ausgangspunkt war der lokale Stand `a33c623`. Gegenstand waren die
Entwicklungsassistenten, ihre Projektanweisungen und die Qualität ihrer
Prüfungen. Die Handelslogik blieb unverändert.

## Ursprünglicher Bestand

Vor der Prüfung gab es keine projektspezifischen Agentenprofile.
`AGENTS.md` und `CLAUDE.md` beschrieben die Arbeit im Projekt. Die
vorhandenen Skills enthielten keinen eigenen Prüfer für den Backtester.
Die Standardrollen decken die allgemeine Codearbeit bereits ab. Dazu gehören
bei [Codex](https://learn.chatgpt.com/docs/agent-configuration/subagents)
`default`, `explorer` und `worker`, bei
[Claude Code](https://code.claude.com/docs/en/sub-agents) unter anderem
`Explore`, `Plan` und `general-purpose`.

## Entscheidung nach der Bestandsaufnahme

Der erste Schritt war eine gemeinsame Prüfrolle. Für den gezielten Einsatz
stehen jetzt zusätzlich fünf Fachprofile zur Verfügung. Der
[Leitfaden für die sechs Rollen](subagents.md) enthält die Zuständigkeiten
und Beispielaufträge. Ich empfehle weiterhin, pro Frage mit einer einzelnen
Rolle zu beginnen. Für die Prüfung einer Korrektur sollte der Auditor die
Rechnung aus den ursprünglichen Daten selbst herleiten.

## Nutzung und Grenzen

Beispiel für einen gezielten Auftrag mit dem [Prüfablauf](backtest_review.md)

> Bitte nutze `backtest-auditor` für das angegebene Laufverzeichnis. Lässt
> sich der Nettogewinn aus den Ausführungen rekonstruieren? Prüfe einen
> Teilverkauf einzeln und nenne die Order-IDs. Ändere keine Dateien.

- Die lokale Codex-Diagnose erkannte alle sechs Profile einschliesslich
  [des Auditors](../.codex/agents/backtest-auditor.toml).
  Codex [übernimmt die Rechte der Hauptsitzung](https://learn.chatgpt.com/docs/agent-configuration/subagents).
  Der Verzicht auf Änderungen ist hier eine Anweisung.
- Das [Claude-Profil](../.claude/agents/backtest-auditor.md) erlaubt
  `Read`, `Grep` und `Glob`. Claude Code aus der VS-Code-Erweiterung
  meldete bei der Initialisierung alle sechs Namen und Beschreibungen.
  Die Prüfung der Erkennung umfasste keine Ausführung der Fachaufträge.
- Die persönliche Claude-Konfiguration enthielt 22 Shell-Freigaben, darunter
  allgemeine Python-Aufrufe und ältere Linux-Pfade. Diese Freigaben sollten
  separat auf ihren heutigen Bedarf geprüft werden. Sie blieben unverändert.

## Stichprobe als Selbstprüfung

Beide lokalen Läufe `outputs/smoke/runs/horizon_qbts_*_8f3c75d1c2` vom
12. Dezember meldeten fünf erfolgreiche Stufen, 31 Ausführungen, 20
geschlossene Trades und keine offenen Positionen oder Matching-Fehler.
Es handelt sich um zwei Wiederholungen desselben Experiments.

| Rechnung in USD | Ergebnis je Lauf |
|---|---:|
| Verkäufe minus Käufe minus Gebühren laut Ausführungen | 26.378,03 |
| Summe von `trades.json` über `pnl_net` | 26.356,52 |
| Zu viel abgezogene Gebühren | 21,51 |

Der [Gebührenabgleich](../scripts/check_run_fees.py) fand 226,88 USD
Rohgebühren und 248,39 USD Abzüge. Eine zusätzliche Zuordnung nach Order-ID
erklärte die volle Differenz durch neun weitere Teilverkäufe. Für Einstieg
13 entfielen beispielsweise 0,74 USD zu viel auf Ausstieg 23.

Im [FIFO-Matcher](../src/backtester/engine/trade_matcher.py#L141) sinkt
die Restmenge, während die ursprüngliche Einstiegsgebühr als Basis erhalten
bleibt. Bei 100 Stück und 10 USD Einstiegsgebühr kosten zwei Verkäufe von
je 50 Stück dadurch 5 und 10 USD anteilige Einstiegsgebühr. Erwartet sind
5 und 5 USD. Die Korrektur sollte zuerst diesen Fall als Regressionstest
festhalten und danach die gespeicherten Ausführungen erneut auswerten.
Die Stichprobe prüft das Verfahren. Eine zweite Agentensitzung fand nicht statt.
