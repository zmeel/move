# Backlog

Wensen van de gebruiker die later aan bod komen.

| Sinds | Wens | Toelichting |
|---|---|---|
| 2026-12-08 | Workouts van een Apple Watch importeren | Voor een vriend en het gezin: vooral hardlopen, fietsen en Hyrox. Voorkeur: geen nieuwe repository, maar een tweede bron per account in Move. De app HealthFit zet elke workout als FIT-bestand in iCloud Drive of Dropbox; de bestaande FIT-parser leest die. Uitzoeken: hartslag om de ~5 s (TRIMP en zones tijdgewogen), geen RR-intervallen, vertaling van Apple-sporten naar Move-sporten (Hyrox staat er nog niet in; nu meestal *Functional Strength Training* of *HIIT*). Eerst een voorbeeldbestand vragen; fixtures blijven synthetisch. Strava-API pas na het lezen van de voorwaarden. |
| 2026-12-10 | Gepland tegenover gedaan per dag | Gereden workouts worden sinds 2026-12-10 herkend; nog niet getoond: afstand, hoogtemeters en tijd van de workouts naast die van de geplande dag, en *gereden* op het planningsoverzicht. |
| 2026-12-10 | Planning als GPX downloaden | Alle dagen als tracks en de waypoints in één bestand, om op het horloge of in een fietscomputer te zetten. Idee van Claude, nog niet gevraagd. |

## Lage punten uit de code-review van 2026-12-10

De punten met ernst kritiek, hoog en middel zijn opgelost. Deze 21 punten wachten nog:

**Web en beveiliging**
- `isdigit()` laat een 500 toe bij bijvoorbeeld `?page=²`.
- De blokkadelijst van het SQL-veld is met een commentaar vooraan te omzeilen. Sinds de aparte consolerollen is dit minder erg, want `SET` en DDL mogen die rollen niet.
- `/docs` en `/openapi.json` staan zonder login open, en `X-Frame-Options` ontbreekt.
- Een beheerdersnaam langer dan 50 tekens breekt de planning (`notes_updated_by`, `created_by`).

**Synchronisatie, opslag en Docker**
- Ruwe bestanden worden niet gefsynct.
- De rate limit geldt per client in plaats van per account, en `Retry-After` wordt genegeerd.
- Dumps zijn leesbaar voor iedereen (0644), en `chown -R` werkt op een instelbaar pad.
- `sync_runs` groeit onbeperkt en heeft geen index.
- `start_run` kan botsen met *Nu synchroniseren*.

**Database**
- `workouts_needing_metrics` gebruikt een `NOT IN`-lijst die steeds langer wordt.
- `write_setting` werkt `updated_at` niet bij.
- De downgrade van migratie 0003 faalt zodra er data is.
- `plan_days.position` is niet uniek, wat bij gelijktijdig gebruik dubbele posities geeft.

**Planning**
- Het nummeren van delen loopt door tussen losse routes met dezelfde naam.

**Analyses**
- `classify_distribution` noemt een verdeling "piramidaal" terwijl zone 3 groter is dan zone 2.
- Efficiency factor en decoupling zijn niet naar tijd gewogen en tellen stilstand mee.
- Na een pauze telt het laatste meetpunt nog 10 s mee.
- De maandgemiddelden op *Conditie* zijn niet naar duur gewogen.
- Hardlopen en zwemmen zonder hartslag krijgen maar 4 MET.
- Het profiel staat een rusthartslag ≥ HRmax toe.
- De importer kiest het profiel op de UTC-datum, de metrics op de lokale datum.
