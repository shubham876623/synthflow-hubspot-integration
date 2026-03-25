from fastapi import FastAPI, Query, Request
from pydantic import BaseModel
from datetime import datetime, timezone
import pytz
import requests, json, os
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="HubSpot Availability + SynthFlow Integration")

# ==============================
# ENVIRONMENT + CONFIG
# ==============================
HUBSPOT_TOKEN = os.getenv("HUBSPOT_TOKEN")
BASE_URL = "https://api.hubapi.com"
HEADERS = {
    "Authorization": f"Bearer {HUBSPOT_TOKEN}",
    "Content-Type": "application/json"
}

# ==============================
# AVAILABILITY ENDPOINT
# ==============================
class AvailabilityRequest(BaseModel):
    timezone: str


@app.post("/availability")
def get_availability(
    slug: str = Query(..., description="HubSpot meeting slug, e.g., 'launchvector/onlineacquisition'"),
    req: AvailabilityRequest = None
):
    """
    Fetch HubSpot meeting availability using slug + timezone.
    Returns: Most recent 3 available time slots.
    """

    url = "https://api.hubspot.com/meetings-public/v3/book/availability-page"

    params = {
        "hs_static_app": "MeetingsPublic",
        "hs_static_app_version": "1.57296",
        "monthOffset": "0",
        "slug": slug,
        "hubspotUtk": os.getenv("HUBSPOT_UTK", ""),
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
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        availabilities = data["linkAvailability"]["linkAvailabilityByDuration"]["1800000"]["availabilities"]

        tz = pytz.timezone(req.timezone)
        slots = []

        for a in availabilities:
            start_dt_utc = datetime.fromtimestamp(a["startMillisUtc"] / 1000, tz=timezone.utc)
            local_start = start_dt_utc.astimezone(tz)
            slots.append({
                "startMillisUtc": a["startMillisUtc"],
                "endMillisUtc": a["endMillisUtc"],
                "starttime": local_start.strftime("%I:%M %p"),
                "date": local_start.strftime("%a, %b %d"),
            })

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


# ==============================
# SYNTHFLOW → HUBSPOT ENDPOINT
# ==============================
@app.post("/synthflow-postcall")
async def synthflow_postcall(request: Request):
    data = await request.json()
    # print("📞 Received SynthFlow webhook:", json.dumps(data, indent=2))

    lead = data.get("lead", {}).get("prompt_variables", {})
    call = data.get("call", {})
    analysis = data.get("analysis", {})
    executed_actions = data.get("executed_actions", {})

    # --- Extract contact details ---
    phone = lead.get("phone_number") or lead.get("phone")
    email = lead.get("email")
    if not (phone or email):
        return {"error": "No phone or email found in SynthFlow data"}

    # --- Base HubSpot Properties ---
    hubspot_props = {
        "sf_last_call_status": call.get("status", ""),
        "sf_call_outcome": "booked" if analysis.get("goal") == "true" else "failed",
        "sf_end_call_reason": call.get("end_call_reason", ""),
        "sf_call_duration": call.get("duration", 0),
        "sf_start_time": call.get("start_time", ""),
        "sf_recording_url": call.get("recording_url", ""),
        "sf_transcript_url": call.get("transcript", ""),
        "sf_agent_name": lead.get("agent_name", ""),
        "sf_agent_version": call.get("model_id", ""),
        "sf_call_summary": analysis.get("call_summary_feedback", ""),
        "sf_meeting_link": "",
        "sf_selected_timeslot": "",
        "sf_attempt_count": 1,
        "sf_last_webhook_response": "200 OK",
        "sf_error_message": data.get("error_message", "")
    }

    # --- Step 1: Find or Create Contact ---
    contact_id = find_contact_by_phone(phone) if phone else find_contact_by_email(email)
    if not contact_id:
        print("⚠️ No contact found, creating new one...")
        contact_id = create_contact(email, phone, hubspot_props)

    # --- Step 2: Check if booking action was executed ---
    book_action = executed_actions.get("book_hubspot_meeting", {})
    meeting_added = False

    if book_action and book_action.get("return_value", {}).get("status") == "success":
        print("📅 Booking action detected — fetching meeting details from CRM...")
        meeting_info = extract_meeting_from_crm(contact_id)
        if meeting_info:
            hubspot_props.update(meeting_info)
            hubspot_props["sf_call_outcome"] = "booked"
            meeting_added = True
            print("✅ Added meeting details from CRM.")
        else:
            print("⚠️ No associated meeting found for contact.")
    else:
        print("ℹ️ No meeting booking action found, updating call details only.")

    # --- Step 3: Update Contact ---
    update_contact(contact_id, hubspot_props)

    return {
        "ok": True,
        "hubspot_contact_id": contact_id,
        "meeting_added": meeting_added,
        "props": hubspot_props
    }


# ==============================
# HUBSPOT UTILITIES
# ==============================
def find_contact_by_phone(phone: str):
    url = f"{BASE_URL}/crm/v3/objects/contacts/search"
    payload = {
        "filterGroups": [{
            "filters": [{"propertyName": "phone", "operator": "EQ", "value": phone}]
        }]
    }
    r = requests.post(url, headers=HEADERS, json=payload)
    if r.status_code != 200:
        print("❌ Error finding contact by phone:", r.text)
        return None
    results = r.json().get("results", [])
    return results[0]["id"] if results else None


def find_contact_by_email(email: str):
    url = f"{BASE_URL}/crm/v3/objects/contacts/search"
    payload = {
        "filterGroups": [{
            "filters": [{"propertyName": "email", "operator": "EQ", "value": email}]
        }]
    }
    r = requests.post(url, headers=HEADERS, json=payload)
    if r.status_code != 200:
        print("❌ Error finding contact by email:", r.text)
        return None
    results = r.json().get("results", [])
    return results[0]["id"] if results else None


def update_contact(contact_id, props: dict):
    url = f"{BASE_URL}/crm/v3/objects/contacts/{contact_id}"
    payload = {"properties": props}
    r = requests.patch(url, headers=HEADERS, json=payload)
    if (r.status_code) =="200":
        return {
            "status": "updated"
        }
    else:
         return {
            "status":  print("❌ something went wrong :", r.text)
        }
  
def create_contact(email, phone, props: dict):
    url = f"{BASE_URL}/crm/v3/objects/contacts"
    props.update({"email": email, "phone": phone})
    payload = {"properties": props}
    r = requests.post(url, headers=HEADERS, json=payload)
    print("🆕 HubSpot create contact:", r.status_code, r.text)
    if r.status_code in [200, 201]:
        return r.json().get("id")
    return None


# ==============================
# MEETING FETCHER
# ==============================
def extract_meeting_from_crm(contact_id):
    """
    Fetch the latest MEETING engagement associated with the contact.
    Works instantly — same data as HubSpot UI under 'Activities → Meetings'.
    """
    try:
        url = f"{BASE_URL}/engagements/v1/engagements/associated/contact/{contact_id}/paged"
        r = requests.get(url, headers=HEADERS)
        if r.status_code != 200:
            print("❌ Error fetching meeting engagements:", r.text)
            return None

        engagements = r.json().get("results", [])
        meetings = [e for e in engagements if e.get("engagement", {}).get("type") == "MEETING"]
        # print(f"✅ Found {len(meetings)} meetings for contact {contact_id}")

        if not meetings:
            print("⚠️ No meeting engagements found for this contact.")
            return None

        # Get the most recent meeting
        latest = sorted(meetings, key=lambda x: x["engagement"]["timestamp"], reverse=True)[0]
        meta = latest.get("metadata", {})

        start_ms = meta.get("startTime")
        subject = meta.get("title", "No subject")
        timezone_str = meta.get("timezone", "UTC")

        # --- Prefer official meeting link fields ---
        meeting_link = (
            meta.get("videoConferenceUrl")
            or meta.get("location")
            or ""
        )

        # --- Fallback: try to parse from body if above fields are empty ---
        if not meeting_link:
            body = meta.get("body", "") or meta.get("bodyPreview", "")
            if "https" in body:
                import re
                links = re.findall(r'https?://\S+', body)
                meeting_link = links[0] if links else ""

        # --- Convert start time to readable format ---
        formatted_time = ""
        if start_ms:
            dt = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc)
            try:
                import pytz
                tz = pytz.timezone(timezone_str)
                dt = dt.astimezone(tz)
            except Exception:
                pass
            formatted_time = dt.strftime("%a, %b %d at %I:%M %p %Z")

        return {
            "sf_meeting_link": meeting_link,
            "sf_selected_timeslot": formatted_time,
            "sf_call_summary": subject,
        }

    except Exception as e:
        print("❌ Error extracting meeting info:", e)
        return None
