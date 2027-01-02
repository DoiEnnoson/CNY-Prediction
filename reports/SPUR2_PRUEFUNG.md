# Spur 2 Prüfung: Baustein 2 (DGS2) und Baustein 3 (PBoC)

Stand: 2027-01-02  |  Datenbasis: 2015-01-01 bis 2026-12-31  |  Schritte: 4 Wochen, ohne Überlappung  |  Newey-West SE: 3 Lags

Gesamtschritte: 153

---

## Baustein 2: DGS2

**Ergebnis: NICHT BESTANDEN**

Messgröße: FRED DGS2 (2-Jahres-US-Staatsanleihe), letzter Wert vor dem Signaltag.
Erwartetes Vorzeichen: negativ (Zinsen hoch → D sinkt).

| | Solo (n=153) | Gemeinsam (n=150) |
|---|---|---|
| Beiwert (beta) | -0.0068 | -0.0082 |
| t-Wert | -0.42 | -0.48 |
| Vorzeichen korrekt | ✓ | ✓ |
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

| | Solo (n=150) | Gemeinsam (n=150) |
|---|---|---|
| Beiwert (beta) | -0.5527 | -0.4830 |
| t-Wert | -0.45 | -0.38 |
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
