# Datenverarbeitung (Schweiz)

**Letzte Aktualisierung:** 29. Dezember 2026
**Version:** 0.5.1
**Geltungsbereich:** Alle Dienste von Dunimd für Nutzerinnen und Nutzer in der Schweiz
**Sprachfassung:** Diese deutsche Fassung ist für die schweizerische Rechtsmaterie massgebend. Bei Abweichungen zu Übersetzungen geht die deutsche Fassung vor. Zwingendes schweizerisches Recht bleibt vorbehalten.

> **Dokumente für die Schweiz:**
> [Datenschutzerklärung](PRIVACY.md) · [Nutzungsbedingungen](TERMS.md) · [Nutzervereinbarung](USER_AGREEMENT.md) · [Minderjährigenschutz](MINORS_PRIVACY.md) · [Inhaltsrichtlinien](CONTENT_GUIDELINES.md) · [Datenverarbeitung](DATA_PROCESSING.md)

---

## Inhaltsverzeichnis

1. [Geltungsbereich, Rollen und Verhältnis zur Datenschutzerklärung](#1-geltungsbereich-rollen-und-verhältnis-zur-datenschutzerklärung)
2. [Architektur und Datenflüsse](#2-architektur-und-datenflüsse)
3. [Datenkategorien und Zwecke](#3-datenkategorien-und-zwecke)
4. [Verarbeitung je Dienst](#4-verarbeitung-je-dienst)
5. [Telemetrie, Diagnose und Einwilligung](#5-telemetrie-diagnose-und-einwilligung)
6. [Auftragsverarbeiter und Dritte](#6-auftragsverarbeiter-und-dritte)
7. [Bekanntgabe ins Ausland](#7-bekanntgabe-ins-ausland)
8. [Sicherheitsmassnahmen](#8-sicherheitsmassnahmen)
9. [Aufbewahrung und Löschung](#9-aufbewahrung-und-löschung)
10. [Betroffenenanfragen](#10-betroffenenanfragen)
11. [Änderungen und Kontakt](#11-änderungen-und-kontakt)

---

## 1. Geltungsbereich, Rollen und Verhältnis zur Datenschutzerklärung

1.1 Dieses Dokument beschreibt technisch, **wie** Dunimd Personendaten im Rahmen der Dienste bearbeitet. Es ergänzt die [Datenschutzerklärung](PRIVACY.md), die die **Rechte und Zwecke** erläutert.

1.2 **Rollen.** Bei kontobasierten und gehosteten Diensten handelt Dunimd als **Verantwortliche Stelle** nach revDSG. Bei Unternehmenskunden kann Dunimd als **Auftragsverarbeiterin** tätig sein; dann gilt ein gesonderter **Auftragsverarbeitungsvertrag (AVV/DPA)**.

1.3 **Local-First.** Bei Encre Agent werden Daten grundsätzlich **auf dem Gerät** bearbeitet. Dunimd erhält keine Prompts, Antworten oder Chatverläufe, es sei denn, Sie aktivieren eine Cloud-Funktion oder konfigurieren einen Drittanbieter.

1.4 Rechtsgrundlagen sind das **revDSG** und die **DSV** (in Kraft seit 1. September 2023).

## 2. Architektur und Datenflüsse

| Modus | Datenfluss | Empfänger |
|---|---|---|
| **Lokaler Modus** | Verarbeitung ausschliesslich auf dem Gerät | keine Übermittlung an Dunimd |
| **Cloud-Funktionen** | Nutzer aktiviert Funktion ausdrücklich | Dunimd (Verantwortliche) |
| **Nutzerkonfigurierte Anbieter** | Übermittlung direkt vom Gerät | gewählter Drittanbieter |
| **Gehostete Inferenz (PiscesLx)** | Anfrage an Dunimd | Dunimd; Metadaten only |
| **Telemetrie** | nur mit Einwilligung | Dunimd |

2.2 **Transport** erfolgt über **TLS 1.2 oder höher**. **API-Schlüssel** werden im Ruhezustand mit **AES-256-GCM** verschlüsselt.

## 3. Datenkategorien und Zwecke

| Datenkategorie | Beispiele | Zweck | Rechtsgrundlage |
|---|---|---|---|
| Lokale Daten | Agentendefinitionen, Prompts, Antworten, Verlauf, Gedächtnis, Einstellungen | Bereitstellung | Vertragserfüllung (lokal) |
| Konto- und Abrechnungsdaten | E-Mail, Konto-ID, Rechnungsdaten | Vertrag, Abrechnung | Vertragserfüllung, gesetzliche Pflicht |
| Support-Daten | Anfrage, Anhänge | Support | Vertrag / berechtigtes Interesse |
| Telemetrie | technische Nutzungs- und Absturzdaten | Verbesserung, Stabilität | Einwilligung |
| Inferenz-Metadaten | Zeitstempel, Modell-ID, Token, Latenz, Fehlercode | Abrechnung, Sicherheit | Vertragserfüllung |
| Sicherheitsdaten | Audit-Protokolle, Zugriffsprotokolle | Sicherheit | berechtigtes Interesse, gesetzliche Pflicht |

3.2 **Keine besonderen Personendaten** im gewöhnlichen Betrieb. **Kein Verkauf** von Personendaten. **Kein Training** von Modellen mit Nutzerinhalten ohne gesonderte ausdrückliche Einwilligung.

## 4. Verarbeitung je Dienst

| Dienst | Verarbeitung | Besonderheiten |
|---|---|---|
| **Encre Agent** | local-first; 28 Chat-Plattform-Integrationen, 53 LLM-Anbieter, 256 Plugin-Pakete | Daten bleiben auf dem Gerät; Cloud optional |
| **PiscesLx** | LLM-Hosting, Fine-Tuning, gehostete Inferenz | Metadaten only; keine Speicherung von Prompts/Antworten standardmässig |
| **Dunimd Enterprise** | Unternehmensfunktionen, Verwaltung | AVV/DPA möglich |
| **StadionOS** | Betriebssystemprojekt | separate Lizenz; lokale Verarbeitung |
| **Dunimd Cloud** | gehostete Dienste | Verantwortliche Stelle; TLS, AES-256-GCM |
| **Dunimd Studio** | Werkzeuge für Erstellung und Verwaltung | kontobasiert |
| **Dunimd Support** | Support-Anfragen | Verarbeitung zur Bearbeitung |

## 5. Telemetrie, Diagnose und Einwilligung

5.1 **Telemetrie ist standardmässig ausgeschaltet** und wird nur mit **ausdrücklicher Einwilligung** erhoben. Sie können die Einwilligung jederzeit mit Wirkung für die Zukunft widerrufen.

5.2 **Keine Erhebung** von **Tastatureingaben**, **Bildschirmaufnahmen**, **Zwischenablageinhalten** oder **vollständigen Chatverläufen**.

5.3 Telemetriedaten dienen ausschliesslich der **Stabilität, Fehleranalyse und Verbesserung** der Dienste und werden nicht für Werbung genutzt.

## 6. Auftragsverarbeiter und Dritte

6.1 **Kategorien von Auftragsverarbeitern:** Hosting, Abrechnung, Support, Sicherheit und Kommunikation. Sie werden sorgfältig ausgewählt, sind vertraulich und handeln nur nach Weisung.

6.2 **Nutzerkonfigurierte Anbieter** erhalten Inhalte **direkt vom Gerät**; Dunimd ist nicht Vermittler.

6.3 **Unternehmenskunden** können einen **AVV/DPA** abschliessen.

6.4 Eine **Liste der Auftragsverarbeiter** stellen wir auf Anfrage unter dunimd@outlook.com bereit.

## 7. Bekanntgabe ins Ausland

7.1 Im **lokalen Modus** findet keine Übermittlung statt.

7.2 Bei **nutzerkonfigurierten Anbietern** erfolgt die Übermittlung direkt vom Gerät.

7.3 Eigene Übermittlungen stützen wir auf einen **Angemessenheitsbeschluss des Bundesrates** (Anhang 1 DSV), auf **anerkannte Standardvertragsklauseln (SCC)** oder auf anerkannte Ausnahmen.

## 8. Sicherheitsmassnahmen

8.1 **Transport:** TLS 1.2 oder höher. **Speicherung:** AES-256-GCM für API-Schlüssel im Ruhezustand.

8.2 **Zugriff:** Least-Privilege-Prinzip, rollenbasierte Rechte, **Audit-Protokollierung**.

8.3 **Organisation:** regelmässige Überprüfungen, Schulungen und Vorfallsmanagement.

8.4 **Meldung von Verletzungen.** Verletzungen mit **hohem Risiko** melden wir dem **EDÖB so rasch wie möglich** und informieren betroffene Personen, soweit erforderlich.

8.5 **Sicherheitslücken:** [docs/SECURITY.md](../../../SECURITY.md).

## 9. Aufbewahrung und Löschung

| Datenkategorie | Aufbewahrung | Löschung |
|---|---|---|
| Lokale Daten | bis zur Löschung durch Sie | durch Sie auf dem Gerät |
| Kontodaten | Vertragsdauer | nach gesetzlichen Pflichten |
| Abrechnungsdaten | gesetzliche Aufbewahrungspflicht (OR) | nach Frist |
| Support-Daten | bis zur Erledigung | angemessen begrenzt |
| Telemetrie | zweckgebunden | nach Zweckentfall |
| Inferenz-Metadaten | 90 Tage | nach Ablauf |

9.2 **Backups** werden innerhalb eines definierten Zyklus überschrieben und nicht aktiv genutzt.

## 10. Betroffenenanfragen

10.1 Rechte und Verfahren sind in der [Datenschutzerklärung](PRIVACY.md) beschrieben (Auskunft, Berichtigung, Löschung, Einschränkung, Widerspruch, Datenübertragbarkeit, Widerruf).

10.2 **Anfragen** richten Sie an **dunimd@outlook.com** (Betreff „Privacy"). Wir antworten grundsätzlich innerhalb von **30 Tagen**.

10.3 **Beschwerde** beim **EDÖB** ist möglich.

## 11. Änderungen und Kontakt

11.1 Wesentliche Änderungen kündigen wir **mindestens 30 Tage** vorher an; zwingende Rechte bleiben unberührt.

11.2 **Kontakt:** dunimd@outlook.com · https://dunimd.com.

---

*Dieses Dokument ist Teil der Dunimd-Dokumente für die Schweiz und ist zusammen mit der [Datenschutzerklärung](PRIVACY.md) und den [Nutzungsbedingungen](TERMS.md) zu lesen. Es stellt keine Rechtsberatung dar. Zwingendes schweizerisches Recht geht vor.*
