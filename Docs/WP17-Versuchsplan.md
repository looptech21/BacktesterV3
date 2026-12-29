# WP17 · Prüfung der Handelbarkeit

29. Dezember 2026 · [Entwicklungsplan](Entwicklungsplan-WP15-WP19.md) · [Bekannte WP14-Stichprobe](WP14-Versuchsplan.md)

## Vor der zusätzlichen LEAN-Gegenprobe

Hypothese ist ein stabil höherer Nettoertrag durch die Bestätigung am Kerzenschluss. Wir verwenden in den vier bekannten WP14-Quartalen die Kontrolle ohne Formation. Für den ersten Ausbruch über das Maximum aus 20-Tage-Hoch und Hoch der ersten fünf Minuten genügt in der Kontrolle das spätere Hoch. Die Gegenprobe fordert den Schluss der betreffenden Fünfminutenkerze strikt über derselben Schwelle. Kein nachträglicher Filter. Gleiches Konto, Auswahl, Zeitauflösung, Kosten und Ausstieg. Beide Varianten werden mit identischem Anwendungscode je Quartal gerechnet, einschliesslich Positionskonkurrenz.

Je Quartal werden Käufe, Nettogewinn, maximaler Drawdown, Kapitalbindung und die im Vergleich ausgebliebenen Käufe nach Symbol und Signaltag ausgewiesen. Ein späterer Einstieg am selben Tag zählt separat. Ein Vorteil verlangt positive Nettodifferenzen in beiden Validierungsquartalen und der Schlussprobe, ohne einen höheren maximalen Drawdown. Auch bei Erfolg bleibt die Stichprobe explorativ. Keine Änderung des Standards.

```powershell
.\.venv\Scripts\python.exe -B scripts/run_filter_study.py outputs/validation/wp17-lean --variants control control_close --jobs 1
```

## Historische Quotes

Die bereits durchgeführte Quote-Diagnose der 310 WP14-Fälle bleibt getrennt. Die Annahmen von 1.000 ms Höchstalter und 100 Aktien je Round Lot sind Diagnosewerte. Eine einzelne angezeigte Quote belegt keine tatsächliche Ausführung. Details und Einschränkungen stehen im [Arbeitsstand](WP15-Abnahme.md).
