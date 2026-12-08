# thebodybrainfiles – automatische planner

- `posts/` – de afbeeldingen (JPEG) en reels (MP4) per week en dag.
- `schedule.json` – welke post, wanneer (UTC), welke bestanden en welke tekst.
- Bij elke wijziging in `schedule.json` zet GitHub de nieuwe posts klaar in Buffer.
- `planned.json` – wat al in Buffer staat (wordt automatisch bijgehouden).
- `index.html` – de live maandplanner (GitHub Pages). Leest bij elk bezoek `schedule.json`, `planned.json` en `status.json`.
- `status.json` – welke posts online staan of mislukt zijn (elke 3 uur bijgewerkt uit Buffer).
- `thumbs/` – kleine voorbeeldplaatjes per post (worden automatisch gemaakt).
