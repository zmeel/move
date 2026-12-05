# Move

Move haalt workouts op van één of meer sports-tracker.com-accounts (Suunto), slaat ze op in PostgreSQL/PostGIS en laat analyses en kaarten zien. De volledige specificatie staat in [`SPEC.md`](SPEC.md), de werkafspraken in [`CLAUDE.md`](CLAUDE.md).

Status: **fase 1**. De basis draait (webapp, database, achtergrondproces). Importeren volgt in fase 2.

## Installeren (bijvoorbeeld op een Synology NAS)

Vereist: Docker met Compose v2 (`docker compose version` werkt). Op een Synology is dat Container Manager (DSM 7.2 of nieuwer).

1. Haal de code op en ga naar de map:

   ```bash
   cd /volume1/docker/move
   git pull
   ```

2. Maak het instellingenbestand en vul minimaal `POSTGRES_PASSWORD` in (alleen letters en cijfers):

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

4. Start Move:

   ```bash
   docker compose up -d --build
   ```

   De eerste keer duurt dit enkele minuten (images downloaden en bouwen). De database-migraties draaien automatisch.

5. Open `http://<ip-adres-van-je-nas>:8000`. Je ziet "Move draait". De technische status staat op `/health`.

### Synology-firewall

Staat de DSM-firewall aan (*Configuratiescherm → Beveiliging → Firewall*), dan blokkeert die ook het verkeer tussen de Move-containers. In de app-log zie je dan `Database not reachable yet (connection timeout expired)`. Maak in je firewallprofiel een regel aan **boven** eventuele weigerregels:

| Instelling | Waarde |
|---|---|
| Poorten | Alle |
| Bron-IP | Specifiek IP → Subnet: `172.16.89.0`, subnetmasker `255.255.255.0` |
| Actie | Toestaan |

Dat is het vaste adresbereik van het Move-netwerk (`MOVE_NETWORK_SUBNET` in `.env`). Wil je Move vanaf andere apparaten openen, sta dan ook poort 8000 (of je `MOVE_PORT`) toe vanaf je thuisnetwerk.

## Dagelijks gebruik

| Wat | Commando |
|---|---|
| Status van de containers | `docker compose ps` |
| Logs bekijken | `docker compose logs -f app worker` |
| Stoppen | `docker compose down` |
| Bijwerken na `git pull` | `docker compose up -d --build` |
| Tests draaien | `docker compose exec app pytest` |

Waar de data staat:

| Wat | Waar | Zichtbaar in File Station |
|---|---|---|
| Database | Docker-volume `move_postgres-data` | Nee |
| Originele FIT-bestanden | Map `MOVE_RAWDATA_PATH` (standaard `./data/rawdata`, dus `/volume1/docker/move/data/rawdata`) | Ja |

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
