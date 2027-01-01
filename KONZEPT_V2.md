# CNY-Prediction: Konzept V2

Stand: 1. Januar 2027

Dieser Auftrag ersetzt KONZEPT_V1.md inhaltlich. V1 bleibt unverändert liegen.
Was wegfällt: Wochenrhythmus, Spur 2, Errata-Verfahren, Steckbriefe.

---

## Was das System macht

Jeden Handelstag nach Börsenschluss werden die Kurse aller Dual-Listed-Paare
geholt und daraus ein Signal berechnet. Die Website zeigt:

1. Ein Signal in sieben Stufen: Wohin geht der Yuan in einem Jahr?
2. Einen Graph: die Prognose für den Tag in einem Jahr (rot) und die
   tatsächliche Yuan-Entwicklung (schwarz), ab 1. Januar 2025. Ein Knopf
   schaltet auf die Ansicht ab 1. Januar 2020.

---

## Datenbasis

- Paare: `pairs_all.csv` aus dem Eichler-Test. Davon 212 aktive Paare,
  17 in der Eichler-Gruppe.
- Börsen: Hongkong (H-Aktien) und Shanghai / Shenzhen (A-Aktien).
- Wechselkurse: USDCNY und USDHKD.

---

## Täglicher Ablauf

- Start um 12:00 UTC. Beide Börsen sind dann geschlossen.
- Geholt werden: A- und H-Schlusskurse aller Paare, dazu USDCNY und USDHKD
  zum Abrufzeitpunkt.
- Ein Paar zählt nur, wenn beide Seiten an diesem Tag gehandelt wurden
  (Volumen über null). Nichts auffüllen.
- Hatte eine der Börsen zu: keine Zeile, kein Signal.
- Zwei Schutzregeln:
  - Springt der Abschlag eines Paares um mehr als 30 Prozent, wird es an
    diesem Tag übersprungen (Verdacht auf Split).
  - Kommen weniger als 80 Prozent der am Vortag gültigen Paare an: nichts
    speichern, Lauf als Fehler melden.
- Anhängen ist die einzige Schreiboperation. Ein zweiter Lauf am selben Tag
  schreibt nichts.

---

## Berechnung

- Abschlag: D = (H-Kurs / USDHKD) / (A-Kurs / USDCNY) minus 1
- Änderung je Firma: D heute minus D vor 364 Tagen. Fehlt dieser Tag, den
  letzten verfügbaren davor nehmen, höchstens 28 Tage zurück.
- Anlaufregel: 84 Tage wie im Eichler-Test V5.
- Signal: einfacher Durchschnitt über alle Firmen, mindestens 10.
- Zieldatum: Signaltag plus 364 Tage.
- Gespeichertes Signal ist die Gruppe Erweitert. Eichlers 17 werden
  mitgespeichert.

---

## Die sieben Stufen

Signal in Prozentpunkten, Richtung aus Sicht des Yuan:

| Stufe | Bereich | Website-Text |
|---|---|---|
| +3 | über +5 PP | Strong rise |
| +2 | +2 bis +5 PP | Rise |
| +1 | +0,5 bis +2 PP | Slight rise |
| 0 | −0,5 bis +0,5 PP | No change |
| −1 | −2 bis −0,5 PP | Slight fall |
| −2 | −5 bis −2 PP | Fall |
| −3 | unter −5 PP | Strong fall |

Genau auf der Grenze gilt die schwächere Stufe.

---

## Was gespeichert wird

Zwei Dateien, beide append-only:

- `data/abschlaege.csv`: Datum, H-Code, Abschlag D.
- `data/signal.csv`: Datum, Abrufzeit, USDCNY, USDHKD, Anzahl Firmen,
  Signal Erweitert (PP), Stufe, Signal Eichlers 17 (PP), Zieldatum,
  Art (historisch / live).

Keine Aktienkurse im Repo.

---

## Historische Daten

- Signale ab 1. Januar 2019, berechnet aus den Eichler-Test-Rohdaten auf
  dem Mac (`data/raw/`, nur lesen). Art: `historisch`.
- Für den Vorjahresvergleich werden Abschläge ab Dezember 2017 gebraucht.
- Wechselkurse für die Vergangenheit aus FRED. `cny.csv` aus CPR_SIGNAL
  nicht verwenden (Datumsfehler bis Ende 2025, Wertefehler Winter 2023/24).
- Kontrolle: An jedem Mittwoch, an dem alle Kurse vom Mittwoch selbst
  stammen, muss das Tagessignal mit `signal_wochen.csv` übereinstimmen.
  Abweichungen melden, nicht wegrechnen.

---

## Website

Englisch, GitHub Pages, Farben und Schrift wie der Eichler-Test.

Oben: Sieben-Felder-Skala, das aktuelle ist hervorgehoben. Darunter
Signaldatum, Zieldatum, USDCNY heute.

Darunter ein Graph (Standard: ab 1. Januar 2025; Knopf: ab 1. Januar 2020):

- Rot: die Prognose, um ein Jahr nach vorn verschoben. Sie läuft von Januar
  2024 bis ein Jahr in die Zukunft. Ab dem ersten Live-Tag kräftiger gezeichnet.
- Schwarz: tatsächliche Veränderung des Yuan gegenüber Vorjahr in Prozent,
  endet heute. Nach oben steht für einen stärkeren Yuan.
- Zwei Achsen, Nulllinien auf gleicher Höhe. Senkrechte Linie bei heute.
- Tooltip beim Darüberfahren: Datum, Signal, Stufe, USDCNY von beiden Tagen.

Ein Textfeld für Hados Kommentar.

---

## Plan

1. Probelauf: Lässt GitHub Actions alle Paare bei Yahoo abrufen? Falls nein:
   Lauf auf dem Mac, Ergebnis hochladen.
2. Täglichen Lauf bauen und ab Montag, 4. Januar 2027, starten. Jeder
   verpasste Tag ist verloren.
3. Historische Daten und Mittwoch-Kontrolle.
4. Website.

Nach Schritt 2 berichten und anhalten.

---

## Abweichungen und Überlegungen

**FX-Quelle für den täglichen Lauf.** FRED liefert Kurse mit ein bis zwei
Tagen Verzögerung. Für die historischen Daten ist FRED richtig. Für den
täglichen Live-Lauf um 12:00 UTC wird FRED noch keinen Kurs für heute haben.
Vorschlag: USDCNY=X und USDHKD=X über die Yahoo-API, dieselbe Methode wie
in CPR_SIGNAL. Der Arbeitsauftrag sagt "zum Abrufzeitpunkt", was dazu passt.

**80-Prozent-Regel am ersten Lauftag.** Es gibt keinen Vortag als Referenz.
Vorschlag: Beim ersten Eintrag in abschlaege.csv die Regel aussetzen und alle
Paare mit Volumen akzeptieren.

**Anlaufregel.** Der Auftrag verweist auf "84 Tage wie in V5". Das bezieht
sich auf das Eichler-Test-Konzept V5. Ich habe die Zahl nicht unabhängig
geprüft, nehme sie als gegeben.

**Mittwoch-Kontrolle.** Wenn die Kontrolle nur auf der Konsole ausgegeben
wird, geht sie verloren. Sinnvoller wäre eine eigene Log-Datei
(z.B. `data/mittwoch_kontrolle.csv`) mit Datum, Tagessignal, Wochensignal
und Differenz.

---

## Offene Punkte

- Yahoo-Throttling: Klappt der Abruf von über 400 Tickern in GitHub Actions
  ohne Abbruch oder Rate-Limit? Unklar bis zum Probelauf.
- FRED HKD-Serie: DEXHKUS aus FRED ist zu verifizieren. Falls es HKD pro USD
  liefert (wahrscheinlich, wie DEXCHUS CNY pro USD liefert), ist es direkt
  verwendbar. Falls es USD pro HKD liefert, muss der Kehrwert gebildet werden.
- Börsenferien: Wenn nur eine Börse schließt, erzeugt das keine Zeile, kein
  Signal. Wie unterscheidet das System einen gültigen Ausfalltag von einem
  Fehler? Ein Kalender der Börsenferien wäre hilfreich, liegt aber nicht vor.
- Erster Live-Tag im Graph: Der Umschaltpunkt von der schmaleren historischen
  zur kräftigeren Live-Linie muss eindeutig in den Daten markiert sein
  (Art = "live" in signal.csv reicht dafür).
