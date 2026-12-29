# Strategiekritik 01 · Was der Backtester übersieht

26. Dezember 2026 · `feature/V3.0` · Prüfbasis `17b4eb0` · Daten bis 31. Juli 2025 · Zeiten in New York

Nachtrag zur Umsetzung mit neuen Kontrollläufen in [WP11 und Folgetests](WP11-Historische-Aktienauswahl.md). Die nachfolgende Kritik beschreibt den Stand vor diesen Änderungen.

**Der nächste Schritt ist die Korrektur der historischen Aktienauswahl.** Ein späterer Aktiensplit kann eine Aktie rückwirkend aus dem 5-Dollar-Filter werfen. Bei NVDA ist der Effekt an 237 Tagen messbar. Ein Renditeranking mit dieser Auswahl wäre wertlos.

**Keine der beiden Strategien ist wirtschaftlich abgenommen.** Common Breakout setzt eine sehr enge Vorauswahl vor einen Einstieg, der auch innerhalb der Konsolidierung kaufen kann. Beim Pivot verwechseln wir leicht die Zahl der vorgemerkten Titel mit echten Ereignissen. Die 1×-Volumenregel ist bei TSLA und NVDA selbst an Tagen mit aussergewöhnlichem Andrang extrem streng. Die aktuelle Umsetzung taugt damit für diese Titel nur als enger Spezialfall. Die Rentabilität der zugrunde liegenden Handelsideen bleibt offen.

| Frage | Befund | Konsequenz |
|---|---|---|
| Verfehlt das System starke Bewegungen? | Im stärksten auswertbaren TSLA-Ausschnitt 2024 fand der Breakout-Scan keinen Kandidaten. Ein einfacher Ausbruchstest meldete sechs Tage. | Den einfachen Test als Vergleich festhalten. Kein rückwirkendes Anpassen an TSLA. |
| Sind fehlende Signale meist Ablehnungen? | Von 954 verschiedenen Symboltagen haben nur 90 einen vollständigen Breakout- und 249 einen vollständigen Pivot-Verlauf. | Unprüfbare Fälle separat zählen. Für NVDA fehlt jeder vollständige Breakout-Tag der starken Phasen. |
| Funktioniert die Buchhaltung? | Nettobeträge aus 17 Ausführungen in elf gespeicherten Läufen stimmen mit neun geschlossenen Lots und den Laufkennzahlen überein. | Für diese Fälle belegt. Allen 17 Ausführungen fehlen Geld- und Briefkurse. Die erzielbaren Preise bleiben offen. |
| Was wird freigegeben? | Quellenprüfung und einzelne technische Entscheidungen sind nachvollziehbar. | Keine Freigabe von M4, `Compare`, `mode=all` oder Optimierung. Keine geänderten Standardwerte. |

## Zwei getrennte Ersturteile

Zwei getrennte Agentensitzungen ohne übernommene Gesprächshistorie lasen jeweils das neue Profil und den [gemeinsamen Prüfauftrag](Strategiekritik.md). Beide erhielten dieselben Zeitfenster und Quelldaten, keine Ergebnisse des jeweils anderen. Die folgenden Urteile sind redaktionell zusammengefasst. Der Hauptagent hat die Kernzahlen selbst nachgerechnet.

### Momentum-Trader

| Dimension | Common Breakout | Episodic Pivot |
|---|---|---|
| Regeltreue | Die Auswahl misst absolute Hürden. Relative Marktführerschaft und ein tatsächlicher Ausbruch aus der Basis sind ungesichert. WP9 verbessert nur die Beschreibung des Kontakts zur Linie. | Kurssprung und frühes Volumen bilden einen Teil der Idee ab. Ein überraschender Anlass und das Verhalten vor dem Ereignis fehlen als Nachweis. |
| Technik | Die Basis wird erkannt, ihr Hoch aber nicht als Eintrittsbedingung verwendet. Ein Hoch über der ersten Kerze kann einen sofort gescheiterten Versuch auslösen. | Ist die Volumenbedingung endlich erfüllt, kann der Kurs längst über dem Eröffnungshoch stehen. Die Regel verlangt kein erneutes Kreuzen. |
| Handelbarkeit | PLTR zeigt zwei Käufe ohne Bruch der Basis. SOXL zeigt zugleich den Preis einer späten Bestätigung. Positionskonzentration und Übernachtrisiko sind zu hoch für eine originalgetreue Nachbildung. | TSLA am 24.10.2024 ist ein ernsthafter verpasster Prüffall. Am 06.11. wäre ein früher Einstieg trotz späterem Anstieg gefährlich gewesen. |
| Nutzen | Als eng definierte Referenz behalten. Die Behauptung, damit die typischen Leader-Ausbrüche zu erfassen, ist unbelegt. | Die 3×-Regel als allgemeine Beschreibung des Setups verwerfen. 1× als strenge Kontrollvariante erhalten und frühes Volumen zur gleichen Uhrzeit untersuchen. |

### Quant-Research-Critic

| Dimension | Common Breakout | Episodic Pivot |
|---|---|---|
| Regeltreue | Die gewählten Zahlen sind Modellannahmen. Es fehlt ein Nachweis, dass jeder Zusatzfilter gegenüber einem einfachen Hoch-Ausbruch etwas beiträgt. | Ein Volumenideal wurde zur Pflichtbedingung. Die 63 Schlusskurse messen höchstens eine Teilstrecke der Vorgeschichte. |
| Technik | Der nominale Preisfilter hängt von späteren Splits ab. Die inklusive 40-%-Grenze scheitert an einer nachgerechneten Rundung. | Der Vortagsscan erzeugt Beobachtungen. Die Bestätigung im Tagesverlauf und die Risikogrenze sind eigene Entscheidungen. Die Statistik verwischt diese Trennung. |
| Handelbarkeit | Nominelles Stop-Risiko, tatsächlich gebundenes Kapital und realisierbarer Verkaufspreis müssen getrennt gemessen werden. | Ein erfolgreicher Ablauf mit nachträglich erhöhtem Stop-Limit belegt die Mechanik. Die Ausführbarkeit zu historischen Quotes ist offen. |
| Nutzen | Kein tragfähiger Nachweis für Mehrertrag nach Kosten. | Kein tragfähiger Nachweis für Mehrertrag nach Kosten. Die bisherige Auswahl eignet sich nicht für einen Variantenvergleich. |

**Wo die Prioritäten auseinandergehen.** Der Trader will für den Breakout zunächst den tatsächlichen Strukturbruch und für den Pivot das frühe Handelsvolumen prüfen. Der Quant stellt zuerst die historische Zulässigkeit, die finanzielle Exposition und den Vergleich mit einfachen Regeln in Frage. Als Vergleich nennt der Trader das Vorwochenhoch mit Fünfminutenbestätigung, der Quant das Hoch von 20 Sitzungen. Beide sehen den Nutzen als offen. Für den ersten kontrollierten Vergleich wählen wir das feste 20-Tage-Hoch. Das Vorwochenhoch bleibt eine separat zu zählende Variante. Die untersuchten Fälle entscheiden diesen Streit nicht.

## P0 · Historische Auswahl und Aussagekraft

### Ein Split von morgen ändert die Auswahl von gestern

**Belegt.** [Der Preisfilter](../src/backtester/engine/algorithm/QM_MVP.py#L752) vergleicht den gelieferten Schluss direkt mit 5 USD. NVDA schloss am 24.10.2018 nominell bei 199,32 USD. Im vorbereiteten Fünfminutenbestand sind es 4,983 USD. Die [späteren Splits 4 zu 1 und 10 zu 1](https://investor.nvidia.com/investor-resources/faqs/default.aspx?sh_print=yes) erklären den Faktor 40. Am 25.10. wäre die Aktie allein dadurch unter der Preisgrenze gewesen. Die gemittelte relative Tagesspanne betrug 4,127 %, der mittlere Tagesumsatz 2,893 Mrd. USD.

| 2018 bis Juli 2025 | Beidseits vollständige Schlusstagesdaten ohne Split am Tag | Unterschied an der 5-USD-Grenze | Davon auch Umsatz, Spanne und 103 vollständige Fünfminutensitzungen erfüllt |
|---|---:|---:|---:|
| NVDA | 1.773 | 237 | 128 |
| TSLA | 1.669 | 0 | 0 |

An allen 237 abweichenden Tagen beträgt der Preisfaktor 40. Die Zahl der dadurch verlorenen Käufe ist unbekannt. Das Problem betrifft die Verwendung bereinigter Kurse für nominale Grenzen. Die splitfreien Rohminuten aus den Kontrollläufen sind gesondert beurteilt.

Auch [Stückgebühren](../src/backtester/engine/algorithm/execution.py#L13) brauchen die damalige Stückzahl. Beim selben Gegenwert kosten hypothetisch 100 Aktien zu 199,32 USD die Mindestgebühr von 1 USD, 4.000 bereinigte Einheiten zu 4,983 USD dagegen 20 USD. Das ist eine Gegenrechnung, kein behaupteter NVDA-Fill.

**Abhilfe und Test.** Bereinigte Kurse für Verhältnisse behalten. Nominalkurs, tatsächlich handelbare Stücke und Gebühren über separat belegte Tagesfaktoren bestimmen. Den bereits bereinigten Bestand niemals erneut splitbereinigen. Unbekannte Faktoren sperren betroffene Aussagen. Das senkt die Abdeckung. Eine spätere Kapitalmassnahme darf bei identischem historischem Informationsstand weder die frühere Zulassung noch das wirtschaftliche Risiko oder die Gebühren ändern. Als Regression 199,32 / 4,983 und einen unveränderten TSLA-Tag verwenden.

Zusätzlich setzt [der Scanner](../src/backtester/engine/algorithm/QM_MVP.py#L795) für `exclude_otc=true` ausdrücklich `exclude_otc_enforced=False`. Es ist kein OTC-Kauf in diesen Piloten belegt. Vor einer breiten Auswahl braucht es historische Börsen- und Instrumentenzuordnung. Bei fehlender Information muss der Status sichtbar unbekannt bleiben. Ein Test mit Börsenwechsel und späterem Delisting muss frühere Mitgliedschaft unverändert lassen.

### Die Datenqualität selektiert die Stichprobe

**Belegt.** Das erste Ergebnis ist eine Messung der Prüfbarkeit. Für jeden Zieltag wurden der ganze Tag und der jeweils erforderliche Vorlauf auf lückenlose reguläre Rohminuten, widerspruchsfreie Zeitstempel und Splitfreiheit geprüft. Die Vollständigkeit des späteren Handelstags ist nur rückblickend bekannt und darf die historische Vorauswahl nicht bestimmen.

| Abschnitt | Untersuchte Plätze | Breakout mit 103 Vortagen | Pivot mit 63 Vortagen |
|---|---:|---:|---:|
| 20 Tage der stärksten Phasen | 320 | 14 | 84 |
| Zehn Tage davor | 160 | 10 | 28 |
| 20 Tage der Kontrollphasen | 320 | 56 | 102 |
| Zehn Tage davor | 160 | 10 | 35 |
| Verschiedene Symboltage nach Abzug der Überschneidungen | 954 | 90 | 249 |

Alle 14 auswertbaren Breakout-Tage der eigentlichen Anstiege stammen aus **einer einzigen Phase**, TSLA im Herbst 2024. Wer anhand dieser Stichprobe eine allgemeine Trefferquote ausweist, beschreibt in erster Linie die Datenverfügbarkeit. Betrachtet man ausschliesslich den Vorlauf bis zum Vortag, steigen die prüfbaren Zahlen auf 91 und 254. Fehlminuten, Kurskonflikte und Splits betreffen beim Breakout jeweils 827, 293 und 169 der 954 Fenster, beim Pivot 592, 225 und 66. Mehrere Gründe können dasselbe Fenster betreffen.

**Warum 2020 besonders lehrreich ist.** TSLA gewann in 20 Sitzungen 105,91 %. Am 9., 12., 16. und 18. März fehlen bei TSLA und NVDA je 14 volle Minuten. Die Intervalle 09:35–09:48, 09:36–09:49, 09:31–09:44 und 12:57–13:10 liegen vollständig innerhalb der [marktweiten Handelsunterbrechungen laut NYSE, S. 5–6](https://www.nyse.com/publicdocs/nyse/markets/nyse/Report_of_the_Market-Wide_Circuit_Breaker_Working_Group.pdf). Dies erklärt genau diese Lücken.

Eine getrennte Gegenrechnung, in der nur diese vier belegten Pausen als handelsfrei gelten, erhöht bei TSLA die prüfbaren Pivot-Tage dieser 30er-Gruppe von 1 auf 29. Beim Breakout bleiben es wegen anderer Lücken null. Für NVDA bleiben es bei beiden null. Am 03.04.2020 hätte TSLA mit 509,79 nach 454,47 USD zwar die Gap-Grenze übertroffen, aber bis 09:50 nur 0,2322 Tagesvolumina erreicht. Die Korrektur der Datenbewertung erzeugt also keinen automatischen Kauf.

**Abhilfe und Test.** Marktweite und titelspezifische Pausen mit Quelle, exaktem Intervall und Wiederaufnahme abgleichen. Nur vollständig überdeckte Minuten entschuldigen. Es entstehen keine Ersatzkurse und keine Fills während der Pause. Eine zusätzliche ungeklärte Minute oder ein tatsächlicher Handel im angeblichen Stopp muss weiterhin auffallen. Das braucht ein gepflegtes Ereignisarchiv. Historische Aktienauswahl, Datenqualität und ökonomische Bewertung bleiben getrennte Auswertungen.

## P1 · Common Breakout

### Was sucht das Modell tatsächlich?

[Kullamägis Beschreibung](https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/) beginnt mit relativen Marktführern über einen, drei und sechs Monate. Anschliessend sucht er einen starken Impuls, eine enger werdende Basis mit steigenden Tiefs und Unterstützung durch gleitende Durchschnitte. Der Einstieg darf über die Eröffnungsspanne erfolgen. Eine starre zusätzliche Pflicht zum Bruch des gesamten Basishochs ist eine separat zu prüfende Auslegung.

| Originalidee | Projektentscheidung und Gegenprobe |
|---|---|
| Führende Aktien mit vorherigem Schub | Mindestens 50 % vom Tief bis zum ersten Basisschluss und zusätzlich 40 % über 63 Schlusskurse. Keine Rangfolge im damaligen Universum. 63 Kurse ergeben 62 Renditeintervalle. |
| Geordnete Konsolidierung | Erste passende Länge 10–40, maximal 25 % Tiefe, zweite Spanne kleiner. Ein bis zu 2 % tieferes zweites Tief ist zulässig. TSLA am 24.10.2024 besteht dieses Teilkriterium bei zehn Tagen trotz 213,75 → 212,11. |
| Unterstützung an steigenden Linien | Die Referenz verlangt mindestens 97 % der SMA20 und SMA50 ohne Obergrenze. WP9 verlangt steigende SMA10 und SMA20 am Vortag und einen einzigen historischen Kontakt mit einer Linie. Auch ein Durchfallen durch die Linie zählt. |
| Abnehmendes Volumen | Mittleres Basisvolumen höchstens 70 % des 63-Tage-Vergleichs. Der Quotient ist eine eigene Projektannahme. |
| Ausbruch und Ausstieg | Tatsächlich 1, 5 oder 60 volle Minuten. Im Stundenchart des Autors endet die erste Kerze um 10:00. Tag +3, ein Drittel, Einstand und SMA10 sind eine feste Auswahl aus mehreren beschriebenen Möglichkeiten. |

**Belegt.** In den 90 streng prüfbaren Fällen erfüllen alle die gemeinsamen Preis-, Umsatz- und Spannenfilter. In beiden Regelfassungen bleiben null Tageskandidaten. Bei keinem dieser 90 Tage rettet das isolierte Weglassen eines einzelnen Filters die Formation. Die Volumenvorgabe scheitert an allen 90 Tagen bei jeder Länge. An allen 24 starken Tagen einschliesslich Vorphase scheitert auch der Impuls. Auf jedem dieser Tage verfehlt selbst die beste Länge mindestens drei Bedingungen. Am 24.10.2024 beträgt der beste Impuls 43,76 %, der geringste Volumenquotient 0,723 und der Anstieg über 63 Kurse −2,91 %. Der Titel kam aus einer Schwächephase. Ein Pivot wäre hier die plausiblere Hypothese.

**Gegenprobe über den ganzen Zeitraum.** Über alle vollständigen, konflikt- und splitfreien Ausschnitte von Januar 2018 bis Juli 2025 gibt es 169 TSLA- und 280 NVDA-Tage mit 103 Vortagen. Auch hier null Kandidaten. Ohne die Volumenbedingung entstehen bei TSLA null, bei NVDA 34 zusätzliche Kandidatentage in der Referenz und 18 in WP9. In beiden Fassungen übertrifft der Tageskurs an nur drei dieser Tage das Hoch der jeweils ersten passenden Basis. Am 04.03.2024 hält NVDA nach dem frühen Ausbruch über 845,45 USD das vorherige Tief, am 09.03.2023 fällt der Kurs nach einem ähnlichen Ausbruch bis auf 233,83 USD. Eine pauschale Lockerung würde beide Fälle aufnehmen.

**Einfacher Vergleich.** Wenn nach den ersten fünf Minuten ein späteres Minutenhoch sowohl deren Hoch als auch das Hoch der vorangegangenen 20 Sitzungen übertreffen muss, bleiben sechs der 90 Symboltage. Alle sechs liegen im selben TSLA-Anstieg. Am 25.10.2024 überschreitet der erste mögliche Abstand zum Tagestief mit 9,67 USD die Grenze von 8,1581. Am 28.10. um 10:21 liegt er bei 5,30 unter 8,3471 USD. Das ergibt bei 1.000 USD Planrisiko rechnerisch 188 Stück vor Kapitalprüfung. Das sind einzelne Signale ohne simulierte Orders. Die sechs Tage sind weder sechs unabhängige Gelegenheiten noch sechs Gewinne.

### Der Scanner berechnet ein Hoch, das den Kauf nicht begrenzt

[Die Strategie](../src/backtester/engine/strategies/common_breakout.py#L230) liefert das Basishoch. Für den Eintritt verwendet [die Ausführung](../src/backtester/engine/algorithm/QM_MVP.py#L1904) das Hoch der Eröffnungsspanne. Ein einzelner Docht darüber genügt.

- **PLTR am 30. und 31.10.2024.** Die Tageshochs 44,79 und 43,32 bleiben unter der Basis von 45,14. Zwei Stopps kosten zusammen 1.507,02 USD. Am zweiten Tag schliesst schon die Signalkerze bei 42,90 unter dem Auslöser 43,28. Selbst das Hoch der Ausführungsminute erreicht nur 43,12.
- **SOXL am 29.07.2025.** Kauf zu 27,743865, Tageshoch 28,16 unter der Basis 28,49. Netto −1.170,42 USD. Am 02.07. hätte eine zusätzliche Pflicht zum Strukturbruch dagegen den späteren Gewinner von 2.681,69 USD ausgeschlossen. Erst um 11:02 übersteigt der Kurs 25,83. Dann beträgt der Stop-Abstand mindestens 1,38 statt zulässiger 1,289 USD. SOXL ist ein [gehebelter ETF](https://www.direxion.com/product/daily-semiconductor-bull-bear-3x-etfs) und dient hier nur als Ablaufkontrolle.
- **HOOD am 03.06.2025.** Die Längen 10–15 passen. Bei zehn Tagen liegt das Hoch bei 68,20, die Spanne fällt von 7,19 auf 5,28 und der Volumenquotient beträgt 0,609. Eröffnung 69,89, Signal 09:34, Kauf 09:35, Ausstieg 09:40. Trotz Bruch der Basis und Tagesende bei 71,72 bleiben −931,46 USD. In den 18 Testtagen liefern beide Varianten einen Kandidaten. Ohne Volumenfilter erscheinen zwölf zusätzliche Tage, ohne Verengung drei. Zwei überschneiden sich über unterschiedliche Längen.

**Abhilfe und Test.** Eröffnungshoch, zusätzliches Basishoch und Bestätigung per Schluss getrennt schaltbar untersuchen. Für jede Länge die gemeinsamen Ablehnungen sichern. PLTR muss unter der strengeren Variante ausfallen und die entgangene frühe SOXL-Chance ebenso sichtbar bleiben. Separat 30 und 60 tatsächliche Minuten prüfen. Mehr Bestätigung kann den Einstieg verteuern und die zulässige Stückzahl senken.

**Reproduzierbarer Grenzfehler.** Bei 100 → 140 liefert [die aktuelle Rechnung](../src/backtester/engine/strategies/common_breakout.py#L214) 39,99999999999999 %. Der Adapter lehnt den exakten Grenzwert in einer sonst zulässigen synthetischen Basis ab. Ohne 40-%-Filter besteht sie. Dezimalen Kreuzvergleich verwenden und 139,9999, 140 sowie 140,0001 im selben Beispiel prüfen. Erwartet sind Ablehnung, Annahme, Annahme. Derzeit scheitern die ersten beiden. Bestehende Referenzfälle nach einer Änderung neu kennzeichnen.

## P1 · Episodic Pivot

### Eine Beobachtung ist noch kein Ereignis

[Der Originalbeitrag](https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/) stellt eine unerwartete Neubewertung in den Mittelpunkt. Häufig liefern Quartalszahlen den Anlass, gelegentlich ein ganzer Sektor. Der Autor nennt mindestens 10 % Eröffnungssprung und idealerweise ein Tagesvolumen in den ersten 15–20 Minuten oder früher. Im [Vortagsscan](../src/backtester/engine/strategies/episodic_pivot.py#L59) genügen unter anderem positives Durchschnittsvolumen und ein Voranstieg von höchstens 100 % über bis zu 63 Kurse. Das belegt keine mehrmonatige Seitwärtsbewegung und keine Überraschung. Erst am Handelstag folgen in der hier geprüften regulären Sitzung Gap, Volumen und Eröffnungshoch.

Im TSLA-Pilot vom 03.06. bis 30.07.2025 gab es 40 Vormerkungen, 120 mögliche Einstiegsstufen, keine Order und keinen Kauf. Je 31, 24 und 19 Stufen übertrafen ihr 1-, 5- oder 60-Minuten-Hoch. Das erklärt die 74 protokollierten Gap-Ablehnungen und 46 übrigen Stufen. Die unabhängige Rechnung zeigt, dass an **allen 40 Tagen beide Hürden** verfehlt wurden. Höchster Sprung +4,94 % am 06.06., höchster Volumenquotient 0,343 am 24.07. Ein Wechsel zu 1× hätte hier nichts geändert. Beim gleichzeitigen Breakout-Pilot sperrte ein Konflikt vom 28.02.2025 um 15:58 den längeren Vorlauf. Das ist keine Entscheidung gegen das Chartmuster.

### Die Volumenvorgabe und der Zeitpunkt wirken zusammen

Von 249 prüfbaren Symboltagen in den Fenstern passieren 229 die gemeinsamen Tagesfilter, 228 auch die Begrenzung des Voranstiegs. Nur drei erreichen 10 % Gap. Alle drei betreffen TSLA. Kein Titel erreicht die Referenz von 3× oder WP9 mit mindestens 1× bis 09:50. Auch unter sämtlichen 881 vollständigen Pivot-Tagen ausserhalb und innerhalb der Fenster erreicht kein einziger 1×. Die Höchstwerte betragen 0,5885 bei TSLA unter 372 Tagen und 0,5262 bei NVDA unter 509 Tagen. Je Aktie gibt es drei 10-%-Gaps. Diese Beobachtung über zwei liquide Titel lässt keine Verallgemeinerung auf kleinere Aktien zu.

| TSLA | Gap | Erste 20 Minuten relativ zum ganzen Tag / zu denselben 20 Minuten der Vortage | Gegenprobe bei entfernter Volumengrenze und unverändertem Prüfzeitpunkt ab 09:50 |
|---|---:|---:|---|
| 26.01.2023 | +10,69 % | 0,215 / 1,60 | Kein späterer Bruch des Hochs der ersten Minute von 161,42. |
| 24.10.2024 | +14,57 % | 0,588 / 3,51 | Um 09:50 liegt der Abstand 250,03 − 242,65 = 7,38 knapp unter 7,4581 USD. Der Kurs stand schon vor der Prüfung über dem Eröffnungshoch. |
| 06.11.2024 | +13,19 % | 0,437 / 2,44 | Erst um 11:55 wieder über dem Einminutenhoch. Abstand 10,08 über 8,2067 USD. |

Beide Bezugsgrössen verwenden den jeweiligen Mittelwert der 20 abgeschlossenen regulären Vortage. Die Variante mit derselben Tageszeit ist eine Diagnose. Volumen allein liefert keinen Eintritt.

**Der aussagekräftigste Fall ist der 24.10.2024.** Die [SEC nahm Teslas Ergebnismeldung](https://www.sec.gov/Archives/edgar/data/1318605/000162828024043432/0001628280-24-043432-index.htm) am Vorabend um 16:09:26 an. Das ist ein belegter Anlass. Wie stark die Zahlen die damaligen Erwartungen übertrafen, ist hier ungeprüft. Um 09:35 steht der Schluss bei 247,09 über dem Hoch der ersten Minute von 245,75. Die 14.899.932 Stück entsprechen dem 3,57-Fachen der typischen ersten fünf Minuten. Um 09:50 sind 37.819.459 von durchschnittlich 64.265.935,75 Tagesstücken gehandelt. Die festgestellte Stärke wird vom Tagesvolumenfilter verworfen.

[Das Signal](../src/backtester/engine/algorithm/QM_MVP.py#L72) prüft, ob das aktuelle Hoch über der Marke liegt. Ein frischer Wechsel von unten nach oben ist keine Voraussetzung. Bereits um 09:49 lag der Schluss bei 249,80. Ein späterer Bruch des 30- oder 60-Minuten-Hochs 251,10 um 11:07 scheitert an 8,70 USD Risiko. Am 06.11. hätte umgekehrt ein früher Ausbruch um 09:33 sein damaliges Tagestief bereits um 09:52 wieder unterschritten. Gerade an einer später stark laufenden Aktie kann ein früher Einstieg verlieren.

**Abhilfe und Test.** Ereigniszeit, Überraschung und Branchenbewegung getrennt erfassen. Bei gleichem Zeitpunkt zuerst den Volumennenner variieren. Dann die Uhr bei festem Nenner prüfen. Erst danach ein frisches Überschreiten separat testen. Nie einen früheren Ausbruch nachträglich kaufen. Fehlende Ereignisdaten bleiben unbekannt. Engere Bestätigung kostet frühe Chancen, schnelle Freigabe bringt zusätzliche Fehlstarts. Die Oktober- und Novemberfälle müssen beide im Test bleiben.

### Kontrollfälle

- **UBER am 02.08.2022.** [Ergebnisse vor Handelsbeginn](https://www.sec.gov/Archives/edgar/data/1543151/000154315122000021/0001543151-22-000021-index.html), +15,81 % Gap. Um 09:50 werden erstmals 1,0153 Tagesvolumina erreicht. Um 09:51 kreuzt der Kurs erneut 28,49 von unten, nach einem früheren Hoch bei 28,77. Der Abstand von 1,455 liegt über 1,07595 und unter 1,61393 USD. WP9 mit Faktor 1,0 lehnt korrekt ab. Ausschliesslich die Kontrolle mit 1,5 kauft 687 Stück um 09:52. SMA20 endet mit Zwangsverkauf und −407,56 USD. SMA10 verkauft nach dem Schluss vom 17.08. am 18.08. um 09:31 mit +1.257,58 USD. Die nachträgliche Auswahl und das abgeschnittene SMA20-Fenster machen eine Rangliste unzulässig.
- **SMCI am 14.05.2025.** +18,18 % Gap und 30.532.984 / 41.391.265,1 = 0,738 Tagesvolumina. Bei unveränderter Wartezeit und entfernter Volumengrenze scheitert der Bruch um 11:03 zusätzlich am Stop von 2,97 gegenüber 2,1124 USD. Bei sofortiger Freigabe um 09:33 lägen 1,64 innerhalb der Grenze. Schon der Folgeschluss 45,65 liegt wieder unter 45,99. Das bisherige Tagestief wird kurz darauf unterschritten.
- **TWTR am 04.04.2022.** 21,78 % Gap und 2,270 Tagesvolumina. Um 12:07 liegt der Abstand von 2,91 USD über 1,409524. Auch ein Volumentreffer ist noch kein zulässiger Kauf.
- **TSLA am 24.10.2019.** Die gesonderte Fünfminutendiagnose liefert einen scheinbar positiven WP9-Fall mit +17,05 % Gap und 1,145 Tagesvolumina. In den 63 Rohminuten-Vortagen fehlen 62 Minuten, davon 13 in der Volumenbasis. Selbst bei vorläufiger Rechnung liegt der Abstand um 09:48 mit 8,49 über 7,4375 USD. Die gröbere Auflösung belegt hier keinen handelbaren Einstieg.

## P1 · Risiko, Fills und Ausstiege

**Die Positionsgrösse ist ein eigenständiges Problem.** [Die Berechnung](../src/backtester/engine/algorithm/QM_MVP.py#L1990) begrenzt das geplante Stop-Risiko und die verfügbare Margin. [Kullamägi](https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/) nennt zusätzlich höchstens 30 % des Kontos in einem Titel über Nacht. Diese Leitlinie fehlt in den geprüften Abläufen.

- SOXL am 02.07.2025 zum Schluss mit 3.225 × 26,08 = 84.108 USD bei 104.394,55 USD Kontowert. **80,57 % über Nacht**. Der verkürzte 03.07. zählt als Sitzung. Der Drittelverkauf über 1.075 Stück erfolgt korrekt am 08.07. Die Einstiegsgebühr von 16,125 USD verteilt sich auf 5,375 und 10,75 USD. Beim Verkauf des Rests am 23.07. kostet allein die Lücke vom Vortagesschluss bis zur Eröffnung 1.376 USD, die erste Minute weitere 150,50 USD vor modellierter Slippage.
- HOOD am 03.06.2025 bindet intraday 87.356,26 USD. 1.242 × (70,33515 − 69,495) ergibt nach der Ausführung 1.043,47 USD Abstand zum Stop vor Gebühren bei 1.000 USD Planrisiko. [Die Kennzahl `exposure`](../src/backtester/analysis/metrics.py#L266) ist annähernd null, weil sie nur die Tagesschlüsse erfasst. Das ist als Schlussmessung korrekt und als Mass für die Tageshöchstbelastung ungeeignet.
- Alle 17 archivierten Ausführungen melden fehlende Quotes. LEAN verwendet Handelsbalken. Zwei modellierte Verkäufe liegen durch die Preisverschlechterung unter dem jeweiligen Balkentief. So ergibt der UBER-Zwangsverkauf 27,9610125 bei mindestens 27,97 im Balken. Das belegt die Modellannahme. Ob und wie viel zu einem solchen Kurs handelbar war, ist ungeklärt.

**Abhilfe und Test.** Stop-Budget, Kostenreserve, maximale Einzelposition und Übernachtgrenze getrennt führen. Vor Schluss mit bekannten Kursen entscheiden, späteren tatsächlichen Schlusswert als Kontrollmessung ausweisen. Keine Garantie eines exakten Schlussgewichts durch einen rückwirkenden Verkauf. Spitzenbelegung und Schlussbelegung getrennt zeigen. SOXL muss einen Grenzverstoss melden, HOOD trotz leerem Schlussbestand eine positive Tagesbelastung. Historische Quotes oder konservative Kostenbandbreiten für die Ausführungsprüfung beiziehen. Kleinere Positionen beschneiden Gewinner, zusätzliche Reduktionen kosten Gebühren.

## P2 · Die Ablehnungsstatistik beantwortet die falsche Frage

[Die Auswertung](../src/backtester/analysis/setup_decisions.py#L388) vergibt `ENTRY_NOT_TRIGGERED` auch als Restkategorie, wenn weder Ausführung noch protokollierte Ablehnung oder Einreichung vorliegt. Bei HOOD überschreiten die späteren 5- und 60-Minuten-Stufen ihre Hochs um 09:47 und 10:46. Der Tageskauf ist schon verbraucht. Im Journal stehen trotzdem zwei nicht ausgelöste Stufen. Dagegen stimmen die 46 nicht ausgelösten Stufen bei TSLA im Pilot tatsächlich mit der Kursprüfung überein.

**Abhilfe und Test.** Beobachtung, Qualifikation, erstmalige und erneute Überschreitung, fehlende Berechtigung, Reservierung, Orderabgabe und Fill getrennt protokollieren. Erstgrund und gleichzeitig verletzte Bedingungen je Basislänge festhalten. `entry_submitted` bezeichnet bisher schon das Einreihen. Tatsächliche Abgabe aus dem Orderjournal lesen. Alte Läufe bei fehlenden Belegen als unbestimmt behandeln. Die zusätzliche Protokollierung kostet Speicher und Laufzeit. Den Detailmodus auf Prüfläufe begrenzen.

## Empfohlene Reihenfolge nach WP10

Diese Reihenfolge ist ein Vorschlag. Es wurden weder neue Handelsregeln aktiviert noch Backtests beauftragt.

| Reihenfolge | Arbeit | Abnahmekriterium |
|---|---|---|
| 1 · P0 | Nominalpreise, Stücke und Gebühren, historische Börsenzugehörigkeit und belegte Handelsunterbrechungen | Der NVDA-Splittest ist invariant. Ein Börsenwechsel verändert die Vergangenheit nicht. Die vier Unterbrechungen vom März 2020 werden erkannt, eine ungeklärte Zusatzminute bleibt gesperrt. |
| 2 · P1/P2 | Risikogrenzen, Preisannahmen, Grenzwerte und nachvollziehbare Ablehnungen | SOXL und HOOD zeigen ihre tatsächliche Kapitalbindung. Der 40-%-Grenzwert stimmt. Tageskauf und ausbleibender Ausbruch sind im Journal unterscheidbar. |
| 3 · P1 | Regeln und Alternativen vorab versionieren | Relative Marktführer, Formationshoch, 30-/60-Minuten-Fenster, Volumenbasis, Ereigniszeit und Stop-Grenzen sind getrennt definiert. PLTR, HOOD, UBER, SMCI und beide TSLA-Gegenfälle bleiben dokumentiert. |
| 4 · P3 | Wirtschaftlichen Vorteil unabhängig prüfen | Zeitgerechtes Universum und ausführbare Kostenannahmen belegt, Regeln eingefroren, neue Daten getrennt und unabhängige Prüfung nach [Abnahmeverfahren](backtest_review.md). |

**Vorgeschlagener Falsifikationstest.** Ausgangshypothese je Strategie ist kein zusätzlicher mittlerer täglicher Nettoertrag gegenüber einer einfacheren Alternative. Für Breakout zählt ein Bruch des Hochs der 20 abgeschlossenen Vortage und des ersten Fünfminutenhochs. Für Pivot zählt ein Eröffnungssprung von mindestens 10 % mit demselben Fünfminutenausbruch. Im ersten Vergleich bekommen die Kandidaten dieselbe Einstiegsuhr, Ausstiege, Stopps, Liquiditätsgrenzen, Risiken, Kapitalgrenzen, Gebühren und Verzögerungen. Die zusätzlichen Bedingungen einzeln prüfen. Marktphasen nur anhand vorher festgelegter und damals verfügbarer Informationen ausweisen.

Vor dem nächsten unberührten vollen Handelsjahr die Varianten und die Auswertung festschreiben. Kalenderblöcke über alle Titel zusammen ziehen, benachbarte Tage zusammenhalten und die Zahl der Versuche bei den Konfidenzgrenzen berücksichtigen. Keine Freigabe, solange die simultane untere 95-%-Grenze für den Zusatznutzen nicht positiv ist oder der maximale Drawdown gegenüber der gleich belasteten Kontrolle steigt. Bei negativer Obergrenze die konkrete Zusatzregel verwerfen. Ein breites Intervall um null bedeutet zu wenig Evidenz. Bei zu wenigen unabhängigen Ereignissen weitere unberührte Daten sammeln. Die bekannte Stichprobe bleibt Entwicklungs- und Diagnosematerial.

## Messgrundlage und Nachrechnung

Die lokalen Zwischenstände liegen unter `outputs/validation/critique01-17b4eb0` und gehören nicht ins Repository. `windows.csv` enthält Auswahl und Bezugsdatum, `availability.csv` die Prüfbarkeit pro Fensterplatz und Auflösung. `screen.csv` hält die einzelnen Filterergebnisse innerhalb der Fenster fest, `all_screen.csv` die zusätzliche Prüfung aller ausreichend belegten Rohminutentage. Beide Tabellen beginnen erst bei vollständigem Pivot-Vorlauf einschliesslich Prüftag. Leere Breakout-Felder bedeuten fehlenden längeren Vorlauf. Für die Zählung nach Titel und Datum zuerst auf die gewünschte Auflösung einschränken und doppelte Tage entfernen.

### Auswahl der 32 Phasen

Je Aktie und Kalenderjahr vom 01.01.2018 bis 31.07.2025 wurden reguläre Schlusskurse aus dem splitbereinigten Fünfminutenbestand über [die Projektpfade](../src/backtester/paths.py) gelesen. Massgeblich ist der letzte geplante Balken der [regulären Sitzung](../src/backtester/analysis/sessions.py), auch an verkürzten Tagen. Verwendet wurden 21 aufeinanderfolgende vollständige Schlussbeobachtungen innerhalb desselben Jahres. Rendite in Prozent ist 100 × (Schluss am letzten Tag / Schluss vor dem ersten Bewegungstag − 1). Ohne passenden Schluss entfällt der betroffene Kandidat. Die stärkste beobachtbare Rendite hat Vorrang. Die Kontrolle ist das disjunkte 20-Tage-Fenster mit geringster Distanz zum Median aller gültigen Renditen desselben Titels und Jahres. Bei Gleichstand zählt das frühere Fenster. Eine mediannahe Phase kann selbst stark zulegen.

Die Datumsbereiche zeigen jeweils die 20 Bewegungstage. Die Spalten **CB / EP** zählen pro Fenster einschliesslich der zehn vorherigen Sitzungen höchstens 30 vollständig prüfbare Symboltage je Strategie. Null bedeutet hier fehlende Prüfbarkeit. Die Vorphasen dürfen ins Vorjahr reichen.

| Titel | Jahr | Stärkste Phase | % | CB / EP | Kontrollphase | % | CB / EP |
|---|---:|---|---:|---:|---|---:|---:|
| TSLA | 2018 | 12.10.–08.11. | +39,22 | 0 / 0 | 11.04.–08.05. | -0,89 | 0 / 0 |
| TSLA | 2019 | 23.10.–19.11. | +40,70 | 0 / 0 | 25.01.–22.02. | +1,03 | 0 / 0 |
| TSLA | 2020 | 19.03.–16.04. | +105,91 | 0 / 1 | 01.12.–29.12. | +17,59 | 0 / 13 |
| TSLA | 2021 | 11.10.–05.11. | +55,54 | 0 / 0 | 08.01.–05.02. | +4,46 | 0 / 0 |
| TSLA | 2022 | 08.03.–04.04. | +42,38 | 0 / 0 | 03.08.–30.08. | -7,58 | 0 / 19 |
| TSLA | 2023 | 09.01.–06.02. | +72,37 | 0 / 24 | 10.08.–07.09. | +3,84 | 19 / 30 |
| TSLA | 2024 | 24.10.–20.11. | +60,11 | 24 / 24 | 25.07.–21.08. | +3,58 | 17 / 30 |
| TSLA | 2025 | 22.04.–19.05. | +50,33 | 0 / 0 | 12.03.–08.04. | -3,87 | 0 / 0 |
| NVDA | 2018 | 03.01.–31.01. | +23,35 | 0 / 0 | 23.02.–22.03. | -0,12 | 0 / 0 |
| NVDA | 2019 | 11.03.–05.04. | +26,73 | 0 / 30 | 23.01.–20.02. | +6,54 | 0 / 7 |
| NVDA | 2020 | 19.03.–16.04. | +44,85 | 0 / 0 | 27.05.–23.06. | +8,39 | 0 / 0 |
| NVDA | 2021 | 12.10.–08.11. | +48,89 | 0 / 10 | 05.08.–01.09. | +10,69 | 0 / 0 |
| NVDA | 2022 | 17.10.–11.11. | +45,41 | 0 / 0 | 24.05.–22.06. | -3,24 | 30 / 30 |
| NVDA | 2023 | 06.01.–03.02. | +47,92 | 0 / 23 | 17.04.–12.05. | +5,91 | 0 / 0 |
| NVDA | 2024 | 21.05.–18.06. | +43,07 | 0 / 0 | 14.10.–08.11. | +9,60 | 0 / 8 |
| NVDA | 2025 | 22.04.–19.05. | +39,97 | 0 / 0 | 17.01.–14.02. | +3,92 | 0 / 0 |

Sechs TSLA-Tage kommen doppelt vor. Vier liegen zwischen 23. und 29.12.2020 und zwei am 07./08.04.2025. Keiner erfüllt die strenge Minutenprüfung. Zwischen den zwei Titeln fallen manche Bewegungen zeitlich zusammen. Das reduziert zusätzlich die Zahl unabhängiger Beobachtungen.

### So wurden die Zahlen gebildet

1. Die 98 Monatsdateien von Juni 2017 bis Juli 2025 unter `RAW_MINUTES` aus [selected_minutes.py](../src/backtester/engine/selected_minutes.py) für beide Titel auslesen. Der frühere Beginn deckt den Vorlauf ab. 2.825.334 Rohzeilen einschliesslich erweiterter Zeiten. Die reguläre Minute beginnt um 09:30 und steht um 09:31 zur Verfügung. Identische Zeilen nur einmal zählen. Bei Konflikten keine Variante bevorzugen. Keine zweite Quelle in die Zeitreihe einfügen.
2. Je Handelssitzung die erwarteten regulären Zeitstempel mit den Rohminuten vergleichen. Ganze Handelstage einschliesslich 210 statt 390 Minuten bei Frühschluss. Ein Widerspruch, eine fehlende Minute oder ein Split im betreffenden Rohzeitraum schliesst dieses Fenster von der strengen Nachrechnung aus. Die gesonderte Prüfung der März-Pausen bleibt separat. Keine Splits ein zweites Mal auf die vorbereiteten Daten anwenden.
3. Je Zieltag 103 bzw. 63 vorangegangene Sitzungen und den Tag selbst prüfen. Nur die abgeschlossenen Vortage zu Tageswerten für die Vorauswahl aggregieren. Mindestpreis 5 USD, durchschnittlicher Tagesumsatz über 20 Sitzungen mindestens 1 Mio. USD und mittlere Spanne relativ zum jeweiligen Schluss über 21 Sitzungen mindestens 3 %. Feste Liste von zwei Titeln. Keine Behauptung über damalige Zugehörigkeit zu einer Gewinnerliste.
4. [Referenz und WP9](Strategieregeln-v3.md) unabhängig nachrechnen. Für jede der 31 Basislängen von 10 bis 40 alle verfehlten Kriterien erfassen. Ein Symboltag besteht, sobald eine Länge alle Anforderungen erfüllt. Beim Weglassen eines Filters gewinnt der Tag nur dann neu, wenn bisher keine Länge passt und mindestens eine Länge allein an diesem Filter scheitert. Für Pivot erst Gap und kumuliertes Volumen vergleichen, danach anhand echter Minuten Trigger und Abstand prüfen. Es gibt keine hypothetischen Fills.
5. Als Zusatzprüfung dieselbe Rechnung über alle Tage beider Titel im Zeitraum durchführen. Das sind 1.905 mögliche reguläre Sitzungen je Titel. Die 449 bzw. 881 vollständigen Ausschnitte überlappen sich. Die Fünfminuten-Gegenrechnung für die 32 Fenster liefert nach Deduplizierung 332 bzw. 523 vollständige Ausschnitte dieser gröberen Auflösung. Der scheinbar positive TSLA-Fall von 2019 zeigt, weshalb eine gröbere Kerze keinen fehlenden Minutennachweis ersetzt.

### Verwendete Laufordner

Unter `outputs/validation/runs` identifizieren Zeitstempel und Suffix die gespeicherten Läufe eindeutig. Die Revision im Manifest ist die damalige Git-Basis. Der Hash des Python-Bestands erfasst zusätzlich lokale Änderungen. Prüfrevision `17b4eb07fa40dc5b6497cc5139466229accf07bf` hat den Python-Hash `b241513d53854acb2b6836faaf4e7bd6dac40e451e8b0df91a8039c1558a7d06`. Nur die entsprechend gekennzeichneten Läufe stimmen darin überein. LEAN-Image der archivierten Läufe ist `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`.

| Titel und Regel | Testzeitraum | Ende des Ordnernamens | Git / Python / Daten, jeweils gekürzt |
|---|---|---|---|
| TSLA Pivot Referenz | 03.06.–30.07.2025 | `20261224T204144286053Z_720af6da7e` | 067d97863 / ca6fd0083d0 / 9626eeb4d2 |
| HOOD Referenz | 03.–27.06.2025 | `20261225T145451315601Z_8faef8e200` | 5e49445ca / d81650d6d02 / 7603462563 |
| HOOD WP9 | 03.–27.06.2025 | `20261225T153238780784Z_800d35575a` | 5e49445ca / b241513d538 / 7603462563 |
| SMCI Referenz | 14.–21.05.2025 | `20261225T145506584254Z_bb66822be9` | 5e49445ca / d81650d6d02 / bf00caf51a |
| SMCI WP9 | 14.–21.05.2025 | `20261225T145550189179Z_2f0de49083` | 5e49445ca / d81650d6d02 / bf00caf51a |
| UBER WP9 | 02.–22.08.2022 | `20261225T153140298535Z_63725a6f3f` | 5e49445ca / b241513d538 / 87215302b6 |
| UBER WP9, 1,5 | 02.–22.08.2022 | `20261225T153254248929Z_ad886b2abf` | 5e49445ca / b241513d538 / 87215302b6 |
| UBER WP9, 1,5 und SMA10 | 02.–22.08.2022 | `20261225T153310175916Z_115b30c55a` | 5e49445ca / b241513d538 / 87215302b6 |
| PLTR WP9 | 30.10.–12.11.2024 | `20261225T153200933640Z_9f2c442884` | 5e49445ca / b241513d538 / bce63e4477 |
| SOXL WP9 | 02.–31.07.2025 | `20261225T153222119749Z_80fe0de2af` | 5e49445ca / b241513d538 / 5d39692009 |
| TWTR WP9 | 04.–22.04.2022 | `20261225T153118612019Z_a77947e297` | 5e49445ca / b241513d538 / 3c492306d9 |

### Tatsächlich geprüft und offen

- **Agenten und Projektprüfungen.** Codex und Claude Code erkannten beide neuen Rollennamen. TOML und YAML-Kopfzeilen aller acht Profilpaare wurden gelesen und die Namen und Beschreibungen abgeglichen. Die neuen Arbeitsanweisungen stimmen je Paar überein. Für die erste Kritik wurden die Profilanweisungen den beiden getrennten Codex-Sitzungen direkt zugewiesen. In Claude wurde die Erkennung geprüft. Der Hauptagent prüfte die internen Verweise und elf Laufpfade, `pip check` und die Projekttests. 296 Tests bestanden mit drei Warnungen aus `vbuild`. Der neu gefundene 40-%-Grenzfall stammt aus einem separaten Gegenbeispiel.

- **Durchgeführt.** Beide Profile untersuchten die 98 Rohmonate separat. Die Gegenrechnung des Hauptagenten für die 32 Fenster stimmt bei den 90 Breakout- und 249 Pivot-Tagen mit beiden überein. 678 Vergleiche mit den aktuellen Tagesadaptern bestätigen für die beiden Fassungen die unabhängig ermittelte Formation bzw. Pivot-Vormerkung vor der Intraday-Prüfung. Das Grenzbeispiel 100 → 140 wurde separat im Adapter reproduziert.
- **Laufnachweise.** Der Trader prüfte alle elf Archivläufe, der Quant davon neun ohne PLTR und TWTR. Der Hauptagent glich für elf Läufe `run_manifest.json`, Tageszähler, Orderjournale, `lean_fills_raw.json`, `trades.json`, offene Lots und Nettobeträge ab. 55 von 55 Stufen mit Status `ok`, einschliesslich Cache-Nutzung. Null Treffer vorberechneter Ganztagesindikatoren, keine offenen Lots, kein Fill auf dem Signalbalken oder nach dem letzten vorhandenen Kurs. Der Trader bestätigte 178 datierte Kontowerte, der Quant 154 in seiner Teilmenge. Keine Renditen über diese sich überlappenden Läufe aufsummieren.
- **Fehlgeschlagene Datenanfragen.** Im Archiv 178 Quote- und elf SPY-Anfragen, keine fehlgeschlagene Trade-Anfrage. Fehlende Quotes verhindern eine Bestätigung der Ausführung am historischen Geld- oder Briefkurs.
- **Ausgelassen.** Keine neuen LEAN-Läufe, Optimierungen oder Strategieänderungen. Kein historisches Volluniversum, kein unberührter Ertragstest und keine unabhängige M4-Abnahme. Die zweite Agentenmeinung ersetzt diese Freigabe nicht. Weitere Belege stehen in der [Datenprüfung](Datenpruefung-2026-12-25.md) und in [WP10](Strategieabnahme-WP10.md).
