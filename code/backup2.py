from fastapi import FastAPI, Query
from pydantic import BaseModel
from datetime import datetime, timezone
import pytz
import requests

app = FastAPI(title="HubSpot Availability API")

class AvailabilityRequest(BaseModel):
    timezone: str

@app.post("/availability")
def get_availability(
    slug: str = Query(..., description="HubSpot meeting slug, e.g., 'launchvector/onlineacquisition'"),
    req: AvailabilityRequest = None
):
    """
    Fetch HubSpot meeting availability using:
    - slug (query param)
    - timezone (POST body)
    Returns: Most recent 3 available time slots in your desired format.
    """

    url = "https://api.hubspot.com/meetings-public/v3/book/availability-page"

    params = {
        "hs_static_app": "MeetingsPublic",
        "hs_static_app_version": "1.57296",
        "monthOffset": "0",
        "slug": slug,
        "hubspotUtk": "43837c51cb6e8796acf5a00783816fc6",
        "timezone": req.timezone,
    }

    headers = {
        "accept": "application/json, text/javascript, */*; q=0.01",
        "accept-language": "en-US,en;q=0.9",
        "origin": "https://launchvector.com",
        "referer": "https://launchvector.com/",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/141.0.0.0 Safari/537.36"
        ),
    }

    try:
        # --- API Call ---
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

     
        availabilities = data["linkAvailability"]["linkAvailabilityByDuration"]["1800000"]["availabilities"]
       

        tz = pytz.timezone(req.timezone)
        slots = []

        for a in availabilities:
            start_dt_utc = datetime.fromtimestamp(a["startMillisUtc"] / 1000, tz=timezone.utc)
            end_dt_utc = datetime.fromtimestamp(a["endMillisUtc"] / 1000, tz=timezone.utc)

            # Convert to local timezone
            local_start = start_dt_utc.astimezone(tz)
            local_end = end_dt_utc.astimezone(tz)

            slots.append({
                "startMillisUtc": a["startMillisUtc"],
                "endMillisUtc": a["endMillisUtc"],
                "starttime": local_start.strftime("%I:%M %p"),
                "date": local_start.strftime("%a, %b %d"),
            })

        # --- Sort and get most recent 3 ---
        slots.sort(key=lambda x: x["startMillisUtc"])
        slots = slots[:3]

        return {
            "status": "ok",
            "slug": slug,
            "timezone": req.timezone,
            "slots": slots
        }

    except Exception as e:
        return {"error": str(e)}
