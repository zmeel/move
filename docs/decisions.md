# Beslissingen

Kleine ontwerpkeuzes die niet in `SPEC.md` staan, met de reden erbij.

| Datum | Beslissing | Reden |
|---|---|---|
| 2026-12-05 | `scripts/explore_api.py` gebruikt alleen de standaardbibliotheek (urllib), niet httpx. | De gebruiker kan het script direct draaien, zonder installatie of Docker. Het is een eenmalig verkenningsscript. De app zelf gebruikt httpx. |
| 2026-12-05 | GPX-fixtures worden naar 52,0° N / 3,0° O verschoven (Noordzee). | Op de breedtegraad van Nederland blijven afstanden realistisch, terwijl de route niet meer naar een echte plek te herleiden is. |
| 2026-12-05 | FIT-fixtures worden synthetisch gemaakt (fase 2). | Echte FIT-bestanden bevatten serienummers en GPS. Die zijn niet betrouwbaar anoniem te maken. |
| 2026-12-05 | ruff met een regellengte van 100 en `pyproject.toml` al in fase 0. | Bij 88 tekens breekt de formatter regels af, waardoor functies sneller over de grens van 20 regels gaan. 100 is nog goed leesbaar. |
| 2026-12-05 | Scripts in `scripts/` blijven werken op Python 3.8 (getest met 3.8.20). ruff-regel UP017 (`datetime.UTC`) staat daarom uit voor `scripts/`. | De gebruiker draait de verkenning op een eigen computer met Python 3.8. De app zelf draait in Docker op 3.12. |
| 2026-12-05 | Hardlopen (activityId 1, 76 workouts) blijft `other`, net als alle sporten buiten de vijf uit SPEC §3. | Besluit van de gebruiker. De data blijft volledig bewaard, dus later toevoegen kan zonder opnieuw te importeren. |
