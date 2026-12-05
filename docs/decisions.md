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
| 2026-12-05 | Aparte tabel `activity_types` (Sports Tracker-ID → Move-sport) naast `sport_types`. | Twaalf activityId's wijzen naar `other`. Met één kolom in `sport_types` kan dat niet. |
| 2026-12-05 | ~~Data in Docker named volumes (`postgres-data`, `rawdata`).~~ Herzien, zie hieronder. | |
| 2026-12-05 | Het PostGIS-image is instelbaar via `POSTGIS_IMAGE`, standaard `postgis/postgis:16-3.5`. | Het officiële image bestaat alleen voor amd64. Een ARM-Synology heeft een multi-arch-image nodig. |
| 2026-12-05 | Migraties met de hand geschreven, opgesplitst in functies per tabel of kolomgroep; ook `migrations/` valt onder de regel van 20 regels. | Leesbaarheid, en de harde regel geldt voor elke functie. Een test bewaakt dat migraties en modellen gelijk blijven. |
| 2026-12-05 | De positie van een meetpunt is een door de database berekende kolom (`ST_MakePoint(lon, lat)`) met een GiST-index. | Geen dubbele logica in Python. De heatmap kan zo direct op `position` filteren. |
| 2026-12-05 | Integratietests slaan zichzelf over zonder `MOVE_DATABASE_URL` en gebruiken altijd een eigen database `<naam>_test`. | Unittests draaien overal. De integratietests kunnen nooit echte data aanraken. |
| 2026-12-05 | Lege waarden in `.env` gelden als "niet ingesteld" (`env_ignore_empty`). | `MOVE_ENCRYPTION_KEY=` in `.env.example` mag niet als lege sleutel worden gelezen. |
| 2026-12-05 | De database staat in een Docker-volume, `rawdata` in een gewone map (`MOVE_RAWDATA_PATH`, standaard `./data/rawdata`). Een eenmalige stap `rawdata-permissions` zet bij elke start de eigenaar op uid 1000. | Keuze van de gebruiker: de originele bestanden moeten zichtbaar zijn en met Hyper Backup mee kunnen. De database blijft in een volume, omdat PostgreSQL gevoelig is voor rechten en ACL's op Synology-mappen. |
| 2026-12-05 | De healthcheck van de database gaat via TCP (`pg_isready -h 127.0.0.1`), met een ruime `start_period`. De app wacht bij het starten zelf op de database (`python -m move.db.wait`, maximaal 300 s). | Op de NAS faalde de eerste start: `pg_isready` via de socket meldde "gezond" terwijl de tijdelijke init-server van het image nog PostGIS installeerde. De app crashte, en Compose gaf op voordat de app herstelde. Nagebootst met een gesmoorde database-container en daarmee opgelost. |
