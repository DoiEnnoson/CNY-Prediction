# Spur 2 Prüfung: Baustein 2 (DGS2) und Baustein 3 (PBoC)

Stand: 2027-01-02  |  Datenbasis: 2015-01-01 bis 2026-12-31  |  Feste 28-Tage-Schritte  |  Newey-West SE: 3 Lags

Gesamtschritte (feste 28-Tage-Schritte, kanonische Mittwoche): 146

**Methodik:** Jeder Wochenwert wird seinem kanonischen Mittwoch (Mittwoch der ISO-Kalenderwoche) zugeordnet. Schritte sind feste 28-Tage-Intervalle auf dem Kalender. Fehlt ein Mittwoch, entfällt der Schritt.

**Früherer Lauf (positionale Schritte, Läufe mit Ersatztagen):** DGS2 beta=−0.007, t=−0.42; PBoC beta=−0.553, t=−0.45; beide nicht bestanden.

---

## Baustein 2: DGS2

**Ergebnis: NICHT BESTANDEN**

Messgröße: FRED DGS2 (2-Jahres-US-Staatsanleihe), letzter Wert vor dem Signaltag.
Erwartetes Vorzeichen: negativ (Zinsen hoch → D sinkt).

| | Solo (n=146) | Gemeinsam (n=135) |
|---|---|---|
| Beiwert (beta) | 0.0030 | 0.0013 |
| t-Wert | 0.21 | 0.09 |
| Vorzeichen korrekt | ✗ | ✗ |
| |t| >= 2 | ✗ | ✗ |

**Halbzeit-Robustheit:**

| Zeitraum | Vorzeichen | Korrekt |
|---|---|---|
| 2015–2020 | + | ✗ |
| 2021–2026 | - | ✓ |

**Kriterium 3 (beide Hälften):** ✗

---

## Baustein 3: PBoC

**Ergebnis: NICHT BESTANDEN**

Messgröße: Lücke = ln(USDCNY Vortag) − ln(CPR), CPR aus CPR_SIGNAL/data/cpr.csv.
Hinweis: Näherung, lässt Währungskorb außer Acht.
Erwartetes Vorzeichen: negativ (CPR stärker → D sinkt).

| | Solo (n=135) | Gemeinsam (n=135) |
|---|---|---|
| Beiwert (beta) | -0.9365 | -0.9422 |
| t-Wert | -1.06 | -1.04 |
| Vorzeichen korrekt | ✓ | ✓ |
| |t| >= 2 | ✗ | ✗ |

**Halbzeit-Robustheit:**

| Zeitraum | Vorzeichen | Korrekt |
|---|---|---|
| 2015–2020 | + | ✗ |
| 2021–2026 | - | ✓ |

**Kriterium 3 (beide Hälften):** ✗

---

## Schlussfolgerung

**Nicht bestanden:** DGS2, PBoC — wird weggelassen.

Kein Baustein besteht. Spur 2 = reine FX-Bereinigung (Baustein 1).

Dieses Ergebnis steht fest und wird nicht durch andere Laufzeiten, Zeiträume oder Messgrößen ergänzt oder korrigiert.

**Hinweis zur Reichweite:** Durchgefallen ist der Zusammenhang über vier Wochen mit dieser Messgröße in diesem Zeitraum. Das ist kein Beweis, dass US-Zinsen oder PBoC-Fixing nie auf den Abschlag wirken. Es bedeutet, dass dieser Effekt mit der gewählten Messgröße und diesem Zeitfenster nicht nachweisbar ist.
