# Gemeinsame Erstprüfung

## Lokal

- 31 deterministische Tests erfolgreich: Parser und Datenpfade, führende Nullen,
  Quellentrennung und konkrete Topics, gleicher Code bei gleichem Sekundenwert,
  Entprellung, retriggerbarer Impuls, Timer-Abbau, echte Administratorabfrage,
  Speicherfehler-Rollback, Rasterbildprüfung und Inhalts-Dubletten.
- Python-Kompilation, JSON-Validierung und JavaScript-Syntaxprüfung erfolgreich.
- Unit-Tests ersetzen HA-Schnittstellen. Sie ersetzen keinen nativen HA-Test.

## Native HA-Erstprüfung

- Ziel ausschließlich das ausdrücklich freigegebene private HA-System, Core 2026.12.3.
- Vorher abgeschlossene Konfigurations-/SSL-Sicherung, ohne Datenbank und Apps.
- Bestehende MQTT-Anmeldung und existierende Melder unverändert.
- Version 0.1.0 wurde als Integration erkannt, deutscher Konfigurationsdialog
  korrekt geladen. Zwei isolierte Testquellen ließen sich nativ anlegen.
- Der erste API-Aufruf deckte einen Fehler auf: ActiveConnection hat keine
  Methode require_admin. In 0.1.1 wird der angemeldete Benutzer ausdrücklich
  auf is_admin geprüft; nicht administrative und fehlende Benutzer werden vor
  Zugriff auf Integrationsdaten abgewiesen. Regressionstests ergänzt.
- MQTT-Empfang ist ausdrücklich als HA-Eventloop-Callback markiert; keine
  Zustandsänderung aus einem Executor-Thread. Regressionstest ergänzt.
- Ein vorheriger Programmordner lag beim ersten Update noch im HA-Suchpfad und
  wurde mit identischem Manifest-Domainnamen zusätzlich erkannt. Alle Sicherungen
  werden jetzt außerhalb von custom_components aufbewahrt. Kein anderer
  Integrationsordner wurde ersetzt. Der Importpfad wird nach Neustart erneut geprüft.
- Version 0.1.1 lud beide Quellen und das Administrator-Panel erfolgreich.
- Native Galerie: Upload gespeichert, identischer zweiter Upload erkannt,
  Bildvorschau und Zuordnung sichtbar, verwendetes Bild nicht löschbar.
- Zwei native Geräte mit identischem Code, aber unterschiedlichen Quellen und
  JSON-Pfaden angelegt; je drei Entitäten vorhanden.
- Native Recorder-Prüfung bestätigte einen Impuls von 0,501 Sekunden und ein
  separates Tastendruck-Ereignis. Gleicher Code mit identischem Senderzeitstempel
  löste bei einer neuen MQTT-Meldung erneut aus. Andere Quelle blieb getrennt.
- Das Überschreiben des Bild-Konfigurationscallbacks hatte dessen Eventloop-Marker
  verloren. HA wies den fremden Thread ab. 0.1.2 markiert auch den überschriebenen
  Callback ausdrücklich und verwendet die aktuelle, konfigurationseintragsbezogene
  Geräteabfrage. Beide Fälle sind lokal getestet.
- Native Abschlussprüfung 0.1.2: beide Quellen geladen, Geräte und Bildzuordnung
  über Core-Neustart erhalten, beide UUIDs und sechs Entitäts-IDs unverändert.
- Retained-Prüfung: genau eine gespeicherte Testmeldung beim Wiederverbinden
  ignoriert, kein neuer RF-Impuls; Ereigniszeitpunkte blieben beim vorherigen
  Tastendruck. Beide Impulszustände nach Start aus.
- Derselbe Bildinhalt ließ sich ohne zweite Datei beiden Geräten zuordnen.
  Native Bildentität aktualisierte ihren Zeitstempel. Nach der Korrektur keine
  RF-Fehler oder RF-Warnungen im verfügbaren Systemprotokoll.
- Erneute native MQTT-Prüfung auf 0.1.2: Quelle A 0,501100 s und Quelle B
  0,501162 s zwischen Ein und Aus. Beide Quellen verwenden denselben Code;
  Quelle B wurde zusätzlich mit anderem JSON-Datenpfad geprüft.
- Testgeräte mit allen sechs Registry-Einträgen, Testbild und eigenes retained
  Testpaket anschließend entfernt. Keine bestehenden Statistikdaten bereinigt.
- Zwei reale, vom Nutzer genannte Tasmota-Topics zum gemeinsamen Anlernen
  vorbereitet. Weitere Quellen über den Quellen-Dialog möglich.
- Vorhandener MQTT-Konfigurationseintrag: ID, Änderungszeit und Optionen vor/nach
  der Arbeit identisch. Keine Broker-/Geräteanmeldung geändert.

Der anschließende gemeinsame Praxistest wurde vom Nutzer als erfolgreich bestätigt:
Sonoff RF Bridge 433 mit Tasmota-Firmware. Auf produktiven Bridge-Topics wird
ausschließlich abonniert, niemals publiziert. Die unten aufgeführten genauen
Timer-Messungen stammen aus isolierten synthetischen MQTT-Tests.

Keine eigenen Hardware-Schaltbefehle oder RF-Aussendungen. Testmeldungen nur
auf neuen isolierten MQTT-Topics. Private Topics, Codes, Bilder und Messdaten
gehören nicht in öffentliche Testberichte.

## Bewegungserkennung 0.1.3

- 35 lokale Tests erfolgreich; hinzugekommen sind unabhängige Bewegungs- und
  Impulstimer, Verlängerung auch bei entprellten Paketen, einstellbare Dauer,
  Geräteklasse motion sowie die ausdrückliche Aktivierung pro Gerät.
- Standard: 10 Sekunden nach letzter passender Funkmeldung bis frei. Der kurze
  Impuls und das Ereignis bleiben erhalten und besitzen eigene eindeutige IDs.
- Bestehende Geräte werden nicht automatisch durch ein Datenformat-Upgrade
  umgedeutet; Bewegung wird ausdrücklich über die Geräteoption aktiviert.
- YAML-/Broker-Einstellungen und vorhandene Geräte-IDs werden nicht migriert.
- Die vom Nutzer gezeigte Oberfläche funktionierte laut Rückmeldung bereits;
  eine Änderung an der Verbindungs-/Wiederverbindungslogik ist nicht enthalten.
- Native Bewegungsprüfung auf Core 2026.12.3 erfolgreich: Zwischenzustand
  Impuls aus / Bewegung an bestätigt. Nach zwei Meldungen im Abstand von
  2,361 s blieb Bewegung durchgehend 12,362 s an und endete 10,001 s nach
  der zweiten Meldung. Die beiden kurzen Impulse blieben bei etwa 0,501 s.
- Bewegungsentitäten mit device_class motion nativ angelegt und bei den beiden
  vorhandenen Meldern mit jeweils 10 Sekunden aktiviert. Die bisherigen sechs
  Entitäts-IDs und alle vorhandenen Gerätefelder/Bildzuordnungen blieben erhalten.
- Temporäres Testgerät mit vier Entitäten und eigene MQTT-Testquelle anschließend
  bereinigt; keine Publikation auf produktiven RF-Topics.
- Keine RF-Fehler/Warnungen im verfügbaren Systemprotokoll nach Abschluss.
