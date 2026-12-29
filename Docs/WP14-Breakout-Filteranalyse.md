# WP14 · Was bringen die Breakout-Filter?

27. Dezember 2026 · [Vorab festgelegter Versuch](WP14-Versuchsplan.md) · [WP13](WP13-Wiedereinstieg-und-Trendfolge.md) · [Referenz](Strategieregeln-v3.md) · [Prüfverfahren](Strategiekritik.md)

**Die vollständige WP9-Formation hat keinen nachgewiesenen Zusatznutzen.** Bei identischer 20-Tage-Schwelle steigt der mittlere Gewinn pro verbliebener Einzelposition von 0,064 auf 0,544 geplante R. Von 1.041 auswertbaren Chancen bleiben jedoch nur 42. Rechnet man auch die 999 ausgelassenen Chancen mit null ein, sinkt der Ertrag von 0,064 auf 0,022 R pro ursprünglicher Chance. Das simultane 95-%-Intervall für den Unterschied reicht von −0,315 bis +0,231 R. Die Richtung lässt sich nicht zuverlässig bestimmen.

In den vier separat gestarteten LEAN-Quartalen verliert die Kontrolle mit 101 Käufen **4.457,80 USD**. WP9 mit derselben Schwelle verliert **259,53 USD**. Sämtliche elf WP9-Käufe liegen in einem Quartal. Im Mittel sind nur 1,61 % des Kontos investiert, gegenüber 9,40 % bei der Kontrolle. Der ursprüngliche WP9-Eintritt über das Eröffnungshoch bringt +2.084,95 USD bei 27 Käufen. Dieser Vergleich vermischt Filter und Eintrittsschwelle.

**Empfehlung für die Forschung.** Von der einfachen Kontrolle ausgehen und den Impuls zuerst einzeln nachprüfen. Die stärksten Zweifel gelten der starren Volumenquote und der Überlagerung mehrerer Momentum-Messungen. Auch die einfache Kontrolle selbst hat keinen belastbaren Nachweis eines handelbaren Vorteils. Der Standard bleibt unverändert. M4 bleibt offen.

## 1 · Warum WP13 die Frage nicht entscheiden konnte

Der ursprüngliche [Adapter](../src/backtester/engine/strategies/common_breakout.py) sortiert die Tageshistorie, verbietet D oder spätere Daten und gibt bei `high_20` unmittelbar ein Signal mit dem höchsten Hoch der letzten 20 Zeilen zurück. Im [Algorithmus](../src/backtester/engine/algorithm/QM_MVP.py) bildet `IntradayState` das Eröffnungshoch, fixiert es erst am vollständigen Fensterende und verlangt bei der nächsten oder einer späteren Kerze strikt mehr als das Maximum beider Niveaus. Dies erfüllt bei lückenloser Historie, Stufe [5] und Hochbestätigung die beabsichtigte Kontrollregel. Der frühere Pfad ignoriert gezielt alle Formationsschalter. Die Stufenwahl und Vollständigkeit sind ausserhalb des historischen Adapters zu sichern. Die 21 Vortage der damaligen Kontrolle reichen für ADR21, für die Formationsmessung braucht es mehr.

Acht alte Fünfminutenläufe nochmals geladen. 27 WP9-Käufe gegen 97 Kontrollkäufe, davon 88 ohne passenden WP9-Tageskandidaten. WP9 verwendete nur das Eröffnungshoch. Selbst ein identischer Titel am selben Tag garantiert weder dieselbe Uhrzeit noch denselben Stop. Die 1-Minuten-, Wiedereinstiegs- und Ausstiegsversuche bleiben [bekannte Diagnosefälle](WP12-Stops-und-Ausstiege.md).

### Unabhängige Ersturteile

Beide Profile erhielten vor der Umsetzung dieselben acht alten Laufordner, Zeitfenster und Fragen. Beide rechneten die 31 ursprünglichen Basislängen unabhängig nach. Die Urteile wurden erst nach Eingang beider Erstfassungen zusammengeführt. Folgende Zusammenfassung trennt ihre Schwerpunkte.

**Momentum-Trader.** Er erwartete, dass WP9 Gewinner und Fehlschläge zugleich sperrt. Bei 25 der 27 WP9-Käufe überstieg die Signalkerze weder das Basis- noch das 20-Tage-Hoch. Bei der Kontrolle lagen 43 von 97 Signalschlüssen und 33 Käufe höchstens auf der Schwelle. In 15 Fällen lag sogar die gesamte Ausführungskerze darunter. TSLA am 07.11.2024 war als Fortsetzung plausibel. Das Hoch um 09:45 New York erreichte 289,99 bei einer Schwelle von 289,96, der Schluss lag bei 288,03. Um 09:50 kaufte das Modell zu 288,414135, das Hoch der Kerze war 289,00. Erst um 10:00 lag der Schluss bei 291,35. Die Position brachte nach Teil- und Zwangsverkauf 1.507,04 USD. COIN am Vortag mit hohem relativem Eröffnungsvolumen und einem Schluss über der Marke war ein plausiblerer bestätigter Ausbruch. Ein Nachrichtenanlass ist ungeprüft. RBLX am 10.08.2022 hatte trotz Rang eins der betrachteten Liste eine negative Eröffnungslücke und einen Rückfall innerhalb der Basis. Den Fall würde der Trader als Ausbruch meiden. NVDA am 04.08.2022 verlor bei schwächerem Vorlauf 40,92 USD. Relative Führung, Richtung des Volumens und die tatsächliche Ausführungsminute verdienen eigene Messungen.

**Quant-Research-Critic.** Seine Ausgangshypothese war kein Mehrwert eines Filters bei identischem Risiko. Er reproduzierte 1.305 Kontroll- und 66 WP9-Kandidaten. Von 97 Kontrollkäufen bestanden neun die Formation, 24 verfehlten im besten Fenster genau eine Bedingung, 64 mindestens zwei. Die 88 ausgeschlossenen Positionen enthielten 53 Verluste und 35 Gewinner. In der 2024er Kontrolle brachten neun zwangsbeendete Positionen 10.104,04 USD, die übrigen zwölf verloren 1.836,44 USD. Am 07.11.2024 lag der PLTR-Kauf unter dem Stop. Division des Verlusts durch den negativen Abstand würde daraus fälschlich +13,14 R machen. UPST am 11.11. ergab bei positivem, sehr kleinem Restabstand +15,11 tatsächliche gegenüber +0,48 geplanten R. Ein am Börsenschluss abgegebener TTD-Verkauf wurde erst am nächsten Morgen ausgeführt. Diese Grenzfälle bestimmen die Kosten- und Risikoprüfung.

**Gemeinsamer Befund und Dissens.** Beide verwerfen die kausale Interpretation des alten Vergleichs. Der Trader priorisiert eine bestätigte Rückeroberung und relative Stärke. Der Quant priorisiert den identischen Auslöser, fehlende Daten, Kapitalbindung und zeitliche Abhängigkeit. Das ist eine unterschiedliche Priorisierung. Die kleinste Gegenprobe zur ersten Frage wäre ein separater Hoch-gegen-Schluss-Vergleich samt verpassten frühen Käufen. Er bleibt ausserhalb der Matrix. Zur zweiten Frage vergleichen wir denselben Eintritt einmal als Einzelchance und einmal unter tatsächlicher Positionskonkurrenz. Der Pivot ist deaktiviert. Aus dieser Untersuchung folgt kein Urteil über den Nutzen seiner Nachrichten- oder Volumenlogik.

## 2 · Eingefrorene Regeln und technische Änderungen

Der [Versuchsplan](WP14-Versuchsplan.md) lag vor der ersten WP14-Ergebnisberechnung vor. SHA-256 `79d5658456325930e6d641f0aeec6ca34ccfb998cd98b008c293f1831a06c570`. Eine externe Vorregistrierung liegt nicht vor. Die neue Studie ändert weder die aktiven Vorgaben noch die Compare-Sperre.

- **Kontrolle.** Der Kauf erfordert eine abgeschlossene spätere Fünfminutenkerze mit Hoch über dem ersten Fünfminutenhoch und über allen 20 vorherigen regulären Tageshochs. Der erste reguläre Balken von 09:30 bis 09:35 steht ab 09:35 zur Verfügung. Ein Signal kann frühestens um 09:40 und der Kauf um 09:45 erfolgen. Das Hoch genügt. Die Market-Order kann deutlich schlechter oder bereits wieder unter der Marke ausgeführt werden.
- **Risikoregeln.** Gemeinsame Grenzen sind 5 USD Nominalpreis, 1 Mio. USD mittlerer Tagesumsatz über 20 Sitzungen und 3 % ADR über 21. Startkapital 100.000 USD, Risiko 1 %, zehn Positionen, 10 % je Titel bei der Planung, keine Aufstockung. Bisheriges Tagestief als Stop. Maximaler Abstand ab höherem Wert von Auslöser und Signalschluss gleich min(ATR14, ADR21). Kostenreserve für Kauf und einen Stopverkauf, 5 Basispunkte je Seite, 0,005 USD je nominalem Stück mit mindestens 1 USD pro Order. Rund ein Drittel an Tag +3, danach Einstand, restlicher Verkauf nach Schluss unter SMA10. Keine 2-R-Absicherung, kein gesonderter Wiedereinstieg oder Übernachtdeckel. Schlussliquidation aktiviert.
- **Messung.** Die [neue Funktion](../src/backtester/engine/strategies/formation.py) prüft 4 bis 60 Sitzungen. Für Einzeltests verankert sie die Basis am jüngsten Maximalhoch der letzten 60 Sitzungen, zählt den Hoch-Tag mit und verwendet mindestens vier Tage für zwei Hälften. Damit lässt sich eine Dauer testen, ohne bereits das gewünschte Ergebnis 10–40 zu verlangen. Diese Basis ist eine Messkonvention. Sie kann ein laufender Anstieg oder eine Korrektur sein. Einzeltests und Weglassungen beantworten verschiedene Fragen.
- **Vollregel.** WP9 sucht weiter die erste Länge, die alle Regeln gleichzeitig erfüllt. Die beiden Kontrollschwellen `opening` und `base` verwenden dieselbe WP9-Formation. Nur `opening` entspricht dem bisherigen WP9-Eintritt. Bei `base` zählt zusätzlich das Hoch der ersten passenden Basis. Alle anderen Vergleiche behalten das 20-Tage-Hoch. Beim Weglassen der Mindestdauer beginnt die Suche bei vier, beim Weglassen der Höchstdauer endet sie bei 60 Tagen. Das sind die vorab definierten Messgrenzen.
- **Protokoll.** `setup_trace.json` enthält nach der gemeinsamen Vorauswahl `formation_evaluated` mit Scan- und Handelstag, Profil, Anker, gewählter Länge und Ablehnungen. Die 57 Zahlen in `failed_masks_from_4_days` beginnen bei Länge vier. Bits 0 bis 9 entsprechen der Reihenfolge der zehn Filter unten. Ein gesetztes Bit bezeichnet ein Scheitern. Die Kontrolle wertet die Merkmale für die Diagnose mit aus. Sie lässt jede messbare Formation durch. Frühe Universumsablehnungen stehen in `scanner_rejected`.
- **Bedienung.** Design unter `/`, `/configure` oder `/sweep` verwendet dieselbe [Szenariodefinition](../src/backtester/gui/pages/scenario_model.py). Im Bereich Common Breakout `formation_profile` auf das gewünschte Profil setzen, `breakout_level_mode=high_20`, `entry_ladder_minutes=[5]`, `ma_alignment_mode=rising_contact`, `ma_alignment_periods=[10,20]`. Pivot abschalten, Vorlauf aktivieren. Für die Filterreihe nur das Profil variieren. Die beiden Schwellenversuche separat mit `wp9` starten. Unvereinbare Parameter werden abgelehnt. `legacy` erhält die bisherigen Pfade und wird für die Experiment-ID ausgelassen. Die technische Kontrolle ist durch die gemeinsame Vorlaufregel und das Protokoll eigens gekennzeichnet.

## 3 · Wer konnte überhaupt teilnehmen?

[Auswahl und Umrechnung](WP11-Historische-Aktienauswahl.md) verwenden den lokalen, bereits splitbereinigten Bestand `bars/5m` über [paths.py](../src/backtester/paths.py), Build vom 02.03.2026 bis 31.07.2025, `split_adjustment_mode=none`. Die belegten späteren Splitfaktoren werden vor der Rundung auf der Arbeitskopie in Einheiten zum Blockende zurückgeführt. Historische Stücke bestimmen Gebühren und Preisgrenze. Das Splitarchiv hat SHA-256 `abd0d4e907dcfa0332d3e7c96c4a74d5eb30c516ba9fe0d29a675140bead81f8`.

Die feste Liste umfasst die 64 WP13-Namen und 16 im Plan benannte weitere Kürzel einschliesslich FB, TWTR, Einzelhandel, Industrie, Verkehr und Energie. Keine Verkettung von Symbolwechseln. Die Jahresdateien des vorbereiteten Bestands beginnen für diese Untersuchung 2018. Von 567 angefragten Symbol-Jahresdateien einschliesslich SPY und Vorlauf waren 474 lesbar und 93 fehlten. Keine unlesbare vorhandene Datei. Kein Beleg einer damaligen vollständigen Börsenzulassung. Die Jahresvorauswahl kann spätere Informationen enthalten. Eine manuelle Liste vermeidet weder Survivorship Bias noch eine Übergewichtung bereits bekannter Titel.

### A · Täglich mit dem Informationsstand bis D−1

Am jeweiligen Blockende liegen in der Reihenfolge der Tabelle für 58, 76, 76 und 78 der 80 Titel überhaupt Fünfminutenbalken vor. Über die volle reguläre Sitzung sind es 55, 71, 69 und 75. Die Einzelrechnung verwendet nur vorhandene Kurse bis zum jeweils erforderlichen Verkauf. Die Spalten «vorher» und «rückblickend vollständig» zählen Titel-Tage vor den gemeinsamen Preis-, Umsatz- und Spannenfiltern.

| Block | Sitzungen | Beobachtete Kürzel | Titel-Tage im Raster | 21 vorher | 103 vorher | 123 vorher | Rückblickend vollständig | Kandidaten | Auswertbare Chancen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Entwicklung 02.07.18–31.12.20 | 631 | 59 | 50.480 | 30.254 | 23.302 | 22.015 | 7.572 | 8.103 | 728 |
| Validierung 04.01.21–30.06.22 | 376 | 77 | 30.080 | 17.571 | 8.319 | 6.981 | 0 | 4.009 | 255 |
| Prüfblock 03.01.–29.09.23 | 187 | 76 | 14.960 | 9.750 | 1.585 | 407 | 0 | 157 | 8 |
| Prüfblock 02.01.–28.03.24 | 61 | 78 | 4.880 | 3.893 | 2.168 | 1.775 | 1.403 | 705 | 50 |
| Gesamt | 1.255 | – | 100.400 | 61.468 | 35.374 | 31.178 | 8.975 | 12.974 | 1.041 |

Die historische Bedingung durchgehender Verfügbarkeit bis zum jeweiligen Blockende würde **71,2 %** der morgens prüfbaren Titel-Tage ausschliessen. Schon in WP13 waren es in den kurzen Fenstern 2.388 gegenüber rollierend 2.476 Tagen mit 103 Vortagen. In A hätten auf der rückblickend durchgehend verfügbaren Liste nur 285 der 1.041 auswertbaren Kontrollchancen gelegen. Deren Mittelwert beträgt +0,121 R gegenüber +0,064 R bei täglicher Prüfung. Alle Validierungsfälle wären entfallen. Der Unterschied enthält eine erhebliche Verschiebung der Zeiträume. Er liefert keine universelle Korrektur für den Bias.

Die gemeinsame 123er-Historie verhindert, dass die neuen Regeln allein wegen verschiedener Vorläufe andere Chancen sehen. Gegenüber den 21 Vortagen einer eigenständigen einfachen Kontrolle kostet das 30.290 ansonsten prüfbare Titel-Tage. Der Test gilt daher ausdrücklich für die gemeinsame Datenbasis. Im ersten Prüfblock stehen an nur 15 von 187 Sitzungen überhaupt Titel mit ausreichender Historie bereit. Am 10., 13. und 14. März 2023 war kein einziges der 80 Kürzel vollständig. Die acht auswertbaren Chancen 2023 liegen an nur drei verschiedenen Tagen. Im März 2020 gab es nur eine geschlossene Kontrollchance. Das begrenzt die Aussage über Stressphasen erheblich.

Von den 31.178 prüfbaren Titel-Tagen scheiterten 129 am Preis und 18.075 an der relativen Spanne. Von den 12.974 Kandidaten blieben 11.526 ohne Ausbruch, 262 verfehlten die Stop-Bedingung, zehn hatten keine vollständige erste Kerze und 124 eine Unterbrechung vor einer Entscheidung. Davon fallen 96 auf die vier dokumentierten Unterbrechungstage im März 2020. A bricht dort konservativ am ersten fehlenden Intervall ab. Kein automatischer Wiedereinstieg nach einer Handelspause. Bei elf weiteren Käufen gingen Daten während der Position verloren. Diese werden als `gap_held` ausgewiesen, weder als null noch als verlorene Trades gezählt. Vier davon betreffen TWTR im Februar 2021, drei AAL Ende Mai und Anfang Juni 2021. Keine künstlich ergänzten Balken.

Von 1.041 geschlossenen Einzelchancen in 59 Kürzeln endeten 904 am Intraday-Stop, 15 nach Kauf am oder unter dem Stop, 113 an SMA10 und neun am Blockende. 457 Signalschlüsse und 418 Käufe lagen höchstens an der Schwelle, in 188 Fällen blieb die ganze Kaufkerze darunter. Selbst vollständige Fünfminutenbalken belegen keine vollständigen Rohminuten. Für WP14 wurden keine neuen Minutenläufe beigemischt. Die Konflikte und Lücken der Primärminuten aus WP13 bleiben offen.

## 4 · Gleiche Einzelchancen, verschiedene Filter

Die [Nachrechnung](../scripts/study_filter_positions.py) hält je möglichem Kauf dieselbe Stückzahl, dieselben Kurse, denselben Anfangsstop und dieselben Verkäufe fest. Jede Chance startet allein mit 100.000 USD. Die Summen sind Zahlungsströme aus überlappenden Einzelsimulationen. Man könnte sie mit einem einzigen Konto nicht gleichzeitig erzielen. Erst in Abschnitt 5 werden Kapital, Drawdown und konkurrierende Einstiege als Portfolio gemessen.

**Plan-R** je Kauf entspricht Stückzahl × (Planpreis − Anfangsstop). Der Planpreis ist der höhere Wert von Auslöser und Schluss der Signalkerze. Im Zähler steht der Nettoerfolg sämtlicher Verkäufe dieses Kaufs nach Kosten. Tatsächliches Fill-R wird zusätzlich nur bei positivem Abstand ausgewiesen. Für die Kontrolle ergibt es im Mittel +0,028 R bei 1.026 gültigen Nennern. Die 15 Käufe mit nichtpositivem Abstand bleiben in sämtlichen USD- und Plan-R-Werten enthalten.

### Die Wirkung des Hinzufügens

«Verlust», «Gewinn» und «≥3» zählen ausgeschlossene Positionen. Die Grossgewinner ab drei Netto-Plan-R sind Teil der Gewinner. Δ bezeichnet die Wirkung des Hinzufügens pro ursprünglicher Kontrollchance, einschliesslich der ausgelassenen als null. Durchschnitt und Median beziehen sich nur auf die verbliebenen abgeschlossenen Positionen. PF ist die Summe positiver Nettoergebnisse geteilt durch den Betrag der negativen Summe.

| Zusatz | Kandidaten | Positionen | Verlust | Gewinn | ≥3 | Ø USD | Ø R | Median R | PF | Δ R/Chance |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Kontrolle | 12.974 | 1.041 | – | – | – | 12,92 | 0,064 | −0,703 | 1,09 | – |
| Impuls ≥50 % | 5.765 | 500 | 384 | 157 | 33 | 57,91 | 0,268 | −0,655 | 1,38 | +0,064 |
| 63 Schlüsse ≥40 % | 2.231 | 322 | 502 | 217 | 51 | 54,71 | 0,305 | −0,648 | 1,35 | +0,030 |
| Mindestens 10 Tage | 9.662 | 526 | 366 | 149 | 39 | −5,98 | −0,019 | −0,724 | 0,96 | −0,074 |
| Höchstens 40 Tage | 8.164 | 743 | 212 | 86 | 21 | 25,97 | 0,115 | −0,665 | 1,18 | +0,018 |
| Tiefe ≤25 % | 6.687 | 716 | 238 | 87 | 16 | 38,18 | 0,189 | −0,647 | 1,28 | +0,066 |
| Geordnete Tiefs | 5.158 | 734 | 203 | 104 | 27 | 3,96 | 0,056 | −0,721 | 1,03 | −0,025 |
| Verengung | 8.679 | 672 | 264 | 105 | 26 | 23,08 | 0,142 | −0,675 | 1,16 | +0,028 |
| SMA10 und SMA20 steigend | 4.991 | 976 | 39 | 26 | 7 | 10,77 | 0,044 | −0,707 | 1,07 | −0,023 |
| Kontakt | 11.725 | 752 | 213 | 76 | 17 | 23,91 | 0,140 | −0,691 | 1,16 | +0,037 |
| Volumen ≤70 % | 1.251 | 117 | 644 | 280 | 68 | −1,73 | 0,046 | −0,704 | 0,99 | −0,059 |
| Trend | 1.547 | 311 | 510 | 220 | 52 | 57,61 | 0,313 | −0,652 | 1,38 | +0,029 |
| Verdichtung | 4.205 | 487 | 389 | 165 | 40 | 30,99 | 0,213 | −0,704 | 1,22 | +0,035 |
| WP9 mit 20-Tage-Hoch | 210 | 42 | 702 | 297 | 73 | 127,75 | 0,544 | −0,430 | 2,03 | −0,042 |

Viele verhinderte Verluste sind bei einer Trefferquote der Kontrolle von 30,1 % zu erwarten. Die durchschnittlich gewonnenen 525,69 USD müssen die 207,55 USD pro Verlust ausgleichen. WP9 steigert die Trefferquote auf 38,1 % und erzielt je Gewinn 662,26 USD gegenüber 201,18 USD je Verlust. Gleichzeitig entfallen 73 der 77 Grossgewinner. Der geschätzte Mehrwert des Impulses wechselt von −0,011 R je Chance in der Entwicklung auf +0,272 in der Validierung. Die Tiefenbegrenzung erzielt dort +0,041 bzw. +0,182 und im letzten Prüfblock −0,246.

### Die Wirkung innerhalb der vollständigen Formation

Jede Zeile zeigt die Variante **ohne** die genannte Bedingung, unter Beibehaltung der 20-Tage-Schwelle. Die drei Spalten zu Verlusten und Gewinnen zählen die zusätzlich zugelassenen kontrollgleichen Trades. Das Vorzeichen von Δ zeigt weiterhin die Wirkung **mit** Filter, also WP9 minus gelockerte Regel, geteilt durch 1.041. Zusätzliche Chancen mehrerer Weglassungen können sich überschneiden.

| Weggelassen | Kandidaten | Positionen | Verlust | Gewinn | ≥3 | Ø USD | Ø R | PF | Δ R/Chance |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Impuls | 214 | 45 | 3 | 0 | 0 | 109,86 | 0,460 | 1,88 | +0,002 |
| 63 Schlüsse | 390 | 86 | 34 | 10 | 1 | 15,25 | 0,013 | 1,10 | +0,021 |
| Mindestdauer | 286 | 56 | 10 | 4 | 1 | 85,00 | 0,359 | 1,67 | +0,003 |
| Höchstdauer | 210 | 42 | 0 | 0 | 0 | 127,75 | 0,544 | 2,03 | 0,000 |
| Tiefe | 289 | 70 | 15 | 13 | 5 | 133,06 | 0,626 | 2,06 | −0,020 |
| Tiefs | 215 | 42 | 0 | 0 | 0 | 127,75 | 0,544 | 2,03 | 0,000 |
| Verengung | 340 | 68 | 21 | 5 | 2 | 68,45 | 0,268 | 1,49 | +0,004 |
| Steigende SMA | 357 | 47 | 2 | 3 | 1 | 149,75 | 0,621 | 2,30 | −0,006 |
| Kontakt | 219 | 46 | 1 | 3 | 2 | 150,45 | 0,644 | 2,23 | −0,007 |
| Volumen | 753 | 140 | 70 | 28 | 12 | 177,54 | 0,895 | 2,33 | −0,098 |

![Simultane Intervalle der Einzeltests und der bedingten Filterbeiträge](WP14-Filter.svg)

**Warum der Volumenbefund trügerisch ist.** Ohne Volumenhürde kämen 98 Positionen mit zusammen +19.490,57 USD hinzu. Davon entfallen +12.484,59 auf AMD und +8.475,01 auf TSLA. Ohne beide zusammen ist der Saldo dieser zusätzlichen Chancen negativ. AMD vom 21. und 22. August 2018 hätte jeweils am 24. September über SMA10 verkauft. Zwei hypothetische Gewinne von 4.164,65 und 4.393,91 USD beruhen damit weitgehend auf derselben Bewegung. Am 08.02.2021 hätte die zusätzliche XOM-Position dagegen 248,52 USD verloren. Der bedingte Beitrag der Volumenregel beträgt in der Entwicklung −0,155 R, in der Validierung +0,032 und im letzten Block +0,047. Eine Abschaffung ausgehend von AMD wäre nachträgliche Optimierung.

**Abhängigkeiten.** Von 322 Chancen mit 40 % Dreimonatsanstieg erfüllen 290 auch den 50-%-Impuls. Die Korrelation der beiden binären Entscheidungen beträgt +0,563. Zwischen Mindestdauer und zulässiger Tiefe beträgt sie −0,633, zwischen Mindestdauer und Kontakt +0,627. Längere Fenster geben einer Kerze mehr Gelegenheiten, eine Linie zu schneiden und zugleich mehr Raum für tiefe Rückschläge. Bei 30 von 42 WP9-Käufen liegt auch die isolierte Volumenquote am neutralen Anker im Soll. Bei den übrigen zwölf passt eine andere Länge. Diese Unterschiede erklären, warum die Einzel- und Weglassungstests nicht spiegelbildlich ausfallen.

### Schwellen und Marktumfeld

| Identische 210 WP9-Kandidaten | Positionen | Treffer | Netto USD | Ø Plan-R | Erzwungen |
|---|---:|---:|---:|---:|---:|
| Eröffnungshoch allein | 147 | 34,7 % | 16.005,14 | 0,473 | 5 |
| Zusätzliches Basishoch | 50 | 38,0 % | 5.018,58 | 0,436 | 3 |
| Zusätzliches 20-Tage-Hoch | 42 | 38,1 % | 5.365,33 | 0,544 | 2 |

Die Auslöser ändern Signalzeit, Stopbreite und Kaufpreis. Die 147 frühen Käufe sind kein Beweis für einen Vorzug der vorgeschalteten Formation. Allein diese Schwellenvariante liefert in der Entwicklung +18.914,06 USD und in den drei weiteren Blöcken jeweils Verluste.

Für die Marktphase zählt der bereits bekannte SPY-Schluss gegenüber dem ersten von 63 abgeschlossenen Schlusskursen. Die Gruppen zeigen den **Ertrag in Plan-R pro Kontrollchance** einschliesslich ausgelassener Geschäfte. Ein Fall ohne hinreichenden SPY-Beleg ist ausgeklammert.

| SPY bis D−1 | Chancen | Kontrolle | Impuls | Tiefe | Volumen | Trend | Verdichtung | WP9 | WP9 ohne Volumen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Unter −5 % | 204 | −0,041 | −0,044 | +0,144 | −0,007 | −0,002 | +0,028 | 0 | 0 |
| −5 bis +5 % | 296 | +0,327 | +0,333 | +0,428 | +0,029 | +0,236 | +0,374 | +0,001 | +0,267 |
| Über +5 % | 540 | −0,039 | +0,082 | −0,038 | −0,003 | +0,052 | −0,023 | +0,042 | +0,086 |

WP9 hatte in der fallenden Gruppe keine Position, in der mittleren drei und in der steigenden 39. Das belegt eine Konzentration. Es reicht nicht, um einen zusätzlichen Marktphasenfilter zu rechtfertigen.

### Zeitliche Stabilität und Konzentration

| Block | Kontrolle n | Ø R | Netto USD | WP9 mit 20-Tage-Hoch n | Ø R | Netto USD |
|---|---:|---:|---:|---:|---:|---:|
| Entwicklung | 728 | +0,253 | +41.367,88 | 21 | +1,267 | +6.405,36 |
| Validierung | 255 | −0,425 | −25.431,41 | 19 | −0,254 | −1.117,58 |
| Prüfung 2023 | 8 | −0,778 | −1.506,96 | 1 | −0,200 | −75,90 |
| Prüfung 2024 | 50 | −0,053 | −983,01 | 1 | +1,265 | +153,44 |

- Bei der Kontrolle bleiben von +13.446,50 USD ohne den grössten Einzelgewinn +9.052,59 USD. TSLA und NVDA gemeinsam aus der Rechnung zu nehmen ergibt −9.626,10 USD bei 937 Chancen. Bei WP9 stammen 54,5 % der positiven Ergebnisse aus TSLA. Allein ohne TSLA verbleiben −24,13 USD statt +5.365,33. Der stärkste Einzelgewinn stellt 29,1 % der WP9-Gewinnsumme.
- Werden ab jeder Kontrollposition alle Folgestarts desselben Titels bis einschliesslich des Verkaufstages ausgeklammert, bleiben 543 statt 1.041 Positionen. Deren Mittel steigt auf +0,158 R. Die Validierung verbleibt bei −0,420 R. Das ist eine ergänzende Sensitivitätsrechnung mit festem Kontrollkalender.
- Eine Verdoppelung der modellierten Slippage bei unveränderten Mengen, Zeiten und Stops senkt die Kontrollsumme auf +3.122,62 USD. Das ist eine Kostenbelastung derselben Trades. Eine Neusimulation könnte zusätzlich andere Stopps und Stückzahlen erzeugen.

## 5 · Was ein Konto tatsächlich kaufen konnte

Alle 26 Varianten je Quartal durchlaufen [dieselbe LEAN-Pipeline](../scripts/run_filter_study.py) mit denselben Dateien und demselben Vorlauf. Die 52 unterschiedlichen Titel sind die Vereinigung der vier nach Datenabdeckung bestimmten Teillisten. In zeitlicher Reihenfolge fehlten von den 80 Kürzeln jeweils 26, 15, 3 und 2 vollständig, weitere 38, 31, 68 und 55 hatten unvollständige Daten oder zu wenig Vorlauf. Diese streng vollständigen Fenster sind für die technische Gegenprobe geeignet. Ihre rückblickende Auswahl schränkt die Übertragbarkeit ein. Die 248 Sitzungen liegen zugleich in den Blöcken aus A. Beide Ebenen liefern damit keine unabhängigen Bestätigungen.

| Fenster | Titel | Sitzungen | Titel-Tage | A im selben Raster | B Kontrolle | B Kontrolle USD | B WP9 Eröffnung USD | B WP9 Basis USD | B WP9 20 Tage USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 01.10.–31.12.2019 | 16 | 64 | 1.024 | 20 | 11 | +318,21 | 0 | 0 | 0 |
| 04.01.–31.03.2021 | 34 | 61 | 2.074 | 97 | 57 | −3.564,01 | +2.269,38 | +711,59 | −259,53 |
| 01.04.–30.06.2022 | 9 | 62 | 558 | 21 | 13 | −2.412,64 | 0 | 0 | 0 |
| 02.01.–28.03.2024 | 23 | 61 | 1.403 | 34 | 20 | +1.200,63 | −184,43 | 0 | 0 |

«A im selben Raster» zählt die einzelnen Kontrollchancen, wenn man auch für sie nur die jeweiligen Portfoliotitel und Quartalsgrenzen verwendet. Von 172 möglichen Positionen kaufte das Kontrollportfolio 101. Ein finanziell schwaches Portfolio kann durch weniger Handel relativ geschlagen werden, selbst wenn der Filter keinen einzigen Gewinner auswählt. Gerade 2022 hatte WP9 auf der strengen Liste überhaupt keinen Kandidaten.

![Tägliche LEAN-Kontowerte je Quartal und Eintrittsschwelle](WP14-Konten.svg)

In Q4 2019 und Q2 2022 liegen beide WP9-Linien ohne Käufe auf der Nulllinie. In Q1 2024 entsteht bei der Eröffnungsvariante ein einziger Verlust.

**ROKU zeigt, weshalb eine nachträgliche Filterung der Käufe nicht genügt.** Am 07.01.2021 um 09:50 kaufte die Kontrolle 27 Stück zu 367,393605 USD. Neun gingen am 12.01., die übrigen 18 nach SMA10 am 27.01. aus dem Konto. Gewinn 827,27 USD. Die Tageschancen am 12. und 15.01. wurden als `ENTRY_ALREADY_USED` protokolliert. Mit der einzelnen Verengungsbedingung fiel der erste Kauf weg. Stattdessen waren am 12.01. um 10:25 und am 15.01. um 09:45 zwei neue Käufe möglich. Beide wurden ausgestoppt, zusammen −369,10 USD. Zu den entgangenen 827,27 USD kam also ein weiterer Verlust. Belege in `2021Q1_control.json` und `2021Q1_only_tightening.json`, jeweils im verknüpften Ordner unter `lean_fills_raw.json` und `setup_decisions.json`.

### Ergebnisse je Portfolio-Regel

Jedes Quartal startet bei 100.000 USD. Die Summe der vier Nettoergebnisse ist eine gleich finanzierte Sammlung getrennter Konten. Es gibt keine Kapitalübertragung zwischen den Quartalen. Die Spalte DD zeigt den grössten der vier Drawdowns ab dem bisherigen Kontohoch einschliesslich Startkapital. Ein Strich bezeichnet fehlende Beobachtungen. Die Zeilen «Ohne» beziehen sich auf WP9 mit 20-Tage-Hoch.

| Profil | Kandidaten | Käufe | Treffer % | Ø Gewinn | Ø Verlust | PF | Ø USD | Ø R | Median R | DD % | Netto USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kontrolle | 2.244 | 101 | 28,7 | 451 | −244 | 0,75 | −44,14 | −0,113 | −0,703 | 6,62 | −4.457,80 |
| Impuls | 1.186 | 62 | 30,6 | 539 | −234 | 1,02 | 2,79 | 0,024 | −0,473 | 5,26 | 173,12 |
| 63 Schlüsse | 640 | 49 | 26,5 | 535 | −231 | 0,84 | −27,51 | −0,125 | −0,546 | 4,93 | −1.348,10 |
| Mindestens 10 | 1.390 | 45 | 28,9 | 628 | −250 | 1,02 | 3,48 | 0,184 | −0,821 | 2,84 | 156,67 |
| Höchstens 40 | 1.689 | 83 | 28,9 | 425 | −236 | 0,73 | −44,81 | −0,255 | −0,680 | 6,87 | −3.719,15 |
| Tiefe | 1.418 | 83 | 30,1 | 345 | −236 | 0,63 | −60,69 | −0,192 | −0,703 | 6,68 | −5.036,88 |
| Tiefs | 1.010 | 86 | 27,9 | 259 | −238 | 0,42 | −99,12 | −0,317 | −0,690 | 6,66 | −8.524,27 |
| Verengung | 1.535 | 74 | 28,4 | 448 | −249 | 0,71 | −51,15 | −0,090 | −0,774 | 4,36 | −3.784,89 |
| Steigung | 960 | 100 | 28,0 | 340 | −233 | 0,57 | −72,28 | −0,339 | −0,722 | 6,14 | −7.227,84 |
| Kontakt | 1.961 | 82 | 29,3 | 517 | −250 | 0,86 | −25,54 | 0,006 | −0,691 | 4,86 | −2.094,27 |
| Volumen | 161 | 20 | 25,0 | 591 | −210 | 0,94 | −9,59 | 0,471 | −0,505 | 2,38 | −191,84 |
| WP9 mit 20-Tage-Hoch | 74 | 11 | 36,4 | 305 | −211 | 0,82 | −23,59 | −0,163 | −0,147 | 1,73 | −259,53 |
| Ohne Impuls | 75 | 12 | 33,3 | 305 | −188 | 0,81 | −23,54 | −0,156 | −0,127 | 1,76 | −282,46 |
| Ohne 63 Schlüsse | 91 | 13 | 46,2 | 262 | −211 | 1,06 | 7,25 | −0,035 | −0,107 | 2,45 | 94,19 |
| Ohne Mindestdauer | 98 | 12 | 33,3 | 304 | −209 | 0,73 | −37,77 | −0,202 | −0,390 | 1,74 | −453,18 |
| Ohne Höchstdauer | 74 | 11 | 36,4 | 305 | −211 | 0,82 | −23,59 | −0,163 | −0,147 | 1,73 | −259,53 |
| Ohne Tiefe | 106 | 14 | 42,9 | 269 | −207 | 0,98 | −2,87 | −0,066 | −0,127 | 1,73 | −40,20 |
| Ohne Tiefs | 74 | 11 | 36,4 | 305 | −211 | 0,82 | −23,59 | −0,163 | −0,147 | 1,73 | −259,53 |
| Ohne Verengung | 144 | 18 | 22,2 | 301 | −209 | 0,41 | −95,37 | −0,444 | −0,669 | 3,06 | −1.716,71 |
| Ohne Steigung | 118 | 14 | 42,9 | 346 | −189 | 1,37 | 40,22 | 0,025 | −0,116 | 2,35 | 563,05 |
| Ohne Kontakt | 74 | 11 | 36,4 | 305 | −211 | 0,82 | −23,59 | −0,163 | −0,147 | 1,73 | −259,53 |
| Ohne Volumen | 209 | 29 | 24,1 | 263 | −221 | 0,38 | −104,00 | −0,524 | −0,565 | 2,93 | −3.016,04 |
| Trend | 424 | 48 | 25,0 | 511 | −219 | 0,78 | −36,57 | −0,180 | −0,570 | 4,44 | −1.755,44 |
| Verdichtung | 786 | 64 | 29,7 | 304 | −228 | 0,56 | −69,91 | −0,166 | −0,610 | 4,16 | −4.474,40 |
| WP9 Eröffnung | 74 | 27 | 37,0 | 593 | −226 | 1,54 | 77,22 | 0,328 | −0,892 | 2,45 | 2.084,95 |
| WP9 Basis | 74 | 13 | 38,5 | 544 | −251 | 1,35 | 54,74 | 0,094 | −0,647 | 1,89 | 711,59 |

### Ablehnungen und Kapitalbindung

Endstatus je Kandidat aus dem Entscheidungsjournal. «Kein Signal» bezeichnet einen nicht bestätigten Einstieg im zulässigen Zeitfenster. «Belegt» bedeutet, dass der Titel bereits gehalten oder reserviert war. «Stop» ist ein abgelehnter Abstand. «Kapital» und «Investiert» sind Mittelwerte der Tagesschlusswerte in USD und Prozent des Kontos. «Spitze» ist das höchste Gesamtgewicht auf einer beobachteten Fünfminutenkerze. Haltedauer in weiteren Sitzungen ab Kauftag 0. «Ende» zählt Positionen mit erzwungenem Restverkauf. Letzte Spalten zeigen die grössten Anteile eines Titels und einer Einzelposition an der Summe aller positiven Nettopositionen.

| Profil | Kein Signal | Belegt | Stop | Kapital | Investiert % | Spitze % | Tage | Ende % | Titel % | Trade % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kontrolle | 2.011 | 77 | 55 | 9.408 | 9,4 | 71,6 | 2,6 | 2,0 | COIN 27,3 | 27,3 |
| Impuls | 1.043 | 48 | 33 | 6.728 | 6,7 | 71,6 | 3,0 | 1,6 | COIN 34,9 | 34,9 |
| 63 Schlüsse | 532 | 38 | 21 | 4.752 | 4,7 | 62,0 | 2,7 | 0,0 | COIN 51,5 | 51,5 |
| Mindestens 10 | 1.301 | 19 | 25 | 4.384 | 4,4 | 34,0 | 2,7 | 2,2 | COIN 43,9 | 43,9 |
| Höchstens 40 | 1.491 | 64 | 51 | 8.041 | 8,0 | 71,6 | 2,7 | 1,2 | COIN 35,1 | 35,1 |
| Tiefe | 1.223 | 62 | 50 | 7.722 | 7,8 | 71,6 | 2,7 | 2,4 | TSLA 18,1 | 17,8 |
| Tiefs | 829 | 57 | 38 | 7.084 | 7,2 | 68,3 | 2,4 | 2,3 | TSLA 25,1 | 24,7 |
| Verengung | 1.389 | 36 | 36 | 6.833 | 6,8 | 58,6 | 2,6 | 2,7 | COIN 38,0 | 38,0 |
| Steigung | 755 | 66 | 39 | 8.032 | 8,1 | 73,8 | 2,2 | 2,0 | COIN 37,5 | 37,5 |
| Kontakt | 1.787 | 44 | 48 | 8.139 | 8,1 | 58,6 | 2,8 | 2,4 | COIN 28,8 | 28,8 |
| Volumen | 120 | 10 | 11 | 2.340 | 2,3 | 37,4 | 3,4 | 0,0 | TSLA 52,0 | 52,0 |
| WP9 mit 20-Tage-Hoch | 52 | 3 | 8 | 1.610 | 1,6 | 20,6 | 4,3 | 0,0 | M 49,1 | 49,1 |
| Ohne Impuls | 52 | 3 | 8 | 1.610 | 1,6 | 20,6 | 3,9 | 0,0 | M 49,1 | 49,1 |
| Ohne 63 Schlüsse | 65 | 4 | 9 | 1.978 | 2,0 | 29,2 | 4,4 | 0,0 | M 38,0 | 38,0 |
| Ohne Mindestdauer | 74 | 4 | 8 | 1.689 | 1,7 | 27,4 | 4,1 | 0,0 | M 49,0 | 49,0 |
| Ohne Höchstdauer | 52 | 3 | 8 | 1.610 | 1,6 | 20,6 | 4,3 | 0,0 | M 49,1 | 49,1 |
| Ohne Tiefe | 71 | 13 | 8 | 2.074 | 2,1 | 30,5 | 4,4 | 0,0 | M 37,1 | 37,1 |
| Ohne Tiefs | 52 | 3 | 8 | 1.610 | 1,6 | 20,6 | 4,3 | 0,0 | M 49,1 | 49,1 |
| Ohne Verengung | 106 | 11 | 9 | 2.125 | 2,1 | 40,9 | 3,3 | 0,0 | M 48,9 | 48,9 |
| Ohne Steigung | 90 | 3 | 11 | 2.503 | 2,5 | 34,8 | 5,2 | 0,0 | ROKU 39,8 | 39,8 |
| Ohne Kontakt | 52 | 3 | 8 | 1.610 | 1,6 | 20,6 | 4,3 | 0,0 | M 49,1 | 49,1 |
| Ohne Volumen | 162 | 8 | 10 | 2.436 | 2,4 | 40,8 | 2,3 | 0,0 | M 47,2 | 32,1 |
| Trend | 327 | 33 | 16 | 4.285 | 4,3 | 64,3 | 2,5 | 0,0 | COIN 58,3 | 58,3 |
| Verdichtung | 665 | 30 | 27 | 5.740 | 5,7 | 58,5 | 2,6 | 3,1 | TSLA 26,7 | 26,7 |
| WP9 Eröffnung | 21 | 23 | 3 | 3.534 | 3,5 | 37,9 | 3,8 | 0,0 | KSS 38,9 | 25,6 |
| WP9 Basis | 49 | 6 | 6 | 2.487 | 2,5 | 28,0 | 5,6 | 0,0 | OXY 55,0 | 55,0 |

### Woher die Portfoliodifferenz stammt

Gezählt wird je Titel und Handelstag. «Fehlt» ist ein Kauf nur im weniger gefilterten Konto. «Neu» ist ein nach der Einschränkung zusätzlich möglicher Einstieg. «Gemeinsam» zeigt die USD-Differenz auf beidseitig vertretenen Starttagen. Bei den Zeilen «WP9 intern» wird der Filter zur jeweils gelockerten Formation wieder hinzugefügt. Δ USD = gemeinsame Differenz + neue Käufe − fehlende Käufe. Der letzte Wert ist die mittlere tägliche Nettorenditedifferenz in Basispunkten, jeweils mit eigenem Vortageskapital.

| Hinzugefügt | Fehlt | Verluste | Gewinne | ≥3 R | Fehlt USD | Neu | Neu USD | Gemeinsam USD | Δ USD | Δ bp/Tag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Impuls | 42 | 32 | 10 | 1 | −4.926 | 3 | −347 | 52 | 4.631 | 1,87 |
| 63 Schlüsse | 59 | 42 | 17 | 3 | −4.406 | 7 | −1.317 | 20 | 3.110 | 1,23 |
| Mindestens 10 | 56 | 40 | 16 | 1 | −4.547 | 0 | 0 | 68 | 4.614 | 1,81 |
| Höchstens 40 | 22 | 16 | 6 | 2 | −1.467 | 4 | −712 | −16 | 739 | 0,28 |
| Tiefe | 21 | 16 | 5 | 1 | 776 | 3 | 80 | 117 | −579 | −0,28 |
| Tiefs | 30 | 21 | 9 | 3 | 2.095 | 15 | −2.087 | 116 | −4.066 | −1,70 |
| Verengung | 37 | 28 | 9 | 2 | −2.197 | 10 | −1.522 | −2 | 673 | 0,25 |
| Steigung | 12 | 8 | 4 | 2 | 1.454 | 11 | −1.412 | 96 | −2.770 | −1,14 |
| Kontakt | 19 | 14 | 5 | 0 | −2.381 | 0 | 0 | −18 | 2.364 | 0,94 |
| Volumen | 84 | 60 | 24 | 2 | −5.172 | 3 | −947 | 40 | 4.266 | 1,66 |
| WP9 mit 20-Tage-Hoch | 90 | 65 | 25 | 4 | −4.195 | 0 | 0 | 3 | 4.198 | 1,64 |
| WP9 intern · Impuls | 1 | 1 | 0 | 0 | −23 | 0 | 0 | 0 | 23 | 0,01 |
| WP9 intern · 63 Schlüsse | 2 | 0 | 2 | 0 | 355 | 0 | 0 | 2 | −354 | −0,15 |
| WP9 intern · Mindestdauer | 1 | 1 | 0 | 0 | −195 | 0 | 0 | −1 | 194 | 0,08 |
| WP9 intern · Höchstdauer | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0,00 |
| WP9 intern · Tiefe | 3 | 1 | 2 | 0 | 220 | 0 | 0 | 1 | −219 | −0,09 |
| WP9 intern · Tiefs | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0,00 |
| WP9 intern · Verengung | 7 | 7 | 0 | 0 | −1.454 | 0 | 0 | 3 | 1.457 | 0,59 |
| WP9 intern · Steigung | 3 | 1 | 2 | 0 | 829 | 0 | 0 | 6 | −823 | −0,34 |
| WP9 intern · Kontakt | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0,00 |
| WP9 intern · Volumen | 18 | 15 | 3 | 0 | −2.760 | 0 | 0 | −4 | 2.757 | 1,11 |
| Trend | 65 | 46 | 19 | 3 | −4.928 | 12 | −2.256 | 30 | 2.702 | 1,05 |
| Verdichtung | 50 | 38 | 12 | 3 | −1.156 | 13 | −1.241 | 69 | −17 | −0,05 |

### Was die kleineren Verluste erklären

- Von den 101 Kontrollkäufen fehlen mit WP9 90, darunter 65 Verluste, 25 Gewinne und vier Grossgewinner. Die fehlenden Käufe ergeben zusammen −4.194,85 USD. Bei den elf gemeinsamen Positionen ändern die jeweiligen Stückzahlen den Saldo um +3,42 USD. Neue Ersatzeinstiege gibt es für diese Regel keine. Alle elf Käufe liegen im ersten Quartal 2021. Der geringere Drawdown von 1,73 % gegenüber 6,62 % geht mit nur 1,61 % gegenüber 9,40 % mittlerer Exposition einher. Ein unverzinstes leeres Konto übertrifft beide Nettowerte.
- **Bisheriges WP9 mit Eröffnungshoch.** Von 27 Käufen stammen 26 aus demselben Quartal. KSS stellt allein elf. M, KSS und OXY steuern zusammen +3.483,33 USD bei, mehr als das gesamte Ergebnis. Die Basisschwelle bringt 13 Käufe, davon stammt über die Hälfte der positiven USD aus OXY. Die Unterschiede zwischen +2.084,95, +711,59 und −259,53 USD entstehen bei denselben 74 Kandidaten. Der direkte Vergleich mit der Kontrolle ändert ausser der Formation auch die Eintrittsschwelle.
- **Impuls und Mindestdauer** sind die einzigen isolierten Regeln mit einem knapp positiven Gesamtsaldo. Am 14.02.2024 brachte allein COIN der Kontrolle und der Impulsvariante je +3.577,93 USD. Ohne diesen Trade verbleiben beim Impuls −3.404,80 USD. Verdoppelte Slippage auf allen seinen Geschäften reduziert +173,12 auf −444,04 USD. Mit der Mindestdauer fällt schon der Entwicklungsbefund in A negativ aus. Ein besseres Verhältnis von Ertrag zu Drawdown ist nicht reproduzierbar belegt.
- **Volumen** ergibt im Portfolio die umgekehrte Empfehlung zum isolierten AMD-Beispiel. Ohne diese Anforderung kauft die Vollregel 18 weitere Positionen, davon 15 Verluste und drei Gewinne. Die Lockerung kostet 2.756,52 USD. Dieser kleine Ausschnitt enthält die AMD-Serie aus 2018 gar nicht. **Steigende SMA** allein verschlechtern den relativen Ertrag in allen vier Quartalen. Zwölf verpasste und elf neue Käufe sind eine schwache Grundlage für einen Verwerfungsentscheid.
- **Trend** kombiniert 40 % Dreimonatsanstieg mit steigenden Linien. Die **Verdichtung** kombiniert Tiefs und Verengung. Die erste Kombination bleibt in B hinter dem Dreimonatstest allein zurück. Die zweite verliert nahezu so viel wie die Kontrolle. Ein Nutzen zusätzlicher UND-Bedingungen ist offen.

## 6 · Belastbarkeit und Grenzen

### Wie die Unsicherheit geschätzt wurde

Die [Auswertung](../scripts/report_filter_study.py) zieht jeweils 10.000 Stichproben mit Seed 14. Sie zieht innerhalb jedes Zeitfensters zusammenhängende Blöcke von 20 Sitzungen mit zyklischer Fortsetzung am Rand. Dieselbe Auswahl gilt für sämtliche Titel und Varianten, auch an Tagen ohne Kauf. A ordnet den gesamten Nettoerfolg in Plan-R dem ursprünglichen Signaltag zu und teilt die Summe durch die mitgezogene Zahl der Kontrollchancen. B verwendet die täglichen Änderungen des Kontowerts in Basispunkten relativ zum eigenen Vortageskapital. Ein Kauf- oder Kalendertag bleibt innerhalb des jeweiligen Vergleichs gepaart.

Für jede Wiederholung zählt die grösste absolute Abweichung vom beobachteten Schätzwert unter allen 23 Vergleichen. Das 95-%-Quantil ergibt je Ebene dieselbe Intervallhalbbreite für alle zehn Einzeltests, zehn bedingten Beiträge, die Vollregel und zwei Kombinationen. Das Verfahren ist unstandardisiert und für selten betroffene Regeln entsprechend konservativ. Die zwei anderen Auslöser werden nur beschrieben. Die simultanen Grenzen gelten jeweils innerhalb der Vergleichsgruppe. Sie korrigieren weder frühere Entwicklungsarbeit noch alle denkbaren nachträglichen Untergruppen.

| Wirkung gegenüber Kontrolle | Schätzung | 95 % mit 20 Tagen | 95 % mit 40 Tagen |
|---|---:|---:|---:|
| A · WP9 mit 20-Tage-Hoch, R je Chance | −0,042 | −0,315 bis +0,231 | −0,311 bis +0,226 |
| B · WP9 mit 20-Tage-Hoch, bp je Tag | +1,638 | −2,308 bis +5,585 | −1,575 bis +4,852 |

**Alle 23 Intervalle in A und alle 23 in B enthalten bei beiden Blocklängen null.** Keine Entscheidung erreicht die vorab verlangten Grenzen. Die positive Richtung müsste zusätzlich in Validierung und Prüfblock halten, ohne höheren Drawdown und ohne Abhängigkeit vom besten Gewinn. Für eine negative Entscheidung fehlt eine negative Obergrenze. Unter 30 betroffenen Positionen oder zehn vollen Zeitblöcken ist der Versuch ohnehin explorativ. B umfasst rechnerisch zwölf volle 20er-Blöcke innerhalb der Quartale, aber nur vier volle 40er-Blöcke. Die längeren Blöcke sind eine Empfindlichkeitsprüfung. Kein Verfahren erzeugt fehlende unabhängige Marktphasen.

**Wichtige Gegenprobe im verkleinerten Raster.** Für die 172 hypothetischen Einzelpositionen genau der LEAN-Titel und -Quartale liegen drei simultane 20-Tage-Intervalle tatsächlich ganz über null. Bei Mindestdauer beträgt der Unterschied +0,373 R je Chance [0,065 bis 0,681], bei Volumen +0,377 [0,069 bis 0,685] und bei WP9 +0,329 [0,022 bis 0,637]. Auch die 40er-Grenzen liegen dort über null. Die Kontrolle verliert auf diesem Raster −0,350 R pro Chance, 97 Fälle stammen aus einem einzigen Quartal. Selbst die drei verbesserten Varianten verlieren in USD. Volumen und WP9 kehren im letzten Quartal das Vorzeichen um. Die Mindestdauer hat im langen A-Test den entgegengesetzten Punktschätzer. Die rückblickende Auswahl und die Konkurrenz im Konto verändern also die Schlussfolgerung. Diese Teilmenge ist keine unabhängige Replikation.

**Gibt es einen Vorteil gegenüber Kasse?** Als nachträgliche Beschreibung der einfachen Kontrolle ergibt dieselbe Blockziehung mit 20 Tagen ein marginales 95-%-Perzentilintervall von −0,186 bis +0,343 R je Chance um +0,064 in A und von −5,77 bis +2,21 bp je Tag um −1,73 in B. WP9 mit 20-Tage-Hoch kommt in B auf −0,09 bp je Tag. Eine Verzinsung, eine risikogleiche passive Alternative und eine marktneutrale Renditezerlegung fehlen. Die Kontrollintervalle sind keine zusätzlichen Auswahlkriterien.

1.041 Positionen in A verteilen sich auf 432 Signaltage. In den beiden letzten Prüfblöcken bleiben zusammen 58 Kontrollchancen und zwei WP9-Positionen. In B repräsentieren 1.093 Käufe über alle Varianten nur 160 unterschiedliche Kombinationen aus Titel und Tag. Mehrere Positionen teilen denselben Trend. Blockziehen kann das teilweise abbilden. Es beseitigt keine Auswahl nach späterer Verfügbarkeit, keine Unsicherheit über fehlende Kurse und keine Konzentration auf einzelne Titel. Die WP14-Fenster sind nun ebenfalls bekannte Diagnosefälle.

### Ausführung, Kapital und Datenabgleich

**Eigene technische Prüfung.** Für alle 12.974 Kandidaten in A die 20 Tageshochs aus den regulären Parquet-Balken neu ermittelt. Bei den 2.231 Fällen, die den obligatorischen 63-Schluss-Test bestanden, den bisherigen Adapter ausgeführt. Alle 210 WP9-Kandidaten und Basishochs stimmen. In B die 2.244 gemeinsamen Scans aus Vorlauf und LEAN-Handelsdateien zusätzlich durch den bisherigen WP9-Pfad geschickt. Einschliesslich Ablehnungen dieselben ausgewählten Längen. Das belegt die getestete Abbildung von WP9 bei diesen Einstellungen. Eine externe Definition der idealen Formation liefert es nicht.

| LEAN-Fenster | Kandidaten aller Profile | Käufe | Verkaufsteile | Rohfills | Tageswerte | Datenhash, gekürzt |
|---|---:|---:|---:|---:|---:|---|
| 2019 Q4 | 1.364 | 94 | 138 | 232 | 1.664 | `0abe3c5414ed` |
| 2021 Q1 | 9.372 | 711 | 964 | 1.675 | 1.586 | `4c530ff0a7ce` |
| 2022 Q2 | 2.406 | 92 | 114 | 206 | 1.612 | `6afdca535444` |
| 2024 Q1 | 3.547 | 196 | 222 | 418 | 1.586 | `8b8b39553135` |
| Gesamt | 16.689 | 1.093 | 1.438 | 2.531 | 6.448 | vier verschiedene |

Über alle Profile lagen erster und letzter Fill in New Yorker Ortszeit in Q4 2019 am 11.10. um 09:50 und 31.12. um 15:55, in Q1 2021 am 06.01. um 10:10 und 31.03. um 09:50, in Q2 2022 am 05.04. um 09:45 und 28.06. um 11:30, in Q1 2024 am 02.01. um 09:45 und 28.03. um 15:55. Am 29.11. und 24.12.2019 galt 13:00 als Handelsschluss. Auch Tage ohne Position gehen vollständig in die Kontoreihe ein.

- **Laufvollständigkeit.** 104 unterschiedliche Experiment- und Ausführungskennungen. Alle 520 Stufen von Konvertierung bis Kennzahlen erfolgreich. 66 Konten mit Status `restricted`, 38 mit `no_trades`. Letztere belegen nur den Verlauf ohne Geschäft. 5.059 Titel-Tage je Profil, zusammen 131.534 abgeschlossene Tagesbalken mit dem erforderlichen Vorlauf. Scanzeit jeweils regulärer Schluss des Vortags. Keine Treffer für vorbereitete Tagesindikatoren. Letzter realer Balken je Titel am vorgesehenen letzten Handelstag. Keine Ausführung nach Datenende.
- **Abgleich mit Einzelpositionen.** Für dieselben Quartalstitel stimmen die Kandidatenmengen aller Profile einschliesslich beider anderen Auslöser überein. Alle 1.093 gekauften Positionen stimmen in Signalzeit, Kaufzeit, Kaufpreis, letzter Verkaufszeit und letztem Verkaufsgrund mit der isolierten Rechnung überein. Bei den 172 Kontrollchancen führten 71 nicht zu einem Portfoliokauf. Das Journal enthält 77 Ablehnungen wegen eines belegten Titels auch auf Tagen, die ohne Belegung keinen Kauf ausgelöst hätten. Diese Zähler sind verschieden.
- **Geld und Bestände.** Orderabsichten, Ereignisse und Rohfills abgeglichen. Der Saldo aus Ausführungen und Gebühren stimmt mit den geschlossenen Lots und dem Nettoergebnis überein. Täglich Kasse plus Bestand zum regulären Schluss auf einen Cent abgeglichen. Keine fehlende Marke, keine offene Restposition. Insgesamt 3.684,06 USD Gebühren und 10.798,81 USD bereits im Preis enthaltene Slippage über alle Varianten. Keine doppelte Belastung. In 20 Fällen lag der Kauf bereits am oder unter dem Anfangsstop. Der Fill-Abstand ist als Risikonenner unbrauchbar. Bei der Kontrolle bleiben für Fill-R nur 98 von 101 Käufen mit einem Mittel von +0,110 gegenüber −0,113 Plan-R über alle 101.
- **Kapitalgrenzen.** Stopp, Auslöser, Planpreis und zulässige Stückzahl an der Signalkerze geprüft. Die 10-%-Grenze gilt bei Planung. Mit dem späteren Kaufpreis, geteilt durch den zeitgleichen Kontowert nach Kosten, liegen 243 Käufe über 10 %, maximal 10,26 % bei RBLX am 24.06.2022 um 09:45 New York. Maximal acht gleichzeitig gehaltene Titel, 73,84 % Gesamtgewicht und mindestens 26.483,49 USD Kasse nach Einzelbuchungen. Keine Ablehnung wegen zehn belegter Plätze, keine Margin-Kürzung. Der Test misst die Wiederverwendung desselben Titels und veränderte Positionsgrössen. Eine harte Konkurrenz um den letzten freien Platz wurde nicht beobachtet.
- **Handelbarkeit.** Ausführungszeit jeweils nach der Signalkerze, Preise anhand der konvertierten regulären Kerzen einschliesslich verkürzter Tage geprüft. 50 von 101 Kontrollsignalen schlossen höchstens auf der Schwelle, 49 Käufe erfolgten höchstens dort und in 19 Fällen lag die gesamte Kaufkerze darunter. Mit der Slippage fallen 310 der 2.531 modellierten Ausführungen ausserhalb der beobachteten Handelsspanne aus. Das ist rechnerisch mit dem Preismodell vereinbar. Für das tatsächliche Geschäft fehlen Geld- und Briefkurse, Markttiefe und Reihenfolge der Intraday-Ticks. LEAN meldete 131.534 fehlende Quote-Dateien und 104 fehlende SPY-Stundendateien, keine fehlende Handels-ZIP. Die Beschreibung der Marktphase verwendet die gesondert geladenen SPY-Fünfminutenbalken.
- **Grenzfall in A.** Sieben Kontrollkäufe nach einem Signal um 15:55 wurden erst in der ersten Folgekerze am nächsten Handelstag modelliert. Sie erbrachten zusammen +630,99 USD, darunter allein TSLA vom 31.01.2020 +1.280,92 USD. Das Modell nimmt bei einer zum Handelsschluss abgegebenen Order den nächsten Eröffnungspreis und berechnet die Slippage aus dem Schluss der ersten Kerze. Dieser Schluss ist bei Eröffnung noch unbekannt. Das ist eine ex post Kostenannahme für die Simulation. In B kam keine solche verzögerte Ausführung vor. Für diesen Sonderfall fehlt die Bestätigung im neuen Quartalsvergleich.

## 7 · Unabhängige Schlussurteile

Beide Kritiker erhielten getrennt dieselben 104 Läufe, Dateien, Prüfaufträge und Beispiele. Keiner änderte Dateien oder startete einen Backtest. Die folgenden Schlussurteile fassen ihre Befunde nach dem zweiten Durchgang zusammen.

### Momentum-Trader

**P0 für eine Freigabe.** Die Vermutung, WP9 sperre neben vielen Verlusten auch grosse Trends, hält stand. Die höhere Qualität pro verbliebenem Kauf kompensiert den Einbruch der Zahl der Chancen nicht verlässlich. Die Kontrolle ist als präzise Hochregel brauchbar. Als Nachweis eines zum Kaufzeitpunkt bestätigten Ausbruchs reicht sie nicht.

**P1 für die Interpretation.** Am 07.01.2021 scheiterte ROKU beim Acht-Tage-Anker an einer Spanne von 31,49 statt weniger als 31,33 USD. Der Schluss war 365,88 gegenüber der Marke 363,77. Bis 09:45 war das Volumen 1,90-mal so hoch wie im gleichen Zeitfenster der vorherigen 20 Sitzungen. Bei den späteren Verengungen am 12. und 15.01. genügten je vier Sitzungen. Das zeitgleiche relative Volumen lag bei 0,81 bzw. 0,53. Kleinere Spannen können ein späteres, schwächeres Stadium erfassen.

Am 21.08.2018 war AMD bei Schluss 20,24 über 20,23 als Einstieg plausibel. Tags darauf überstieg nur das Hoch von 20,53 die Marke 20,50. Der Schluss lag bei 20,33 und das Hoch der Kaufkerze bei 20,48. Am 21.09. schloss AMD bei 31,01 unter SMA10 von 31,317. Beide Einstiege haben denselben Ausstieg am 24.09. Beim Gegenbeispiel XOM am 08.02.2021 entsprach der Signalschluss genau dem Auslöser 51,29 USD. Der Stop lag bei 50,71. Die starre Volumenquote allein trennt diese Situationen unzureichend.

**Geprüft.** Für die 24 Profile bei gleicher Schwelle die A-Positionszahlen und Nettoergebnisse nachgerechnet, für B alle Rohsalden, Stückzahlen, Zeitfolgen, Belegungen und Ablehnungsereignisse geprüft. Eigene Parquet-Rechnung für die Beispiele. Keine fehlgeschlagene Schlussprüfung gemeldet. Die Intervalltabellen wurden gelesen. Eine eigene Bootstrap-Rechnung und der vollständige Neuaufbau aller 104 Konten blieben beim Trader aus.

### Quant-Research-Critic

**P0 für eine Freigabe.** Weder Vorteil noch Schädlichkeit eines Filters sind nach den vorab bestimmten Regeln belegt. Alle vier Prüfungen der 23 Kontraste in A und B bei zwei Blocklängen enthalten null. Mehr Buchungen derselben Bewegung liefern keine entsprechend grössere Zahl unabhängiger Beobachtungen. 21 Kontrollpositionen in A dauern mindestens 20 weitere Sitzungen.

**P1 für den Volumenbefund.** Bei AMD bestanden am 21. und 22.08.2018 die sonstigen Bedingungen über Längen von 13–32 bzw. 14–33 Sitzungen. Die kleinsten Volumenquoten in diesen Fenstern waren 1,040 und 1,027 bei höchstens 0,70. Die beiden Chancen erklären 53,89 der 102,50 zusätzlichen Plan-R ohne Volumen. Ohne AMD und TSLA beträgt der Zusatz −17,74 R oder −1.469,03 USD. Bei XOM passte ohne Volumen nur die 19er-Basis mit einer Quote von 0,978. Der vermiedene Verlust betrug bei 194 Aktien in A 248,52 USD und bei 195 im Portfolio 249,79 USD. Auch beim ROKU-Ersatzkauf am 12.01. änderte sich die Menge von 23 auf 24 Stück.

**Geprüft.** Sämtliche Manifeste, Stufen und 22 Hashes der Verifikationsdatei, Rohfills, zugehörige Orders und Journale, Signale, Anfangsstops, Gebühren, Verkaufsteile, Tageswerte, Drawdowns, Endbestände und Tageszähler geprüft. Die gepaarten Differenzen und simultanen Grenzen für A und B mit eigener Blockrechnung reproduziert. Für AMD, ROKU und XOM alle 31 WP9-Längen aus den Kursen nachgerechnet. Keine materielle Abweichung gemeldet. Kein vollständiger separater Scan des A-Universums oder Quote-Abgleich.

### Übereinstimmung und offene Streitfrage

Beide priorisieren die Vereinfachung der Höchstdauer und der Tiefs innerhalb WP9. Beide sehen ein Warnsignal bei steigenden SMA. Der Trader würde auch die Dreimonatsleistung als Alternative zum Impuls behandeln und die SMA-Pflicht im Forschungsmodell zuerst weglassen. Der Quant lässt diese Entscheidungen wegen der geringen Fallzahl offen. Einen echten Widerspruch in den Messwerten gibt es nicht.

Die strittige Annahme ist, ob der kleine Zusatzbeitrag der zweiten Trendmessung auch in einer neuen Stichprobe ausbleibt. Kleinster Vergleich dafür sind Impuls allein gegen Impuls plus Dreimonatsbedingung auf demselben vorab fixierten Anker. `trend` misst etwas anderes. Für die SMA-Frage genügt die Wiederholung der einzelnen Steigungsbedingung gegen Kontrolle und ihrer Weglassung innerhalb WP9. Die Tests gehören auf neue Daten. Fortgesetzte Vereinfachung spart Bedingungen, kann aber einzelne Verlustphasen schlechter eingrenzen. Eine zuverlässig positive Zusatzwirkung bei vergleichbarer Exposition würde gegen den Verzicht sprechen.

## 8 · Entscheidungen und nächste Schritte

### Urteil zu jedem Filter

Die statistische Kategorie lautet für alle zehn Filter **Weitere Untersuchung erforderlich**. Das gilt auch bei wiederholt ungünstigen Punktschätzungen. Die letzte Spalte priorisiert die nächste Forschungsvariante. Daraus folgt keine Freigabe und keine Änderung des Standards.

| Filter | Befund | Empfehlung für den nächsten Versuch |
|---|---|---|
| Kursimpuls | +0,064 R je Chance und +1,87 bp am Tag. Absoluter Portfoliogewinn verschwindet ohne COIN und bei höheren Kosten. | Als einzelne Momentum-Hypothese zuerst replizieren. |
| Dreimonatsleistung | Stark mit dem Impuls überlappend. B isoliert −1.348 USD. In WP9 fallen beim Hinzufügen zwei B-Gewinne weg. | Als einfache Alternative prüfen. Zusätzlichen Nutzen über dem Impuls eigens messen. |
| Mindestdauer | −0,074 R im langen A-Test, +0,373 im Quartalsraster, +1,81 bp im Konto. | Keine starre Mindestdauer ableiten. Unterschied zwischen kurzen Rücksetzern und längeren Basen auf neuen Zeitfenstern prüfen. |
| Höchstdauer | Innerhalb WP9 weder ein zusätzlicher Kandidat noch ein weiterer Kauf beim Wegfall. | Vereinfachung zuerst prüfen. Hatte im Bereich bis 60 Tage keinen marginalen Einfluss auf Käufe. |
| Tiefe | Allein +0,066 R in A, in WP9 −0,020 R. B isoliert −0,28 bp, mit höherem Drawdown. | Vor einer festen Grenze Zusammenhang mit Volatilität und Trendalter prüfen. |
| Geordnete Tiefs | Fünf zusätzliche A-Kandidaten ohne diese Bedingung, keine zusätzlichen WP9-Käufe. Isoliert −1,70 bp in B. | Zusammen mit der Höchstdauer erster Kandidat für eine schlankere Forschungsvariante. |
| Verengung | Innerhalb WP9 in B sieben Verluste vermieden. ROKU und das letzte Quartal zeigen den umgekehrten Effekt. | Rohspannen und die zeitliche Lage grosser Kerzen dokumentieren. Keine universelle Bestätigung unterstellen. |
| Steigende SMA10/20 | −0,023 R isoliert, −0,006 R innerhalb WP9. In B isoliert viermal schwächer. | Verzicht auf die Pflicht zuerst gegenprüfen. Geringe Zahl tatsächlich geänderter Käufe beachten. |
| SMA-Kontakt | Isoliert +0,037 R. In WP9 nur vier zusätzliche A-Positionen ohne diese Regel, keine zusätzliche B-Position. | Als Beschreibung des Rücksetzers erfassen. Zusatznutzen getrennt von der Fensterlänge prüfen. |
| Volumenrückgang | 68 von 77 Grossgewinnern isoliert gesperrt. Bedingter Effekt in A und B gegenläufig. | Historisches Basisvolumen und zeitgleiches relatives Ausbruchsvolumen getrennt testen. Keine Anpassung der 70-%-Grenze an AMD. |

### Antworten auf die sieben Leitfragen

1. **Liefert WP9 Mehrwert?** Bei gleicher Einstiegsmarke ist keiner nachgewiesen. Das positive Ergebnis mit der ursprünglichen Eröffnungsmarke beantwortet eine andere Frage.
2. **Welche Filter schaden?** Keiner ist als generell schädlich belegt. Steigende SMA und die geordneten Tiefs sind die stärksten Warnsignale über beide Ebenen. Mindestdauer und Volumen sperren im langen Einzeltest viele Gewinnchancen, helfen aber in Teilen der kurzen Stichprobe.
3. **Welche verbessern die Strategie?** Keiner erfüllt die vorab definierten Kriterien. Der Impuls ist ein prüfenswerter Kandidat. Die zwei Kombinationen zeigen keinen belastbaren Zusatznutzen. Auch für eine Beschränkung auf eine bestimmte Marktphase reicht die Evidenz nicht.
4. **Ist die Strategie zu komplex?** Ja, gemessen am belegten Zusatznutzen. Eine Suche über zahlreiche Basislängen mit zehn teils stark abhängigen Pflichten endet bei nur 42 messbaren Käufen in A. Zwei Bedingungen ändern dort innerhalb WP9 keinen Kauf.
5. **Ist eine Neuentwicklung sinnvoll?** Eine einfache Forschungsstrategie als Ausgangspunkt ist sinnvoll. Für einen Neubau der Engine oder das Ersetzen des bisherigen Standards fehlt die Grundlage. Die wiederverwendbaren Risiko-, Ausführungs- und Protokollfunktionen erhalten.
6. **Ist ein handelbarer Vorteil belegt?** Nein. Die Kontrollgewinne in A stammen aus der Entwicklungsphase. Die späteren Blöcke sind negativ. Beide Kontovarianten am gleichen Auslöser liegen über die vier Quartale unter dem Ergebnis unverzinster Kasse. Die Daten lassen auch einen positiven Effekt zu.
7. **Was verhindert die Abnahme?** Jahresvorauswahl, lückenhafte und nachträglich selektierte Historien, fehlender Beleg damaliger Börsenzulassung, wenige unabhängige Trends, keine echte unberührte Stichprobe, unzureichende Stressabdeckung, fehlende Quotes und die Ausführungsannahmen. Die technische Nachrechnung ersetzt die unabhängige M4-Prüfung nicht.

### Empfohlene Reihenfolge

1. **Universum und Datenstand.** Mit datierten historischen Zulassungen, Symbolwechseln und ausgeschiedenen Titeln die Auswahl bis D−1 auch im Portfolio umsetzen. Vorab festlegen, wie Positionslücken, Handelsunterbrechungen und Kapitalmassnahmen behandelt werden. Dokumentieren, welche später ausgefallenen Titel sonst Gewinne oder Verluste hätten verbergen können.
2. **Handelbarkeit.** Eine getrennte, vorab festgelegte Studie der Hoch- gegen Schlussbestätigung durchführen. Kosten für die erste Folgekerze mit damals verfügbaren Kursen modellieren. Die abweichenden Minuten und Fünfminutenbalken sowie die verzögerten Orders gesondert vergleichen. Ausführungskurse, Umsatzanteil, Spreads und die bei späterer Bestätigung verlorenen frühen Gewinner zählen. Ein restriktiverer Eintritt ist zu verwerfen, wenn der Nettoertrag trotz weniger Fehlstarts nicht stabil steigt.
3. **Kleine Folgestudie.** Ein neues vollständiges Testjahr ausserhalb dieses Bestands nach Juli 2025 vor Sichtung reservieren, soweit die Daten später verfügbar werden. Kontrollausbruch, unveränderte Referenz, eine vorab gewählte Momentum-Messung und eine in der Exposition angeglichene Kontrolle vergleichen. Alle Aufträge einschliesslich konkurrierender Käufe neu berechnen. Mit einem breiteren Universum prüfen, ob das Positionslimit tatsächlich bindet. Vor Freigabe die Entscheidungskriterien aus dem Plan wieder anwenden. Keine Optimierung an den hier beschriebenen Einzelfällen.
4. **Formale Prüfung.** Erst nach reproduzierbaren unabhängigen Ergebnissen die gesonderte M4-Abnahme beauftragen. Bis dahin bleiben die bisherigen Vorgaben, die Einschränkung der Vergleiche und der diagnostische Status bestehen.

## 9 · Laufnachweise und Wiederholung

Selbstprüfung des Hauptagenten auf `feature/V3.0`, Git `17b4eb07fa40dc5b6497cc5139466229accf07bf`, ein Commit nach `v3.0.0-alpha.1`, einschliesslich uncommitteter Vorarbeiten. Anwendungshash vor WP14 `160938870a50243f6ca454d995d7b35fb0c60c63ddc6be09f7bbc1794911fab6`. Für die Vergleichsmatrix `fdc700b83877b00d8b7bd174c4535b00d32135e0272b3d848c404503920d51f5`. Der Anwendungshash umfasst `src/backtester`. Die drei Programme für Serienläufe, Einzelchancen und Auswertung sind separat in `verification.json` erfasst. Python 3.13.12, Image `quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0`. Die Ausführungskennung ist für Vergleichszwecke zusätzlich zur Experiment-ID erforderlich.

### Tatsächlich ausgeführte Prüfungen

- **Bestanden.** `pip check`, 368 Pytest-Fälle gegenüber 342 zu Beginn (drei Abkündigungswarnungen in `vbuild`), Ruff für die WP14-Dateien und `git diff --check`. Die Tests prüfen unter anderem alte IDs und gespeicherte Konfigurationen, die zehn isolierten Masken, den erneuten Längensuchlauf, unzulässige Kombinationen, D−1, Gleichstand am Hoch, die Folgekerze, verkürzte Sitzungen, Teilverkauf, Stop, Zwangsverkauf, Kostenzuordnung und Portfolioersatz.
- **Anwendung.** `python -m backtester` mit eigenem temporärem Ausgabeordner gestartet, fünf Routen per HTTP geprüft, in Edge im Einzel- und Serienentwurf das Feld «Formation Profile» nachgewiesen. Die gespeicherte Serie `outputs/validation/gui/20a564e64a704efe85d192edcad5727a` mit `scripts/validate_gui_sweep.py --reload` über eine Kopie geprüft. Vier ältere WP13-Paarberichte mit `scripts/validate_formation_sample.py --verify` erneut geprüft. Kein durchgeklickter Browserlauf aller 26 Varianten.
- **Daten und Docker.** `smoke_lean.py` mit und ohne `--prepare-only` durchgeführt. In `smoke_5m_20261227T104442599610Z_461d3c45bd` alle fünf Stufen, 66 Tagesbalken, keine Ausführung. Das belegt nur die Verarbeitung, einschliesslich der bekannten NVDA-Lücke. Die neue Serie liefert die Ausführungsbelege. Gebühren aus `2021Q1_control` zusätzlich mit dem isolierten Gebührenprüfer über 19 Titel abgeglichen, keine Differenz. Synthetischer Teilverkauf in den Tests.
- **Behobene Startfehler.** Bei elf Konvertierungsversuchen liefen parallele Schreib- und Lesezugriffe auf den Windows-ZIP-Cache zusammen. Diese Versuche gelangten nicht in die Auswertung. Der erste Lauf pro Quartal befüllt den Cache jetzt allein. Die übrigen verwenden ihn parallel. Ein vorübergehender Windows-Dateilock beim Aufräumen eines UI-Testordners wurde durch einen neuen isolierten Testlauf geklärt.
- **Fehlgeschlagen.** Projektweites Ruff meldet dieselben 21 bereits vor WP14 vorhandenen Befunde. Keine fachfremde Bereinigung.
- **Nicht durchgeführt.** Neue Primärminutenläufe, Volluniversum einschliesslich historisch ausgeschiedener Titel, Abgleich mit handelbaren Geld-/Briefkursen und unabhängige M4-Abnahme.

### Lokale Belege

Wegen des geringen freien Platzes auf Laufwerk D liegen die grossen Laufordner unter `$env:TEMP\BacktesterV3-WP14-20261227`. Die Studienergebnisse liegen unter `outputs/validation`. Die vorhandene Benutzer-Datenbank und die Marktquellen blieben unverändert. Die folgenden lokalen Nachweise sind von Git ausgeschlossen.

- `WP14-Studie.zip` bündelt den Bericht, den Plan, die Diagramme, den verwendeten Python-Quellstand, die Studienprogramme, die Tabellen und die Einzelentscheidungen. Die im Archiv enthaltene Prüfsummenliste bezieht sich auf die Dateien im Archiv. Die grossen LEAN-Ordner sind separat gesichert.

- `WP14-LEAN.zip` sichert die vollständigen technisch geprüften Laufordner, `plan.json` und die 104 Zuordnungsdateien. Zum Wiederherstellen auf diesem Rechner in den ursprünglichen, freien WP14-Ordner entpacken. Keine anderen alten Laufordner für die Prüfung zusammenmischen. Das Cachelaufwerk ist Teil der gespeicherten Konfiguration. 361.813.349 Bytes, 265.839 Einträge, CRC vollständig geprüft, SHA-256 `7545f4c120fa690f3fdf6d3d82fa32afa8a993afe55251a029a4d320ed092c59`.
- `plan.json` enthält den eingefrorenen Codebeleg und die Auswahl je Quartal. Die Namen `<Quartal>_<Variante>.json` verweisen über `directory` auf die exakten Laufordner. Dort liegen `run_config.json`, `run_manifest.json`, `data_quality.json`, die konvertierten ZIPs, `lean_runtime_debug.json`, die drei Order- und Fill-Dateien, die Setup-Protokolle, `trades.json`, `open_lots.json` und `metrics_summary.json`.
- `wp14-positions/sources.json` enthält die Kursdateihashes, Skalierungen und Abgrenzungen. Die komprimierten CSVs `*-coverage` und `*-decisions` belegen je Symbol und Sitzung die verfügbare Historie, die Filter und die tatsächlichen oder fehlenden Kursverläufe. Intradayzeiten in dieser Nachrechnung sind New Yorker Minuten ab Mitternacht. LEAN-Journalzeiten sind UTC.
- `wp14-final/B-runs.csv` enthält Ordner, Experiment-, Daten- und Ausführungskennungen. `B-positions.csv` und `B-equity.csv` enthalten die abgeglichenen Käufe und Tageswerte. Die Dateien mit `A-`, `bridge-` und `B-` trennen den langen rollierenden Einzeltest, die isolierten Quartalschancen und LEAN. Je Ebene zeigen `summary`, `blocked` und `bootstrap20/40` die Kennzahlen, ausgeschlossene oder zusätzliche Geschäfte und die gepaarten Differenzen. `A-sensitivity`, `A-overlap`, `A-correlations` und `A-states` ergänzen die Abhängigkeiten und Marktphasen.
- `wp14-final/supplement.py` reproduziert die zusätzlichen Kontrollintervalle, die Gewichtung zu Ausführungspreisen und die Parquet-Gegenprobe mit dem alten Adapter. Dieses lokale Prüfskript gehört zu den Nachweisen der gespeicherten Studie. SHA-256 `b6296ccc1a7961bacbd3ece34538edf6fe79bca3a5e4a2e25302ed482291b8c6`.

### Befehle ab Projektwurzel

Die folgende Prüfung liest die dokumentierten Läufe. Für die Ergebnisdateien erzeugt sie einen eigenen Ordner. Der Schalter `--verify` führt keine neuen Backtests aus.

```powershell
$python = '.\.venv\Scripts\python.exe'
$root = Join-Path $env:TEMP 'BacktesterV3-WP14-20261227'
$a = 'outputs/validation/wp14-positions'
$report = Join-Path 'outputs/validation' ('wp14-check-' + [guid]::NewGuid().ToString('N'))
$wp13 = Get-ChildItem -LiteralPath 'outputs/validation' -Filter 'wp13-*-5m-*.json'
& $python -B scripts/validate_formation_sample.py --verify $wp13.FullName
& $python -B scripts/run_filter_study.py $root --verify --jobs 2
& $python -B outputs/validation/wp14-final/supplement.py $root $a
& $python -B scripts/report_filter_study.py $a $root $report
& $python -B scripts/plot_filter_study.py $report $report
$case = Get-Content -Raw (Join-Path $root '2021Q1_control.json') | ConvertFrom-Json
& $python -I -B scripts/check_run_fees.py (Join-Path (Join-Path $root 'runs') $case.directory)
```

Für eine neue Serie einen freien Pfad verwenden. Gleiche Konfigurationen im selben WP14-Ordner werden bei einem Neustart geprüft und wiederverwendet. Geänderter Anwendungscode verlangt einen neuen Ordner. Ein anderer Cachepfad kann die Experiment-ID verändern.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m pip check
& $python -m pytest -q
& $python -m ruff check src tests scripts
& $python -B scripts/smoke_lean.py --prepare-only
& $python -B scripts/smoke_lean.py
$root = Join-Path $env:TEMP ('BacktesterV3-WP14-' + [guid]::NewGuid().ToString('N'))
$a = Join-Path $root 'positions'
$report = Join-Path $root 'report'
& $python -B scripts/run_filter_study.py $root --jobs 4
& $python -B scripts/study_filter_positions.py $a $root
& $python -B scripts/report_filter_study.py $a $root $report
& $python -B scripts/plot_filter_study.py $report $report
```
