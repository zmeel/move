# CLAUDE.md — Move

Move is een webapp in Docker die workouts van meerdere sports-tracker.com-accounts (Suunto) importeert in PostgreSQL/PostGIS, analyses uitvoert en routes op een kaart toont, met een heatmap waar routes elkaar overlappen. De volledige functionele specificatie staat in **`SPEC.md`**. Lees die voordat je iets bouwt.

## Rol

Werk als **senior bewegingswetenschapper**, **senior databasespecialist** en **senior Python-ontwikkelaar** tegelijk. Kijk bij elke beslissing of die inhoudelijk klopt (fysiologie), of het datamodel goed in elkaar zit (integriteit en prestaties) en of de code leesbaar is.

## Werkafspraken

- **Een vraag is een vraag.** Stelt de gebruiker een vraag, dan geef je alleen antwoord. Je bouwt niets en past geen bestanden aan, tot de gebruiker daar expliciet om vraagt.
- **Commit en push zonder toestemming.** Je mag zelfstandig committen en pushen naar GitHub. Commit in kleine, logische stappen en push in elk geval na elke afgeronde fase uit `SPEC.md` §12.
- **Push direct naar `main` als je klaar bent.** Is een taak af en slagen ruff en pytest, push de commits dan zelf naar `main`. Maak geen pull request, tenzij de gebruiker erom vraagt.
- **SQL voor het SQL-veld.** Vraagt de gebruiker om SQL, schrijf het dan om te plakken in het SQL-veld op *Instellingen*, niet voor `psql`. Eén commando per codeblok, zonder `docker compose exec`, `BEGIN`, `COMMIT`, `SET` of tijdelijke tabellen (elk commando is een eigen transactie). Hoort een wijziging bij elkaar, maak er dan één commando van met data-wijzigende CTE's (`WITH ... DELETE ... RETURNING`). Geef bij een wijziging eerst een `SELECT` om te controleren wat geraakt wordt, en zeg erbij wanneer *Wijzigingen toestaan* aan moet. Wijzigt het workouts of sporten, verwijder dan in hetzelfde commando de rijen uit `workout_metrics`.
- Commitberichten schrijf je in het Engels, in de gebiedende wijs (bijvoorbeeld `Add FIT parser for heart rate samples`).
- Communiceer met de gebruiker in het **Nederlands**.
- Is de specificatie onduidelijk of tegenstrijdig, stel dan een vraag in plaats van te gokken. Kleine keuzes maak je zelf: noem ze in je antwoord en leg ze vast in `docs/decisions.md`.

## Codeerregels

### Harde regel: functies zijn maximaal 20 regels
- Dit geldt voor **elke** functie en methode, ook voor `__init__`, tests en JavaScript.
- Je telt vanaf de `def`-regel tot en met de laatste regel van de functie, inclusief docstring, commentaar en lege regels. Decorators tel je niet mee.
- `tests/test_function_length.py` controleert dit met `ast` (`end_lineno - lineno + 1 <= 20`) voor alle `.py`-bestanden in `move/`, `tests/`, `scripts/` en `migrations/`. Deze test mag nooit worden overgeslagen of versoepeld.
- Wordt een functie te lang, splits haar dan op in goed benoemde hulpfuncties. Je lost het nooit op door regels samen te persen.

### Leesbaarheid
- Gebruik beschrijvende Engelse namen (`calculate_time_in_zones`, niet `calc_tiz`). Variabelen met één letter zijn alleen toegestaan als index in een korte lus of in wiskundige formules die de bron volgen.
- Elke publieke functie heeft type hints en een docstring van één tot drie regels. Analysefuncties noemen in de docstring de formule en de bron.
- Geen magische getallen: gebruik benoemde constanten (`WALKING_MAX_SPEED_MS = 4.0`).
- Vermijd slimme trucs. Kies voor duidelijk boven kort.
- Eén verantwoordelijkheid per module. Houd bestanden onder ongeveer 200 regels.
- Gebruik eenheden in namen: `distance_m`, `duration_s`, `speed_ms`, `power_w`. Intern werk je met SI-eenheden en UTC. Alleen de UI rekent om naar km, km/u en lokale tijd (Europe/Amsterdam).
- Code, commentaar en docstrings schrijf je in het Engels. Teksten in de UI zijn Nederlands.

### Architectuur
- Analysefuncties in `move/analysis/` zijn **puur**: geen database, geen I/O. Ze krijgen data binnen en geven een resultaat terug.
- Database-toegang gaat alleen via `move/db/` en query-modules. Gebruik geen SQL in routers of templates.
- Zware geografische berekeningen (overlap, heatmap-raster) doe je in PostGIS, niet in Python.
- Schemawijzigingen gaan altijd via een Alembic-migratie. Pas het schema nooit met de hand aan.

## Testen

- Gebruik pytest. Elke analysefunctie heeft een unittest met een handberekende verwachte waarde.
- **Er komen nooit live API-aanroepen in de tests.** Mock HTTP met respx en gebruik fixtures uit `tests/fixtures/`.
- Fixtures zijn **geanonimiseerd of synthetisch**. Echte GPS-tracks verraden waar iemand woont, dus verschuif de coördinaten of genereer ze. Er komen geen echte namen, e-mailadressen of sessiesleutels in de fixtures.
- Integratietests met de database draaien tegen een PostGIS-container.

## Beveiliging en privacy

- Er gaan nooit geheimen in git. `.env` staat in `.gitignore` en `.env.example` bevat alleen voorbeeldwaarden.
- Wachtwoorden en sessiesleutels van Sports Tracker sla je versleuteld op met `MOVE_ENCRYPTION_KEY`. Je logt ze nooit, ook niet bij een fout.
- Ruwe bestanden in de `rawdata`-map (`data/`) komen nooit in git.
- De Sports Tracker-API is onofficieel. Houd je aan de rate limit (standaard 1 verzoek per seconde) en doe geen onnodige verzoeken.

## Commando's

```bash
cp .env.example .env                                  # eenmalig; vul POSTGRES_PASSWORD in
docker network create --subnet 172.16.90.0/24 notities-api   # eenmalig: netwerk naar Notities
docker compose up -d --build                          # hele stack starten (migraties draaien automatisch)
docker compose exec app alembic upgrade head          # migraties handmatig draaien
docker compose exec app alembic revision --autogenerate -m "describe change"
docker compose run --rm --build test                  # alle tests, inclusief integratietests (eigen testcontainer)
docker compose run --rm --build test sh -c "ruff check . && ruff format --check ."
docker compose exec worker python -m move.worker --sync-now   # direct synchroniseren
docker compose exec worker python -m move.worker --compute-metrics   # ontbrekende metrics en DFA-α1 berekenen
docker compose run --rm --no-deps app python -m move.security.passwords   # hash voor MOVE_ADMIN_PASSWORD_HASH
scripts/lock_requirements.sh                          # nieuwste toegestane versies naar de drie lockfiles (daarna opnieuw bouwen en committen)
scripts/lock_requirements.sh --keep                   # hashes en nieuwe pakketten bijwerken, huidige versies houden
python scripts/make_fit_fixtures.py                   # synthetische FIT-fixtures opnieuw maken (vereist fit-tool)
node scripts/render_icons.js                          # PNG-iconen (ook app-iconen 192/512) opnieuw maken uit icons/logo.svg (vereist Playwright)
docker compose exec app sh -c "cd scripts && python performance_test.py"   # prestatietest (docs/performance.md)
docker compose exec -T db pg_dump -U move -Fc move | docker compose exec -T worker sh -c 'f=/data/backup/move-handmatig.dump; touch $f && chmod 600 $f && cat > $f'   # back-up met de hand (de worker maakt er elke nacht om 03:30 een)
docker compose logs worker | grep -i back-up            # nachtelijke back-ups en terugzetten volgen
```

Zonder Docker: `pip install --require-hashes -r requirements-dev.lock -r requirements-build.lock && pip install --no-deps --no-build-isolation -e .` en `pytest`. Integratietests (`@pytest.mark.integration`) draaien alleen als `MOVE_DATABASE_URL` is gezet. Ze maken zelf een database `<naam>_test` aan.

### Migraties schrijven
- Schrijf migraties met de hand, leesbaar en opgesplitst in functies per tabel of kolomgroep (de regel van 20 regels geldt ook hier). Gebruik `--autogenerate` alleen als referentie.
- `tests/test_migrations.py` controleert dat migraties en modellen exact overeenkomen, en dat terugdraaien werkt.

Werk deze lijst bij als er commando's veranderen.

## Voor je een taak afrondt

1. `ruff check` en `ruff format --check` slagen.
2. `pytest` slaagt, inclusief `test_function_length.py`.
3. Nieuwe analyses hebben een bronvermelding en een test.
4. Schemawijzigingen hebben een migratie.
5. Commit en push.
