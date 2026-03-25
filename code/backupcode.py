from fastapi import FastAPI
from pydantic import BaseModel
from datetime import datetime, timezone
import pytz, requests

app = FastAPI()

class AvailabilityRequest(BaseModel):
    timezone: str

def is_conflicting(slot_start, slot_end, busy_list):
    """Return True if the given slot overlaps with any busy time."""
    for busy in busy_list:
        busy_start, busy_end = busy["start"], busy["end"]
        # Overlap check
        if not (slot_end <= busy_start or slot_start >= busy_end):
            return True
    return False


@app.post("/availability")
def get_availability(req: AvailabilityRequest):
    slug = "shubhamsaini8766"
    timezone_str = req.timezone

    url = (
        f"https://app.hubspot.com/api/meetings-public/v3/book"
        f"?slug={slug}&includeInactiveLink=true&timezone={timezone_str}"
    )

    headers = {
        "accept": "application/json, text/javascript, */*; q=0.01",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
        ),
    }

    # === Fetch Data ===
    response = requests.get(url, headers=headers)
    if response.status_code != 200:
        return {"error": f"Failed to fetch data: {response.status_code}", "details": response.text}

    data = response.json()

    try:
        availabilities = data["linkAvailability"]["linkAvailabilityByDuration"]["1800000"]["availabilities"]
        busy_times = data["allUsersBusyTimes"][0]["busyTimes"]
    except KeyError:
        return {"error": "Invalid HubSpot response structure"}

    tz = pytz.timezone(timezone_str)
    filtered_slots = []

    # === Filter Out Busy Slots ===
    for slot in availabilities:
        start_utc = slot["startMillisUtc"]
        end_utc = slot["endMillisUtc"]

        if is_conflicting(start_utc, end_utc, busy_times):
            continue  # skip overlapping/busy slots

        start_dt_utc = datetime.fromtimestamp(start_utc / 1000, tz=timezone.utc)
        start_local = start_dt_utc.astimezone(tz)
        date_str = start_local.strftime("%a, %b %d")
        time_str = start_local.strftime("%I:%M %p")

        filtered_slots.append({
            "startMillisUtc": start_utc,
            "endMillisUtc": end_utc,
            "starttime": time_str,
            "date": date_str
        })

    if not filtered_slots:
        return {"status": "ok", "message": "No available non-busy slots found"}

    # Sort chronologically and return 2–3 nearest slots
    filtered_slots.sort(key=lambda s: s["startMillisUtc"])
    final_slots = filtered_slots[:3]

    return {
        "status": "ok",
        "slug": slug,
        "timezone": timezone_str,
        "slots": final_slots
    }
