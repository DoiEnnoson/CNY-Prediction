# Bauauftrag CNY-Prediction

Stand: 1. Januar 2027. Das Konzept V2 ist freigegeben, mit den Änderungen unten. Bei Widerspruch gilt dieser Auftrag.

**Arbeitsort ist nur https://github.com/DoiEnnoson/CNY-Prediction.** Eichler-Test und CPR_SIGNAL bleiben unverändert. Ziel: morgen, am 2. Januar, fertig samt Workflow. Erster Live-Lauf ist Montag, der 4. Januar.

## A. Änderungen am Konzept

**1. Handelstag.** Ein Tag zählt nur, wenn alle vier Daten für genau diesen Tag da sind: Hongkong, Festland, CNY, HKD. Fehlt eines, gibt es keine Zeile. Das gilt live und historisch.

**2. Fünf Stufen statt sieben.**

| Stufe | Signal in Punkten |
|---|---|
| +2 | über +5 |
| +1 | über +1 bis +5 |
| 0 | -1 bis +1 |
| -1 | -5 bis unter -1 |
| -2 | unter -5 |

Erst rechnen, dann einstufen, nicht mit gerundeten Werten.

**3. Anzeige ist ein Tacho.** `Tacho_Vorlage.html` ist die verbindliche Vorlage. Sie enthält die neuen Grenzen. Nur die Beispielwerte durch die letzte Zeile aus `signal.csv` ersetzen und den Testparameter `?s=` entfernen. Die Beschriftungen ändert Hado selbst.

**4. 80-Prozent-Regel.** Eine Ausnahme für den ersten Tag ist nicht nötig. Die Historie wird zuerst gebaut, damit gibt es immer einen vorigen Handelstag. Verglichen wird mit der Zahl gültiger Paare an diesem Tag.

**5. 30-Prozent-Regel genau:** (1+D) heute geteilt durch (1+D) beim letzten gespeicherten Wert liegt über 1,3 oder unter 1/1,3. Dann auslassen und melden.

**6. Wechselkurse.**
- Live: Yahoo `USDCNY=X` und `USDHKD=X`, zum Abrufzeitpunkt. Der Zeitstempel muss vom selben Tag sein.
- Historisch: FRED `DEXCHUS` und `DEXHKUS`. Beide geben Einheiten je US-Dollar an, kein Kehrwert nötig. FRED erscheint montags für die Vorwoche.
- 28. bis 31. Dezember 2026: FRED fehlt noch, hier Yahoo nehmen.
- Neue Spalte `fx_quelle` in `signal.csv`: `FRED` oder `Yahoo`.

**7. Feiertag oder Fehler?**
- Yahoo antwortet, aber alle Aktien einer Börse enden an einem früheren Tag: Feiertag. Lauf endet grün, schreibt nichts.
- Keine Antwort oder weniger als 80 Prozent: Fehler. Lauf endet rot, schreibt nichts.

**8. Mittwoch-Kontrolle** als Datei, wie von dir vorgeschlagen.

## B. Rohdaten sichern

Neues **privates** Repo `Eichler-Rohdaten` anlegen. Hinein kommen `data/raw/` und `config/cache/` aus Eichler-Test und eine kurze README, was das ist und wie es wieder eingespielt wird. Nach dem Anlegen prüfen, dass es wirklich privat ist, erst dann hochladen. Vorher die Dateigrößen prüfen, GitHub lehnt Dateien über 100 MB ab. Zugangsschlüssel und das PDF von Eichler bleiben draußen. Danach das Repo in einen leeren Ordner klonen und Dateizahl und Prüfsummen vergleichen.

## C. Workflow

- Nur `workflow_dispatch`, **kein** `schedule`. Gestartet wird über cron-job.org wie bei CPR_SIGNAL.
- Zwei Startzeiten: **20:03 und 22:03 Uhr, Zeitzone Asia/Shanghai**, Montag bis Freitag. Der zweite Start fängt einen Fehlschlag ab. Ist der Tag schon gespeichert, tut er nichts.
- Option `dry_run`: alles holen und rechnen, nichts schreiben.
- Zwei Läufe dürfen nicht gleichzeitig laufen (`concurrency`).
- Derselbe Workflow veröffentlicht auch die Website (`actions/deploy-pages`). Ein Push durch den Workflow selbst löst bei GitHub Pages sonst keinen neuen Aufbau aus.
- Schlägt ein Lauf fehl, muss er rot sein. Kein `continue-on-error`.
- Keine Aktienkurse in Repo, Protokollen oder Artefakten. Das Repo ist öffentlich.

## D. Reihenfolge

1. **Probelauf in GitHub Actions:** alle Paare, letzter Handelstag, `dry_run`. Zweimal im Abstand von mindestens einer Stunde. Davon hängt alles ab. Scheitert er: anhalten und melden.
2. Rohdaten sichern (B).
3. Historie ab 1. Januar 2019 bis 31. Dezember 2026, Mittwoch-Kontrolle. Hochladen und **kurz berichten**, dann ohne Warten weiter.
4. Täglicher Lauf und Workflow.
5. Website: Tacho, darunter der Graph aus dem Konzept. Im Browser prüfen bei 390, 820 und 1280 Pixel Breite, auch den Knopf „ab 2020“.
6. Gesamter Workflow einmal als `dry_run`. Dazu lokal prüfen: Ein zweiter Lauf am selben Tag schreibt nichts, ein Feiertag schreibt nichts, unter 80 Prozent bricht ab.
7. Hado eine kurze Anleitung für cron-job.org geben: Adresse, Inhalt, Zeiten, und welche Rechte der Schlüssel braucht. Den Schlüssel trägt Hado selbst ein, er gehört nicht in den Chat.

`KONZEPT_V2.md` an A anpassen. Danach berichten und **anhalten**: Was läuft, was wurde geprüft, was ist offen. Keine Trefferquoten berechnen.
