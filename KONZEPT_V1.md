# CNY-Prediction: Konzept V1

Stand: 1. Januar 2027

## Grundlage

Das Signal: Werden H-Aktien gegenüber A-Aktien über zwölf Monate teurer, ist der Yuan ein Jahr später eher stärker. Der Eichler-Test hat gezeigt, dass dieses Signal in Phasen funktioniert und in anderen versagt. Ab 2022 trifft es die Richtung bei 78 Prozent der Wochen. Das reicht nicht als Beweis, aber als Arbeitsgrundlage für laufende Prognosen.

Das neue Repo stellt keine historischen Behauptungen auf. Es friert jede Prognose mit Datum und Commit ein und rechnet sie nach 52 Wochen ab.

---

## Spur 1

### A1: Rhythmus

Täglich einen neuen Stand zu zeigen ist sinnvoll, weil Nutzer auch zwischen zwei Mittwochsstichtagen auf die Website kommen. Die Berechnung bleibt dennoch wöchentlich: Mittwoch als Stichtag, Mittelwert über alle Firmen.

Empfehlung: Die Website zeigt täglich den Stand des letzten verfügbaren Handelstags als Vorschau. Einmal pro Woche wird eine offizielle Prognose eingefroren. Zeitpunkt: Donnerstag, 18:30 Uhr Hongkong-Zeit (10:30 Uhr MEZ). Zu diesem Zeitpunkt sind die Mittwochswerte aus Yahoo vollständig und Yahoo hat die Schlusskurse abgerechnet.

### A2: Wechselkurse

FRED DEXCHUS und DEXHKUS haben einen Rückstand von ein bis zwei Geschäftstagen. Yahoo CNY=X und HKD=X sind tagesaktuell. Geprüft am 1. Januar 2027:

| Quelle | Reihe | Letztes Datum | Kurs |
|---|---|---|---|
| Yahoo | CNY=X | 1. Januar 2027 | 6,6650 |
| Yahoo | HKD=X | 1. Januar 2027 | 7,8431 |
| FRED | DEXCHUS | 24. Dezember 2026 | 6,6785 |
| FRED | DEXHKUS | 24. Dezember 2026 | 7,8387 |

Empfehlung: Yahoo für die tägliche Vorschau, weil kein Rückstand. Für das wöchentliche Einfrieren: FRED-Wert für den Mittwoch der Signalwoche, sofern er zum Einfrier-Zeitpunkt Donnerstagabend vorliegt. Liegt er nicht vor, wird der Yahoo-Wert verwendet und in der Errata-Datei dokumentiert. Der Kurs, mit dem gerechnet wurde, steht in `prognosen/prognosen.csv`.

Zur Yahoo-Quelle: Der CPR_SIGNAL-Scraper verwendet `USDCNY=X` (Onshore) und `USDCNH=X` (Offshore) als getrennte Symbole. Beide liegen als Tagesdaten bereits in CNY-CPR-Analysis vor (cny.csv ab 2015-01-01, cnh.csv ab 2015-01-02). Die CNY-Prediction-Skripte können dieselbe Methode übernehmen. Die Onshore/Offshore-Frage ist damit geklärt: cny.csv ist Onshore, passend zu FRED DEXCHUS.

Geprüft am 1. Januar 2027: Spread CNY minus CNH im Median 0,006 Yuan, Maximum 0,14 Yuan (bei Stressphasen). Im Normalfall vernachlässigbar.

### A3: Einfrieren

Jede Prognose ist ein Git-Commit. Das Skript fügt beim wöchentlichen Einfrieren eine Zeile an `prognosen/prognosen.csv` an. Die Spalten: Signalwoche, Einfrierdatum (UTC), Signalrichtung, Signalwert in Prozentpunkten, Zieldatum (364 Tage nach dem Mittwoch), Yuan-Kurs am Einfrier-Tag, Anzahl Firmen, verwendete Kursquelle.

Zusätzlich werden die Abschlags-Einzelwerte aller Firmen in `prognosen/abschlaege_eingefroren.csv` gespeichert. Das ermöglicht die Prüfung, mit welchen Rohwerten gerechnet wurde.

Yahoo ändert alte Kurse rückwirkend bei Splits. Dagegen: Die Abschlags-Einzelwerte werden mit den Werten eingefroren, die Yahoo an diesem Tag lieferte. Nachträgliche Split-Korrekturen verändern diese Werte nicht.

Datenfehler: Das Original bleibt unverändert. Der Fehler wird in `prognosen/errata.csv` dokumentiert: Signalwoche, Art des Fehlers, korrigierter Wert, Entdeckungsdatum. Die Website zeigt einen Hinweis neben der betroffenen Prognose.

### A4: Firmenliste

Grundlage ist pairs_all.csv aus Eichler-Test (216 Paare, Stand 1. Januar 2027). Kopie, kein Verweis. Danach eigenständig.

Aktualisierungsrhythmus: Quartalsweise Prüfung am ersten Werktag im Januar, April, Juli, Oktober. Neue Paare: werden aufgenommen, sobald Yahoo vollständige Kurse liefert; Anlaufregel 84 Tage gilt weiter. Herausgenommene Paare: Enddatum setzen, historische Werte bleiben erhalten. Jede Änderung wird mit Datum und Begründung in der Datei notiert.

### A5: Grenze für "kein klares Signal"

Empfehlung: |Signal| unter 0,5 Prozentpunkten = kein klares Signal.

Begründung: Der Abschlag schwankt intraday und bei fehlenden Mittwochswerten um einige Zehntel Prozentpunkte. Eine Mittelwerts-Änderung von weniger als 0,5 Prozentpunkten über 100 bis 130 Firmen liegt im Rauschen der Datenbasis. Der Wert ist konservativ gewählt und nicht am Datensatz optimiert. Er wird vor dem ersten Einfrieren festgeschrieben und danach nicht mehr verändert.

Über die drei Aussagen hinaus (stärker, schwächer, kein Signal) wird die Stärke des Signals nicht nach außen kommuniziert, weil die Abbildung auf konkrete Kursveränderungen nicht getestet ist.

### A6: Keine Prognose bei Dollarbindung

Wenn der Yuan über mehrere Wochen im Bereich von weniger als 0,1 Prozent um einen festen Kurs pendelt, gilt das als Dollarbindung. Das Skript erkennt das und gibt keine Richtungsprognose aus, sondern zeigt: "Yuan derzeit gebunden, kein Signal."

Die Grenze ist zu prüfen, bevor der erste Workflow live geht. Als Referenz: 2008 bis 2010 pendelte der Yuan bei 6,83 je Dollar.

### A7: Signale von 2026

Die Signalwochen aus Eichler-Test (commit b3d1c11, signal_wochen.csv, 2015 bis 2026) werden als historische Referenz in CNY-Prediction importiert. Sie bekommen das Feld `nacherrechnet = ja`.

Warum das transparent bleiben muss: Ein Teil der Zieldaten war zum Zeitpunkt der Berechnung bereits bekannt. Die Berechnungen erfolgten regelkonform, aber das ist kein vollständiger Schutz gegen nachträgliche Verzerrung.

Auf der Website erscheinen diese Wochen grau als "Historischer Test (2016 bis 2026)". Laufende Prognosen ab Eröffnung des Repos sind farbig.

### A8: Auswertung

Eine Prognose gilt als abgerechnet, wenn der FRED-Kurs für das Zieldatum vorliegt. Benchmarks: die zwei einfachen Regeln aus dem Eichler-Test ("immer dieselbe Richtung" und "der Yuan läuft weiter").

Keine Aussage über die Modellgüte vor 52 abgerechneten Prognosen. Wegen der wöchentlichen Überlappung entsprechen 52 Wochen nur etwa einem unabhängigen Beobachtungspaar. Für einen ersten Hinweis reicht das; für einen Beleg nicht. Für ein bescheidenes statistisches Urteil sind vier solcher Jahreswerte nötig.

Jede Auswertung wird in `prognosen/auswertung.md` notiert, mit Datum und Ergebnis, auch wenn das Ergebnis schlecht ausfällt.

---

## Spur 2

Ziel: fünf Klassen statt drei (stark schwächer, etwas schwächer, etwa unverändert, etwas stärker, stark stärker). Klassengrenzen: mehr als 5 Prozent, 2 bis 5 Prozent, bis 2 Prozent, jeweils für beide Richtungen.

Spur 2 muss sich gegen Spur 1 beweisen. Was Spur 2 schlägt: mindestens zehn Prozentpunkte mehr Richtungstreffer als Spur 1 in denselben Wochen, bei 52 abgerechneten Prognosen. Schafft sie das nicht, bleibt Spur 1 die offizielle Prognose.

Alle Jahre bis 2026 sind bereits bekannt. Das ist ein Problem: Jeder Blick verbraucht Daten. Die Phase 2017 bis 2021 (schwächste Phase) darf für Plausibilitätstests genutzt werden, gilt aber nicht als Beleg. Die Phase ab 2022 ist reserviert. Als Beleg zählen nur abgerechnete Prognosen ab heute.

### Reihenfolge

Empfehlung: B3 zuerst, weil einfachste Prüfung mit vorhandenen Daten. Dann B4 (Branchenmaterial liegt vor). Dann B1 (Zinsreihe muss erst beschafft werden). Dann B5 (kleinerer Basket). Dann B2 (Datennachbau nötig). Immer nur eine Idee auf einmal.

### Steckbriefe

**B3: Gelaufene Yuan-Bewegung**

Mechanismus: Wenn der Yuan in den letzten zwölf Monaten bereits stark aufgewertet hat, haben Anleger das in Abschlags-Änderungen eingepreist. Das Signal zeigt dann teils Vergangenheit statt Erwartung.
Messgröße: Veränderung USDCNY in den letzten 12 Monaten.
Quelle: FRED DEXCHUS. Bereits vorhanden, letzter Eintrag 24. Dezember 2026.
Am Tag verfügbar: mit einem bis zwei Tagen Rückstand.
Prüfregel: Lässt sich der Zusammenhang mit einem einfachen Korrekturterm beschreiben? Prüfregel schriftlich festlegen, bevor Zahlen angesehen werden.

**B4: Branchen**

Mechanismus: Banken und Versicherer reagieren auf US-Zinsen anders als Industriefirmen. Ihr Abschlags-Anteil könnte das Signal in Hochzinsphasen verzerren.
Messgröße: Abschlags-Änderung getrennt nach Branche (sieben Gruppen, Spalte in pairs_all.csv).
Quelle: Bereits in pairs_all.csv. Ab 2022 hat die Erweitert-Gruppe 107 bis 131 Firmen mit Branchenzuordnung.
Am Tag verfügbar: ja.
Prüfregel: Wie verändert sich die Trefferquote, wenn der Finanzsektor herausgenommen wird? Erst Prüfregel festlegen, dann rechnen.

**B1: US-Zinsen und HKD-Peg**

Mechanismus: Der HKD ist fest am USD gebunden. Hohe US-Zinsen ziehen Kapital in HK-Instrumente, ohne etwas über den CNY auszusagen. Das bewegt den Abschlag ohne CNY-Signal.
Messgröße: HIBOR 3 Monate minus SHIBOR 3 Monate.
Quelle: HKMA (HIBOR), PBoC (SHIBOR). Beide veröffentlichen täglich. Ob eine maschinenlesbare Langzeitreihe bis 2015 existiert: nicht geprüft.
Am Tag verfügbar: vermutlich ja, steht noch aus.
Prüfregel: Verbessert dieser Term die Trefferquote in der Phase 2017 bis 2021? Erst Prüfregel festlegen, dann rechnen.

**B5: Export gegen Binnenmarkt**

Mechanismus: Exportorientierte Firmen haben tatsächliche Fremdwährungseinnahmen. Ihre Aktionäre sollten CNY-Erwartungen direkt in H-Aktien einpreisen, ohne den Umweg über Zinseffekte.
Messgröße: Abschlags-Änderung nur für Firmen mit Auslandsanteil mindestens 30 Prozent (Spalte in pairs_all.csv).
Quelle: Bereits in pairs_all.csv.
Am Tag verfügbar: ja.
Prüfregel: Trefferquote Export-Basket gegen Gesamtgruppe. Basket muss mindestens zehn Firmen umfassen.

**B2: PBoC-Bremse**

Mechanismus: Wenn die PBoC den Fixing weiter vom Marktpreis setzt als das Modell erwartet, signalisiert sie politischen Willen.
Messgröße: Fixing des Vortages abzüglich modellierter Erwartung (aus CFETS-Korb).
Quelle: Fixing-Reihe ab 2015-01-05 vorhanden (CNY-CPR-Analysis). Schätzwert für den Erwartungskurs ist erst ab Oktober 2026 verfügbar (26 Datenpunkte, Quelle investinglive). Für frühere Jahre ist ein Modellnachbau aus CFETS-Gewichten nötig. CFETS existiert offiziell erst seit Dezember 2015; Gewichte wurden seitdem mehrfach angepasst.
Am Tag verfügbar: Fixing ja. Schätzwert nur mit Modellrekonstruktion.
Prüfregel: Erst nach vollständiger Datenvorbereitung festlegen.

### Versuchsliste

Jeder Versuch wird in `spur2/versuche.md` protokolliert: Datum, Hypothese, Prüfregel, Ergebnis. Auch schlechte Ergebnisse stehen dort. Nur so lässt sich am Ende beurteilen, ob ein gutes Ergebnis bei der Anzahl der Versuche auch durch Zufall zu erwarten war.

---

## Technik

**C1: Übernahme aus Eichler-Test**

Kopie, kein Verweis. Die Skripte 05 bis 07 aus Eichler-Test werden als Vorlage übernommen und neu geschrieben. pairs_all.csv ist der Startpunkt und wird in CNY-Prediction eigenständig weiterentwickelt. Eichler-Test bleibt unverändert.

**C2: Wo läuft das Skript**

Empfehlung: GitHub Actions. Zwei Workflows: einer täglich nach Börsenschluss Hongkong für den laufenden Stand, einer wöchentlich Donnerstagabend für das Einfrieren.

Problem (nicht geprüft): Yahoo drosselt oder sperrt Anfragen aus Actions-IPs. Abhilfe: Sleep-Zeiten und Retry-Logik wie in 05_fetch_all.py bereits vorhanden. Falls Yahoo in Actions dauerhaft blockiert: Hados Mac als Fallback mit launchd-Timer.

**C3: Ausfall einer Quelle**

Wenn Yahoo ausfällt: Die Ausgabedatei enthält keinen Zahlenwert, sondern den Status "nicht erreichbar". Die Website zeigt "Daten ausstehend", keine leere Zelle und kein Null-Wert. Wenn FRED beim Einfrieren ausfällt: Yahoo-Wert verwenden und in der Errata-Datei dokumentieren.

**C4: Ordner und Dateien**

```
CNY-Prediction/
  config/
    pairs.csv           (Kopie aus Eichler-Test, eigenständig)
    events.csv          (markante Ereignisse für Legende)
    model_params.json   (Schwellenwert, Mindestzahl Firmen)
  data/
    processed/          (discounts_current.csv, signal_current.csv)
    raw/                (.gitignore — Rohkurse nie im Repo)
  prognosen/
    prognosen.csv       (append-only, eine Zeile je Signalwoche)
    abschlaege_eingefroren.csv
    errata.csv
    auswertung.md
  spur2/
    versuche.md
  scripts/
    01_fetch.py
    02_discounts.py
    03_signal.py
    04_page.py
  docs/                 (GitHub Pages)
  .github/workflows/
    daily.yml
    weekly_freeze.yml
  .gitignore
```

**C5: Schnittstelle zum CNY-Signal**

Eine Datei `output/signal_aktuell.json` mit diesen Feldern: Signalwoche, Einfrierdatum (UTC), Richtung (staerker / schwaecher / kein_signal), Signalwert in Prozentpunkten, Zieldatum, Anzahl Firmen. Das CNY-Signal-Repo liest diese Datei. Eingebaut wird die Schnittstelle erst, wenn sich die Prognosen bei 52 abgerechneten Wochen bewährt haben.

---

## Website

Eine Seite, drei Abschnitte.

Oben: Das aktuelle Signal, groß und eindeutig. "CNY in 12 Monaten wahrscheinlich STÄRKER" oder "kein klares Signal". Darunter: letztes Einfrierdatum, Anzahl Firmen, Zieldatum.

Mitte: Zeitreihe der wöchentlichen Signale auf der X-Achse, Abschlags-Änderung in Prozentpunkten auf der Y-Achse. Überlagert der tatsächliche Yuan-Verlauf, 364 Tage versetzt. Fertige Prognosen farbig (grün = richtig, rot = falsch). Nacherechnete Wochen aus dem Eichler-Test in Grau.

Unten: Tabelle der letzten abgerechneten Prognosen mit Ergebnis.

Auf der Seite steht gut sichtbar: Das Signal war ab 2022 in drei Viertel der Wochen richtig. Das entspricht etwa vier unabhängigen Jahresbeobachtungen. Das ist kein Beweis, sondern ein Hinweis.

---

## Entscheidungen für Hado

1. **Grenze für "kein klares Signal":** Empfehle 0,5 Prozentpunkte. Zustimmen oder andere Zahl festlegen, bevor die erste Prognose eingefroren wird.

2. **GitHub Actions oder Mac:** Erst nach einem Testlauf entscheiden, ob Yahoo in Actions drosselt.

3. **Nacherechnete Signale auf der Website:** Als graue historische Referenz zeigen? Empfehle: ja.

4. **Reihenfolge Spur 2:** Empfehle B3 zuerst. Abweichende Meinung hier festhalten.

5. **Schnittstelle zum CNY-Signal:** Frühestens nach 52 abgerechneten Prognosen einbauen. Abweichende Meinung hier festhalten.

---

## Was nicht geklärt werden konnte

- GitHub Actions und Yahoo-Drosselung: Nicht geprüft. Muss im Testlauf vor dem ersten Workflow festgestellt werden.
- HIBOR-Langzeitreihe für B1: Keine maschinenlesbare Quelle bis 2015 identifiziert.
- PBoC-Bremse: Schätzwert für Erwartungs-Fixing liegt nur ab Oktober 2026 vor (26 Datenpunkte, Quelle investinglive). Für frühere Jahre ist ein Modellnachbau aus CFETS-Gewichten nötig, dessen Machbarkeit nicht geprüft ist.

---

## Ablauf

| Schritt | Ergebnis | Danach |
|---|---|---|
| 1. Hado liest und kommentiert das Konzept | Freigabe oder Korrektur | Anhalten |
| 2. Repo anlegen, Grundstruktur, pairs.csv übernehmen | leeres Repo mit Ordnern | Anhalten |
| 3. 01_fetch.py und 02_discounts.py | Abschlags-Zeitreihe, Datenbericht | Anhalten, Prüfung |
| 4. 03_signal.py, erstes Einfrieren | erste offizielle Prognose | Anhalten, Prüfung |
| 5. 04_page.py und Website | laufende Prognose sichtbar | Anhalten, Hado prüft |
| 6. GitHub Actions einrichten | automatischer Tageslauf | Anhalten, Prüfung |
| 7. Spur 2, B3 | erstes Ergebnis, in versuche.md | Anhalten nach jedem Versuch |
