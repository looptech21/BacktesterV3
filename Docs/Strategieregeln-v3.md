# Strategieregeln der technischen Referenz v3

Stand 25. Dezember 2026 · [Plan](Umsetzungsplan.md) · [Prüfstand](Sanierungsstand.md) · [Varianten und Referenzfälle](Datenpruefung-2026-12-25.md) · [WP11 und weitere Testvarianten vom 26. Dezember](WP11-Historische-Aktienauswahl.md)

[WP12](WP12-Stops-und-Ausstiege.md) und [WP13](WP13-Wiedereinstieg-und-Trendfolge.md) dokumentieren die Ausstiegsanalyse und die optionalen Versuche vom 27. Dezember. Die folgenden Referenzregeln gelten weiterhin bei unveränderten Einstellungen.

Die Regeln legen reproduzierbare Entscheidungen fest. Die beiden ODT-Dateien beschreiben auch diskretionäre Varianten. Die hier gewählten Schwellen sind Ausgangswerte für Tests. Ihre wirtschaftliche Eignung ist ungeprüft. Die Skripte für technische Referenzläufe lockern die Schwellen ausdrücklich, damit die Buchführung geprüft werden kann.

## Gemeinsamer Einstieg und Ausführung

Quelle sind jeweils §2 und §3 der beiden ODTs sowie die Entscheidung des Eigentümers vom 12. Dezember 2026. Die strikte Überschreitung ist eine vorläufige Wahl.

| Regel | Bestätigung | Ablehnung oder Grenze |
|---|---|---|
| Zeit | Der in New York um 09:30 beginnende Minutenbalken ist um 09:31 verfügbar. Verfügbarkeit, Signal, Abgabe und Ausführung sind getrennte Zeitpunkte. | Keine fortgeschriebenen Kurse. Ein 5-Minuten-Balken ab 09:30 ist erst um 09:35 verfügbar. Keine 1-Minuten-Regel auf 5-Minuten-Daten. |
| Eröffnungshoch | Alle Fenster beginnen um 09:30. Das höchste Hoch aus vollständigen 1, 5 bzw. 60 Minuten bleibt fix. Das Hoch eines später abgeschlossenen Balkens muss strikt darüber liegen. | Bei fixiertem Hoch 105 lösen 104 und 105 nichts aus. 106 kann auslösen. Ein fehlender Fensterbalken sperrt dieses Fenster. |
| Erster gültiger Kauf | Bei zeitgleichem Signal gilt die Sortierung nach Symbol, Strategie und kürzerer Stufe. Ohne Aufstockung blockieren eine reservierte Order, eine gehaltene Position auch vom Vortag sowie ein bereits erfolgter Tageskauf weitere Einstiege je Titel. | Weitere Käufe brauchen beim kaufenden Setup ausdrücklich `allow_scale_in=true`. Die Zahl offener und reservierter Lots ist durch `max_positions` begrenzt. |
| Stop und Stückzahl | Referenz ist das bisherige Tagestief beim Signal. Für Risikoprüfung, Positionsgrösse und Margin gilt der höhere Wert aus Trigger und bekanntem Schlusskurs. Der Abstand zum Stop darf bei `hard` höchstens `max_stop_multiple × min(ATR14, ADR21)` betragen. | Kein Kauf bei fehlender Referenz im harten Modus, nicht positivem Abstand oder Stückzahl null. `warn` protokolliert eine Überschreitung, `off` lässt die Kappung aus. Ausführungslücken können das tatsächliche Risiko erhöhen. |
| Ausführung | Market-Order frühestens einen Quellbalken später auf einer echten Kerze desselben Titels. Ein unterschrittener Stop beim Kauf führt zu einem vorgemerkten Verkauf. | Das Signal garantiert keinen Preis. Keine Schlussauktion, keine Ausführung ausserhalb der regulären Sitzung. Für `next_open` wird die erste verfügbare abgeschlossene reguläre Kerze des Folgetags verwendet. |
| Kosten | Je Order gilt das Maximum aus Mindestprovision und Stückzahl × Stückprovision. Slippage ist bereits im Ausführungspreis enthalten. Teilverkäufe übernehmen die anteilige verbleibende Einstiegsgebühr. | Beim Kauf von 100 und Verkauf von 40 und 60 zu konstantem Kurs mit 10, 4 und 6 USD Kosten verbleiben −20 USD. Abweichungen zwischen Ereignisjournal, Ausführungen und Bestand sperren den Lauf. |
| Ausstieg | Positionen werden vor den Aufnahmefiltern geprüft. Das Kaufdatum ist Tag 0, danach zählen US-Handelssitzungen. Ein erzwungener Verkauf zum Laufende bezieht sich auf die letzte reguläre Sitzung. | Ein Filter für neue Einstiege darf offene Positionen nicht blockieren. Ein Freitag mit Tag +3 führt ohne Feiertag zum Mittwoch. |

## Common Breakout · `common_breakout_v3_reference`

Quelle [Regelhafte Zerlegung der Common Breakout Regeln](regelhafte%20Zerlegung%20der%20Common%20Breakout%20Regeln.odt), §§1–6. Siehe auch `engine/strategies/common_breakout.py`.

| Regel | Bestätigung | Ablehnung oder Grenze |
|---|---|---|
| Vorauswahl §1 | Nur abgeschlossene reguläre Tagesbalken bis zum Vortag. Mindestens 45 Tageszeilen bei den Vorgaben. Impuls vom vorherigen Tief zum ersten Konsolidierungsschluss mindestens 50 % mit Rückblick bis 63 Sitzungen. Ab 63 Zeilen zusätzliche 40 % über die zurückliegenden 63 Schlusskurse. | Keine späteren Tagesindikatoren. Der 3-Monats-Filter wirkt bei kürzerer Historie noch nicht. Die absoluten Grenzen bilden keine Top-1–2-%-Rangliste ab. |
| Konsolidierung §1 | Erste passende Dauer zwischen 10 und 40 Tagen. Tiefe höchstens 25 %, Tief der zweiten Hälfte höchstens 2 % unter dem der ersten Hälfte, kleinere zweite Spanne. Der bisherige Code verlangt mindestens 97 % der SMA20 und mindestens 97 % der SMA50. Nach oben gibt es keine Grenze. Mittleres Volumen höchstens 70 % des vorherigen Vergleichsfensters. | Gleiche Spannen erfüllen die Verengung nicht. Eine verlangte, nicht berechenbare SMA sperrt das Setup. Die genannten Filter sind einzeln konfigurierbar. |
| Ausbruch §§2–3 | Das Eröffnungshoch löst nach der gemeinsamen Regel aus. Das Konsolidierungshoch wird separat festgehalten. | Ein zusätzlicher Bruch des Konsolidierungshochs ist keine Voraussetzung der Referenz. Die im ODT als erste 60er-Kerze beschriebene halbe Stunde ist als eigenes 30-Minuten-Fenster zu prüfen. Hier sind 60 tatsächlich 60 Minuten. |
| Management §§4–5 | Standardmässig einmal rund ein Drittel an Tag +3, danach Stop auf Einstand. Beispiel 30 von 90 Stück. Der Rest folgt dem SMA10. | Kein Teilverkauf bei nur einem Stück. Ein Schluss strikt unter der SMA löst aus, Gleichstand genügt nicht. |

## Episodic Pivot · `episodic_pivot_v3_reference`

Quelle [Regelhafte Zerlegung der Episodic Pivot Regeln](regelhafte%20Zerlegung%20der%20Episodic%20Pivot%20Regeln.odt), §§1–5. Siehe `engine/strategies/episodic_pivot.py` und die Aktivierungsprüfung in `QM_MVP.py`.

| Regel | Bestätigung | Ablehnung oder Grenze |
|---|---|---|
| Vorauswahl §1 | Mindestens 30 abgeschlossene Sitzungen, positives mittleres Volumen der letzten 20 Tage. Vorheriger Anstieg über bis zu 63 Kurse höchstens 100 % bei aktivem Filter. | Ein höherer Anstieg scheitert. Es gibt keinen eigenständigen Nachweis eines Nachrichtenereignisses. |
| Reguläre Eröffnung §§1–2 | `off` schaltet Vorbörsendaten aus. Wie `proxy` verlangt es die reguläre Eröffnung mindestens 10 % über dem Vortagesschluss und die ersten 20 vollständigen Minuten mit Volumen von mindestens 3 × mittlerem Tagesvolumen der letzten 20 Tage. | 20 × 150.000 bei 1 Mio. Tagesvolumen ergibt genau 3. Vor 09:50 ist dieses Verhältnis unbekannt. Fehlende Eröffnungsbalken sperren den Einstieg. Der hohe Faktor ist fachlich offen. |
| Vorbörse §§1–2 | `full` kann vorberechnetes Gap und relatives Vorbörsenvolumen verwenden. 10 % und 3,0 erreichen die Standardgrenzen. | 9,99 % oder 2,99 verfehlen sie. `require_precomputed` sperrt bei fehlenden Werten, `precomputed_preferred` kann auf die reguläre Eröffnung zurückfallen. Quelle und Bezugsgrösse sind bei der Auswertung zu trennen. |
| Management §§3–4 | Eröffnungshoch, Stückzahl und Stop wie oben. Die SMA20 muss den ursprünglichen Stop strikt übersteigen. Erst ein Schluss unter dieser SMA aktiviert den Tagesausstieg. | Kein automatischer Drittelverkauf. `max_stop_multiple_hard` ist eine Konfigurationsgrenze für die weiche Schwelle und kein zweiter wirksamer Handelsfilter. |

## Gesonderte Varianten vom 25. Dezember 2026

Die Standardeinstellungen bilden weiterhin die Referenz. Die frühere Formulierung «innerhalb 3 %» beschrieb die tatsächlich einseitige Untergrenze ungenau. Die beiden folgenden Varianten lassen sich getrennt auswählen. Die genaue Zuordnung zu den Originalquellen steht im [Prüfbericht](Datenpruefung-2026-12-25.md).

- `common_breakout_v3_rising_contact` verlangt in der WP9-Konfiguration am letzten abgeschlossenen Handelstag eine gegenüber dem Vortag strikt steigende SMA10 und SMA20. An mindestens einem Konsolidierungstag liegt mindestens eine dieser Linien innerhalb der damaligen Tagesspanne einschliesslich der Grenzen. Die 3-%-Untergrenze entfällt.
- `episodic_pivot_v3_by_deadline` verlangt in der WP9-Konfiguration weiterhin mindestens 10 % Eröffnungssprung. Das kumulierte Volumen ab 09:30 muss bis einschliesslich 09:50 mindestens den Mittelwert der letzten 20 abgeschlossenen regulären Sitzungen erreichen. Prüfung nach jeder abgeschlossenen Quellkerze. Der Ausbruch muss bei erfüllter Volumenbedingung feststellbar sein. Ein früheres Signal wird nie rückdatiert. Das Volumen nach 09:50 zählt nicht mehr.

Für beide Varianten gelten die gemeinsamen Ausführungsregeln. Die Stückzahl wird seit dem 25. Dezember auch in der Referenz mit dezimalen Preisen abgerundet. Dadurch entfallen Rundungsfehler an exakten Stückgrenzen.

## Grenzfälle und Kontrollläufe aus WP10

Bei exakt 10 % Eröffnungssprung, einer Berührung auf Hoch oder Tief und einer Stop-Distanz exakt auf der zulässigen Grenze ist die jeweilige Bedingung erfüllt. Ein Schluss auf der gleitenden Linie löst keinen Verkauf aus. Beim Pivot aktiviert Gleichstand der Linie mit dem Anfangsstop den Tagesausstieg noch nicht. Eine tatsächlich gehandelte Sitzung mit True Range null zählt im ATR-Fenster mit null.

Für den [UBER-Kontrollfall](Strategieabnahme-WP10.md) wurde die maximale Stop-Distanz separat von 1,0 auf 1,5 × min(ATR14, ADR21) gesetzt. Der Stop selbst bleibt am bisherigen Tagestief. Ein zweiter Test verwendet zusätzlich SMA10 statt SMA20 für den Ausstieg. Die Standardparameter bleiben unverändert.

## WP14 · Optionale Filterstudie

Seit WP15 gilt für alle Profile dieselbe Dezimalrechnung für die Verengung. Gleiche Spannen scheitern auch bei anderer Aktienstückelung. Für die [Gegenprobe WP17](WP17-Versuchsplan.md) darf ausschliesslich die Kontrolle der Filterstudie mit `confirm_close=true` wiederholt werden. Sie erhält die eigene Regelversion `common_breakout_wp17_control_high_20_close`. Die 26 WP14-Varianten und die Vorgaben der Anwendung bleiben gleich.

Im [Versuch](WP14-Versuchsplan.md) gilt für sämtliche Filter derselbe Ausbruch über das Hoch der letzten 20 abgeschlossenen Sitzungen und die erste vollständige Fünfminutenkerze. `formation_profile=legacy` bleibt die Vorgabe. Bei diesem historischen Profil ersetzt `high_20` die Formation weiterhin vollständig.

Für den isolierten Vergleich im Szenarioeditor auf `rising_contact`, SMA [10, 20], Einstieg [5] und `high_20` stellen. `control` lässt alle Formationen durch. `only_…` misst eine Eigenschaft am letzten Höchststand in 60 Sitzungen. `wp9` durchsucht die ursprünglichen Längen. `without_…` lässt jeweils eine Anforderung weg und wiederholt die Suche. `trend` und `compression` sind zwei feste Kombinationen. Alle neuen Profile benötigen 123 vollständige Vortage. Von diesen lässt nur `wp9` zusätzlich den Vergleich mit `opening` oder `base` zu. Die [Auswertung](WP14-Breakout-Filteranalyse.md) beschreibt Messung und Grenzen. Die Standardstrategie bleibt unverändert.

## Noch vor einem Strategieexperiment festzulegen

Die Referenz legt keine optimale Variante fest. Vor einer wirtschaftlichen Auswertung sind die Leader-Auswahl, die zusätzliche Konsolidierungsschwelle, die 30- oder 60-Minuten-Konvention, die Volumenbezugsgrösse und die Ausführungsannahme bei Kurslücken festzuschreiben. Bei Änderungen an diesen Definitionen müssen die Regelversion, die Beispiele und die zugehörigen Tests zusammen aktualisiert werden.
