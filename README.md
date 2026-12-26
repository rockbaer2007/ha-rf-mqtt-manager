# UGSo RF MQTT Manager

Lokale Home-Assistant-Integration zum Anlernen von Funkcodes aus mehreren MQTT-Quellen.
Stand 0.1.3, für HA 2026.12 oder neuer; keine Sendefunktion.

- Je Quelle frei einstellbares MQTT-Topic, Code-Datenpfad und optionaler Zeitpfad.
- Beispiel: `tele/TasmotaBridge_433_2/RESULT`, `RfReceived.Data`, `Time`.
- Weitere Quellen über **Quelle hinzufügen**, nicht durch Kopieren einer Integration.
  Technisch erhält jede Quelle einen eigenen nativen HA-Konfigurationseintrag.
- Eigenes Administrator-Panel **RF MQTT Manager** in der Seitenleiste.
- Anlernen für 60 Sekunden; höchstens 100 temporäre Empfangseinträge im Speicher.
- Gerätezuteilung nach Quelle, konkretem Topic und Code. Mehrere Codes können
  denselben Taster auslösen. Keine automatische Übernahme unbekannter Codes.
- Pro Gerät drei native Entitäten: Impuls-Binärsensor, Tastendruck-Ereignis und Bild.
- Standardimpuls 0,5 Sekunden, nach jedem passenden Paket neu gestartet.
- Optionale Bewegungserkennung pro Gerät: eigener Binärsensor mit Geräteklasse
  `motion`. Standardmäßig 10 Sekunden bis frei nach der letzten Funkmeldung,
  einstellbar von 0,5 bis 3600 Sekunden. Jede passende Meldung verlängert die Zeit,
  auch wenn die Ereignis-Entprellung sie zusammenfasst. Der kurze Impuls und das
  Tastendruck-Ereignis bleiben unabhängig. Unter **Gerät → Bearbeiten** aktivieren.
- Standardentprellung 0,15 Sekunden Funkruhe für separate Ereignisse; 0 für jedes Paket.
- Gleicher Code mit gleichem Sekunden-Zeitstempel bleibt ein gültiger Empfang.
  Die Empfangszeit und Entprellung entscheiden, nicht ein Vergleich des Senderdatums.
- Retained-Meldungen lösen keine Entitäten aus. Startzustand des Impulses ist aus.
- Zentrale Vorschaugalerie: PNG/JPEG/WebP bis 2 MB, Inhalts-Hash gegen Dubletten,
  wiederverwendbare Zuordnung und Löschsperre für verwendete Bilder.
- Bilder sind über native HA-Bildentitäten verfügbar; kein öffentliches Upload-Verzeichnis.
- UUID-basierte IDs bleiben bei Bearbeitung erhalten. Keine Änderung vorhandener
  MQTT-Entitäten oder Automationen. Bestehende Automationen separat umstellen,
  falls später ausdrücklich gewünscht.

## Installation

Vorher HA sichern. `custom_components/ugso_rf_manager` nach
`/config/custom_components/ugso_rf_manager` kopieren. Core einmal neu starten.
Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach
**UGSo RF MQTT Manager** suchen und erste MQTT-Quelle anlegen. Die bestehende
MQTT-Integration und ihre Anmeldung werden genutzt; kein weiterer Broker nötig.
Weitere Quellen und Geräte im Seitenleisten-Panel anlegen.

Zur gemeinsamen Prüfung zunächst einen neuen, isolierten Test-Topic verwenden.
Danach Anlernen auf einer vorhandenen Bridge starten und einen Sender betätigen.
Es wird nichts an die Bridge oder angeschlossene Geräte gesendet.

## Grenzen

Diese Version behandelt Codes als Taster und optional als Bewegung. Zustandsbehaftete Fensterkontakte,
Sabotagezustände, RF-Protokolldekodierung und RF-Senden sind nicht enthalten.
Bei Paketverlust kann kein Tastendruck erfunden werden. Identische Bilder werden
bytegenau erkannt; anders komprimierte oder zugeschnittene Bilder können verschieden sein.
Maximal 20 Quellen, 256 Geräte, 30 Bilder / ca. 12 MB Bilddaten.
Galerie und Geräte werden über HA Store gesichert und sind Teil einer Konfigurationssicherung.
Keine eigenen Anmeldedaten, externen Bildabrufe oder Drittanbieter-Skripte.

## Entwicklung

`python -m unittest discover -s tests -v`

Deterministische Tests für Parser, Quellentrennung, Entprellung, Timer und Bilder.
HA-Schnittstellen sind in Unit-Tests ersetzt; echte API-/Frontend-Prüfung erfolgt
zusätzlich auf dem ausdrücklich freigegebenen HA-Testziel.
