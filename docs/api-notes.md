# Sports Tracker API — bevindingen (fase 0)

De API is onofficieel en niet gedocumenteerd. Dit document houdt bij wat **bevestigd** is en wat nog **te verifiëren** valt. Werk het bij na elke run van `scripts/explore_api.py`.

Legenda: ✅ bevestigd · ❓ nog te verifiëren · ❌ werkt niet

Eerste echte run: 2026-12-05, één account, 2822 workouts in 17 activityId's, periode 2013-07 t/m 2026-12.

## Algemeen

| Onderwerp | Status | Bevinding |
|---|---|---|
| Basis-URL | ✅ | `https://api.sports-tracker.com/apiserver/v1` (nginx, HTTP/2) |
| Antwoordformaat | ✅ | JSON-envelop: `{"error": {...} \| null, "payload": ..., "metadata": {"ts": "<ms>"}}` |
| Fout zonder authenticatie | ✅ | HTTP 403 met JSON-foutmelding (`"description": "Forbidden"`) |
| Onbekend pad | ✅ | HTTP 404. Soms JSON, soms leeg `text/plain` |
| Tijden | ✅ | Unix-tijd in milliseconden (`startTime`, `metadata.ts`). `timeOffsetInMinutes` geeft de lokale tijdzone van de workout. **Uitzondering:** bij Suunto Ambit2-workouts zonder GPS is de offset 0 en zijn `startTime` en de FIT-tijden de klok van het horloge alsof het UTC is (1 à 2 uur te laat); Move corrigeert dat bij de import (`move/importer/watch_clock.py`) |
| Rate limit | ✅ | Ongeveer 120 verzoeken bij 1 per seconde gaven geen 429. De echte grens is onbekend |

## Authenticatie

| Onderwerp | Status | Bevinding |
|---|---|---|
| Header `STTAuthorization: <sessionkey>` | ✅ | Werkt voor alle endpoints hieronder |
| Queryparameter `?token=<sessionkey>` | ✅ | Werkt voor `exportGpx` en `exportFit`, met dezelfde bytes als via de header |
| Sessiesleutel uit de browser | ✅ | Request-header `STTAuthorization` in DevTools → Network, na inloggen op sports-tracker.com |
| `POST /login` met `l` en `p` | ❌ | HTTP 403 met **lege** body voor een echt account. Oorzaak onbekend: login via Apple/Google/Suunto-ID (geen wachtwoord), blokkade van de client, of verkeerde invoer |
| Geldigheid van de sleutel | ❓ | Onbekend hoe lang een sessiesleutel geldig blijft |

**Gevolg voor fase 2:** de app ondersteunt in de eerste plaats een **handmatig ingevoerde sessiesleutel** per account. Inloggen met e-mail en wachtwoord blijft optioneel, met een duidelijke foutmelding. Als een sleutel verloopt (403 op een endpoint dat eerder werkte), meldt de UI dat er een nieuwe sleutel nodig is.

## Endpoints

| Endpoint | Status | Content-type | Bevinding |
|---|---|---|---|
| `GET /workouts?limited=true&limit=1000000` | ✅ | JSON | Alle 2822 workouts in één antwoord, in `payload` (lijst). Velden: zie hieronder |
| `GET /workouts/{workoutKey}` | ✅ | JSON | Volledige workout, tot 4,2 MB. Zie *Structuur van de JSON-antwoorden* |
| `GET /workouts/{workoutKey}/data` | ✅ | JSON | Klein (0,4–7,6 kB): **gedownsamplede** locaties en hartslag. Niet geschikt als bron voor tijdreeksen |
| `GET /workouts/combined/{workoutKey}` | ❌ | — | 404, bestaat niet |
| `GET /workout/exportGpx/{workoutKey}` | ✅ | `text/xml` | Let op: niet `application/gpx+xml` zoals de deellink |
| `GET /workout/exportFit/{workoutKey}` | ✅ | `application/octet-stream` | Werkt voor **alle** 17 sporttypes, ook zonder GPS (gym, yoga, spinning) |
| `GET /workouts/export/{code}?brand=SUUNTOAPP` | ✅ | `application/gpx+xml` | Deellink uit de Suunto-app, werkt zonder inloggen. Zie hieronder |

### Grootte en duur van een volledige import (schatting)

- FIT per workout: 0,2 kB (handmatig toegevoegd) tot 250 kB (lange wandeling). Gemiddeld waarschijnlijk 30–80 kB, dus in totaal ongeveer 100–250 MB voor 2822 workouts.
- Met 1 verzoek per seconde en 2–3 verzoeken per workout (FIT, eventueel detail-JSON) duurt de eerste volledige synchronisatie ongeveer 1,5–2,5 uur. Daarna zijn de synchronisaties incrementeel.

## Velden in de workoutlijst

Aandeel workouts waarin het veld gevuld is (2822 workouts):

| Veld | Gevuld | Gebruik in Move |
|---|---|---|
| `workoutKey`, `activityId`, `startTime`, `totalTime`, `totalDistance` | 100 % | Kernvelden |
| `totalAscent`, `totalDescent`, `avgSpeed`, `maxSpeed`, `avgPace` | 100 % | Samenvatting |
| `hrdata` | 100 % | `{workoutAvgHR, workoutMaxHR, avg, max, userMaxHR, hrmax}`. `userMaxHR`/`hrmax` = de HRmax die in Suunto is ingesteld: bruikbaar als startwaarde voor het profiel |
| `cadence` | 100 % | `{avg, max}` |
| `energyConsumption` | 100 % | Geheel getal, vermoedelijk kcal ❓ |
| `startPosition`, `stopPosition`, `centerPosition` | 100 % | `{x, y}`, vermoedelijk x = lengtegraad, y = breedtegraad ❓. Ook bij sporten zonder GPS gevuld. Niet blind gebruiken voor de kaart |
| `minAltitude`, `maxAltitude` | 77 % | Samenvatting |
| `recoveryTime`, `cumulativeRecoveryTime` | 100 % | Suunto-hersteltijd. Bewaren en tonen |
| `tss`, `tssList` | 68 % / 65 % | `{calculationMethod, trainingStressScore, intensityFactor, normalizedPower, averageGradeAdjustedPace}`. **Suunto TSS**: goed om naast onze eigen TRIMP te zetten (validatie) |
| `zoneSense` | 9 % | Suunto ZoneSense (recente horloges). Bewaren in `raw_summary` |
| `timeOffsetInMinutes` | 100 % | Lokale tijdzone van de workout |
| `isManuallyAdded`, `isEdited` | 100 % | Handmatige workouts hebben geen tijdreeks. Markeren in de UI |
| `extensions`, `extensionTypes` | 100 % | In de lijst o.a. een fitness-extensie `{type, maxHeartRate, vo2Max, estimatedVo2Max, fitnessAge}`. **VO2max** bewaren voor de conditietrend |
| `avgPower` | 0 % | Geen vermogensmeter. De vermogensanalyses in SPEC §8.5/8.6 tonen dan "geen data" |
| `externalMoveId` | 30 % | Oude Movescount-ID (vermoedelijk) |
| `description` | 2 % | Vrije tekst van de gebruiker |
| `achievements`, `rankings`, `suuntoTags`, `commentCount`, `viewCount`, `pictureCount`, `mapVisibility`, `headerBlobSourceRaw`, `externalBlobSourceRaw`, `estimatedFloorsClimbed` | divers | Alleen in `raw_summary` bewaren |

## Sporten (`activityId`) ✅

Bevestigd met de FIT-bestanden: de kolom *FIT-sport* is wat het horloge zelf vastlegt in het `session`-bericht (`sport/sub_sport`). Suunto-FIT-bestanden hebben geen apart `sport`-bericht.

| activityId | Sports Tracker | FIT-sport | Move-code | Aantal | Periode | Mediaan |
|---|---|---|---|---|---|---|
| 0 | Walking | `walking` | `walking` | 1216 | 2013–2026 | 90 min, 7,8 km |
| 2 | Cycling | `cycling` | `cycling` | 189 | 2013–2026 | 38 min, 13,6 km |
| 52 | Indoor cycling | `cycling/indoor_cycling` | `indoor_cycling` | 959 | 2013–2026 | 60 min |
| 23 | Gym / Weight training | `training/strength_training` | `weight_training` | 172 | 2015–2026 | 28 min |
| 51 | Yoga / Pilates | `training/yoga` | `pilates` | 145 | 2023–2026 | 59 min |
| 1 | Running | `running` | `other` | 76 | 2013–2018 | 27 min, 3,8 km |
| 70 | Trekking | `hiking` | `other` | 21 | 2015–2022 | 253 min, 9,5 km |
| 34 | Tennis | `tennis` | `other` | 14 | 2013–2014 | 76 min |
| 83 | Mountaineering | `mountaineering` | `other` | 14 | 2018–2019 | 246 min, 10,5 km |
| 21 | Swimming | `swimming` | `other` | 7 | 2016–2017 | 50 min, 2,3 km |
| 54 | Crossfit | `training` | `other` | 2 | 2015 | 38 min |
| 61 | Stand-up paddling | `stand_up_paddleboarding` | `other` | 2 | 2020–2023 | 105 min, 4,8 km |
| 4 | Other 1 | `generic` | `other` | 1 | 2013 | 4 min, 2,1 km |
| 9 | Other 6 | `generic` | `other` | 1 | 2024 | 57 min |
| 15 | Rowing | `rowing` | `other` | 1 | 2019 | 95 min, 6,4 km |
| 68 | Multisport | `multisport` | `other` | 1 | 2016 | 60 min |
| 85 | Open water swimming | `swimming/open_water` | `other` | 1 | 2013 | 3 min, 0,2 km |

De koppeling gebeurt op `activityId` (tabel `sport_types`). De FIT-sport is een controle: wijkt die af, dan logt de import een waarschuwing.

## FIT-bestanden ✅

Bron: `scripts/inspect_fit.py` op één voorbeeld per sport (de meest recente workout). Hierdoor zijn de percentages indicatief, niet representatief voor alle workouts.

### Horloges

Suunto Vertical (recente workouts), Suunto 9 Peak Pro, Suunto 5, Suunto Ambit3 Peak en Suunto Ambit2 S (oude workouts). In `file_id` staan fabrikant, productnummer en productnaam. Het model komt in `workouts.device_name` (het serienummer wordt niet opgeslagen).

### Velden per seconde (`record`)

| Veld | Bevinding |
|---|---|
| `timestamp` | Altijd. Eén record per seconde bij recente horloges |
| `heart_rate` | **Aanwezig** bij krachttraining, spinnen, yoga, SUP, hiking en de Ambit2-workouts. **Ontbreekt volledig** in de voorbeelden van wandelen en fietsen (zie *Gevolgen*) |
| `position_lat`, `position_long` | Wandelen: in 49 % van de records (GPS elke 2 s). Fietsen: 96 %. Eenheid: semicircles (× 180 / 2³¹ = graden) |
| `enhanced_altitude`, `altitude` | Barometrisch bij de Vertical, ook binnen. Gebruik `enhanced_altitude` |
| `enhanced_speed`, `speed`, `distance` | Bij sporten met GPS |
| `cadence` | Wandelen (stappen/min, per voet ❓) |
| `vertical_speed`, `temperature` | Recente horloges |
| `ddfa` | Developer-veld bij spinnen, krachttraining en *generic* (73–82 %). Vermoedelijk de **DDFA-waarde van Suunto ZoneSense**: een maat voor intensiteit op basis van de hartslagvariabiliteit ❓ |

### Berichten

| Bericht | Bevinding |
|---|---|
| `session` | Eén per workout, met sport, sub-sport en totalen |
| `hrv` | **RR-intervallen** (slag-tot-slag) bij spinnen, krachttraining en *generic*: ongeveer één bericht per seconde |
| `lap` | Alleen in een Ambit3-workout (handmatige rondes) |
| `event`, `device_info`, `activity` | Start, stop, pauze en apparaatinformatie |
| `developer_data_id`, `field_description` | Definities van de developer-velden (zoals `ddfa`) |

Uitzonderingen: zwemmen (Ambit2) en tennis hebben **0 records**, alleen een `session`. Open water zwemmen heeft maar 9 records.

### Gevolgen voor Move

1. **FIT is de primaire bron** voor alle sporten. De JSON-detail is niet nodig als tijdreeksbron.
2. **Er is niet altijd hartslag.** Analyses op basis van hartslag (zones, TRIMP, decoupling) worden alleen berekend als er genoeg hartslagdata is (bijvoorbeeld ≥ 80 % van de records). Anders gebruikt Move een schatting op basis van MET-waarden en markeert die zo in de UI.
3. **RR-intervallen en DDFA** worden bewaard (`workout_hrv`). Ze maken latere analyses mogelijk, zoals de aerobe drempel via DFA-α1.
4. **Workouts zonder records** krijgen alleen een samenvatting (`source = 'summary'`).
5. **Posities** komen in semicircles en worden bij de import omgerekend naar graden.

## Structuur van de JSON-antwoorden

Bron: `report.json` (alleen veldnamen en types). Beperking van het verkenningsscript: van een lijst is alleen het **eerste** element beschreven, dus niet alle extensietypes zijn zichtbaar.

### `GET /workouts/{workoutKey}` (detail)

Alle velden uit de workoutlijst, plus:

| Veld | Bevinding | Gebruik in Move |
|---|---|---|
| `key`, `username`, `stopTime`, `created`, `lastModified` | Tijden in ms | `lastModified` maakt het mogelijk **gewijzigde** workouts te herkennen; de lijst heeft dat veld niet |
| `timeInZone0` … `timeInZone5` | Tijd per hartslagzone volgens Suunto | Vergelijken met onze eigen zoneberekening |
| `stepCount` | Aantal stappen | Wandelen: stappen en cadans |
| `polyline` | Gecodeerde route (vermoedelijk Google-polyline) ❓ | Terugvaloptie voor `route` als FIT geen GPS heeft |
| `extensions` (recente workouts) | Tijdreeksen: `{type, points: [{value, timestamp}]}` | Terugvaloptie. FIT blijft de primaire bron |
| `extensions` (oude workouts, met `externalMoveId`) | Samenvatting uit het Movescount-tijdperk: `avgCadence`, `ascentTime`, `pte` (Peak Training Effect), `peakEpoc`, `recoveryTime`, temperaturen, `gear` (horlogemodel, geen serienummer) | In `raw_summary` bewaren; `pte` ook in `workouts.suunto_pte`. In de workoutlijst van de gebruiker had elk jaar PTE |
| `zoneSense` | Alleen bij recente workouts | In `raw_summary` bewaren |
| `visibility*`, `sharingFlags`, `reactionCount` | Sociale functies | Negeren |

Bij oude workouts (Movescount, tot ongeveer 2019) ontbreken `tss`, `tssList` en `suuntoTags`. Bij sporten zonder GPS ontbreekt `polyline`.

### `GET /workouts/{workoutKey}/data`

| Veld | Bevinding |
|---|---|
| `activityId`, `name`, `description`, `starttime`, `totaldistance`, `totaltime`, `center {lat, lng}` | Samenvatting |
| `locations` | `[{t, la, ln, s, h, v, d}]`: tijd, breedte- en lengtegraad, en vermoedelijk snelheid, hoogte, verticale snelheid en afstand ❓. Leeg zonder GPS |
| `heartrates` | `[{t, hr, d}]`. Soms leeg, ook als er wel hartslag is |
| `eventlaps`, `events` | Rondes en gebeurtenissen (`type` als getal) |

De omvang (maximaal 7,6 kB) laat zien dat dit een **gedownsamplede** weergave is, waarschijnlijk voor de kaart op de website. Het endpoint is niet nodig voor Move.

## Deellink-export (`/workouts/export/{code}`)

Getest met een echte wandeling. Het bestand zelf staat **niet** in git; een geanonimiseerd stuk staat in `tests/fixtures/gpx/walking_suunto_share_export.gpx`.

- GPX 1.1, `creator="Suunto app"`. Per trackpunt alleen `lat`, `lon`, `time` en meestal `ele`. **Geen hartslag.**
- In de metadata staan de gebruikersnaam en `<name>suuntoapp-<Sport>-<starttijd></name>`.
- De code in de link is geen `workoutKey`, dus niet bruikbaar voor bulk-import.

## Openstaande vragen

1. ~~Sportnamen controleren~~ ✅ via FIT. De GPX van de API bevat geen sportnaam.
2. ~~Inhoud van de FIT-bestanden~~ ✅ zie *FIT-bestanden*.
3. **Hoe vaak ontbreekt hartslag bij wandelen en fietsen?** Te controleren met `hrdata` in de workoutlijst.
4. Eenheid van `energyConsumption` (kcal?) en de betekenis van `s`, `h`, `v` in `locations`.
5. Bevat `exportGpx` met authenticatie wél hartslag (`gpxtpx:hr`)? Minder belangrijk nu FIT voor alle sporten werkt.
6. Hoe lang blijft een sessiesleutel geldig?
7. Waarom geeft `POST /login` een lege 403?
8. Wat is het developer-veld `ddfa` precies (ZoneSense?) en in welke eenheid?

## Werkwijze

```bash
read -rs STT_SESSION_KEY && export STT_SESSION_KEY    # sleutel plakken, Enter
python3 scripts/explore_api.py
```

FIT-bestanden samenvatten (sport volgens het horloge, apparaat, velden per seconde). Op de Synology kan dat zonder iets te installeren, via Docker:

```bash
docker run --rm -v "$PWD":/work -w /work python:3.12-slim sh -c "pip install -q fitdecode && python scripts/inspect_fit.py"
```

De uitvoer staat in `exploration_output/`, die buiten git blijft. `report.md` en `report.json` bevatten alleen veldnamen, types, aantallen en datums, maar `workout_list.json` en de gedownloade bestanden zijn echte workouts. Move gebruikt de map niet: gooi haar weg als je klaar bent. Echte GPX-bestanden maak je anoniem met:

```bash
python3 scripts/anonymize_gpx.py <in.gpx> tests/fixtures/gpx/<naam>.gpx
```

FIT-fixtures worden in fase 2 **synthetisch** gemaakt. Echte FIT-bestanden bevatten serienummers van het horloge en GPS-data, en die zijn niet betrouwbaar anoniem te maken zonder het bestand opnieuw te schrijven.
