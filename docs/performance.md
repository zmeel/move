# Prestatietest (SPEC §7)

SPEC §7 vraagt te testen of de query's snel blijven met **1000 workouts × 5000 meetpunten**.
Dit document beschrijft de test, de knelpunten die hij liet zien en de resultaten na de
verbeteringen.

## De test draaien

```bash
docker compose exec app sh -c "cd scripts && python performance_test.py"
```

Het script maakt een aparte database `<naam>_perf` (bijvoorbeeld `move_perf`) en vult die met
synthetische data:

- 1000 workouts, één per dag;
- per workout 5000 meetpunten, één per seconde, dus 5 miljoen rijen in `workout_samples`;
- drie van de vier workouts zijn wandelingen en fietstochten: rondjes met een straal van
  500–2300 m rond een verzonnen punt (45° N, 5° O), die elkaar deels overlappen, zoals routes
  vanaf huis;
- de vierde is spinnen, met hartslag maar zonder GPS.

Het script meet:

- hoe lang de worker doet over de metrics van alle workouts;
- de query's achter de schermen, elk één keer en daarna nog vijf keer (de mediaan).

Na afloop verwijdert het de database weer. Met `--keep` blijft hij staan, om zelf query's te
onderzoeken. Vullen kost ongeveer 1,5 minuut; de hele test ongeveer 4 minuten.

## Omgeving

| | |
|---|---|
| Processor | 4 vCPU, Intel Xeon 2,1 GHz (cloud-VM) |
| Geheugen | 15 GB |
| Database | PostGIS 3.5 op PostgreSQL 16, standaardinstellingen (`shared_buffers` 128 MB, `work_mem` 4 MB), `shm_size` 256 MB |

De cache was warm: de data stond na het vullen al in het geheugen. Dezelfde test in de
Docker-stack uit `docker-compose.yml` (`docker compose exec app …`) gaf dezelfde orde van grootte
(heatmap 188 ms, overlapcontrole 27 ms, worker 65 s voor 1000 workouts). Een NAS met een zuinige
processor is waarschijnlijk 2 tot 4 keer zo langzaam. Ook dan blijft alles ruim onder een seconde.

## Resultaten

| Tabel | Rijen | Grootte (incl. indexen) |
|---|---:|---:|
| `workout_samples` | 5.000.000 | 1125 MB |
| `workouts` | 1.000 | 60 MB |

Een meetpunt kost dus ongeveer 235 bytes, inclusief de primaire sleutel `(workout_id, ts)` en de
GiST-index op `position`. Bij 2800 echte workouts van gemiddeld een uur (3600 punten) is dat
ongeveer 2,4 GB.

De worker berekende de metrics van alle 1000 workouts in **56 s**, ongeveer 57 ms per workout.
De eerste berekening na de installatie duurt bij 2800 workouts dus zo'n 3 minuten.

| Wat | Eerste keer (ms) | Mediaan (ms) |
|---|---:|---:|
| Workoutpagina: 5000 meetpunten voor de grafieken | 21 | 14 |
| Worker: metrics van één wandeling berekenen en opslaan | 58 | 57 |
| Workoutlijst: eerste pagina | 9 | 5 |
| Analyses: alle workouts met metrics laden | 21 | 20 |
| Analyses: tabblad Volume, alle jaren | 32 | 26 |
| Analyses: tabblad Belasting, alle jaren | 28 | 30 |
| Dashboard | 37 | 23 |
| Kaart: samenvatting met overlapcontrole | 48 | 28 |
| Kaart: heatmap van het hele gebied (zoom 13) | 321 | 319 |
| Kaart: heatmap ingezoomd (zoom 16) | 232 | 240 |
| Kaart: losse routes, hele gebied (zoom 13) | 81 | 75 |

De heatmap is gemeten met vakken van 4 pixels en telt per stap tussen twee aangrenzende vakken
(sinds 2026-12-06, voor dunne, doorlopende lijnen). Met de eerdere, grotere vakken en tellen per vak
kostte het hele gebied 189 ms. Kleinere vakken geven langs elke route meer punten, en het bepalen
van de stappen (`lag()` per routedeel) en de gemiddelde positie per vak kost extra.

Het ophalen van de meetpunten van één workout gebruikt de primaire sleutel `(workout_id, ts)`.
Dat blijft even snel, hoe groot de tabel ook wordt.

## Wat de eerste meting liet zien

| Wat | Voor | Na |
|---|---:|---:|
| Kaart: samenvatting met overlapcontrole | 13.938 ms | 28 ms |
| Kaart: heatmap van het hele gebied (zoom 13) | 1278 ms | 189 ms (319 ms met lijnstukken en vakken van 4 px) |
| Kaart: heatmap ingezoomd (zoom 16) | 697 ms | 196 ms |
| Kaart: losse routes (zoom 13) | 597 ms | 75 ms |
| `VACUUM ANALYZE` na het vullen | foutmelding | goed |

1. **Overlapcontrole.** De controle mat de afstand tussen hele routes van 5000 punten op de
   bol (`ST_DWithin` op `geography`). Dat kostte ongeveer 18 ms per paar rondjes waarvan de
   rechthoeken overlappen, maar de routes zelf niet. Nu worden de routes eerst vereenvoudigd
   (tolerantie 2 m, wat van een rondje van 5000 punten er hooguit een paar honderd overlaat) en omgerekend naar Web Mercator.
   Daarna wordt `ST_DWithin` op `geometry` gebruikt, met 25 m vermenigvuldigd met
   1/cos(breedtegraad van de route). `EXISTS` stopt bij het eerste overlappende paar. Een test
   controleert dat 23 m nog overlapt en 27 m niet.
2. **Heatmap en losse routes.** `ST_Transform` werkte op alle GPS-punten van elke route. Nu
   wordt de route eerst afgeknipt op het beeld en dan vereenvoudigd in graden: een halve
   rastercel voor de heatmap en één pixel voor de lijnen. Pas daarna wordt hij geprojecteerd.
3. **JIT.** PostGIS-functies hebben hoge kostenramingen, waardoor PostgreSQL de heatmapquery
   JIT-compileerde. Dat kostte 290 ms van de 460 ms. Move zet JIT daarom uit voor zijn eigen
   verbindingen (`-c jit=off`). Voor deze korte query's levert JIT niets op.
4. **Gedeeld geheugen.** Docker geeft een container standaard 64 MB `/dev/shm`. PostgreSQL
   gebruikt dat voor parallelle query's en VACUUM, en liep vast met *could not resize shared
   memory segment … No space left on device*. `docker-compose.yml` geeft de database nu 256 MB
   (`shm_size`).

## Planning dicht bij huis (2026-12-27)

Een tocht met dagen dicht bij huis was traag: elke workout waarvan de rechthoek een dag raakt,
werd op volledig GPS-detail met die dag vergeleken. Gemeten met ruizige, verzonnen routes die
allemaal vanaf hetzelfde punt vertrekken (1200 workouts van gemiddeld 6600 punten op breedtegraad
52, en 400 op breedtegraad 67); dit zit nog niet in `performance_test.py`.

| Wat | Voor | Na |
|---|---:|---:|
| Gereden workouts van 14 dagen, 1200 workouts | 78 s | 1,8 s |
| Gereden workouts van 14 dagen, 400 workouts | 27 s | 0,6 s |
| Workouts om toe te voegen bij 6 dagen, 400 workouts | 11,9 s | 3,2 s |
| Kaart: losse routes (zoom 11 / 13), 400 workouts | 103 / 267 ms | 62 / 203 ms |

1. **`workouts.route_light`** is de route vereenvoudigd tot 2 m, als berekende kolom die PostgreSQL
   zelf bijhoudt. De kolom toevoegen (migratie 0032) kostte 3,5 s voor 1200 lange routes.
2. **Eerst 50 punten per workout.** Ligt daarvan minder dan 30 % op de route, dan valt de workout
   af (gereden is vanaf 50 %). Het aandeel uit 50 punten week hoogstens 0,08 af van het nauwkeurige.
3. **Punten op een platte kaart**, met de lengtegraad versmald naar de breedtegraad
   (`route_samples.py`). Dat is sneller dan op de bol, en `ST_LineInterpolatePoints` op de bol geeft
   in PostGIS 3.5 onzin op een stuk dat precies noord-zuid loopt.

De gevonden ritten en de dekking per dag waren voor en na gelijk (177 en 57 ritten).

## Grenzen

- **Overlapcontrole in het slechtste geval.** De controle kost bijna niets als routes elkaar
  overlappen; dan stopt hij bij het eerste paar. Het slechtste geval is honderden routes
  waarvan de rechthoeken elkaar wel overlappen, maar de routes niet binnen 25 m komen. Dan
  moet elk paar bekeken worden; met 750 rondjes kostte dat ongeveer 12 s. Bij routes die vanaf
  huis vertrekken komt dat in de praktijk niet voor.
- **Groei.** De grootte van `workout_samples` groeit lineair met het aantal meetpunten. De
  query's per workout blijven even snel. De query's voor de kaart en de analyses groeien met
  het aantal workouts in de selectie, niet met het aantal meetpunten.
