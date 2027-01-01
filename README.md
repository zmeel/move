# Move

Move haalt workouts op van één of meer sports-tracker.com-accounts (Suunto), slaat ze op in PostgreSQL/PostGIS en toont analyses en kaarten. Het draait in Docker, bijvoorbeeld op een Synology NAS.

De volledige functionele beschrijving staat in [`SPEC.md`](SPEC.md), keuzes in [`docs/decisions.md`](docs/decisions.md) en de werkafspraken in [`CLAUDE.md`](CLAUDE.md).

## Wat zit erin

- **Workouts**: lijst met filters; per workout route, grafieken, tijd per hartslagzone en ronden.
- **Kaart**: alle routes, als heatmap of als losse lijnen.
- **Dashboard en analyses**: volume, intensiteit, belasting, Beweegrichtlijn, conditie, records en vrij te kiezen grafieken.
- **Competitie en Spinnen**: uren per jaar tegen elkaar, en samen gereden spinlessen naast elkaar.
- **Planning**: tochten uit GPX. Splitsen doe je op de kaart van de tocht, de rest op een pagina per dag: samenvoegen, workouts en waypoints toevoegen. Met *✏ Route bewerken* open je een editor die de route verlegt, verlengt, inkort, een stuk eruit haalt of omdraait, en waarin je zelf tekent met steunpunten (BRouter op brouter.de zoekt de wegen, met een profiel per etappe; een recht stuk kan ook). Een nieuwe dag teken je op de kaart met *✚ Nieuwe dag tekenen*. Elke wijziging is een stap in een concept met ongedaan maken en opnieuw; pas *Opslaan* verandert de dag, en eerdere versies kun je terugzetten. Met de schakelaar *🚶 Street View* opent een tik op de route Google Street View op die plek. Een tocht of één dag download je als GPX (dagen als tracks, met de waypoints) voor je horloge of fietscomputer. Notities in Markdown, per tocht en per dag, met afvinklijsten. Gereden dagen herkent Move vanzelf. De ondergrond van de routes (asfalt, klinkers, gravel, onverhard) kan Move uit OpenStreetMap halen; je ziet hem met *Ondergrond* op de kaart. Dat staat standaard uit, omdat de worker daarvoor het gebied rond elke route naar de Overpass-API stuurt (zonder de eerste en laatste 200 m). Zet `MOVE_SURFACE_LOOKUP=true` in `.env` en start Move opnieuw om het aan te zetten; de bestaande dagen worden dan ook opgehaald. Bij *💡 Inspiratie* bewaar je GPX-routes als voorbeeld (een lange route in losse etappes wordt één route; met *⇄ Omdraaien* loopt hij andersom): Move herkent welke in de buurt van een tocht komen, en je zet ze daar als gele band onder je eigen route. Met *💡 Overnemen* in de editor neem je een stuk van zo'n band over in je route, en bij *✚ Nieuwe dag tekenen* maak je er een nieuwe dag van.
- **Gebruikers**: iedereen ziet alleen de eigen data, tenzij de beheerder *Mag alles zien* aanzet.
  Een gebruiker met *Alleen kaart en planning* heeft geen eigen accounts, doet nergens aan mee en ziet alleen de kaart (met de workouts van iedereen) en de planning.

## Installeren

Je hebt Docker met Compose v2 nodig. Op een Synology is dat Container Manager (DSM 7.2 of nieuwer).

```bash
cd /volume1/docker/move
cp .env.example .env        # vul POSTGRES_PASSWORD in (alleen letters en cijfers)
sudo chmod 600 .env         # alleen jij leest de wachtwoorden en sleutels
docker compose build
```

Maak de twee beveiligingswaarden (zie [Beveiliging](#beveiliging)) en start Move:

```bash
docker network create --subnet 172.16.90.0/24 notities-api   # eenmalig, ook zonder Notities
docker compose up -d --build
```

Scherm daarna de mappen met FIT-bestanden (GPS-routes) en back-ups af. Dit is eenmalig:

```bash
sudo chmod -R go-rwx data/rawdata data/backup
sudo ls -lnd .env data/rawdata data/backup    # controle
```

Goed is `-rw-------` bij `.env`, en `drwx------` met eigenaar `1000` (Move) bij de mappen. Heb je
in `.env` andere mappen gekozen (`MOVE_RAWDATA_PATH`, `MOVE_BACKUP_PATH`), gebruik dan die. Zie
ook [Bestandsrechten op een Synology](#bestandsrechten-op-een-synology).

Migraties draaien vanzelf. Move luistert alleen op de NAS zelf (`127.0.0.1:8000`), zodat
niemand op je thuisnetwerk over onversleuteld http inlogt. Maak Move bereikbaar via de reverse
proxy (zie [Op je telefoon](#op-je-telefoon), stap 1) en log in als `admin`. Wil je Move toch
direct op het thuisnetwerk openen via `http://<ip-van-je-nas>:8000`, bijvoorbeeld om het eerst
te proberen of omdat de proxy op een andere machine draait, zet dan `MOVE_BIND_ADDRESS=0.0.0.0`
in `.env`. Wachtwoorden gaan dan onversleuteld over je netwerk.

- **ARM-NAS** (`uname -m` geeft `aarch64`): zet in `.env` `POSTGIS_IMAGE=imresamu/postgis:16-3.5`.
- **DSM-firewall aan**: sta de subnets `172.16.89.0/24` (`MOVE_NETWORK_SUBNET`) en `172.16.90.0/24` (`notities-api`) toe. Anders bereikt de app de database of Notities niet.
- **Bijwerken**: `git pull` en dan `docker compose up -d --build`.

Alle instellingen staan met uitleg in [`.env.example`](.env.example).

## Beveiliging

```bash
# MOVE_ENCRYPTION_KEY
docker compose run --rm --no-deps app python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# MOVE_ADMIN_PASSWORD_HASH
docker compose run --rm --no-deps app python -m move.security.passwords
```

Zet beide waarden in `.env`.

- **Verander `MOVE_ENCRYPTION_KEY` nooit.** Opgeslagen sessiesleutels zijn alleen met deze sleutel te lezen.
- **Nieuw beheerderswachtwoord:** maak een nieuwe hash en start Move opnieuw.
- **Andere gebruikers** maak je aan bij *Instellingen → Gebruikers*.
- **Inlogpogingen in Notities:** zet `MOVE_NOTITIES_URL=http://notities:8080` en
  `MOVE_NOTITIES_API_TOKEN` (het token van Move uit `NOTITIES_LOG_TOKENS` van Notities) in
  `.env` en start Move opnieuw. Move praat met Notities via het Docker-netwerk
  `notities-api`, niet over het thuisnetwerk. Elke poging komt dan als regel in de notitie *Inlogpogingen Move*, bijvoorbeeld
  `2026-12-17 09:30:12 · Move · mislukt · jan · 192.168.1.20`. Wachtwoorden worden nooit
  verstuurd. Is Notities onbereikbaar, dan werkt inloggen gewoon; Move schrijft dan alleen een
  waarschuwing in het log.

## Op je telefoon

Move werkt als app op je telefoon, ook zonder verbinding voor planningen die je offline bewaart, met je plek op de kaart. Daarvoor moet Move via **https** bereikbaar zijn; via gewoon http werken offline bewaren en *Waar ben ik?* niet.

1. Maak Move bereikbaar via https, bijvoorbeeld met de reverse proxy van Synology (*Configuratiescherm → Aanmeldingsportaal → Geavanceerd → Reverse proxy*, van `https://move.jouwdomein.nl:443` naar `http://localhost:8000`) of met [Tailscale](https://tailscale.com) op de server en je telefoon (`tailscale serve --bg 8000` geeft een adres als `https://server.jouw-tailnet.ts.net`). Een andere reverse proxy met een certificaat (Caddy, Traefik) kan ook.
2. Zet `MOVE_SECURE_COOKIES=true` in `.env`. Move stuurt dan ook HSTS mee, zodat de browser een jaar lang alleen nog https gebruikt voor Move.
3. **Achter een reverse proxy:** zet ook `FORWARDED_ALLOW_IPS=172.16.0.0/12` in `.env`. Zonder die regel ziet Move elke bezoeker met het adres van de proxy, en dan blokkeren tien foute inlogpogingen van één persoon het inloggen voor iedereen, een kwartier lang. Met de regel gelooft Move het adres dat de proxy meestuurt (`X-Forwarded-For`; DSM doet dat vanzelf), maar alleen als het verzoek uit het Docker-netwerk komt, waar een proxy op dezelfde NAS vandaan komt. Gebruik nooit `*`: dan gelooft Move het adres dat de bezoeker zelf meestuurt, en kan iemand de blokkade omzeilen en onbeperkt wachtwoorden proberen. Draait de proxy op een andere machine, zet dan het adres van die machine in plaats van `172.16.0.0/12`, en `MOVE_BIND_ADDRESS=0.0.0.0`.
4. Start Move opnieuw met `docker compose up -d`.
5. Open Move op de iPhone in Safari, tik op *Deel* en kies *Zet op beginscherm*. Op Android: *App installeren* in Chrome.
6. Open een planning en tik op *📥 Offline bewaren* voor je vertrekt. Bekijk ook even de kaart van de gebieden waar je heen gaat: alleen kaartdelen die je hebt gezien, zijn offline te zien.

## Account toevoegen

Move logt in met de **sessiesleutel** van sports-tracker.com:

1. Log in op sports-tracker.com en open de ontwikkelaarstools (`F12`), tabblad *Netwerk*.
2. Ververs de pagina en kopieer bij een verzoek naar `api.sports-tracker.com` de header `STTAuthorization`.
3. Plak de sleutel in Move bij *Accounts → Account toevoegen*.

De eerste synchronisatie haalt alle FIT-bestanden op, met één verzoek per seconde (2800 workouts duren ongeveer een uur). Daarna synchroniseert Move elke 6 uur. Vul op de accountpagina ook een **profiel** in (HRmax, rusthartslag, gewicht). Zonder profiel berekent Move geen TRIMP of richtlijnminuten.

## Bestandsrechten op een Synology

Een gedeelde map zoals `docker` kan alle DSM-accounts leesrechten geven, en nieuwe bestanden nemen
die over. `chmod` op een bestand of map vervangt die overgenomen rechten door gewone Linux-rechten.
Zo controleer je dat:

```bash
sudo /usr/syno/bin/synoacltool -get .env    # goed: "It's Linux mode"
```

- De back-ups maakt Move zelf al alleen leesbaar voor de eigenaar. De database staat in een Docker-volume, buiten de gedeelde map.
- De afgeschermde mappen open je daarna niet meer met een gewoon account in File Station.
- Is de eigenaar van een map niet `1000`, start Move dan eerst opnieuw met `docker compose up -d`: dat zet de eigenaar van de map zelf goed.

## Back-up

- **Database:** de worker maakt elke nacht om 03:30 een `pg_dump` in `MOVE_BACKUP_PATH`. Terugzetten doe je op *Instellingen*.
- **Wat je zelf in Hyper Backup meeneemt:** de back-upmap, de map met FIT-bestanden (`MOVE_RAWDATA_PATH`) en `.env`.
- **Gebruik nooit `docker compose down -v`**: dat verwijdert de database.

Met de hand maak je een back-up in dezelfde map, alleen leesbaar voor Move. Move ruimt dit bestand niet op:

```bash
docker compose exec -T db pg_dump -U move -Fc move | docker compose exec -T worker sh -c 'f=/data/backup/move-handmatig.dump; touch $f && chmod 600 $f && cat > $f'
```

## Commando's

| Wat | Commando |
|---|---|
| Status en logs | `docker compose ps` / `docker compose logs -f app worker` |
| Nu synchroniseren | `docker compose exec worker python -m move.worker --sync-now` |
| Ontbrekende analyses berekenen | `docker compose exec worker python -m move.worker --compute-metrics` |
| Back-up met de hand | zie [Back-up](#back-up) |
| Tests | `docker compose run --rm --build test` |
| Stoppen | `docker compose down` |

## Pakketten bijwerken

Het image installeert de exacte versies uit `requirements.lock`. Zo draait er altijd
wat daar staat, en kan Notities elke dag controleren of er bekende kwetsbaarheden in
zitten (de notitie *Beveiligingsmeldingen*). Bijwerken naar de nieuwste versies die
`pyproject.toml` toestaat:

```bash
sudo scripts/lock_requirements.sh          # nieuwste versies naar beide lockfiles
sudo docker compose up -d --build          # opnieuw bouwen
sudo docker compose run --rm --build test  # controleren, ook de integratietests
```

Commit daarna `requirements.lock`, `requirements-dev.lock` en `requirements-build.lock`
(of laat dat Claude doen).
Bij elke versie staan de SHA-256-hashes van de pakketbestanden; het image installeert met
`pip install --require-hashes`, zodat een vervalst of gewijzigd pakket wordt geweigerd. Het
script maakt de hashes met `uv` (alleen in een tijdelijke container). Wil je alleen hashes
of een nieuw pakket toevoegen zonder de andere versies op te hogen, gebruik dan
`scripts/lock_requirements.sh --keep`. Ook setuptools, dat alleen nodig is om Move zelf te
bouwen, staat met hashes vast in `requirements-build.lock`; het image bouwt Move daarmee
(`--no-build-isolation`) en verwijdert setuptools daarna weer.
Testgereedschap (pytest, respx, ruff) staat niet in het image dat draait, maar alleen in
`requirements-dev.lock` en de aparte testcontainer `test`. Die start niet mee met
`docker compose up`. Een nieuw pakket gaat eerst
in `pyproject.toml` en daarna draai je het script; een test controleert dat de twee bij
elkaar passen.

## Ontwikkelen zonder Docker

```bash
pip install --require-hashes -r requirements-dev.lock -r requirements-build.lock && pip install --no-deps --no-build-isolation -e .
ruff check . && ruff format --check .
pytest   # integratietests draaien alleen met MOVE_DATABASE_URL
```

De integratietests maken zelf een database `<naam>_test` aan; je eigen data blijft onaangeroerd. JSON-API-documentatie staat na inloggen op `/docs`.
