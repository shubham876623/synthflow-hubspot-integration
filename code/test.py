import requests, json

HUBSPOT_TOKEN = "YOUR_HUBSPOT_PRIVATE_APP_TOKEN"
HEADERS = {
    "Authorization": f"Bearer {HUBSPOT_TOKEN}",
    "Content-Type": "application/json"
}

group_payload = {
    "name": "synthflow_ai_integration",
    "label": "SynthFlow AI Integration",
    "displayOrder": 1,
    "description": "All fields used for SynthFlow ↔ HubSpot integration"
}

response = requests.post(
    "https://api.hubspot.com/crm/v3/properties/contacts/groups",
    headers=HEADERS,
    json=group_payload
)

print(response.status_code, response.text)
