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
| 2026-12-05 | De sessiesleutel is de primaire manier van inloggen. E-mail en wachtwoord zijn optioneel. | `POST /login` gaf een 403 voor het echte account. De sessiesleutel uit de browser werkt voor alle endpoints. |
| 2026-12-05 | FIT is de enige bron voor tijdreeksen. GPX en `/data` worden niet gebruikt, de detail-JSON is optioneel (standaard uit). | FIT werkt voor alle 17 sporttypes en bevat hartslag, RR-intervallen, hoogte en GPS. De detail-JSON kan tot 4 MB per workout zijn. |
| 2026-12-05 | Gewijzigde workouts herkennen via een hash van het item uit de workoutlijst. | De lijst heeft geen `lastModified`. Een hash werkt zonder extra verzoeken per workout. |
| 2026-12-05 | Analyses op basis van hartslag alleen bij `hr_coverage` ≥ 0,8, anders een schatting met MET-waarden. | In de voorbeelden van wandelen en fietsen ontbrak hartslag volledig. |
| 2026-12-05 | RR-intervallen als array per workout (`workout_hrv`), niet als rij per slag. | Ze worden altijd per workout geanalyseerd. Een array scheelt miljoenen rijen. |
| 2026-12-05 | Bij wandelen en fietsen wordt de intensiteit geschat met een snelheidsmodel: ACSM-loopvergelijking, en voor fietsen een fysisch vermogensmodel plus de ACSM-fietsvergelijking. %VO2R ≈ %HRR maakt één TRIMP-maat voor alle sporten mogelijk. | De gebruiker meet bij wandelen en fietsen geen hartslag. Zonder model zouden ruim 1400 workouts niet meetellen in de belasting (ATL/CTL). |
| 2026-12-05 | Suunto TSS dient als validatie van de eigen TRIMP. VO2max van Suunto is de belangrijkste conditiemaat. | Beide zijn in de workoutlijst beschikbaar. Efficiency factor en decoupling vragen om hartslag plus snelheid, en die combinatie is er zelden. |
