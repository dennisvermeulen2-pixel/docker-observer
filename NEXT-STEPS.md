# Fase C/D — Optimus integratie (volgende sessie)

Status: observer draait, SKILL.md geschreven, NIET-actief tot:

1. Edit /docker/openclaw-tzrl/docker-compose.yml:
   Add onder openclaw service environment:
     OBSERVER_TOKEN: ${OBSERVER_TOKEN}
   (var vult vanuit eventueel .env of expliciete export)

2. cd /docker/openclaw-tzrl && docker compose up -d openclaw
   → ~30s openclaw downtime
   → Optimus herlaadt SOUL + skills automatisch

3. Verifieer:
   docker exec openclaw-tzrl-openclaw-1 env | grep OBSERVER_TOKEN | sed 's/=.*/=<REDACTED>/'
   docker exec openclaw-tzrl-openclaw-1 openclaw agent --agent main \
     --message "Welke containers draaien op de server? Gebruik docker-observer." \
     --json --timeout 30

4. Verwacht: Optimus geeft container lijst met status, gebruikt
   curl + jq via $OBSERVER_TOKEN.

5. Bij issues: docker logs openclaw-tzrl-openclaw-1 --tail 50

Geen verdere actie nodig observer-kant.
