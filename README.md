# Move

Move haalt workouts op van één of meer sports-tracker.com-accounts (Suunto), slaat ze op in PostgreSQL/PostGIS en laat analyses en kaarten zien. De volledige specificatie staat in [`SPEC.md`](SPEC.md), de werkafspraken in [`CLAUDE.md`](CLAUDE.md).

Status: **fase 4**. Move importeert workouts van één of meer accounts, inclusief de FIT-bestanden met hartslag, GPS en hoogte. Je ziet ze in een lijst, per workout met route, grafieken, tijd per hartslagzone en ronden, en samen op een kaart met heatmap. De analyses volgen in fase 5.

## Installeren (bijvoorbeeld op een Synology NAS)

Vereist: Docker met Compose v2 (`docker compose version` werkt). Op een Synology is dat Container Manager (DSM 7.2 of nieuwer).

1. Haal de code op en ga naar de map:

   ```bash
   cd /volume1/docker/move
   git pull
   ```

2. Maak het instellingenbestand en vul `POSTGRES_PASSWORD` in (alleen letters en cijfers):

   ```bash
   cp .env.example .env
   vi .env
   ```

3. Controleer de processor van je NAS:

   ```bash
   uname -m
   ```

   Is de uitkomst `x86_64`, dan hoef je niets te doen. Is het `aarch64`, zet dan in `.env`:
   `POSTGIS_IMAGE=imresamu/postgis:16-3.5`

4. Bouw Move en maak de twee beveiligingswaarden (zie [Beveiliging](#beveiliging)):

   ```bash
   docker compose build
   docker compose run --rm --no-deps app python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   docker compose run --rm --no-deps app python -m move.security.passwords
   ```

   Zet de sleutel in `.env` achter `MOVE_ENCRYPTION_KEY=` en de regel `MOVE_ADMIN_PASSWORD_HASH=...` eronder.

5. Start Move:

   ```bash
   docker compose up -d --build
   ```

   De eerste keer duurt dit enkele minuten. De database-migraties draaien automatisch.

6. Open `http://<ip-adres-van-je-nas>:8000` en log in met `admin` en je wachtwoord. Voeg daarna een account toe (zie [Account toevoegen](#account-toevoegen)). De technische status staat op `/health`.

### Bijwerken

Haal de nieuwe versie op met `git pull` en start opnieuw met `docker compose up -d --build`. De migraties draaien vanzelf.

### Bijwerken vanaf fase 1

Draait Move al, dan heb je twee nieuwe instellingen nodig. Doe stap 4 hierboven (bouwen en de twee waarden in `.env` zetten) en start daarna opnieuw met `docker compose up -d --build`. Zonder deze waarden toont de inlogpagina welke instelling ontbreekt.

### Beveiliging

| Instelling | Waarvoor | Let op |
|---|---|---|
| `MOVE_ENCRYPTION_KEY` | Versleutelt de sessiesleutels van Sports Tracker en ondertekent het inlogcookie | Bewaar hem goed en **verander hem nooit**: opgeslagen sessiesleutels zijn alleen met deze sleutel te lezen. Is hij toch kwijt, maak dan een nieuwe en vul bij elk account de sessiesleutel opnieuw in. |
| `MOVE_ADMIN_USERNAME` | Gebruikersnaam om in te loggen (standaard `admin`) | |
| `MOVE_ADMIN_PASSWORD_HASH` | Je wachtwoord, als scrypt-hash | Het wachtwoord zelf staat nergens. Nieuw wachtwoord: maak een nieuwe hash en start opnieuw. |

### Synology-firewall

Staat de DSM-firewall aan (*Configuratiescherm → Beveiliging → Firewall*), dan blokkeert die ook het verkeer tussen de Move-containers. In de app-log zie je dan `Database not reachable yet (connection timeout expired)`. Maak in je firewallprofiel een regel aan **boven** eventuele weigerregels:

| Instelling | Waarde |
|---|---|
| Poorten | Alle |
| Bron-IP | Specifiek IP → Subnet: `172.16.89.0`, subnetmasker `255.255.255.0` |
| Actie | Toestaan |

Dat is het vaste adresbereik van het Move-netwerk (`MOVE_NETWORK_SUBNET` in `.env`). Wil je Move vanaf andere apparaten openen, sta dan ook poort 8000 (of je `MOVE_PORT`) toe vanaf je thuisnetwerk.

## Account toevoegen

Move logt bij Sports Tracker in met de **sessiesleutel** uit je browser (inloggen met e-mail en wachtwoord werkt niet via de API).

1. Log op een computer in op [sports-tracker.com](https://www.sports-tracker.com).
2. Open de ontwikkelaarstools (`F12`, Mac: `Cmd`+`Option`+`I`) en kies het tabblad *Netwerk*.
3. Ververs de pagina en klik op een verzoek naar `api.sports-tracker.com`, bijvoorbeeld `workouts`.
4. Kopieer onder *Request Headers* de waarde van `STTAuthorization`.
5. Ga in Move naar *Accounts → Account toevoegen*, geef het account een naam en plak de sleutel.

De worker begint binnen een minuut. De eerste synchronisatie haalt alle FIT-bestanden op met één verzoek per seconde; bij 2800 workouts duurt dat ongeveer een uur. De voortgang zie je op de accountpagina. Daarna synchroniseert Move elk account elke 6 uur (`MOVE_SYNC_INTERVAL_MINUTES`, aan te passen bij *Instellingen*) en haalt dan alleen nieuwe of gewijzigde workouts op.

Weigert Sports Tracker de sleutel (die verloopt na verloop van tijd), dan staat het account op *Nieuwe sleutel nodig*. Plak dan een nieuwe sleutel bij *Account wijzigen*.

Vul op de accountpagina ook een **profiel** in (geslacht, geboortejaar, gewicht, HRmax, rusthartslag). De hartslagzones rekenen met de HRmax uit het profiel dat gold op de dag van de workout; de analyses gebruiken de rest. HRmax en VO2max zijn vooraf ingevuld met wat Suunto weet. **Zonder profiel berekent Move geen TRIMP, zones op snelheid of richtlijnminuten.** Na het opslaan of wijzigen van een profiel rekent de worker de workouts van dat account binnen enkele minuten opnieuw uit.

## Workouts bekijken

*Workouts* toont alle workouts van alle accounts, 50 per pagina. Filter op account, sport en periode, en sorteer door op een kolomkop te klikken. Klik op de datum voor de details: kerngetallen, de route op de kaart, grafieken van hartslag, snelheid, hoogte, cadans en vermogen, de tijd per hartslagzone en de ronden. Tijden staan in Nederlandse tijd.

De tijd per zone uit hartslag verschijnt als bij minstens 80 % van de meetpunten hartslag is gemeten. De zones stel je in bij *Instellingen* (standaard 50–60–70–80–90–100 % van HRmax). Welke HRmax is gebruikt, staat boven de tabel: uit je profiel, anders de waarde op het horloge, anders een schatting met de formule van Tanaka (208 − 0,7 × leeftijd). Bij wandelen en fietsen zonder hartslag toont Move de zones die het uit snelheid en helling schatte, als percentage van de zuurstofreserve (%VO2R), met het label *schatting*.

Onder *Berekend door Move* staan de eigen berekeningen: waar de intensiteit vandaan komt (gemeten hartslag, geschat uit snelheid en helling, of geschat uit de MET-tabel), TRIMP, MET-minuten, matig- en zwaar-intensieve minuten, en bij wandelen de hellingsgecorrigeerde snelheid of bij fietsen het geschatte vermogen.

## Kaart

*Kaart* toont de routes van alle workouts met GPS. Filter op account, sport en periode; het gebied kies je door te schuiven en te zoomen. Overlappen twee of meer routes elkaar (binnen 25 m), dan opent de kaart met een **heatmap**, anders met **losse routes** in verschillende kleuren. Je kunt altijd wisselen.

De kleur van de heatmap is het aantal **verschillende workouts** dat door een vak van de kaart gaat, niet het aantal meetpunten. Een langzame wandeling maakt een plek dus niet heter dan een snelle fietsrit. Ingezoomd is een vak 10 m; verder uitgezoomd worden de vakken groter. Onder de kaart staat hoe groot een vak is en hoeveel workouts het drukste vak heeft. Klik in de weergave *Losse routes* op een route om naar de workout te gaan. Staan er meer dan 500 routes in beeld, dan toont Move alleen de nieuwste 500 als lijn.

Dezelfde gegevens zijn als JSON op te vragen onder `/api/...`. De documentatie staat op `/docs` (alleen na inloggen bruikbaar).

## Dashboard

De startpagina toont deze week tegenover vorige week (workouts, tijd, afstand, matig-intensieve minuten en TRIMP), of je deze week de Beweegrichtlijn haalt, je belasting van vandaag (fitheid, vermoeidheid, vorm en ACWR), de laatste vijf workouts en de synchronisatiestatus per account.

## Analyses

*Analyses* heeft zes tabbladen: **Volume** (uren per sport, actieve dagen, langste reeks, kalender), **Intensiteit** (tijd per zone, gemeten en geschat apart, en de verdeling in drie zones), **Belasting** (fitheid, vermoeidheid, vorm, ACWR en de vergelijking met Suunto TSS), **Richtlijn** (150 minuten en 2 krachtdagen per week), **Conditie** (VO2max-trend, hellingsgecorrigeerde wandelsnelheid, fietssnelheid en geschat vermogen, spinnen, rusthartslag) en **Records** per sport. Elk tabblad heeft een uitleg in gewone taal en is te filteren op account, sport en periode (standaard de laatste 12 maanden, per week, maand of jaar). Boven elk tabblad staat hoeveel workouts op gemeten hartslag rusten en hoeveel op een schatting.

De afgeleide waarden berekent de worker op de achtergrond, elke minuut een portie. Na de eerste installatie of een wijziging van een profiel of instelling kan dat bij duizenden workouts enkele minuten duren. Dezelfde gegevens staan als JSON onder `/api/analyses/{tabblad}`.

## Instellingen

Bij *Instellingen* kies je het zonemodel (% van HRmax of Karvonen, en de zes grenzen), de waarden van het fietsmodel (gewicht fiets, rolweerstand, luchtweerstand, rendement), het synchronisatie-interval, welke sporten als spierversterkend tellen (bijvoorbeeld pilates) en welke Move-sport bij een Sports Tracker-activiteit hoort. Na een wijziging van zones, fietsmodel of sportkoppeling rekent de worker de betrokken workouts opnieuw uit.

## Dagelijks gebruik

| Wat | Commando |
|---|---|
| Status van de containers | `docker compose ps` |
| Logs bekijken | `docker compose logs -f app worker` |
| Alle accounts nu synchroniseren | `docker compose exec worker python -m move.worker --sync-now` |
| Ontbrekende analyses nu berekenen | `docker compose exec worker python -m move.worker --compute-metrics` |
| Stoppen | `docker compose down` |
| Bijwerken na `git pull` | `docker compose up -d --build` |
| Tests draaien | `docker compose exec app pytest` |

Waar de data staat:

| Wat | Waar | Zichtbaar in File Station |
|---|---|---|
| Database | Docker-volume `move_postgres-data` | Nee |
| Originele FIT-bestanden | Map `MOVE_RAWDATA_PATH` (standaard `./data/rawdata`, dus `/volume1/docker/move/data/rawdata`), per account een submap `<account-id>/<workoutKey>.fit` | Ja |

Bij elke start maakt de stap `rawdata-permissions` de app-gebruiker (uid 1000) eigenaar van de rawdata-map. Daarom staat die stap in `docker compose ps -a` als *Exited (0)*. Dat is goed.

De database blijft bewaard bij `docker compose down`. **Gebruik nooit `docker compose down -v`**: dat verwijdert de database. Een back-up van de database via `pg_dump` volgt in fase 6.

## Ontwikkelen zonder Docker

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                      # integratietests worden overgeslagen zonder database
MOVE_DATABASE_URL=postgresql+psycopg://move:<wachtwoord>@localhost:5432/move pytest
```

De integratietests maken zelf een aparte database `<naam>_test` aan. Je eigen data wordt nooit aangeraakt.
