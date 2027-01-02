# CNY-Prediction: Konzept V2

Stand: 1. Januar 2027. Aktualisiert nach BAUAUFTRAG_CNY-Prediction.md.

Dieser Auftrag ersetzt KONZEPT_V1.md inhaltlich. V1 bleibt unverändert liegen.
Was wegfällt: Wochenrhythmus, Spur 2, Errata-Verfahren, Steckbriefe.

---

## Was das System macht

Jeden Handelstag nach Börsenschluss werden die Kurse aller Dual-Listed-Paare
geholt und daraus ein Signal berechnet. Die Website zeigt:

1. Einen Tacho in fünf Zonen: Wohin geht der Yuan in einem Jahr?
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

- Start um 20:03 Uhr, Zeitzone Asia/Shanghai (12:03 UTC). Beide Börsen sind
  dann geschlossen. Ein zweiter Lauf um 22:03 fängt Fehlschläge ab.
- Geholt werden: A- und H-Schlusskurse aller Paare, dazu USDCNY und USDHKD
  zum Abrufzeitpunkt.
- Ein Tag zählt nur, wenn alle vier Datenpunkte (Hongkong, Festland, CNY, HKD)
  vom selben Handelstag stammen. Fehlt eines, gibt es keine Zeile.
- Drei Schutzregeln:
  - Feiertag: Yahoo antwortet, aber alle Aktien einer Börse enden an einem
    früheren Tag. Lauf endet grün, schreibt nichts.
  - Split-Verdacht: (1+D) heute geteilt durch (1+D) des letzten gespeicherten
    Werts liegt über 1,3 oder unter 1/1,3. Paar auslassen, melden.
  - Weniger als 80 Prozent der am letzten Handelstag gültigen Paare da:
    Fehler, schreibt nichts.
- Anhängen ist die einzige Schreiboperation. Ein zweiter Lauf am selben Tag
  schreibt nichts.

---

## Berechnung

- Abschlag: D = (H-Kurs / USDHKD) / (A-Kurs / USDCNY) minus 1
- Änderung je Firma: D heute minus D vor 364 Tagen. Fehlt dieser Tag, den
  letzten verfügbaren davor nehmen, höchstens 28 Tage zurück.
- Anlaufregel: 84 Tage ab dem echten gemeinsamen Börsenstart jedes Paares
  (Spalte Startdatum in pairs_all.csv, gespeichert in config/pair_starts.csv).
  Historie und Live-Lauf benutzen dieselbe Datei.
- Signal: einfacher Durchschnitt über alle Firmen, mindestens 10.
- Zieldatum: Signaltag plus 364 Tage.
- Erst rechnen, dann einstufen, nicht mit gerundeten Werten.
- Gespeichertes Signal ist die Gruppe Erweitert. Eichlers 17 werden
  mitgespeichert.

---

## Die fünf Stufen

Signal in Punkten, Richtung aus Sicht des Yuan:

| Stufe | Bereich | Website-Text |
|---|---|---|
| +2 | über +5 | Much stronger |
| +1 | über +1 bis +5 | Stronger |
| 0 | −1 bis +1 | Neutral |
| −1 | −5 bis unter −1 | Weaker |
| −2 | unter −5 | Much weaker |

Genau auf der Grenze gilt die schwächere Stufe. Die Anzeige ist ein Kompass
(`Kompass_Vorlage.html`).

---

## Was gespeichert wird

Zwei Dateien, beide append-only:

- `data/abschlaege.csv`: Datum, H-Code, Abschlag D.
- `data/signal.csv`: Datum, Abrufzeit, USDCNY, USDHKD, Anzahl Firmen,
  Signal Erweitert (Punkte), Stufe, Signal Eichlers 17 (Punkte), Zieldatum,
  Art (historisch / live), fx_quelle (FRED / Yahoo).

Keine Aktienkurse im Repo.

---

## Spur 2: FX-bereinigtes Signal

Das Erweitert-Signal (Spur 1) misst die Änderung des H/A-Abschlags über 364
Tage. Es enthält jedoch einen Wechselkurseffekt: Bewegt sich USDCNY gegenüber
USDHKD, ändert sich der Abschlag in HKD/CNY-Einheiten, auch wenn kein
Hongkonger oder chinesischer Anleger seine Position verändert hat. Spur 2
neutralisiert diesen Effekt.

**Baustein 1 — FX-Neutralisierung:**

`q = USDCNY / USDHKD`

`D_ber = (1 + D_heute) * q_Vergleichstag / q_heute - 1`

Das bereinigte Signal ist der Mittelwert der bereinigten Änderungen über alle
Erweitert-Firmen. Der FX-Anteil (`anteil_yuan`) ergibt sich als Differenz:
`signal_bereinigt − signal_spur1`.

Invariante: `signal_spur1 + anteil_yuan = signal_bereinigt` (auf 0,002 PP
genau, geprüft bei jedem Historiklauf).

**Prüfung Bausteine 2 und 3:**

Vor der Implementierung wurde untersucht, ob US-Zinsen (DGS2) und PBoC-Fixing
(CNH/CNY-Prämie) über 4-Wochen-Schritte statistisch auf das FX-bereinigte
Signal wirken. Methode: OLS mit Newey-West-Standardfehlern (3 Lags), Aufteilung
in zwei Hälften.

Ergebnis:
- DGS2: Beta = +0,003, t = +0,21 — falsches Vorzeichen, nicht bestanden.
- PBoC: Beta = −0,937, t = −1,06 — Betrag kleiner 2, nicht bestanden.

Beide Kräfte durchgefallen. Spur 2 bleibt bei Baustein 1. Ein Beweis, dass
Zinsen oder PBoC-Fixing nie auf den Abschlag wirken, ist das nicht. Die
vollständigen Ergebnisse stehen in `reports/SPUR2_PRUEFUNG.md`.

**Gespeichert wird:**

`data/signal_bereinigt.csv`: Datum, signal_spur1, anteil_yuan,
signal_bereinigt, Stufe, Zieldatum, Art. Append-only, gleiche Regeln wie
signal.csv. Fehler in Spur 2 blockieren Spur 1 nicht (try/except-Schutz in
01_daily.py).

Für Vergleichsdaten vor 2019 wird `data/fx_historisch.csv` verwendet (FRED
USDCNY und USDHKD vor 2019-01-02). Ab 2019 stammen die Vergleichskurse aus
signal.csv.

**Website:**

Ein Knopf "Adjusted" blendet das bereinigte Signal als zweite Linie (Farbe
#4DB397, linke Achse) ein und aus. Er ist unabhängig von den Zeitraum-Knöpfen.
Der Tooltip zeigt signal_bereinigt und anteil_yuan.

---

## Historische Daten

- Signale ab 1. Januar 2019, berechnet aus den Eichler-Test-Rohdaten auf
  dem Mac (`data/raw/`, nur lesen). Art: `historisch`.
- Für den Vorjahresvergleich werden Abschläge ab Dezember 2017 gebraucht.
- Wechselkurse für die Vergangenheit:
  - FRED `DEXCHUS` (CNY je USD) und `DEXHKUS` (HKD je USD). Kein Kehrwert
    nötig. FRED erscheint montags für die Vorwoche.
  - 28. bis 30. Dezember 2026: FRED fehlt noch, Yahoo verwendet (Korrekturen
    in CNY_CORRECTIONS hinterlegt). 31. Dezember: ebenfalls FRED-Lücke.
  - `cny.csv` aus CPR_SIGNAL nicht verwenden (Datumsfehler bis Ende 2025,
    Wertefehler Winter 2023/24).
- Fehlende Tage: 24. und 31. Dezember sind HK-Halbtage (Half Day Trading).
  Yahoo liefert für diese Tage meistens keine Schlusskurse. Deshalb fehlen
  sie in `abschlaege.csv`. Das ist korrektes Verhalten, kein Datenfehler.
- Kontrolle: An jedem Mittwoch, an dem der aktuelle Kurs UND der
  Vergleichskurs vom Vorjahr vom Mittwoch selbst stammen, muss das
  Tagessignal mit `signal_wochen.csv` übereinstimmen. Je Firma prüfen,
  nicht nur den Durchschnitt. Ergebnis in `data/mittwoch_kontrolle.csv`
  speichern. Abweichungen melden, nicht wegrechnen. Vorhandene Abweichungen
  kommen von Firmen, bei denen das Wochensystem einen Ersatztag verwendet
  hat (kein exakter Mittwoch in `signal_wochen.csv`). Sie sind kein
  FX-Fehler und kein Rechenfehler.

---

## Website

Englisch, GitHub Pages, Farben und Schrift wie der Eichler-Test.

Oben: Kompass (`Kompass_Vorlage.html`). Letzte Zeile aus `signal.csv`
wird automatisch eingesetzt.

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

Die vollständige Reihenfolge steht in `BAUAUFTRAG_CNY-Prediction.md`,
Abschnitt D. Kurzfassung:

1. Probelauf in GitHub Actions (dry_run, alle Paare, zweimal).
2. Rohdaten-Backup in privatem Repo `Eichler-Rohdaten`.
3. Historische Daten 2019 bis 2026, Mittwoch-Kontrolle.
4. Täglicher Lauf und Workflow.
5. Website.
6. Gesamttest als dry_run.
7. Anleitung für cron-job.org.

Nach Schritt 1 berichten und anhalten.

---

## Offene Punkte

- Yahoo-Throttling: Klappt der Abruf von über 400 Tickern in GitHub Actions
  ohne Abbruch oder Rate-Limit? Unklar bis zum Probelauf.
- Keine Antwort oder 429 von Yahoo: mehrere Versuche mit Pause, danach
  Fehler-Abbruch (Lauf endet rot, schreibt nichts).
- Erster Live-Tag im Graph: Der Umschaltpunkt von der schmaleren historischen
  zur kräftigeren Live-Linie muss eindeutig in den Daten markiert sein.
  Art = `live` in signal.csv reicht dafür.
