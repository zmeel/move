# Move

Move haalt workouts op van één of meer sports-tracker.com-accounts (Suunto), slaat ze op in PostgreSQL/PostGIS en laat analyses en kaarten zien. De volledige specificatie staat in [`SPEC.md`](SPEC.md), de werkafspraken in [`CLAUDE.md`](CLAUDE.md).

Move importeert workouts van één of meer accounts, inclusief de FIT-bestanden met hartslag, GPS en hoogte. Je ziet ze in een lijst, per workout met route, grafieken, tijd per zone en ronden, en samen op een kaart met heatmap. Daarnaast zijn er een dashboard, analyses (volume, intensiteit, belasting, Beweegrichtlijn, conditie en records) en een instellingenscherm.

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

Ontbreekt na het bijwerken een verplichte instelling in `.env`, dan toont de inlogpagina welke.

### Instellingen in `.env`

`.env.example` bevat alle instellingen met uitleg. Kopieer het naar `.env`; `.env` komt nooit in git.

| Instelling | Standaard | Betekenis |
|---|---|---|
| `POSTGRES_PASSWORD` | (verplicht) | Wachtwoord van de database. Alleen letters en cijfers. |
| `POSTGRES_USER`, `POSTGRES_DB` | `move` | Gebruiker en naam van de database. Verander ze alleen bij de eerste installatie. |
| `POSTGIS_IMAGE` | `postgis/postgis:16-3.5` | Het database-image. Op een ARM-NAS: `imresamu/postgis:16-3.5`. |
| `MOVE_NETWORK_SUBNET` | `172.16.89.0/24` | Adresbereik van het netwerk tussen de containers (zie [Synology-firewall](#synology-firewall)). |
| `MOVE_RAWDATA_PATH` | `./data/rawdata` | Map voor de originele FIT-bestanden. |
| `MOVE_BACKUP_PATH` | `./data/backup` | Map voor de nachtelijke back-ups van de database, bijvoorbeeld `/volume1/docker/move/backup` (zie [Back-up](#back-up)). |
| `MOVE_AUTO_RESTORE` | `false` | `true`: zet bij het starten de nieuwste back-up terug als de database helemaal leeg is. |
| `POSTGRES_MAJOR` | `16` | Hoofdversie van PostgreSQL. `pg_dump` in het Move-image heeft dezelfde versie; verander hem alleen samen met het database-image. |
| `MOVE_PORT` | `8000` | Poort waarop Move bereikbaar is. |
| `MOVE_ENCRYPTION_KEY` | (verplicht) | Zie [Beveiliging](#beveiliging). |
| `MOVE_ADMIN_USERNAME` | `admin` | Gebruikersnaam om in te loggen (hoogstens 50 tekens). |
| `MOVE_ADMIN_PASSWORD_HASH` | (verplicht) | Zie [Beveiliging](#beveiliging). |
| `MOVE_SECURE_COOKIES` | `false` | `true` als Move alleen via HTTPS bereikbaar is: de browser stuurt het inlogcookie dan nooit over gewoon HTTP. |
| `MOVE_SYNC_INTERVAL_MINUTES` | `360` | Hoe vaak de worker elk account synchroniseert. Het interval bij *Instellingen* gaat hiervoor. |
| `MOVE_API_REQUESTS_PER_SECOND` | `1.0` | Maximaal aantal verzoeken per seconde naar Sports Tracker. Zet dit niet hoger: de API is onofficieel. |
| `MOVE_LOG_LEVEL` | `INFO` | `DEBUG` geeft meer details in de logs. Sessiesleutels en wachtwoorden komen nooit in de logs. |
| `STT_SESSION_KEY`, `STT_USERNAME`, `STT_PASSWORD` | leeg | Alleen voor het verkenningsscript `scripts/explore_api.py`. Move zelf gebruikt ze niet. |

### Beveiliging

| Instelling | Waarvoor | Let op |
|---|---|---|
| `MOVE_ENCRYPTION_KEY` | Versleutelt de sessiesleutels van Sports Tracker en ondertekent het inlogcookie | Bewaar hem goed en **verander hem nooit**: opgeslagen sessiesleutels zijn alleen met deze sleutel te lezen. Is hij toch kwijt, maak dan een nieuwe en vul bij elk account de sessiesleutel opnieuw in. |
| `MOVE_ADMIN_USERNAME` | Gebruikersnaam van de beheerder (standaard `admin`) | Andere gebruikers maak je aan bij *Instellingen → Gebruikers*. |
| `MOVE_ADMIN_PASSWORD_HASH` | Je wachtwoord, als scrypt-hash | Het wachtwoord zelf staat nergens. Nieuw wachtwoord: maak een nieuwe hash en start opnieuw; ingelogde sessies van de beheerder eindigen dan. |

Na 10 mislukte inlogpogingen vanaf hetzelfde adres binnen een kwartier weigert Move dat adres een kwartier lang. Krijgt een gebruiker een nieuw wachtwoord (zelf of van de beheerder), dan eindigen de andere sessies van die gebruiker.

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

Onder **Hartslagzones** op de accountpagina kies je per account *Standaard* (het zonemodel van *Instellingen*) of een eigen model: % van HRmax of Karvonen, met zes eigen grenzen. Na het opslaan rekent de worker de workouts van dat account opnieuw uit.

## Gebruikers (een vriend laten meedoen)

Naast jou als beheerder kunnen anderen een eigen login krijgen, bijvoorbeeld een vriend die ook een Suunto heeft.

1. Ga naar *Instellingen → Gebruikers*, vul een gebruikersnaam en een **tijdelijk wachtwoord** (minstens 10 tekens) in en kies *Toevoegen*.
2. Geef de gebruikersnaam en het tijdelijke wachtwoord door.
3. Bij de eerste keer inloggen kiest de gebruiker een eigen wachtwoord. Daarna voegt hij bij *Accounts* zijn eigen Sports Tracker-account toe met zijn sessiesleutel, zoals hierboven. Je kunt het account ook zelf voor hem aanmaken: kies dan bij *Van wie* zijn naam.

Wie ziet wat:

- **Een gebruiker** ziet alleen de workouts, kaart, analyses en accounts van zichzelf. *Instellingen* ziet hij niet.
- **Mag alles zien** (aanvinken bij *Instellingen → Gebruikers*): de gebruiker ziet ook de workouts, kaart en analyses van de anderen. Hun accounts (sessiesleutel, profiel) kan hij niet openen.

Wie meer dan één gebruiker ziet, kiest bij *Kaart* en *Analyses* een **gebruiker**. Een gebruiker heet naar zijn account(s), bijvoorbeeld *Hardlopen + Werk*. De kaart toont *Alle* gebruikers of één; analyses en het dashboard gaan altijd over één gebruiker, standaard jezelf.
- **Jij als beheerder** ziet en beheert alles, en kiest bij elk account van wie het is.

Wachtwoord vergeten? Vul bij de gebruiker een nieuw tijdelijk wachtwoord in en kies *Resetten*. Een gebruiker verwijderen kan pas als er geen accounts meer van hem zijn. Jouw eigen wachtwoord blijft in `.env` staan (`MOVE_ADMIN_PASSWORD_HASH`).

## Workouts bekijken

*Workouts* toont alle workouts van alle accounts, 50 per pagina. Filter op account, sport en periode, en sorteer door op een kolomkop te klikken. Klik op de datum voor de details: kerngetallen, de route op de kaart, grafieken van hartslag, snelheid, hoogte, cadans en vermogen, de tijd per hartslagzone en de ronden. Tijden staan in Nederlandse tijd.

De tijd per zone uit hartslag verschijnt als bij minstens 80 % van de meetpunten hartslag is gemeten. De zones stel je per account in op de accountpagina; zonder eigen zones gelden die van *Instellingen* (standaard 50–60–70–80–90–100 % van HRmax). Welke HRmax is gebruikt, staat boven de tabel: uit je profiel, anders de waarde op het horloge, anders een schatting met de formule van Tanaka (208 − 0,7 × leeftijd). Bij wandelen en fietsen zonder hartslag toont Move de zones die het uit snelheid en helling schatte, met het label *schatting*: bij Karvonen als percentage van de zuurstofreserve (%VO2R), bij % HRmax omgerekend naar de hartslag die erbij hoort. De drie zones (laag, drempel, hoog) volgen Seiler: grenzen op ongeveer 82 % en 87 % van HRmax.

Onder *Berekend door Move* staan de eigen berekeningen: waar de intensiteit vandaan komt (gemeten hartslag, geschat uit snelheid en helling, of geschat uit de MET-tabel), TRIMP, MET-minuten, matig- en zwaar-intensieve minuten, en bij wandelen de hellingsgecorrigeerde snelheid of bij fietsen het geschatte vermogen.

## Kaart

*Kaart* toont de routes van alle workouts met GPS. De kaart vult het scherm onder de menubalk; filters, weergave, kleur, lijndikte en legenda staan rechts ernaast (op een smal scherm eronder). Filter op gebruiker (*Alle* of één), sport en periode; het gebied kies je door te schuiven en te zoomen. Overlappen twee of meer routes elkaar (binnen 25 m), dan opent de kaart met een **heatmap**, anders met **losse routes**. Je kunt altijd wisselen.

De heatmap tekent de routes als gloeiende lijnen op een donkere kaart. De kleur is het aantal **verschillende workouts** dat over een stukje van de kaart gaat, niet het aantal meetpunten: violet voor een route die je één keer deed, via rood en oranje naar lichtgeel voor de drukste route in beeld. Een langzame wandeling maakt een plek dus niet heter dan een snelle fietsrit. De database telt per stap tussen twee aangrenzende vakken; ingezoomd is een vak 10 m, verder uitgezoomd worden de vakken groter. Onder de kaart staat hoe groot een vak is en hoeveel workouts de drukste plek heeft.

Met het schuifje **Lijndikte** onder de weergave kies je hoe dik de lijnen zijn, apart voor de heatmap (1–6 px, standaard 2) en voor losse routes (1–8 px, standaard 3). Je browser onthoudt de keuze.

In de weergave *Losse routes* worden de lijnen dikker naarmate je verder uitzoomt. Met **Kleur** kies je of routes de kleur van hun sport krijgen (dezelfde kleuren als in de analyses, met een legenda) of elk een eigen kleur; je browser onthoudt de keuze. Wijs je een route aan, dan licht hij op, vallen de andere terug en zie je de sport en de datum. Klik op een route om naar de workout te gaan. Staan er meer dan 500 routes in beeld, dan toont Move alleen de nieuwste 500 als lijn.

Dezelfde gegevens zijn als JSON op te vragen onder `/api/...`. De documentatie staat op `/docs` (alleen na inloggen bruikbaar).

## Planning

*Planning* is voor tochten die je nog gaat maken, bijvoorbeeld een fietsvakantie of een meerdaagse wandeling. Je begint op een kaart met al je planningen, elk in een eigen kleur. Klik op een route of op een naam in de lijst om die planning te openen; daar werk je eraan. Onder de kaart staat het hoogteprofiel van de hele tocht: beweeg erover en een stip op de kaart wijst de plek aan. Andersom kan ook: beweeg over een route op de kaart en een punt in het profiel toont afstand en hoogte.

- **Nieuwe planning.** Op het overzicht: geef een naam en kies meteen een of meer GPX-bestanden; dat mag ook later. Eén GPX met meerdere tracks wordt één dag per track. Losse GPX-bestanden (bijvoorbeeld één per dag) komen op volgorde van bestandsnaam, dus `dag 2` vóór `dag 10`. Per keer kun je hoogstens 50 bestanden inlezen, elk hoogstens 20 MB en samen hoogstens 120 MB.
- **Dagen.** Elke dag krijgt een eigen kleur op de kaart, met afstand en hoogtemeters. Klik op een route op de kaart of op de naam van een dag: dan open je de pagina van die dag, met alleen die route en het hoogteprofiel van die dag. Daar doe je al het werk aan de dag: een andere naam, eerder of later, samenvoegen met de volgende, verwijderen, splitsen en workouts. Met de links bovenaan ga je naar de vorige of volgende dag.
- **Route opdelen.** Klik op de pagina van een dag op de route en kies *Hier splitsen*: het stuk erna wordt een nieuwe dag, met eigen afstand en hoogtemeters. Met *Samenvoegen met volgende* plak je delen weer aan elkaar. Routes die vóór 10 december 2026 zijn ingelezen, hebben geen hoogte per punt bewaard; hun delen krijgen geen hoogtemeters tot je de GPX opnieuw inleest.
- **Gereden.** Heb je (een deel van) de route gefietst of gelopen, dan ziet Move dat vanzelf na de synchronisatie. Bij de dag staat *Gereden* met het percentage; op de pagina van de dag zie je de workouts, en op de kaart zie je ze als donkere stippellijn. Een workout telt als minstens de helft ervan binnen 50 m van de route ligt en hij minstens een tiende van de dag beslaat; een rit die de route alleen kruist of een klein stukje volgt, telt dus niet. Je ziet alleen je eigen workouts (de beheerder ziet alles): een gedeelde planning deelt geen workouts.
- **Workout toevoegen of verbergen.** Ontbreekt een workout omdat je te ver van de route afweek, open dan op de pagina van de dag *Workout toevoegen*. Je ziet de workouts binnen 2 km van de route; wijs er een aan om zijn lijn op de kaart te zien, vink aan wat erbij hoort en klik *Toevoegen*. Hij staat er dan met *handmatig toegevoegd* bij. Je kunt ook rechtsboven op de kaart *Routes in de buurt* aanzetten (op de planning voor alle dagen, op de pagina van een dag voor die dag): klik op een grijze lijn, kies zo nodig de dag en klik *Toevoegen*. Het percentage telt alleen het stuk dat binnen 50 m van de route lag. Hoort een gevonden workout niet bij de dag, klik dan op ×; onder *Verborgen* zet je hem terug.
- **Waypoints.** Klik op de kaart van de planning (naast een route), of op de pagina van een dag op de kaart (of op de route en kies *Waypoint hier*). Kies de soort (camping, hotel/B&B, bakker, supermarkt, eten en drinken, water, fietsenmaker of overig), geef een naam en eventueel een notitie. Waypoints uit de GPX komen er vanzelf bij. Wil je er veel tegelijk kwijt, vink ze dan aan (of kies bij *Selecteren* alle of alle van één soort) en klik op *Geselecteerde verwijderen*.
- **Notities.** Eén gedeeld tekstvak, bijvoorbeeld voor afspraken, reserveringen en de paklijst. Heeft iemand anders het intussen opgeslagen, dan zie je beide teksten en voeg je ze samen; niemand verliest tekst.
- **Wie ziet de planning.** Alleen wie de planning maakte, kiest wie meekijkt en kan hem verwijderen. Wie meekijkt, mag verder alles wijzigen. De beheerder ziet alleen eigen planningen en planningen die met de beheerder gedeeld zijn.

Met *← Alle planningen* ga je terug naar het overzicht.

## Dashboard

De startpagina toont jouw eigen cijfers (analyses zijn persoonlijk): deze week tegenover vorige week (workouts, tijd, afstand, matig-intensieve minuten en TRIMP), of je deze week de Beweegrichtlijn haalt, je belasting van vandaag (fitheid, vermoeidheid, vorm en ACWR), de laatste vijf workouts en de synchronisatiestatus per account.

## Analyses

*Analyses* heeft zes tabbladen: **Volume** (uren per sport, actieve dagen, langste reeks, kalender), **Intensiteit** (tijd per zone, gemeten en geschat apart, en de verdeling in drie zones), **Belasting** (fitheid, vermoeidheid, vorm en ACWR, in TRIMP of in Suunto's PTE, en onze TRIMP naast Suunto TSS of PTE), **Richtlijn** (150 minuten en 2 krachtdagen per week), **Conditie** (VO2max-trend, hellingsgecorrigeerde wandelsnelheid, fietssnelheid en geschat vermogen, spinnen, rusthartslag), **Records** per sport en **Verkennen**: twee grafieken waarin je zelf kiest wat je ziet (een variabele door de tijd, per workout of per week/maand/jaar, en twee variabelen tegen elkaar), met deelnemers samen of apart en alle sporten of één sport. Elk tabblad heeft een uitleg in gewone taal en gaat over één gebruiker (standaard jezelf, nooit meer samen); alleen *Verkennen* toont iedereen die je mag zien. Je filtert op sport en periode (standaard de laatste 12 maanden, per week, maand of jaar). Boven elk tabblad staat hoeveel workouts op gemeten hartslag rusten en hoeveel op een schatting.

De afgeleide waarden berekent de worker op de achtergrond, elke minuut een portie. Na de eerste installatie of een wijziging van een profiel of instelling kan dat bij duizenden workouts enkele minuten duren. Dezelfde gegevens staan als JSON onder `/api/analyses/{tabblad}`.

## Competitie

*Competitie* toont wie in een kalenderjaar (1 januari t/m 31 december) de meeste uren sport. Alle sporten tellen mee, en de uren van alle accounts van een persoon worden opgeteld. Stand en grafieken noemen iemand bij de naam van zijn account; wie meer accounts heeft, krijgt de namen samen (bijvoorbeeld *Hardlopen + Werk*).

- **Scorebord**: per persoon een kaart met de uren, de voorsprong of achterstand, en in het lopende jaar hoeveel extra sport per dag nodig is om tot 31 december gelijk te komen. Daaronder een tabel met deze week, deze maand, het gemiddelde per week, het aantal dagen gesport en een prognose voor 31 december (de prognose gaat uit van hetzelfde tempo als tot nu toe). In de tabel is de hoogste waarde van elke kolom groen. Voor een afgelopen jaar staan alleen het gemiddelde per week en de dagen gesport erin.
- **Per sport**: voor wandelen en fietsen de totale afstand, de gemiddelde afstand per wandeling of tocht en de gemiddelde snelheid (totale afstand / totale duur van de workouts met een afstand); voor spinnen de totale duur, de gemiddelde TRIMP (zonder uitschieters boven 200) en de gemiddelde PTE (Peak Training Effect van Suunto, 1–5). Een sport die niemand dat jaar deed, staat er niet.
- **Verloop**: per persoon een balk met de uren sinds 1 januari, verdeeld in tinten van zijn kleur per sport (donker is de eerste sport in de legenda).
- **Wie staat voor?** (alleen bij twee personen, naast *Verloop*): het verschil in uren per dag. Boven de lijn staat de eerste voor, eronder de tweede, en je leest af hoeveel dagen ieder aan kop stond.
- Kies bovenaan een ander jaar om eerdere jaren terug te zien. De dag van een workout is de lokale datum (Europe/Amsterdam): een workout die om 00:30 op 1 januari begint, telt voor het nieuwe jaar.

Alleen jij en gebruikers met *Mag alles zien* zien *Competitie* in het menu.

## Spinnen

*Spinnen* zet een spinles die jullie samen reden naast elkaar. Move vindt die sessies zelf: twee spinworkouts van verschillende personen horen bij elkaar als ze minstens de helft van de kortste workout tegelijk liepen. Kies bovenaan een sessie (standaard de nieuwste).

- **Hartslag**: beide curves op de kloktijd van de les, zodat de horloges gelijk lopen.
- **Hartslag als % van de eigen HRmax**: zo zie je eerlijk hoe zwaar het voor ieder was, ook als jullie HRmax verschilt.
- **Samenhang**: hoe gelijk jullie hartslagen op en neer gingen (Pearson r).
- **Vergelijking**: duur, gemiddelde en hoogste hartslag, HRmax, gemiddeld en hoogste % HRmax, de zwaarste 5 minuten, hartslagdrift (2e helft t.o.v. 1e), TRIMP, trainingseffect (PTE), energie en hersteltijd volgens Suunto, met het verschil. Verschillen tussen percentages staan in procentpunten.
- **Tijd per hartslagzone**: ieder met de eigen zones en HRmax.
- **Alle gezamenlijke sessies**: onderaan een punt per persoon per sessie, over de tijd, met een keuzevak voor TRIMP of PTE (Peak Training Effect van Suunto). De sessie die je bovenaan vergelijkt, staat er als grote donkere rondjes in. De punten zijn open rondjes, zodat je ziet als er een achter een ander ligt. Klik op een punt om die sessie te openen. Een TRIMP boven 200 laat de grafiek weg als uitschieter; onder de grafiek staat hoeveel.

Ook *Spinnen* zie je alleen als beheerder of met *Mag alles zien*.

## Instellingen

Bij *Instellingen* kies je het standaard zonemodel (% van HRmax of Karvonen, en de zes grenzen; een account kan een eigen model hebben), de waarden van het fietsmodel (gewicht fiets, rolweerstand, luchtweerstand, rendement), het synchronisatie-interval, welke sporten als spierversterkend tellen (bijvoorbeeld pilates) en welke Move-sport bij een Sports Tracker-activiteit hoort. Na een wijziging van zones, fietsmodel of sportkoppeling rekent de worker de betrokken workouts opnieuw uit.

Daaronder staan de **back-ups van de database**: wanneer de laatste is gemaakt, een waarschuwing als die ouder is dan 36 uur, en per back-up een knop *Terugzetten* (zie [Back-up](#back-up)).

Onderaan *Instellingen* staat een **SQL-veld** (alleen voor de beheerder). Je voert er één SQL-commando tegelijk uit; het resultaat staat eronder (hoogstens 500 rijen, 30 seconden). Standaard is het alleen lezen: Move maakt alles daarna ongedaan en een INSERT, UPDATE of DELETE geeft een foutmelding. Vink *Wijzigingen toestaan* aan om gegevens echt te wijzigen; dat is direct definitief. `BEGIN`, `COMMIT`, `ROLLBACK`, `SET` en een tweede commando na een puntkomma weigert Move, omdat Move de transactie zelf regelt. Wijzig je workouts of sporten, verwijder dan ook hun rijen uit `workout_metrics`, zodat de worker ze opnieuw uitrekent.

## Dagelijks gebruik

| Wat | Commando |
|---|---|
| Status van de containers | `docker compose ps` |
| Logs bekijken | `docker compose logs -f app worker` |
| Alle accounts nu synchroniseren | `docker compose exec worker python -m move.worker --sync-now` |
| Ontbrekende analyses nu berekenen | `docker compose exec worker python -m move.worker --compute-metrics` |
| Back-ups en terugzetten volgen | `docker compose logs worker \| grep -i back-up` |
| Stoppen | `docker compose down` |
| Bijwerken na `git pull` | `docker compose up -d --build` |
| Tests draaien | `docker compose exec app pytest` |
| Prestatietest (zie [docs/performance.md](docs/performance.md)) | `docker compose exec app sh -c "cd scripts && python performance_test.py"` |

Waar de data staat:

| Wat | Waar | Zichtbaar in File Station |
|---|---|---|
| Database | Docker-volume `move_postgres-data` | Nee |
| Originele FIT-bestanden | Map `MOVE_RAWDATA_PATH` (standaard `./data/rawdata`, dus `/volume1/docker/move/data/rawdata`), per account een submap `<account-id>/<workoutKey>.fit` | Ja |
| Back-ups van de database | Map `MOVE_BACKUP_PATH` (standaard `./data/backup`), bestanden `move-JJJJMMDD-UUMMSS.dump` (tijd in UTC) | Ja |

Bij elke start maakt de stap `rawdata-permissions` de app-gebruiker (uid 1000) eigenaar van de rawdata- en de back-upmap. Daarom staat die stap in `docker compose ps -a` als *Exited (0)*. Dat is goed.

De database blijft bewaard bij `docker compose down`. **Gebruik nooit `docker compose down -v`**: dat verwijdert de database.

## Back-up

Maak een back-up van drie dingen: de database, de map met FIT-bestanden en `.env`.

**Database: automatisch.** De worker maakt elke nacht om 03:30 (Nederlandse tijd) een back-up met `pg_dump` in de map `MOVE_BACKUP_PATH`. Stond de worker om 03:30 uit, dan maakt hij de back-up zodra hij weer draait. Back-ups ouder dan twee dagen verwijdert hij, maar de twee nieuwste blijven altijd staan. Een lege database (zonder workouts) slaat hij over, zodat lege back-ups nooit de goede wegdrukken. Lukt een back-up niet, dan staat de reden in `docker compose logs worker` en probeert de worker het na een uur opnieuw; *Instellingen* waarschuwt als de nieuwste back-up ouder is dan 36 uur.

Zet op een Synology in `.env`:

```bash
MOVE_BACKUP_PATH=/volume1/docker/move/backup
```

Neem deze map en `.env` mee in Hyper Backup. Zonder dezelfde `MOVE_ENCRYPTION_KEY` zijn de opgeslagen sessiesleutels onleesbaar.

**Terugzetten** gaat op *Instellingen* met de knop *Terugzetten* naast een back-up (alleen de beheerder). De worker doet dan het volgende:

1. Hij bewaart de huidige database eerst als nieuwe back-up.
2. Hij pauzeert synchronisatie en berekeningen, en wacht tot een lopende synchronisatie klaar is.
3. Hij zet de back-up terug in een aparte database en brengt het schema bij met de migraties, want een back-up kan van een oudere versie van Move zijn.
4. Pas als dat helemaal gelukt is, vervangt hij de database. Gaat er iets mis, dan blijft de huidige database staan.

De status staat op *Instellingen*. Wie op dat moment Move gebruikt, kan één foutmelding zien terwijl de database wordt gewisseld.

**Wanneer is de database weg?** De database staat in het Docker-volume `move_postgres-data`. Dat volume blijft bestaan bij een herstart van de NAS, van Docker (Container Manager) en bij `docker compose down`. Het verdwijnt alleen als je het zelf verwijdert: met `docker compose down -v`, `docker volume rm` of `docker volume prune`, of door Container Manager te verwijderen met zijn data.

**Automatisch terugzetten.** Met `MOVE_AUTO_RESTORE=true` zet de app bij het starten de nieuwste back-up terug als de database helemaal leeg is (Move heeft er nog nooit tabellen in gemaakt), bijvoorbeeld na een verwijderd volume. Het log van de app noemt welke back-up dat was. Een database met data raakt Move nooit aan. Standaard staat dit uit.

**Met de hand** kan het ook:

```bash
docker compose exec -T db pg_dump -U move -Fc move > backup/move-handmatig.dump
```

Gebruik je een andere `POSTGRES_USER` of `POSTGRES_DB`, vervang dan `move` achter `-U` en de laatste `move` door die namen. Leg je zo'n bestand in `MOVE_BACKUP_PATH` met een naam als `move-20261210-120000.dump`, dan kun je het op *Instellingen* terugzetten.

**FIT-bestanden.** De map `MOVE_RAWDATA_PATH` is een gewone map; neem hem op in Hyper Backup. Move verwijdert daar nooit iets uit.

## Ontwikkelen zonder Docker

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                      # integratietests worden overgeslagen zonder database
MOVE_DATABASE_URL=postgresql+psycopg://move:<wachtwoord>@localhost:5432/move pytest
```

De integratietests maken zelf een aparte database `<naam>_test` aan. Je eigen data wordt nooit aangeraakt.

**Logo.** Het logo staat in `move/web/static/icons/logo.svg`. Pas je het aan, maak dan de PNG-iconen opnieuw met `node scripts/render_icons.js` (vereist Playwright met Chromium).
