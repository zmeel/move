# Sports Tracker API — bevindingen (fase 0)

De API is onofficieel en niet gedocumenteerd. Dit document houdt bij wat **bevestigd** is en wat nog **te verifiëren** valt. Werk het bij na elke run van `scripts/explore_api.py`.

Legenda: ✅ bevestigd · ❓ nog te verifiëren (community-kennis) · ❌ werkt niet

## Algemeen

| Onderwerp | Status | Bevinding |
|---|---|---|
| Basis-URL | ✅ | `https://api.sports-tracker.com/apiserver/v1` (nginx, HTTP/2) |
| Antwoordformaat | ✅ | JSON-envelop: `{"error": {...} \| null, "payload": ..., "metadata": {"ts": "<ms>"}}` |
| Fout zonder authenticatie | ✅ | HTTP 403, `{"error": {"code": "403", "description": "Forbidden"}, "payload": null}` |
| Onbekend pad | ✅ | HTTP 404, `{"error": {"code": "404", "description": "Not found"}}` |
| Tijden | ✅ | `metadata.ts` is een Unix-tijd in milliseconden (string) |

## Authenticatie

| Onderwerp | Status | Bevinding |
|---|---|---|
| `POST /login` | ✅ bestaat | Zonder parameters: HTTP 400, `Required request parameter 'l' ... is not present`. Formulierveld `l` is dus verplicht. |
| Velden | ❓ | `l` = gebruikersnaam of e-mail, `p` = wachtwoord |
| Sessiesleutel in antwoord | ❓ | Veld `sessionkey` (op het hoogste niveau of in `payload`) |
| Header | ❓ | `STTAuthorization: <sessionkey>` |
| Queryparameter | ❓ | `?token=<sessionkey>` voor downloads |
| Geldigheid van de sleutel | ❓ | Onbekend hoe lang een sessiesleutel geldig blijft |

## Endpoints

| Endpoint | Status | Bevinding |
|---|---|---|
| `GET /workouts?limited=true&limit=<n>` | ✅ bestaat (403 zonder auth) | Lijst van workouts in `payload` ❓ |
| `GET /user` | ✅ bestaat (403 zonder auth) | Gebruikersprofiel ❓ |
| `GET /workout/exportGpx/{workoutKey}` | ✅ bestaat (403 zonder auth) | GPX-export ❓ |
| `GET /workout/exportFit/{workoutKey}` | ✅ bestaat (403 zonder auth) | FIT-export ❓ |
| `GET /workouts/{workoutKey}` | ❓ | Details van één workout |
| `GET /workouts/{workoutKey}/data` | ❓ | Tijdreeksen van één workout |
| `GET /workouts/export/{code}?brand=SUUNTOAPP` | ✅ | Deellink uit de Suunto-app, werkt **zonder** inloggen. Zie hieronder. |

## Deellink-export (`/workouts/export/{code}`)

Getest met een echte wandeling (2026-12-05). Het bestand zelf staat **niet** in git; een geanonimiseerd stuk staat in `tests/fixtures/gpx/walking_suunto_share_export.gpx`.

- Content-type `application/gpx+xml;charset=UTF-8`, `content-disposition: attachment; filename="suuntoapp-Walking-<starttijd>-track.gpx"`.
- GPX 1.1, `creator="Suunto app"`. Er wordt een Garmin `TrackPointExtension`-namespace gedeclareerd, maar die wordt niet gebruikt.
- Per trackpunt alleen `lat`, `lon`, `time` (UTC, `Z`) en meestal `ele`: 5945 punten, 5587 met hoogte. **Geen hartslag, cadans of snelheid.**
- Ongeveer 1 punt per 2 seconden.
- In de metadata staan de gebruikersnaam (`<author><name>`) en de sport plus starttijd (`<name>`).
- De code in de link is versleuteld of ondertekend en dus geen `workoutKey`. Daarom is deze link niet bruikbaar voor bulk-import.

**Conclusie:** GPX uit de deellink is te mager voor de analyses (geen hartslag). Dit bevestigt de keuze in SPEC §5 om FIT als primaire bron te nemen. Te verifiëren: of `exportGpx` met authenticatie wél hartslag in `gpxtpx:TrackPointExtension` zet.

## Sporten (`activityId`)

Nog in te vullen na de eerste echte run. Herken de sporten aan datums en duur in de rapporttabel.

| activityId | Sport (Move-code) | Aantal | Opmerking |
|---|---|---|---|
| ❓ | `walking` | | |
| ❓ | `cycling` | | |
| ❓ | `indoor_cycling` | | |
| ❓ | `weight_training` | | |
| ❓ | `pilates` | | |

## Velden in de workoutlijst

Nog in te vullen na de eerste echte run (zie `report.md`, sectie *Field coverage*).

## Openstaande vragen

1. Geeft login met e-mail en wachtwoord een sessiesleutel, en hoe lang blijft die geldig?
2. Welke `activityId` hoort bij welke sport?
3. Werkt `exportFit` voor alle sporten, ook voor sporten zonder GPS?
4. Is er een endpoint met tijdreeksen in JSON, en hoeveel kan `limit` maximaal zijn?
5. Hoe gaat de API om met tempo: is er een rate limit, en wat antwoordt hij dan?

## Werkwijze

```bash
cp .env.example .env    # vul STT_SESSION_KEY of STT_USERNAME + STT_PASSWORD in
set -a; . ./.env; set +a
python scripts/explore_api.py
```

De uitvoer staat in `exploration_output/`, die buiten git blijft. `report.md` bevat alleen veldnamen, aantallen en datums. Echte GPX-bestanden maak je anoniem met:

```bash
python scripts/anonymize_gpx.py <in.gpx> tests/fixtures/gpx/<naam>.gpx
```

FIT-fixtures worden in fase 2 **synthetisch** gemaakt. Echte FIT-bestanden bevatten serienummers van het horloge en GPS-data, en die zijn niet betrouwbaar anoniem te maken zonder het bestand opnieuw te schrijven.
