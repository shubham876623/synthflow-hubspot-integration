import requests
import json
from dotenv import load_dotenv
load_dotenv()
import os
token = os.getenv("HUBSPOT_TOKEN")
# =====================================================
# CONFIGURATION
# =====================================================

BASE_URL = "https://api.hubspot.com"
HEADERS = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}

# =====================================================
# 1️⃣ CREATE CUSTOM PROPERTIES
# =====================================================
def create_properties():
    """Create all SynthFlow-related HubSpot contact properties"""
    payload = {
        "inputs": [
            {"name": "sf_last_call_status", "label": "SF Last Call Status", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Call status (completed, no-answer, voicemail)"},
            {"name": "sf_call_outcome", "label": "SF Call Outcome", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Call outcome (qualified, booked, declined)"},
            {"name": "sf_end_call_reason", "label": "SF End Call Reason", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Reason why the call ended"},
            {"name": "sf_call_duration", "label": "SF Call Duration", "type": "number", "fieldType": "number",
             "groupName": "synthflow_ai_integration", "description": "Duration of the call in seconds"},
            {"name": "sf_start_time", "label": "SF Call Start Time", "type": "datetime", "fieldType": "date",
             "groupName": "synthflow_ai_integration", "description": "Start time of the call"},
            {"name": "sf_recording_url", "label": "SF Recording URL", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Recording URL of the call"},
            {"name": "sf_transcript_url", "label": "SF Transcript URL", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Transcript URL or text"},
            {"name": "sf_agent_name", "label": "SF Agent Name", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Name of the AI agent"},
            {"name": "sf_agent_version", "label": "SF Agent Version", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Version of the SynthFlow agent"},
            {"name": "sf_call_summary", "label": "SF Call Summary", "type": "string", "fieldType": "textarea",
             "groupName": "synthflow_ai_integration", "description": "Summary of the call"},
            {"name": "sf_meeting_link", "label": "SF Meeting Link", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Meeting booking link (HubSpot or Calendly)"},
            {"name": "sf_selected_timeslot", "label": "SF Selected Timeslot", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Human-readable selected meeting time"},
            {"name": "sf_attempt_count", "label": "SF Attempt Count", "type": "number", "fieldType": "number",
             "groupName": "synthflow_ai_integration", "description": "Number of call attempts"},
            {"name": "sf_last_webhook_response", "label": "SF Last Webhook Response", "type": "string", "fieldType": "text",
             "groupName": "synthflow_ai_integration", "description": "Last webhook response status"},
            {"name": "sf_error_message", "label": "SF Error Message", "type": "string", "fieldType": "textarea",
             "groupName": "synthflow_ai_integration", "description": "Error or failure message"}
        ]
    }

    response = requests.post(f"{BASE_URL}/crm/v3/properties/contacts/batch/create", headers=HEADERS, json=payload)
    if response.status_code in [200, 201]:
        print("✅ All properties created successfully!")
    else:
        print("❌ Error creating properties:", response.status_code)
        print(json.dumps(response.json(), indent=2))

# =====================================================
# 2️⃣ UPDATE CONTACT PROPERTIES
# =====================================================
def update_contact(contact_id, synthflow_data):
    """Update HubSpot contact with SynthFlow webhook data"""
    call = synthflow_data.get("call", {})
    lead = synthflow_data.get("lead", {}).get("prompt_variables", {})
    analysis = synthflow_data.get("analysis", {})

    payload = {
        "properties": {
            "sf_last_call_status": call.get("status", ""),
            "sf_call_outcome": "failed" if analysis.get("goal") == "false" else "qualified",
            "sf_end_call_reason": call.get("end_call_reason", ""),
            "sf_call_duration": call.get("duration", 0),
            "sf_start_time": call.get("start_time", ""),
            "sf_recording_url": call.get("recording_url", ""),
            "sf_transcript_url": call.get("transcript", ""),
            "sf_agent_name": lead.get("agent_name", ""),
            "sf_agent_version": "v1.0",
            "sf_call_summary": analysis.get("call_summary_feedback", ""),
            "sf_meeting_link": "",
            "sf_selected_timeslot": "",
            "sf_attempt_count": 1,
            "sf_last_webhook_response": "200 OK",
            "sf_error_message": synthflow_data.get("error_message", "")
        }
    }

    url = f"{BASE_URL}/crm/v3/objects/contacts/{contact_id}"
    response = requests.patch(url, headers=HEADERS, json=payload)

    if response.status_code in [200, 204]:
        print(f"✅ Contact {contact_id} updated successfully.")
    else:
        print("❌ Failed to update contact:", response.status_code)
        print(json.dumps(response.json(), indent=2))

# =====================================================
# 3️⃣ (OPTIONAL) FIND CONTACT BY PHONE OR EMAIL
# =====================================================
def find_contact_by_email(email):
    """Search HubSpot contact by email"""
    url = f"{BASE_URL}/crm/v3/objects/contacts/search"
    payload = {
        "filterGroups": [
            {"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}
        ],
        "properties": ["email", "firstname", "lastname"]
    }
    response = requests.post(url, headers=HEADERS, json=payload)
    if response.status_code == 200:
        results = response.json().get("results", [])
        return results[0]["id"] if results else None
    print("❌ Error searching contact:", response.status_code, response.text)
    return None

# =====================================================
# USAGE EXAMPLE
# =====================================================
if __name__ == "__main__":
    # Run once to create all properties
    create_properties()

    # Example SynthFlow webhook data
    synthflow_response = {
        "status": "completed",
        "error_message": "",
        "lead": {
            "prompt_variables": {
                "agent_name": "Julie",
                "email": "875596sh@gmail.com"
            }
        },
        "call": {
            "status": "completed",
            "end_call_reason": "human_pick_up_cut_off",
            "duration": 18,
            "start_time": "2025-10-26T11:33:19+05:30",
            "recording_url": "https://storage.googleapis.com/...mp4",
            "transcript": "bot: Hey there! This is Julie..."
        },
        "analysis": {
            "goal": "false",
            "call_summary_feedback": "The call was initiated but cut off early."
        }
    }

    # Find and update the contact
    email = synthflow_response["lead"]["prompt_variables"]["email"]
    contact_id = find_contact_by_email(email)
    if contact_id:
        update_contact(contact_id, synthflow_response)
    else:
        print("⚠️ Contact not found for email:", email)
