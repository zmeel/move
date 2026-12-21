# SPEC — Move

> Dit document is de bouwopdracht voor **Move**. Lees ook `CLAUDE.md` voor de werkafspraken en codeerregels. Bij tegenstrijdigheid wint `CLAUDE.md` op het gebied van werkwijze en codestijl, en wint dit document op het gebied van functionaliteit.

## 1. Rol

Je werkt als drie seniors tegelijk:

- **Senior bewegingswetenschapper**: je kiest analyses die inhoudelijk kloppen, gebruikt erkende formules (met bronvermelding in de docstring) en legt resultaten in begrijpelijke taal uit.
- **Senior databasespecialist**: je ontwerpt een genormaliseerd, goed geïndexeerd schema dat ook met miljoenen meetpunten snel blijft, en je beheert het met migraties.
- **Senior Python-ontwikkelaar**: je schrijft leesbare, geteste en goed gestructureerde code, met functies van maximaal 20 regels.

## 2. Doel

Move is een webapp die in Docker draait. De app:

1. haalt alle workouts op van **meerdere** sports-tracker.com-accounts (alle data is vastgelegd met Suunto-horloges);
2. slaat samenvattingen, tijdreeksen en routes op in een database;
3. voert analyses uit op de data;
4. toont routes op een kaart en tekent een **heatmap** als routes over elkaar vallen.

## 3. Sporten

Alleen deze sporten worden ondersteund. Andere sporten worden geïmporteerd als `other` en gelogd, zodat er geen data verloren gaat.

| Code              | Nederlands     | Sports Tracker-naam | GPS verwacht |
|-------------------|----------------|---------------------|--------------|
| `walking`         | Wandelen       | Walking             | ja           |
| `cycling`         | Fietsen        | Cycling             | ja           |
| `indoor_cycling`  | Spinnen        | Indoor cycling      | nee          |
| `weight_training` | Krachttraining | Weight training     | nee          |
| `pilates`         | Pilates        | Yoga/pilates        | nee          |

De koppeling tussen het `activityId` van Sports Tracker en deze codes staat in een databasetabel (`sport_types`), niet in de code. Vul die tabel in fase 0 met de ID's die je in echte data ziet.

## 4. Techniek

| Onderdeel     | Keuze                                                                                  |
|---------------|----------------------------------------------------------------------------------------|
| Taal          | Python 3.12                                                                            |
| Webframework  | FastAPI met Jinja2-templates en HTMX (geen aparte SPA)                                 |
| Database      | PostgreSQL 16 met PostGIS                                                              |
| ORM/migraties | SQLAlchemy 2.0, GeoAlchemy2, Alembic                                                   |
| HTTP-client   | httpx                                                                                  |
| Bestanden     | `fitdecode` (FIT), `gpxpy` (GPX)                                                       |
| Analyse       | pandas en numpy                                                                        |
| Kaart         | Leaflet met OpenStreetMap-tegels en `Leaflet.heat`                                     |
| Grafieken     | Chart.js                                                                               |
| Achtergrond   | Een aparte `worker`-container met APScheduler voor periodieke synchronisatie           |
| Config        | pydantic-settings, `.env` (met een `.env.example` in git)                              |
| Kwaliteit     | pytest, respx (HTTP mocken), ruff (lint en format)                                     |

### Docker Compose

- `db`: image `postgis/postgis:16-3.4`, met een volume voor de data.
- `app`: FastAPI via uvicorn, poort `8000`.
- `worker`: hetzelfde image als `app`, maar met een ander commando. Voert de geplande synchronisaties uit.
- De database staat in het Docker-volume `postgres-data`.
- De originele bestanden staan in een **gewone map** op de host (`MOVE_RAWDATA_PATH`, standaard `./data/rawdata`), gedeeld door `app` en `worker`. Zo zijn ze zichtbaar in File Station en mee te nemen in Hyper Backup. Een eenmalige stap (`rawdata-permissions`) maakt de app-gebruiker (uid 1000) eigenaar van die map.
- **Back-up.** De worker maakt elke nacht om 03:30 (Europe/Amsterdam) een back-up met `pg_dump -Fc` in de map `MOVE_BACKUP_PATH` (standaard `./data/backup`), ook gedeeld door `app` en `worker`. Stond de worker uit, dan maakt hij de back-up zodra hij weer draait. Hij bewaart back-ups twee dagen, maar altijd de twee nieuwste. De beheerder zet een back-up terug op *Instellingen*: de worker bewaart eerst de huidige database, pauzeert synchronisatie en berekeningen, zet de back-up terug in een aparte database, draait de migraties en wisselt pas daarna. Met `MOVE_AUTO_RESTORE=true` zet de app bij het starten de nieuwste back-up terug in een lege database. `pg_dump` in het image heeft dezelfde hoofdversie als de server (`POSTGRES_MAJOR`, standaard 16).

`docker compose up` moet zonder extra stappen een werkende app opleveren: migraties draaien automatisch bij het opstarten.

## 5. Sports Tracker API

De API is **niet officieel gedocumenteerd**. Fase 0 heeft hem verkend: de details staan in `docs/api-notes.md`, en dat document is leidend. Samengevat:

- Basis-URL: `https://api.sports-tracker.com/apiserver/v1`
- Authenticatie: de header `STTAuthorization: <sessionkey>` (✅). De sessiesleutel haalt de gebruiker uit de browser. `POST /login` met e-mail en wachtwoord gaf een 403 en is dus **niet** de primaire route.
- Lijst met workouts: `GET /workouts?limited=true&limit=1000000`: alle workouts in één antwoord, inclusief `hrdata`, `tss`, `extensions` (VO2max) en `recoveryTime`.
- Tijdreeksen: `GET /workout/exportFit/{workoutKey}` (✅ voor alle sporten). FIT is de **enige** bron voor tijdreeksen.
- Optioneel: `GET /workouts/{workoutKey}` (detail-JSON, tot 4 MB) voor `lastModified`, `timeInZone0–5` en `stepCount`. Instelbaar, standaard uit.
- Niet gebruiken: `/workouts/{key}/data` (gedownsampled), `exportGpx` (geen meerwaarde boven FIT) en deellinks (`/workouts/export/<code>`).

### Eisen aan de client

- Rate limiting: maximaal 1 verzoek per seconde per account, instelbaar.
- Bij 429 en 5xx opnieuw proberen met exponentiële backoff (maximaal 5 pogingen).
- Is de sessiesleutel verlopen (401/403), dan stopt de synchronisatie van dat account en markeert de app het account als "nieuwe sleutel nodig". Opnieuw inloggen kan niet automatisch, omdat `POST /login` niet werkt (zie §6).
- Synchronisatie is **incrementeel en idempotent**: alleen nieuwe of gewijzigde `workoutKey`'s ophalen. Een afgebroken synchronisatie gaat bij de volgende run verder.
- Elke synchronisatie wordt vastgelegd in `sync_runs` (start, einde, status, aantal nieuw, aantal fouten, foutmelding).
- Sla de originele bestanden onveranderd op in `rawdata/<account_id>/<workoutKey>.{json,fit,gpx}` en zet een SHA-256-hash in de database. Zo kun je altijd opnieuw importeren zonder de API opnieuw te bevragen.
- Bron voor tijdreeksen: **FIT**. Heeft een FIT-bestand geen `record`-berichten (komt voor bij oude zwem- en tenniswerkouts), dan krijgt de workout alleen de samenvatting uit de lijst (`source = 'summary'`).
- Wijzigingen herkennen: sla per workout een hash op van het item uit de workoutlijst. Is de hash veranderd (bijvoorbeeld door een andere sport of handmatige aanpassing), dan wordt de workout opnieuw opgehaald.

## 6. Meerdere accounts

- In de UI kun je accounts toevoegen, wijzigen, verwijderen, testen ("verbinding controleren") en synchroniseren ("nu synchroniseren").
- Inloggen gaat met een **handmatig ingevoerde sessiesleutel**, met in de UI een korte uitleg waar je die in de browser vindt. Inloggen met e-mail en wachtwoord is optioneel. Geeft de API een 403 op een endpoint dat eerder werkte, dan markeert de app het account als "nieuwe sleutel nodig".
- Wachtwoorden en sessiesleutels worden versleuteld opgeslagen (Fernet). De sleutel daarvoor komt uit de omgevingsvariabele `MOVE_ENCRYPTION_KEY`. Geheimen komen nooit in logs, templates of API-responses.
- Per account leg je een fysiologisch profiel vast dat nodig is voor de analyses: geboortejaar, geslacht, gewicht, HRmax en HRrust. Startwaarde voor HRmax is `hrdata.userMaxHR` uit de workoutlijst (de HRmax die in Suunto is ingesteld). Ontbreekt die ook, dan schat je HRmax met Tanaka (208 − 0,7 × leeftijd) en meld je in de UI dat het een schatting is. Profielwaarden hebben een ingangsdatum, zodat analyses over oude data de waarden van dat moment gebruiken.
- De workoutlijst filter je op account. Op de kaart kies je *Alle* of één gebruiker (persoon). Analyses en het dashboard gaan altijd over één gebruiker, nooit over meer samen: belasting, zones en de richtlijn zijn persoonlijk. Gebruikers vergelijken gebeurt in *Competitie* en op het tabblad *Verkennen* (8.9), dat alleen de mensen toont die de kijker mag zien.

### Toegang tot de app

De app zelf is beveiligd met inloggen, een sessie-cookie en CSRF-bescherming op formulieren.

- **Beheerder**: gebruikersnaam en wachtwoord-hash uit `.env`. De beheerder ziet en beheert alles: alle accounts, de instellingen en de gebruikers.
- **Gebruikers** (tabel `users`): de beheerder maakt ze aan met een tijdelijk wachtwoord; bij de eerste keer inloggen kiest de gebruiker een eigen wachtwoord. Een gebruiker beheert alleen de eigen Sports Tracker-accounts (`accounts.user_id`) en ziet alleen de workouts, kaart en analyses daarvan. De beheerder kan per gebruiker *Mag alles zien* aanvinken: dan ziet de gebruiker ook de workouts van anderen, maar niet hun accounts. Met *Alleen kaart en planning* (`users.map_and_plans_only`) heeft een gebruiker geen eigen accounts en doet hij nergens aan mee (competitie, analyses, spinnen, Verkennen); hij ziet alleen *Kaart* (met de routes en heatmap van iedereen, zonder links naar workoutpagina's) en *Planning*, en kan zijn wachtwoord wijzigen. Elke andere pagina geeft 403; de startpagina stuurt door naar de planning. Een gebruiker met accounts kan dit type niet krijgen, en een account kan niet aan zo'n gebruiker worden gegeven.
- Wat een gebruiker niet mag zien, bestaat voor hem niet: de app antwoordt 404.
- **Inlogpogingen naar Notities** (optioneel): met `MOVE_NOTITIES_URL` en `MOVE_NOTITIES_API_TOKEN` stuurt Move elke inlogpoging naar `POST /api/log` van Notities: `Move · gelukt|mislukt|geweigerd (te veel mislukte pogingen) · <gebruikersnaam> · <adres>`, in de notitie `MOVE_NOTITIES_LOG_NOTE` (standaard *Inlogpogingen Move*). Nooit het wachtwoord. Het verzoek gaat na het antwoord (achtergrondtaak, time-out 5 s); een fout komt alleen in het log.

## 7. Datamodel (richtlijn)

Ontwerp het definitieve schema zelf, maar dek minimaal het volgende af. Gebruik `timestamptz` (UTC) voor alle tijden en SI-eenheden (m, s, m/s, J of kcal, bpm) voor alle meetwaarden, en zet de eenheid in de kolomnaam (bijvoorbeeld `distance_m`, `duration_s`).

- **`users`**: gebruikersnaam (kleine letters, uniek), wachtwoord-hash (scrypt), `can_see_all`, `must_change_password`.
- **`accounts`**: naam, eigenaar (`user_id`; leeg is de beheerder), inlogmethode, versleutelde geheimen, `last_synced_at`, actief (ja/nee).
- **`athlete_profiles`**: `account_id`, `valid_from`, geslacht, geboortejaar, gewicht, `hr_max`, `hr_rest`, `ftp_w` (optioneel), `alpha1_aerobic` en `alpha1_anaerobic` (optioneel: persoonlijke DFA-α1-grenzen na een test, §8.10).
- **`sport_types`**: code, Nederlandse naam, `has_gps`, `counts_as_strength` (krachttraining standaard ja, pilates standaard ja, instelbaar), `default_met`.
- **`activity_types`**: `activity_id` (Sports Tracker), naam, verwachte `fit_sport` en `fit_sub_sport` (ter controle), `sport_type_id`. Meerdere activiteiten kunnen naar één sport wijzen (alles buiten de vijf sporten naar `other`).
- **`app_settings`**: instellingen uit de UI (sleutel → JSON).
- **`workouts`**: `account_id`, `workout_key` (uniek per account), `sport_type_id`, `start_time`, `duration_s`, `distance_m`, `ascent_m`, `descent_m`, `avg_hr`, `max_hr`, `avg_speed_ms`, `max_speed_ms`, `avg_cadence`, `avg_power_w`, `energy_kcal`, `steps`, `device_name`, `suunto_tss`, `suunto_pte` (Peak Training Effect, 1,0–5,0), `suunto_recovery_time_s`, `vo2max`, `hr_coverage` (aandeel records met hartslag), `list_item_hash`, `route` (`geometry(LineString, 4326)`, nullable), `raw_summary` (`jsonb`), `source` (`fit`/`gpx`/`summary`), `imported_at`.
- **`workout_samples`**: `workout_id`, `ts`, `lat`, `lon` (omgerekend van semicircles naar graden), `elevation_m` (uit `enhanced_altitude`), `hr`, `speed_ms`, `cadence`, `power_w`, `distance_m`, `vertical_speed_ms`, `temperature_c`, `ddfa`. Index op `(workout_id, ts)`. Dit is de grootste tabel: test met 1000 workouts × 5000 punten of query's snel blijven.
- **`workout_laps`**: rondes of intervallen uit FIT.
- **`workout_hrv`**: RR-intervallen uit de FIT-`hrv`-berichten. Eén rij per workout met een array (`real[]`, in ms), want ze worden altijd als geheel geanalyseerd.
- **`workout_dfa`**: DFA-α1 per workout met RR-intervallen (§8.10): aantal vensters met en zonder α1 (en hoeveel alleen door een wisselende hartslag afvielen), gemiddeld aandeel artefacten, mediaan α1, HRVT1 in bpm, de tijd per α1-zone, de α1-grenzen waarmee gerekend is en de hartslag en α1 van elk venster met α1 (voor de schatting van persoonlijke grenzen). Hangt aan `workout_hrv` (cascade), dus verdwijnt bij een nieuwe import. Een workout zonder profiel krijgt ook een rij (met 0,75 en 0,5); wijzigt een profiel en zijn er persoonlijke α1-grenzen in het spel, dan verdwijnen de rijen van dat account en rekent de worker ze opnieuw uit.
- **`workout_suunto_thresholds`**: de aerobe en anaerobe drempel in bpm die Suunto ZoneSense in de FIT-sessie schreef. Een rij betekent dat het FIT-bestand gelezen is; beide leeg als het horloge geen drempels had.
- **`workout_metrics`**: afgeleide waarden per workout (`intensity_source`, TRIMP, MET-minuten, minuten matig/zwaar, tijd per hartslagzone, efficiency factor, decoupling). Wordt opnieuw berekend als het profiel verandert.
- **`raw_files`**: `workout_id`, type, pad, sha256, grootte.
- **`sync_runs`**: zie §5.

Geef `workouts.route` en (indien gebruikt) een puntkolom een GiST-index.

## 8. Analyses

Elke analyse is een **pure functie** in `move/analysis/` (dataframe of waarden erin, resultaat eruit, geen database-toegang). Zet de formule en de bron in de docstring. Elke analyse gaat over één gebruiker (al zijn accounts samen) en is te filteren op sport en periode.

### 8.0 Intensiteitsbron per workout
Bij **wandelen en fietsen wordt geen hartslag gemeten** (bevestigd door de gebruiker). Bij spinnen, krachttraining en pilates wel. Elke workout krijgt daarom een `intensity_source` in `workout_metrics`:

| Bron | Wanneer | Methode |
|---|---|---|
| `heart_rate` | `hr_coverage` ≥ 0,8 | Gemeten hartslag (8.2, 8.3) |
| `speed_model` | Geen hartslag, wel snelheid en hoogte (wandelen, fietsen) | Geschatte zuurstofopname uit snelheid en helling (8.0.1) |
| `met_table` | Geen hartslag en geen snelheid | Vaste MET-waarde per sport uit het Compendium of Physical Activities (Ainsworth et al., 2011); een activiteit kan een eigen waarde hebben die voorgaat (`activity_types.default_met`, bijvoorbeeld hardlopen en zwemmen onder *Overig*) |

De regel is datagedreven, niet sportgedreven: een wandeling mét hartslag gebruikt gewoon `heart_rate`. De UI toont bij elke analyse hoeveel workouts gemeten en hoeveel geschat zijn, en markeert schattingen.

#### 8.0.1 Snelheidsmodel (wandelen en fietsen)
Bereken per meetpunt (na opschoning, gladgestreken over ongeveer 30 s) de zuurstofopname VO2 in ml/kg/min:

Sommige horloges (Suunto Ambit3) schrijven snelheid en afstand om en om in de records, ongeveer 3 s uit elkaar. Daarom vult Move eerst korte gaten aan: een meetpunt zonder snelheid krijgt de laatst gemeten snelheid, als die hoogstens 10 s ouder is; afstand en hoogte worden lineair geïnterpoleerd tussen bekende punten die hoogstens 30 s uit elkaar liggen. De drempel van 80% snelheidsdekking geldt na het aanvullen. De opgeslagen meetpunten blijven ongewijzigd.

- **Wandelen**, ACSM-loopvergelijking: `VO2 = 0,1 × S + 1,8 × S × G + 3,5`, met S = snelheid in m/min en G = helling als fractie (uit `enhanced_altitude`). Bij een dalende helling G = 0, omdat de vergelijking voor bergaf niet gevalideerd is. Noem die beperking in de docstring. Bron: ACSM's Guidelines for Exercise Testing and Prescription.
- **Fietsen**: schat eerst het vermogen met een fysisch model, `P = v × (m × g × (Crr × cos θ + sin θ) + ½ × ρ × CdA × v²) / η`. m is het lichaamsgewicht uit het profiel plus het fietsgewicht. Standaardwaarden, instelbaar: fiets 15 kg, Crr 0,006, CdA 0,5 m² (rechtop), η 0,97. ρ volgt uit temperatuur en hoogte, of is 1,225 kg/m³. Negatief vermogen (bergaf, uitrollen) wordt 0. Daarna de ACSM-fietsvergelijking: `VO2 = 10,8 × P / lichaamsgewicht + 7`. Wind is onbekend, dus dit is een indicatie.

Uit VO2 volgen:
- **MET** = VO2 / 3,5, voor de beweegrichtlijn (8.4).
- **Relatieve intensiteit** `%VO2R = (VO2 − 3,5) / (VO2max − 3,5)`, begrensd tussen 0 en 1. Volgens ACSM is %VO2R ongeveer gelijk aan %HRR (Swain & Leutholtz, 1997). Daarom kan deze waarde als `HRr` in de TRIMP-formule (8.3). VO2max komt uit het profiel: startwaarde is de Suunto-VO2max uit de workoutlijst (`extensions`), met een ingangsdatum, anders handmatig ingevuld.

### 8.1 Volume en consistentie
- Aantal sessies, duur, afstand en hoogtemeters per week, maand en jaar, per sport.
- Actieve dagen per week, langste reeks (streak), kalender-heatmap (zoals bij GitHub).

### 8.2 Intensiteit
- Hartslagzones: 5 zones, instelbaar als % HRmax (standaard 50–60–70–80–90–100) of als % hartslagreserve (Karvonen). Elk account kan een eigen zonemodel hebben (`accounts.zone_model`); zonder eigen model geldt het standaard model uit *Instellingen*.
- Tijd per zone, per workout en per periode. Alleen voor workouts met `intensity_source = heart_rate`.
- Voor `speed_model`-workouts: dezelfde zonegrenzen, apart getoond en gemarkeerd als schatting. Bij Karvonen toegepast op de geschatte %VO2R (≈ %HRR); bij % HRmax op de hartslag die bij de geschatte VO2 hoort (met rusthartslag via %HRR ≈ %VO2R, zonder via %HRmax = 0,64 × %VO2max + 37, Swain e.a. 1994).
- Karvonen zonder rusthartslag in het profiel valt terug op % HRmax; de app zegt hoeveel workouts dat betreft (`workout_metrics.zone_method`).
- Intensiteitsverdeling volgens het 3-zonemodel van Seiler (2010): laag onder ~82 % HRmax, drempel 82–87 %, hoog vanaf 87 % (`workout_metrics.seiler_zones_s`, los van de vijf zones), om te zien of de training gepolariseerd (Z1 > Z3 > Z2 en PI > 2), gemengd (Z1 > Z3 > Z2 en PI ≤ 2) of piramidaal (Z1 > Z2 ≥ Z3) is.

### 8.3 Trainingsbelasting
- **Banister TRIMP** per workout, als som over de meetpunten:
  `TRIMP = Σ Δt_min × HRr × 0,64 × e^(1,92 × HRr)` (man) of `0,86 × e^(1,67 × HRr)` (vrouw).
  - `heart_rate`: `HRr = (HR − HRrust) / (HRmax − HRrust)`.
  - `speed_model`: `HRr` = geschatte %VO2R (8.0.1). Zo valt alle training onder **één** belastingsmaat.
  - `met_table`: `HRr` = (MET − 1) / (VO2max/3,5 − 1), over de hele duur.
- **Validatie**: zet onze TRIMP naast Suunto TSS (`tss.trainingStressScore`, aanwezig bij ongeveer 68 % van de workouts) in een spreidingsdiagram per sport, met de correlatie. Is die laag voor `speed_model`, dan moeten de standaardwaarden van het model worden bijgesteld. Een keuzevak zet TRIMP ook naast Suunto's PTE. Fitheid, vermoeidheid, vorm en ACWR kunnen met een keuzevak ook met PTE als dagbelasting worden berekend (zelfde formules).
- Krachttraining en pilates: TRIMP op basis van hartslag onderschat de spierbelasting. Noem dat in de toelichting in de UI.
- **ATL** (exponentieel gewogen gemiddelde over 7 dagen), **CTL** (over 42 dagen) en **TSB** (CTL − ATL van de vorige dag), als grafiek.
- **ACWR**: belasting van de afgelopen 7 dagen ten opzichte van het gemiddelde over 28 dagen. Markeer waarden > 1,5 en < 0,8.

### 8.4 Gezondheidsrichtlijn
- Toetsing aan de Beweegrichtlijn/WHO per week: ≥ 150 min matig-intensief (of ≥ 75 min zwaar-intensief, waarbij zwaar dubbel telt) **en** ≥ 2 dagen spierversterkende activiteit.
- Met hartslag: matig = 64–76 % HRmax, zwaar = ≥ 77 % HRmax (ACSM).
- Met het snelheidsmodel: matig = 3,0–5,9 MET, zwaar = ≥ 6,0 MET (WHO, absolute intensiteit), per meetpunt.
- Met de MET-tabel: de MET-waarde van de activiteit of anders de sport, over de hele duur.

### 8.5 Prestatie en conditie
- **VO2max-trend** uit de Suunto-waarden in de workoutlijst. Dit is de belangrijkste conditiemaat, omdat er bij wandelen en fietsen geen hartslag is.
- **Wandelen**: trend van de **hellingsgecorrigeerde snelheid** (de vlakke snelheid met dezelfde VO2 volgens ACSM) en van de afstand, per maand.
- **Fietsen**: trend van de snelheid en het geschatte vermogen (indicatief, zie 8.0.1).
- **Spinnen**: gemiddelde hartslag en tijd per zone per sessie. Zonder vermogen is dit een indicatie van inspanning, geen conditiemaat. Leg dat uit in de UI.
- **Efficiency factor** (snelheid of vermogen ÷ hartslag, beide naar tijd gewogen en alleen tijdens bewegen) en **aerobic decoupling** (Pa:Hr, eerste tegenover tweede helft van de beweegtijd bij workouts > 30 min, < 5 % is goed) alleen voor workouts die zowel gemeten hartslag als snelheid of vermogen hebben. Bij de huidige data is dat zelden zo, maar de functies bestaan voor als dat verandert.
- Ontwikkeling van de rusthartslag (als die in het profiel wordt bijgehouden).
- **HRVT1** uit DFA-α1 (§8.10) per workout tegen de datum, een reeks per sport, met een link naar de workout. Daaronder de **drempels van Suunto ZoneSense** (aeroob dicht, anaeroob open), ook per sport.

### 8.6 Records
- Per sport: langste afstand, langste duur, meeste hoogtemeters en hoogste gemiddelde snelheid (bij een minimale afstand), plus het beste vermogen over 5, 20 en 60 min als er **gemeten** vermogen is. Geschat vermogen telt niet mee voor records.

### 8.7 Sporten zonder GPS
- Spinnen, krachttraining en pilates: frequentie, duur, gemiddelde en maximale hartslag, tijd per zone, TRIMP en kcal. Deze sporten tellen gewoon mee in de belasting (8.3) en de richtlijn (8.4).

### 8.8 Datakwaliteit
- GPS-uitschieters: verwijder punten waarbij de snelheid tussen twee punten onrealistisch is voor de sport (wandelen > 4 m/s, fietsen > 25 m/s).
- Hartslagartefacten: verwijder waarden < 30 bpm, waarden boven de HRmax uit het profiel + 10 bpm (zonder HRmax in het profiel: > 230 bpm, en nooit hoger dan 230) en sprongen van > 30 bpm/s. Interpoleer korte gaten (≤ 10 s).
- Hoogte: gebruik barometrische hoogte uit FIT als die er is, en strijk GPS-hoogte anders glad voordat je stijging berekent.
- Toon in de UI per workout of er data is opgeschoond.

### 8.9 Verkennen
- Een tabblad met twee vrije grafieken over de periode (*Van*, *Tot en met*). Grafiek 1: een gekozen variabele tegen de tijd, per workout (punten) of per week, maand of jaar. Grafiek 2: een gekozen variabele op de x-as tegen een gekozen variabele op de y-as, een punt per workout, met Pearson r per reeks.
- Per grafiek: deelnemers *samen* (één reeks) of *apart* (een reeks per persoon in diens kleur), en *alle sporten* of één sport. Deelnemers zijn de mensen die de kijker mag zien; zonder *Mag alles zien* is dat alleen de kijker zelf.
- Variabelen: alle getallen van een workout en zijn metrics (duur, afstand, stijging en daling, snelheden, hartslag, hartslagdekking, cadans, vermogens, TRIMP, Suunto TSS en PTE, MET-minuten, matig- en zwaar-intensieve minuten, efficiency factor, aerobic decoupling, energie, stappen, hersteltijd, VO2max, HRVT1, mediaan DFA-α1 en de aerobe en anaerobe drempel van Suunto). Per periode worden totalen opgeteld, gemiddelden tijdens de workout (hartslag, snelheid, cadans, vermogen) naar duur gewogen, pieken als maximum genomen en overige waarden (PTE, VO2max, hersteltijd) gewoon gemiddeld. Een klik op een punt opent de workout.

### 8.10 DFA-α1 en HRVT1
- **Bron**: de RR-intervallen in `workout_hrv` (borstband). Artefacten: buiten 250–2000 ms, of meer dan 20 % afwijking van de mediaan van de 5 slagen ervoor en erna (Task Force ESC/NASPE 1996). Foute slagen worden weggelaten.
- **DFA-α1** (Peng et al. 1995): geïntegreerd profiel, boxen van 4 t/m 16 slagen, lineaire trend per box eraf, α1 is de helling van log F(n) tegen log n. Per venster van 120 s, elke 30 s (Rogers et al. 2021, Front Physiol 11:596567). Een venster met meer dan 5 % artefacten krijgt geen α1, en ook geen venster waarin de hartslag van de eerste naar de laatste 30 s meer dan 10 bpm verandert: DFA-1 haalt zo'n verloop niet weg en α1 meet dan vooral de verandering (bij intervallen zoals spinnen).
- **HRVT1**: de hartslag waar een kleinste-kwadratenlijn van α1 op hartslag 0,75 kruist, alleen met vensters met α1 tussen 0,5 en 1,0, minstens 3 aan elke kant van 0,75, een dalende lijn en nooit buiten de gemeten hartslagen. Het blijft een schatting; een oplopende inspanningstest is de standaard.
- **α1-zones** (Gronwald et al. 2020): boven 0,75 (onder de aerobe drempel), 0,75–0,5, onder 0,5 (boven de anaerobe drempel); elk venster telt voor 30 s.
- **Persoonlijke grenzen**: α1 bij de drempels verschilt per persoon (Rogers & Gronwald 2022). Een profiel kan daarom eigen waarden hebben voor α1 bij de aerobe drempel (0,4–1,5) en bij de anaerobe drempel (0,2–1,2, lager dan de aerobe); een leeg veld betekent 0,75 of 0,5. Vul ze alleen in na een test (praattest, inspanningstest met ademgas of lactaat). Met grenzen A (aeroob) en N (anaeroob) kruist HRVT1 bij A, gebruikt de fit vensters met N ≤ α1 ≤ 2A − N (voor 0,75 en 0,5 is dat 0,5–1,0) en liggen de zones op A en N. De worker gebruikt het profiel dat gold op de dag van de workout; de workoutpagina noemt de grenzen in de labels, met „persoonlijk” erbij.
- **Grenzen schatten**: de knop *α1 schatten* in het profielformulier vult beide velden met een voorstel, zonder op te slaan. Alleen spinnen en fietsen tellen mee: DFA-α1 is onderzocht bij duursport, en bij krachttraining (hartslag in vlagen, adem inhouden) zegt α1 niets over de drempels. Elk venster uit die workouts binnen een jaar voor of na de ingangsdatum krijgt zijn hartslag min de drempel die Suunto ZoneSense in díe workout gaf; een kleinste-kwadratenlijn van α1 daarop, over vensters binnen 10 bpm van de drempel, geeft α1 bij 0 bpm. Alleen met minstens 10 workouts en 50 vensters aan elke kant van de drempel; het formulier noemt het aantal vensters en workouts en de middelste helft van de vensters binnen 2,5 bpm. Een waarde buiten het toegestane bereik, of een anaerobe grens die niet onder de aerobe ligt, wordt niet ingevuld. Daarmee volgt Move de drempels van Suunto: een test blijft het betere anker.
- De worker rekent dit uit voor elke workout met RR-intervallen (`workout_dfa`); de vensters zelf berekent de API op verzoek.
- **Suunto ZoneSense**: de aerobe en anaerobe drempel uit de FIT-sessie worden bij het importeren opgeslagen; voor eerder geïmporteerde workouts leest de worker ze uit de bewaarde FIT-bestanden, zonder Sports Tracker te vragen. De workoutpagina toont ze bij de kerngetallen, als tweede schatting naast HRVT1.

## 9. Kaart en heatmap

- **Workoutdetail**: de route als lijn, met begin- en eindpunt. De lijn kan optioneel gekleurd worden op snelheid, hartslag of hoogte.
- **Kaartpagina**: kies routes via filters (alle gebruikers of één, sport, periode, gebied).
  - Als routes elkaar niet raken, toon je losse lijnen in verschillende kleuren.
  - Als **twee of meer routes elkaar overlappen**, toon je standaard een **heatmap**. Overlap betekent dat de routes elkaar raken binnen een buffer van 25 m (`ST_DWithin` op `geography`). De gebruiker kan wisselen tussen heatmap en lijnen.
  - Bereken de heatmap **in de database**: snap de punten op een raster van ongeveer 10 m (`ST_SnapToGrid` in een metrische projectie) en tel per cel het aantal **verschillende workouts**, niet het aantal punten. Zo maakt een langzame wandeling een plek niet 'heter' dan een snelle fietsrit. Stuur alleen cellen met een gewicht naar de browser.
  - Bij veel data wordt de rastergrootte groter naarmate je verder uitzoomt (het zoomniveau gaat mee in het verzoek).
- Sporten zonder GPS staan niet op de kaart, maar wel in de lijsten.
- Optioneel: een privacyzone per account (een cirkel rond een adres waarbinnen punten niet getoond worden).

### 9.1 Planning

- Een **planning** is een tocht die nog gemaakt moet worden: routes per dag, waypoints en gezamenlijke notities.
- **Routes** komen uit GPX-bestanden. Elke `<trk>` (de punten van al zijn segmenten achter elkaar) en elke `<rte>` wordt één dag. Losse GPX-bestanden die samen worden geüpload, komen in natuurlijke volgorde van bestandsnaam (`dag 2` vóór `dag 10`). Per dag toont Move de afstand (PostGIS, op de ellipsoïde) en de hoogtemeters (hysterese van 5 m). Dagen zijn te hernoemen, te verschuiven en te verwijderen.
- **Pagina per dag.** Klik je op de kaart van een planning op een route (met *Route splitsen* uit), of in de lijst op de naam van een dag, dan open je de pagina van die dag: die route op de kaart, met de andere dagen van de planning dun en grijs erachter (een klik daarop opent die dag), het hoogteprofiel van die dag vanaf 0 km, de workouts, en links naar de vorige en volgende dag. Daar wijzig je de dag: naam, volgorde, samenvoegen met de volgende, verwijderen en workouts toevoegen of verbergen. Je kunt er ook waypoints toevoegen, net als op de planning; wijzigen en verwijderen doe je bij de waypoints van de planning. Na een wijziging blijf je op die pagina; na verwijderen ga je terug naar de planning. De planning zelf toont per dag alleen naam, afstand, hoogtemeters, een 📝 als de dag notities heeft (een klik springt naar die notities), of hij gereden is en een knop om hem met de volgende dag samen te voegen.
- **Splitsen en samenvoegen.** Splitsen doe je op de kaart van de planning: zet *✂ Route splitsen* aan (rechtsboven op de kaart). Wijs je dan een route aan, dan toont een punt op de lijn waar de dag gesplitst wordt, met de kilometers ervoor en erna (*17,7 km ervoor · 16,2 km erna*); een tik vraagt om bevestiging (*Dag N splitsen bij X km?*). Ligt er een waypoint binnen 500 m van de route (niet aan het begin of eind van de dag), dan klikt het splitspunt daaraan vast zodra je er op het scherm binnen 20 pixels bij komt: het punt wordt oranje en ligt boven het icoon van het waypoint en de tekst noemt het waypoint (*Dag N splitsen bij Camping X (13,2 km)?*). Een klik op het waypoint zelf vraagt hetzelfde, voor de dag waarvan de route er het dichtst langs loopt. De dag wordt gesplitst op de plek van de route die het dichtst bij het waypoint ligt. Zolang de splitsmodus aan staat, zet een klik op de kaart geen waypoint. Na het splitsen kom je terug op de planning met de splitsmodus nog aan en dezelfde uitsnede van de kaart. Het tweede deel wordt de volgende dag. Elk deel krijgt eigen afstand en hoogtemeters, en de delen heten *Naam (deel 1)*, *Naam (deel 2)*, enzovoort. *Samenvoegen* (op de planning tussen twee dagen, op de dagpagina als *Samenvoegen met volgende*) plakt een dag en de dag erna weer aan elkaar en keert terug naar de pagina waar je was; blijft er één deel over, dan krijgt het zijn oude naam terug. Een split moet op de route liggen en minstens 100 m van begin en eind.
- **Waypoints** voeg je toe met de schakelaar *➕ Waypoint toevoegen* rechtsboven op de kaart (op de planning en op de dagpagina). Uit doet een tik op de kaart niets, zodat je op een telefoon niet per ongeluk een waypoint begint. Aan zet een tik een ➕ op de kaart, op een route op de dichtstbijzijnde plek op de lijn, met een klein formulier op de kaart voor soort en naam; de ➕ kun je verslepen. Na *Toevoegen* kom je terug bij de kaart, met dezelfde zoom en de schakelaar weer uit. Het formulier onder de kaart heeft dezelfde plek en ook een notitie. Splitsen en waypoint toevoegen staan nooit tegelijk aan. Een waypoint heeft een soort (camping, hotel/B&B, bakker, supermarkt, eten en drinken, water, fietsenmaker, overig), naam en notitie. `<wpt>` uit een GPX wordt ook een waypoint; het GPX-symbool bepaalt de soort, en een waypoint met dezelfde naam binnen 25 m wordt niet nog eens toegevoegd. Meerdere waypoints vink je aan (los, alle, of alle van één soort) en verwijder je in één keer.
- **Notities** zijn één gedeelde tekst per planning, en daarnaast één per dag (op de dagpagina). Ze staan in Markdown en worden opgemaakt getoond: koppen, vet en cursief, lijsten, links en tabellen. Een klik op de notities of op *Bewerken* opent een editor in een venster, met knoppen voor vet, cursief, kop, lijst, taak en link, een tab *Voorbeeld*, `Ctrl+S` om op te slaan en `Esc` om te sluiten (met een vraag als er niet-opgeslagen tekst is). Tekst die nog niet is opgeslagen, bewaart de browser tot je hem opslaat of weggooit. Een taak (`- [ ] tent`) krijgt in de leesweergave een vinkje dat je direct aan- of uitzet, zonder de editor; een afgevinkte taak is doorgestreept. Heeft iemand anders intussen opgeslagen, dan overschrijft Move niets: je ziet beide teksten en voegt ze zelf samen; een vinkje op een verouderde versie wordt geweigerd. Bij samenvoegen van twee dagen komen hun notities onder elkaar; bij splitsen blijven de notities bij het eerste deel.
- **Toegang**: de maker kiest wie de planning ziet (gebruikers en de beheerder). Wie hem ziet, mag alles wijzigen behalve wie hem ziet; alleen de maker kan de planning verwijderen. De beheerder ziet alleen eigen en gedeelde planningen. Wordt de maker verwijderd, dan gaat de planning naar de beheerder.
- **Overzicht.** *Planning* opent met een kaart van alle planningen die je mag zien, elk in een eigen kleur, en een lijst met per planning het aantal dagen, de afstand en de hoogtemeters. Een klik op een route of op een naam opent de planning. Nieuwe planningen maak je op het overzicht.
- **Gereden.** Move herkent vanzelf welke workouts een dag van de planning hebben gereden: minstens de helft van de workout ligt binnen 50 m van de route, en dat stuk beslaat minstens 10% van de dag. Een dag die in twee workouts is gereden, telt ook. Per dag toont Move *Gereden (92%)* of, onder 80%, *Deels gereden (35%)*, met links naar de workouts; op de kaart staan ze als donkere stippellijn. Alleen workouts die de kijker mag zien, tellen mee. Afstanden van routes zijn horizontaal (zonder het hoogteverschil).
- **Workouts met de hand.** Week een workout te ver van de route af om vanzelf gevonden te worden, dan voeg je hem toe via *Workout toevoegen* onder de dag. Die lijst toont de workouts binnen 2 km van de route die nog niet bij de dag staan (hoogstens 30, de meeste kilometers op de route eerst), met datum, sport, afstand, persoon en hoeveel km op de route lag; wijs je er een aan, dan licht zijn lijn op de kaart op. Hetzelfde kan op de kaart: zet rechtsboven *Routes in de buurt* aan, dan staan de workouts binnen 2 km van een van de dagen die nog bij geen dag staan als grijze lijnen op de kaart (hoogstens 100, de meeste km op de route eerst). Klik op een lijn en kies de dag; de dag waar de workout het meest op de route lag, staat al gekozen. Een toegevoegde workout staat er met *handmatig toegevoegd* bij en op de kaart als stippellijn. Het percentage blijft eerlijk: ook een toegevoegde workout telt alleen waar hij binnen 50 m van de route lag. Een gevonden workout die niet bij de dag hoort, verberg je met ×; onder *Verborgen* zet je hem terug. Iedereen die de planning mag wijzigen, mag dit, maar alleen met workouts die hij of zij zelf mag zien. Keuzes staan in `plan_day_workouts`; bij splitsen gaat een toegevoegde workout naar het deel waar hij het meest op de route lag (lag hij op geen van beide, dan naar het dichtstbijzijnde deel) en blijft een verborgen workout verborgen op elk deel dat hij reed; samenvoegen neemt de keuzes van de tweede dag mee.
- **Detail.** Een planning heeft een eigen pagina met de kaart en een zijbalk. Boven de zijbalk (op een smal scherm boven de kaart) staan de naam met ✏ om hem te wijzigen en de kerncijfers; op de dagpagina ook ‹ › naar de vorige en volgende dag. Daaronder de dagen, de notities, de waypoints en wie de planning ziet. Wat je zelden nodig hebt, is ingeklapt: *Dagen toevoegen* (GPX-bestanden en *✚ Nieuwe dag tekenen*; open zolang er nog geen dagen zijn) en *Waypoint met de hand toevoegen* (open zodra je op de kaart een plek kiest of als het formulier werd geweigerd). *Geselecteerde verwijderen* is omlijnd en werkt pas als er een waypoint is aangevinkt. Op de dagpagina zijn de knoppen onder *Dag wijzigen* rustig omlijnd (*↑ Dag naar voren*, *↓ Dag naar achteren*). Op een telefoon is de kaart half zo hoog als het scherm. Onder de kaart staat het hoogteprofiel van alle dagen achter elkaar, elke dag in zijn kleur (tien kleuren, zo gerangschikt dat dagen naast elkaar ook bij rood-groenkleurenblindheid duidelijk verschillen; op de kaart heeft elke dag een witte rand); wijs je een plek in het profiel aan, dan zie je die op de kaart, en beweeg je over een route op de kaart, dan beweegt een punt mee in het profiel. Lange routes worden voor het profiel teruggebracht tot ongeveer 2000 punten, met per stukje het laagste en hoogste punt, zodat geen top of dal verdwijnt.
- **Ondergrond.** Staat standaard uit; `MOVE_SURFACE_LOOKUP=true` zet het aan. Per dag zoekt de worker dan op welke wegen de route volgt en wat hun ondergrond is, uit OpenStreetMap via de Overpass-API (`MOVE_OVERPASS_URL`). De eerste en laatste 200 m van elke dag gaan niet mee (een route kan thuis beginnen; van een korte route hoogstens een kwart aan elke kant), en een lange route gaat in delen van hoogstens 1000 punten (50 tot 100 km). Vóór elke vraag leest de worker `/api/status` en wacht hij tot de server een slot vrij heeft (hoogstens 5 minuten; een server zonder statuspagina krijgt 5 s pauze). Een deel waarvoor de server te druk is, probeert hij tot drie keer, met 30 s of de `Retry-After` van de server ertussen; een deel waar de server mee stopt (uit de tijd of het geheugen), knipt hij doormidden, tot 125 punten. De vragen gaan één voor één. PostGIS knipt de route in stukjes van 25 m en koppelt elk stukje aan de dichtstbijzijnde weg binnen 20 m (eerst de tien dichtstbijzijnde via een ruimtelijke index, dan in meters). De OSM-tag `surface` bepaalt de klasse: *Asfalt / verhard*, *Klinkers / kasseien*, *Gravel*, *Onverhard* of *Onbekend*. Zonder `surface` schat Move het uit `tracktype` (grade1 verhard, grade2–3 gravel, grade4–5 onverhard) of uit het soort weg (doorgaande wegen, `unclassified` en woonstraten verhard). Een kruisende weg van één stukje breekt een stuk niet af. De uitkomst staat in `plan_day_surfaces` (stukken van de dag in fracties van de route), dus hij werkt ook offline. Een nieuwe of gewijzigde dag krijgt de status *wordt opgehaald*; de worker probeert elke twee minuten tot twintig dagen. Een vraag die de server weigert of niet afkrijgt, telt als poging; na vijf pogingen staat de dag op *mislukt*. Blijft de server druk (429, 5xx, geen antwoord), dan telt dat niet mee: de ronde stopt en de worker laat de server 4 minuten met rust, daarna steeds twee keer zo lang tot een uur, of zo lang als de server vraagt (`Retry-After`). Wacht een terugzetactie van een back-up, dan stopt de ronde na de dag die bezig is. Splitsen en samenvoegen nemen de ondergrond mee, zonder nieuwe opvraag, ook als de dag nog wacht; de lijn tussen twee dagen die niet op elkaar aansluiten, wordt *Onbekend*. Op de kaart kleurt de schakelaar *Ondergrond* de routes; de dagen zelf worden dan grijs, zodat een dag zonder ondergrond niet als ondergrond wordt gelezen. Linksonder staan per klasse km en procent en, in het grijs, de dagen die nog geen gegevens hebben; dezelfde kleuren komen als band onder het hoogteprofiel. De dagpagina toont de verdeling in procenten en heeft een knop *Ondergrond opnieuw ophalen*. Overpass krijgt alleen het gebied rond de route en het adres van de server, geen namen of gebruikers.
- **Op je telefoon.** Move is een web-app die je via *Zet op beginscherm* (Safari) of *App installeren* (Chrome) als app opent, zonder adresbalk. Dat werkt alleen via https. Met *📥 Offline bewaren* op een planning bewaart de telefoon de planning, alle dagpagina's, kaartlijnen, hoogteprofielen, waypoints en notities, zodat je ze zonder verbinding kunt bekijken; een gele balk zegt dan dat je de bewaarde versie ziet. Kaartdelen blijven alleen bewaard als je ze eerder hebt bekeken: Move downloadt geen kaartdelen vooruit (gebruiksregels van OpenStreetMap). Zonder verbinding kun je niets opslaan; een notitie die je typt, blijft als concept bewaard. Andere pagina's tonen offline een lijst met de bewaarde planningen. Uitloggen wist de bewaarde planningen en concepten op dat apparaat; logt er iemand anders in op dat apparaat (bijvoorbeeld na een verlopen sessie), dan gebeurt hetzelfde. Is er verbinding, dan wacht Move op de server, ook als die traag is, zodat je nooit stilletjes een oude versie ziet.
- **Route bewerken.** De route van een dag verander je in een eigen editor: *✏ Route bewerken* op de dagpagina. Boven de kaart staan de gereedschappen *Verleggen*, *Verlengen*, *Inkorten*, *Stuk eruit* en *Omdraaien*, de keuze *Nieuwe stukken via* (op een breed scherm met de naam klein erboven), en rechts *↶*, *↷*, *Weggooien* en *Opslaan*; op een breed scherm zo veel mogelijk op één rij. De gereedschappen zijn één groep knoppen met een grijze rand die ook in fel licht te zien is. *Verleggen*: tik op het begin en het eind van een stuk (ze springen op de route) en sleep het ✏-punt, of tik op de kaart, naar waar de route langs moet. *Stuk eruit*: tik op het begin en het eind van het stuk dat weg moet; Move verbindt de twee punten (recht als ze hoogstens 50 m uit elkaar liggen, anders via BRouter). *Verlengen*: sleep A (begin) of B (eind) naar een nieuwe plek; BRouter zoekt de weg van die plek naar het begin, of van het eind naar die plek. *Inkorten*: tik op de route; een popup zegt hoeveel er vóór en na die plek ligt en haalt het begin of het eind eraf (minstens 50 m van de randen, minstens 100 m blijft over). Elke knop noemt ook wat er overblijft, en wie hem aanwijst (of met het toetsenbord bereikt) ziet rood gestreept op de kaart wat eraf gaat. *Omdraaien* laat de route andersom lopen. Nieuwe stukken komen van BRouter (`MOVE_BROUTER_URL`, standaard brouter.de, profiel `MOVE_BROUTER_PROFILE`, standaard `trekking`); de voorvertoning toont het nieuwe stuk blauw gestreept op een witte rand, een kleur die verder nergens op de kaart staat. Past het stuk niet in beeld, dan zoomt de kaart erheen; de popup staat erboven, zodat hij het stuk niet bedekt. Hij toont afstand en klimmen *nu*, *straks* en het *verschil* in een tabel (afstand altijd met één decimaal), de ondergrond nu en straks als twee balken met één legenda, en *Toepassen* / *Annuleren*. Move vraagt bij toepassen opnieuw, in plaats van de voorvertoning te vertrouwen. BRouter krijgt alleen de gekozen punten, geen namen of de rest van de route. Een stuk is minstens 50 m. Elke wijziging is een stap in een **concept**: de dag houdt zijn route tot je opslaat. *↶* en *↷* (ook Ctrl+Z en Ctrl+Y) gaan stappen terug en weer vooruit; een nieuwe stap na ↶ vervangt de ongedane. De zijbalk begint als de dagpagina: klein *Route bewerken* boven de naam van de dag met zijn kleur, en één regel met afstand, ↑ klimmen en ↓ dalen, elk met het verschil met de opgeslagen route tussen haakjes (*gelijk* als het verschil op nul afrondt); de uitleg van de editor is ingeklapt onder *Hoe werkt de editor?*. *Omdraaien* doet zijn werk meteen en staat daarom na een scheidingslijn, apart van de gereedschappen die je kiest; de opgeslagen route staat als brede, lichtgrijze band onder het concept, en met de ondergrond aan heeft het concept een smalle rand in de kleur van de dag om de (dan smallere) ondergrondkleuren, zodat de route niet breder is dan elders (zonder ondergrond ziet het concept eruit als elke dag), zodat asfalt in het concept niet op de opgeslagen route lijkt; zodra het concept afwijkt, noemt de legenda van de ondergrond ze allebei. Het hoogteprofiel en de ondergrond (altijd aan, ook als band onder het profiel) volgen het concept. De ondergrond schuift mee: stukken vóór en na een wijziging houden hun ondergrond, een nieuw stuk krijgt die van de wegen die BRouter volgt (OSM-tags per blok weg, ingedeeld zoals bij het ophalen), omdraaien spiegelt hem, inkorten houdt het deel dat blijft. Stuurt BRouter geen wegen mee, of had de dag nog geen ondergrond, dan is hij onbekend en haalt de worker hem na opslaan opnieuw op. *Opslaan* maakt het concept de route van de dag (klimmen opnieuw berekend) en bewaart het als één **versie** met de stappen als omschrijving; *Weggooien* laat de dag zoals hij was. De editor toont de opgeslagen versies (hoogstens 20 per dag) met *Terugzetten*, dat een oude versie als nieuwe stap in het concept zet. Op de dagpagina zet *↶ Vorige versie terugzetten* de route van vóór de laatste keer opslaan terug (niet zolang er een concept open staat); die vorige versie staat daar als brede, lichtgrijze band op de kaart; de andere dagen zijn er dun en lichtgrijs. Splitsen of samenvoegen wist de versies en een open concept van die dagen; hun routes gaan eerst naar het archief. Een stap gaat op de achtergrond naar de server: de pagina laadt niet opnieuw, de kaart en de uitsnede blijven staan, en alleen de route (met etappes en de grijze opgeslagen route), het hoogteprofiel, de ondergrond en de zijbalk worden opnieuw getekend. Het gekozen gereedschap blijft aan. Stappen gaan na elkaar naar de server, elk op de route van de vorige, zodat snelle tikken bij Tekenen niet verloren gaan (een rondje markeert waar de route nog heen komt). De uitleg van het gekozen gereedschap staat in de balk bovenaan de kaart (zonder gereedschap staat daar niets); een geweigerde stap toont daar de reden in rood, en in de zijbalk. Een popup met alleen een melding heeft een sluitknop. Een schermlezer hoort na elke stap de status en de nieuwe afstand in een eigen statusregel; de zijbalk zelf wordt niet voorgelezen. *Opslaan* en *Weggooien* gaan naar de dagpagina. Met de iconen *Profiel* (een berglijn) en *Zijbalk* (een paneel) aan het eind van de balk, apart van de acties, verberg je het hoogteprofiel of de zijbalk (nog een klik toont ze weer); de browser onthoudt die keuze. Met een gereedschap aan gaat een tik op een waypoint naar de route eronder. Een open popup gaat voor de legenda van de ondergrond, die zolang verdwijnt (ook op de plan- en dagpagina), zodat hij op een telefoon de knoppen niet bedekt. Op een smal scherm (tot 50rem) staan de gereedschappen in één rij die opzij schuift (rechts vervaagd zolang er meer komt), alle knoppen minstens 44 px; afstand en klimmen met hun verschil, *Profiel*, *↶*, *↷* en *Opslaan* staan in een balk die onderaan het scherm blijft. *Zijbalk* is er dan niet (de zijbalk staat onder de kaart) en *Concept weggooien* staat in de zijbalk. Liggend is de kaart zo hoog als het scherm boven die balk. *Profiel* en *Zijbalk* hebben, net als de schakelaars op de kaart, een groene ring als ze aan staan; alleen het gekozen gereedschap en *Opslaan* zijn groen gevuld. De editor werkt alleen online: de service worker bewaart hem niet.
- **Steunpunten en etappes.** Een route is een rij **etappes** tussen **steunpunten**. Een etappe is *vast* (zoals geïmporteerd uit GPX), *via BRouter* (met een profiel) of *recht* (een rechte lijn, voor een veerpont of een pad dat niet op de kaart staat). Een geïmporteerde route is één vaste etappe; pas waar je hem wijzigt, ontstaan nieuwe etappes. Elk nieuw stuk is een etappe: *Verleggen* geeft er één van het begin naar het ✏-punt en één verder naar het eind, *Verlengen* en *Tekenen* één aan het begin of eind, *Stuk eruit* één (recht als de uiteinden hoogstens 50 m uit elkaar liggen). Boven de kaart kies je bij *Nieuwe stukken via* het profiel voor nieuwe etappes (Fiets (toer) = `trekking`, Racefiets = `fastbike`, Gravelfiets = `gravel`, Mountainbike = `mtb`, Kortste weg = `shortest`, Wandelen = `hiking-mountain`; het profiel uit `MOVE_BROUTER_PROFILE` staat bovenaan) of, onder *Zonder wegen*, *Rechte lijn*. Bij *Inkorten* en *Steunpunten*, die zelf geen nieuwe etappes leggen, is die keuze grijs. De editor begint met het profiel van de laatste etappe via BRouter. *✚ Tekenen*: elke tik op de kaart is een nieuwe etappe aan het eind, meteen toegepast (met ↶ terug te draaien). *● Steunpunten* toont de etappes (doorgetrokken via BRouter, gestreept recht, gestippeld vast, op een witte rand boven de ondergrond) en genummerde steunpunten; een steunpunt aan een vaste etappe is grijs met een gestippelde rand. Sleep een steunpunt en BRouter legt de etappes ernaast opnieuw, elk met zijn eigen profiel (een rechte blijft recht); dat kan alleen als geen van beide vast is. Een tik op een steunpunt opent een popup met *Weghalen*: de twee etappes worden er één, gelegd zoals de eerste. Een tik op een etappe opent een popup met zijn nummer, lengte en hoe hij gelegd is (*Stuk 2 · 4,1 km · Gravelfiets*). Daar leg je hem opnieuw met een gekozen profiel (*Opnieuw leggen*, ook een vaste), maak je hem recht (*Recht maken*, niet bij een rechte) of zet je er een steunpunt bij (*Steunpunt hier*; niet op een vaste, minstens 20 m van de steunpunten ernaast). Deze wijzigingen gaan zonder voorvertoning: elke stap is ongedaan te maken, en zo vraagt Move BRouter één keer per etappe. Tekenen en Steunpunten blijven aan na een stap, met hetzelfde profiel. Etappes worden bewaard in `plan_day_legs` (een dag zonder rijen is één vaste etappe) en bij elke versie; ze schuiven mee bij omdraaien, inkorten, splitsen en samenvoegen (het rechte stuk tussen twee samengevoegde dagen is een rechte etappe). Twee vaste etappes achter elkaar zijn er één.
- **Eigen routes, alternatieven en archief.** Elke route heeft een eigenaar: wie de dag toevoegt (uit GPX of getekend), of de maker van de tocht voor dagen van vóór deze regel. Alleen de eigenaar van de route en de maker van de tocht veranderen hem: bewerken in de editor, *Vorige versie terugzetten*, splitsen, samenvoegen (beide dagen) en de dag verwijderen. Waypoints, notities, workouts, de naam en de volgorde van dagen blijven voor iedereen die de tocht ziet. Wie de route niet mag veranderen, maakt een kopie: *⧉ Kopiëren en bewerken* op de dagpagina maakt een **alternatief** van de opgeslagen route (met ondergrond, etappes en klimmen), van jou, met de naam „jouw naam: naam van de dag” (een kopie van je eigen alternatief houdt zijn naam; bestaat de naam al bij die dag, dan komt er „(2)”, „(3)” achter), en opent het in de editor. Een alternatief heeft zijn eigen concept en versies; de editor is dezelfde (onder `/days/{id}/alternatives/{id}/editor`), maar zegt het steeds: bovenaan de kaart staat *Jouw alternatief* of *Alternatief van naam* met „de route van de dag blijft zoals hij is” (op een telefoon alleen het eerste), in de zijbalk boven de naam hetzelfde met de dag, en het kleurblokje is hol. Opslaan gaat naar de alternatieven op de dagpagina. Wie een editor opent van een route die niet van hem is, of van een alternatief dat er niet meer is (een oude link, de terugknop), komt op de dagpagina met een melding die zegt van wie de route is, of dat het alternatief in het archief staat. Op de dagpagina staan de alternatieven onder *Alternatieven*, met de naam en daaronder wie ze maakte, afstand, klimmen en datum. De knoppen staan voor iedereen in dezelfde volgorde: *✏ Bewerken*, *⧉ Kopiëren* (iedereen) en *✏ Naam*, *Weghalen* rechts, en op een eigen regel over de volle breedte *✓ Gebruiken als route van de dag*. Bewerken, Naam en Weghalen zijn voor de eigenaar van het alternatief of de maker van de tocht, kiezen voor de eigenaar van de route van de dag of de maker van de tocht; ontbreekt er iets, dan zegt een regel onder de kop wie het mag (één persoon één keer genoemd: „admin (eigenaar van de route en maker van de tocht)”). Wie een alternatief in de lijst aanwijst of met het toetsenbord bereikt, ziet zijn lijn op de kaart naar voren komen, vol en breed; een tik op de lijn markeert het in de lijst. Na weghalen staat de melding in de sectie zelf, met een link naar die route in het archief; na kiezen staat bovenaan dat de vorige route in het archief staat, met een link. Onder de alternatieven staat „Vervangen en weggehaalde routes staan in het 🗄 Archief (N).” (alleen als het archief niet leeg is). Kiezen maakt het alternatief de route van de dag (met zijn ondergrond, etappes en klimmen, en zijn eigenaar als eigenaar van de route) en gooit een open concept op de oude route weg. Niets verdwijnt daarbij: de oude route gaat naar het **archief** van de tocht, net als een weggehaald alternatief, de route en notities van een verwijderde dag (met de alternatieven van die dag), en de routes en alternatieven van vóór splitsen of samenvoegen. *🗄 Archief (N)* onder de dagen opent het archief: een kaart met de dagen dun eronder en de gearchiveerde routes grijs gestreept op een witte rand erboven, en een lijst met naam, reden (*Vervangen*, *Weggehaald*, *Verwijderde dag*, *Vóór splitsen*, *Vóór samenvoegen*; ook als knoppen om op te filteren, „Alle (2)”, alleen als er meer dan één reden is), afstand, klimmen, van welke dag, datum en wie hem archiveerde. Een route kiezen in de lijst of op de kaart toont hem als holle lijn boven alles en opent zijn acties: *↶ Terughalen* als alternatief van een gekozen dag (standaard de dag waar hij vandaan kwam; eronder staat dat het een alternatief van jou wordt en de route van de dag blijft, zodat terughalen nooit zelf een route vervangt), *＋ Nieuwe dag* met ernaast „achteraan de tocht, met de notities”, *⬇ GPX*, en voor wie de route had of de maker van de tocht *✏ Naam* en *Definitief verwijderen*; anderen lezen wie dat mag. Een link naar `#archived-{id}` kiest die route bij het openen. Terughalen haalt de route uit het archief. Bovenaan staat één terugknop: *← Terug naar* de dag waarvan je het archief opende (`?day=`, met de dagnaam zoals op de kaart: „Dag 2: …” zonder extra nummer), met daaronder klein „naam van de tocht › Archief”; anders terug naar de tocht. Na een actie in het archief blijft die terugweg staan. Een tik op een dag op de kaart van het archief opent die dag. Ook hier staat de schakelaar *Street View*: staat hij aan, dan opent een tik op een dag of een gearchiveerde route Google Street View op het dichtstbijzijnde punt van die lijn. Op de kaart van een dag en in de editor staat linksonder **Routes op de kaart**: vinkjes voor de route zelf (*Route van de dag*, in de editor *Concept*), *Vorige versie* of *Opgeslagen route*, in de editor van een alternatief *Route van de dag* (holle lijn: donker met een witte kern), *Alternatieven* (donkerblauw gestippeld op een witte rand), *Andere dagen* en *Archief* (standaard uit, pas dan opgehaald; op de dagkaart met een brede witte rand die onder de dag uitsteekt). Elke regel begint met een voorbeeld van zijn lijn; achter *Alternatieven* en *Archief* staat hoeveel het er zijn. Zo vergelijk je routes die over elkaar liggen. De browser onthoudt de keuzes; de route zelf staat bij het openen altijd aan. In de editor en op een telefoon begint het paneel dicht (▸; open ▾). Op een telefoon is het een knop *☰ Routes op de kaart* die het over de volle breedte opent, met de vinkjes in twee kolommen boven de knop, zodat je het altijd weer dicht kunt doen. Overal heet het ding zelf een *tocht*; *Planning* is het menu.
- **Nieuwe dag tekenen.** Onder de dagen van een tocht staat *✚ Nieuwe dag tekenen*: een kaart met de dagen van de tocht, waarop je het begin (A) en het eind (B) tikt en bij *Nieuwe stukken via* een profiel of *Rechte lijn* kiest, dezelfde keuze als in de editor. *Dag maken* voegt achteraan een dag „Getekende dag” toe (bron „Getekend in Move”), met de ondergrond van BRouters wegen en echte hoogtes als BRouter de weg legde, en opent hem in de editor met *Tekenen* aan.
- **GPX downloaden.** *⬇ Hele tocht als GPX* onder de dagen geeft één GPX 1.1-bestand met elke dag als track (`<trk>` met naam „1. Dag 1”, in de volgorde van de dagen, met hoogte als die er is) en alle waypoints van de tocht (`<wpt>` met naam, notitie als `<desc>`, de soort als `<type>` en een Garmin-symbool als `<sym>`: Campground, Lodging, Bakery, Shopping Center, Restaurant, Drinking Water, Bike Shop, "Flag, Blue"; bij het inlezen geven die symbolen dezelfde soort terug). *⬇ GPX van deze dag* op de dagpagina geeft die ene dag met de waypoints tot 1 km van de route. Het bestand heeft de opgeslagen route, niet een concept uit de editor. De bestandsnaam is de naam van de tocht (en de dag), met een gewone ASCII-naam erbij voor oude programma's.
- **Schakelaars op de kaart.** Rechtsboven op de kaart van een planning en een dag staan *🔍 Routes in de buurt*, *🛣 Ondergrond*, *➕ Waypoint toevoegen*, *🚶 Street View* en (op de planning) *✂ Route splitsen*. Op een smal scherm (tot 640 px) zijn het vierkante iconen, net als de zoomknoppen; de naam staat in de tooltip en is er voor schermlezers, en het aantal routes in de buurt staat als badge op de hoek. Op een aanraakscherm zijn de schakelaars, de zoomknoppen, 📍 en de knoppen in popups minstens 44 × 44 px. Op een breed scherm staan de schakelaars in twee blokken van gelijke breedte: wat de kaart toont (*Routes in de buurt*, *Ondergrond*) en wat een tik op de kaart doet (*Waypoint toevoegen*, *Street View*, *Route splitsen*). Een schakelaar die aan staat (en 📍 terwijl hij je volgt) krijgt een donkergroene ring op een lichtgroen vlak, ook in fel licht te zien. Op een telefoon komt het formulier voor een nieuw waypoint bovenaan de kaart, en de knoppen op de kaart wijken zolang het open is. De uitleg van een modus (waypoint toevoegen, Street View, splitsen) staat zolang die aan staat in een balk bovenaan de kaart. Er staat steeds hoogstens één modus aan. Een dag heet op de kaart en in het profiel naar zijn naam; alleen als die niet met *Dag N* begint, staat het nummer ervoor (*2. Bos*). *Annuleren* in een popup is omlijnd, naast de groene knop die het doet. Het aantal routes in de buurt staat alleen op de schakelaar zolang die aan staat. Waypoints die elkaar overlappen, komen naar voren als je ze aanwijst of met het toetsenbord bereikt. Wie in het systeem om minder beweging vraagt, krijgt kaarten zonder zoom- en vervaganimaties.
- **Street View.** Met *🚶 Street View* aan opent een tik op de kaart Google Maps in Street View. Een tik op een route (ook een grijze andere dag) gaat naar het dichtstbijzijnde punt van de lijn, kijkend in de richting van de dag. Een tik ernaast, of op een route in de buurt, gaat naar die plek zelf; Google kiest dan de kijkrichting. Een waypoint opent ook dan zijn eigen popup. Dat gaat in een nieuw tabblad, op een telefoon in de Google Maps-app als die er is, met een gewone Google Maps-link (`map_action=pano`, zonder API-sleutel). Is daar geen beeld, dan kiest Google het dichtstbijzijnde. Google krijgt alleen de plek waarop je tikt. De schakelaar staat standaard uit en is er voor iedereen die de planning ziet. In de route-editor staat hij er ook, zodat je kunt kijken voor je een stuk verlegt, ook naar een weg waar de route nog niet langs gaat: Street View en een gereedschap staan daar nooit tegelijk aan (Street View aanzetten zet het gereedschap uit, een gereedschap kiezen zet Street View uit), zodat een tik op de route óf kijken óf wijzigen is. Bij het tekenen van een nieuwe dag ontbreekt hij.
- **Waar ben ik?** De knop 📍 op de kaart van een planning of dag toont je plek (met GPS, alleen na toestemming en alleen in de browser; Move slaat je plek niet op). Een paneel noemt de dag waarvan de route het dichtst bij is, hoeveel km je van die dag hebt gedaan en nog moet, hoe ver je naast de route zit (vanaf 150 m) en het volgende waypoint langs de route (binnen 500 m ervan) met de afstand ernaartoe. Ook dit werkt offline en alleen via https.

## 10. Schermen (Nederlandstalige UI)

1. **Dashboard** van de ingelogde gebruiker zelf: deze week tegenover vorige week, CTL/ATL/TSB, de richtlijn-check, de laatste workouts en de synchronisatiestatus.
2. **Workouts**: een tabel met filters, sortering en paginering.
3. **Workoutdetail**: kaart, grafieken (hartslag, snelheid, hoogte, cadans en vermogen tegen de tijd), DFA-α1 (HRVT1, mediaan, tijd per α1-zone en een grafiek van α1 en hartslag per venster) als er RR-intervallen zijn, tijd per zone, rondes en afgeleide metrics.
4. **Kaart**: zie §9.
4a. **Planning**: zie §9.1.
5. **Analyses**: tabbladen voor 8.1 t/m 8.6, met grafieken en een korte toelichting in gewone taal bij elke grafiek.
6. **Competitie**: wie sport de meeste uren in een kalenderjaar (1 januari t/m 31 december). Alle sporten tellen mee; een persoon is de eigenaar van de accounts (een gebruiker of de beheerder) en heet in stand en grafieken naar de naam van zijn account(s). Bovenaan een scorebord: per persoon de uren, de voorsprong of achterstand en (lopend jaar) de extra uren per dag om gelijk te komen, met een tabel van deze week, deze maand, gemiddelde per week, dagen gesport en een prognose voor 31 december. Daarna per sport een samenvatting: wandelen en fietsen met totale afstand, gemiddelde afstand per workout en gemiddelde snelheid (totale afstand / totale duur); spinnen met totale duur, gemiddelde TRIMP (zonder uitschieters boven 200) en gemiddelde PTE. Tot slot naast elkaar balken per persoon (uren sinds 1 januari, per sport een tint van de kleur van de persoon) en bij twee personen het verschil in uren per dag (wie staat voor). Alleen voor de beheerder en voor gebruikers die *Mag alles zien* hebben.
7. **Spinnen**: een spinles die twee mensen samen reden, naast elkaar. Twee spinworkouts van verschillende personen horen bij elkaar als ze minstens de helft van de kortste workout tegelijk liepen. Twee hartslaggrafieken op de kloktijd van de sessie (in bpm en als % van ieders eigen HRmax), de samenhang van de curves (Pearson r), DFA-α1 van beiden in één grafiek (per venster van 2 minuten op de kloktijd, met gaten voor vensters zonder α1 en de α1-grenzen van ieder; een keuzevak toont in plaats daarvan Suunto's ddfa van het horloge, gemiddeld per 30 s) en een vergelijking: duur, gemiddelde en hoogste hartslag, HRmax, gemiddeld en hoogste % HRmax, zwaarste 5 minuten, hartslagdrift, TRIMP, trainingseffect (PTE), energie en hersteltijd volgens Suunto, en de tijd per zone (ieder met eigen zones). Onderaan de Banister-TRIMP van ieder in alle gezamenlijke sessies als punten over de tijd, met de gekozen sessie in een afwijkende kleur; waarden boven 200 vallen als uitschieter weg. Een keuzevak toont in plaats daarvan Suunto's PTE. Alleen voor wie *Mag alles zien* heeft.
8. **Accounts**: beheer, profiel en synchronisatiegeschiedenis.
9. **Instellingen**: gebruikers, standaard zonemodel, synchronisatie-interval, sporttypekoppeling en of pilates als spierversterkend telt. Onderaan een SQL-veld voor de beheerder: één commando tegelijk, standaard alleen lezen, schrijven alleen met *Wijzigingen toestaan*; hoogstens 500 rijen en 30 seconden.

De UI haalt data op via JSON-endpoints onder `/api/...`. Die endpoints zijn ook los te gebruiken en staan in de automatische OpenAPI-documentatie.

## 11. Projectstructuur

```
move/
  config.py            # instellingen (pydantic-settings)
  db/                  # engine, sessie, modellen
  sportstracker/       # API-client, login, rate limiting
  importer/            # FIT- en GPX-parsers, opslag van ruwe bestanden, sync-orkestratie
  cleaning/            # datakwaliteit (8.8)
  analysis/            # pure analysefuncties (8.1–8.7)
  geo/                 # route-opbouw, overlapdetectie, heatmap-query's
  planning/            # planningen: GPX lezen, waypoint-soorten, import in een planning
  web/
    routes/            # FastAPI-routers per scherm
    api/               # JSON-endpoints
    templates/
    static/
  worker.py            # scheduler-ingang
migrations/            # Alembic
tests/
  fixtures/            # geanonimiseerde of synthetische JSON-, FIT- en GPX-bestanden
docs/
  api-notes.md         # bevindingen over de Sports Tracker API (fase 0)
scripts/
  explore_api.py       # verkenningsscript voor fase 0
docker-compose.yml
Dockerfile
.env.example
pyproject.toml
```

## 12. Fasering en acceptatiecriteria

Werk per fase. Commit en push na elke afgeronde fase (zie `CLAUDE.md`).

**Fase 0: API verkennen** ✅ afgerond, zie `docs/api-notes.md`
- `scripts/explore_api.py` logt in, haalt de lijst met workouts op en downloadt van elke sport één JSON-, FIT- en GPX-bestand.
- `docs/api-notes.md` beschrijft de echte endpoints, velden, eenheden en de `activityId`'s.
- De testfixtures zijn geanonimiseerd: coördinaten verschoven of synthetisch, geen echte namen of sleutels.

**Fase 1: Basis** ✅ afgerond
- Docker Compose start `db`, `app` en `worker`. `/health` geeft 200 terug.
- De Alembic-migratie maakt het volledige schema aan.
- `tests/test_function_length.py` faalt zodra er een functie langer dan 20 regels is.
- ruff en pytest slagen.

**Fase 2: Import** ✅ afgerond
- Accounts beheren in de UI, met versleutelde opslag van geheimen. De app zelf is beveiligd met inloggen en CSRF-bescherming.
- Volledige en incrementele synchronisatie voor meerdere accounts. Dubbel draaien levert geen dubbele records op.
- FIT-parsing met opschoning, vulling van `workout_samples` en `route`, en opslag van ruwe bestanden. GPX valt af: FIT is de enige bron voor tijdreeksen (zie §5 en `docs/decisions.md`).
- Tests met gemockte HTTP (respx): geen live API-aanroepen in de tests.

**Fase 3: Workouts** ✅ afgerond
- Lijst- en detailscherm met grafieken en tijd per zone.
- JSON-endpoints `/api/workouts`, `/api/workouts/{id}/series` en `/api/workouts/{id}/route`, gedocumenteerd in OpenAPI (`/docs`).

**Fase 4: Kaart** ✅ afgerond
- Losse routes en een heatmap op basis van overlap, zoals beschreven in §9. Er is een test voor de overlapdetectie en voor het tellen per workout.
- JSON-endpoints `/api/map/summary`, `/api/map/heatmap` en `/api/map/routes`.

**Fase 5: Analyses** ✅ afgerond
- Alle analyses uit §8 zijn als pure functies gebouwd en hebben unittests met handberekende verwachte waarden.
- Er is een analysescherm met toelichting, plus het dashboard en het instellingenscherm (§10).
- JSON-endpoints `/api/analyses/{tabblad}`.

**Fase 6: Afronding** ✅ afgerond
- `README.md` met installatie, `.env`-uitleg, het toevoegen van een account en de back-up (nachtelijk door de worker, terugzetten op *Instellingen*).
- De prestatietest uit §7 is gedaan en de resultaten staan in `docs/performance.md` (`scripts/performance_test.py`).

## 13. Buiten scope

- Data terugschrijven naar Sports Tracker.
- Mobiele app.
- Andere bronnen (Strava, Garmin). Ontwerp de importer wel zo dat je later een bron kunt toevoegen (een `Source`-interface).
