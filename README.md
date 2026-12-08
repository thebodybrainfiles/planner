# thebodybrainfiles – automatische planner

- `posts/` – de afbeeldingen (JPEG) en reels (MP4) per week en dag.
- `schedule.json` – welke post, wanneer (UTC), welke bestanden en welke tekst.
- Bij elke wijziging in `schedule.json` zet GitHub de nieuwe posts klaar in Buffer.
- `planned.json` – wat al in Buffer staat (wordt automatisch bijgehouden).
- `status.json` – welke posts online staan of mislukt zijn (elke 3 uur bijgewerkt uit Buffer).
