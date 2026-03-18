import os
from urllib.parse import urlencode
from fastapi import FastAPI, HTTPException, Request, Body
from pathlib import Path
from fastapi.responses import FileResponse, RedirectResponse
from bs4 import BeautifulSoup
import requests
from main import chatbot, gmail_agent

app = FastAPI()
GENERATED_IMAGE_PATH = Path(__file__).resolve().parent / "generated.png"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

# Environment variables
CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI", "http://localhost:8000/google/callback"
)

# Gmail + Calendar scopes
SCOPE = (
    "https://www.googleapis.com/auth/gmail.readonly "
    "https://www.googleapis.com/auth/calendar"
)

# temporary token storage (replace with DB later)
user_tokens = {}


import base64

def extract_email_body(payload):

    if payload.get("body", {}).get("data"):
        try:
            return base64.urlsafe_b64decode(
                payload["body"]["data"]
            ).decode("utf-8")
        except Exception:
            return ""

    if "parts" in payload:
        for part in payload["parts"]:
            body = extract_email_body(part)
            if body:
                return body

    return ""

def clean_html(body):

    if not body:
        return ""

    soup = BeautifulSoup(body, "html.parser")

    return soup.get_text(" ", strip=True)

@app.get("/")
async def read_root():
    return {"message": "Hello, FastAPI!"}


@app.get("/chatbot")
async def chat_with_bot(input_text: str):
    chatbot_instance = chatbot()
    response = await chatbot_instance.chat_bot(input_text)
    return response


@app.get("/generated-image")
def get_generated_image():
    if not GENERATED_IMAGE_PATH.exists():
        raise HTTPException(status_code=404, detail="No generated image found.")
    return FileResponse(GENERATED_IMAGE_PATH, media_type="image/png")

def validate_config():
    if not CLIENT_ID or not CLIENT_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Missing GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET",
        )


# ------------------------------------------------
# Step 1: Redirect user to Google login
# ------------------------------------------------
@app.get("/google/login")
def google_login():
    validate_config()

    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
    }

    auth_url = f"{GOOGLE_AUTH_URL}?{urlencode(params)}"
    print(auth_url)

    return RedirectResponse(auth_url)


# ------------------------------------------------
# Step 2: Google redirects here with auth_code
# ------------------------------------------------
@app.get("/google/callback")
def google_callback(request: Request):
    validate_config()

    auth_code = request.query_params.get("code")

    if not auth_code:
        raise HTTPException(status_code=400, detail="Authorization code missing")

    token_response = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code": auth_code,
            "grant_type": "authorization_code",
            "redirect_uri": REDIRECT_URI,
        },
        timeout=20,
    )

    if not token_response.ok:
        raise HTTPException(
            status_code=token_response.status_code,
            detail=token_response.text,
        )

    tokens = token_response.json()

    access_token = tokens.get("access_token")

    # store token (in production store in DB)
    user_tokens["default_user"] = access_token

    return {
        "message": "Google authentication successful",
        "access_token_saved": True,
    }


# ------------------------------------------------
# Step 3: Gmail Tool – Read emails
# ------------------------------------------------

@app.get("/gmail/emails")
async def read_emails():

    access_token = user_tokens.get("default_user")

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    # list_url = "https://gmail.googleapis.com/gmail/v1/users/me/messages?q=newer_than:30d&maxResults=5"
    #list_url = "https://gmail.googleapis.com/gmail/v1/users/me/messages?q=in:inbox newer_than:30d"
    list_url = "https://gmail.googleapis.com/gmail/v1/users/me/messages?q=category:primary newer_than:30d"

    res = requests.get(list_url, headers=headers).json()

    emails = []

    for msg in res.get("messages", []):

        msg_id = msg["id"]

        detail_url = f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg_id}?format=full"

        msg_data = requests.get(detail_url, headers=headers).json()

        payload = msg_data["payload"]

        headers_data = payload["headers"]

        subject = next((h["value"] for h in headers_data if h["name"] == "Subject"), None)

        sender = next((h["value"] for h in headers_data if h["name"] == "From"), None)

        date = next((h["value"] for h in headers_data if h["name"] == "Date"), None)

        # Extract email body
        body = clean_html(extract_email_body(payload))

        emails.append({
            "subject": subject,
            "from": sender,
            "date": date,
            "body": body[:500]  # limit length
        })

    return emails

@app.post("/summarize-emails")
async def summarize_emails(raw_emails: list = Body(...)):

    email_summarizer_instance = gmail_agent()

    email_text = "\n\n".join(
        f"Subject: {email.get('subject')}\nFrom: {email.get('from')}\nDate: {email.get('date')}"
        for email in raw_emails
    )

    response = await email_summarizer_instance.summarize_emails(email_text)

    return {"summary": response}


@app.get("/calendar/events")
async def get_calendar_events():

    access_token = user_tokens.get("default_user")

    if not access_token:
        raise HTTPException(status_code=401, detail="User not authenticated")

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"

    params = {
        "maxResults": 10,
        "singleEvents": True,
        "orderBy": "startTime",
        "timeMin": "2026-03-17T00:00:00Z",
        "timeMax": "2026-03-18T23:59:59Z"
    }

    response = requests.get(url, headers=headers, params=params)
    cleaned_response = clean_calendar_events(response.json())

    return cleaned_response

def clean_calendar_events(data):

    events = []

    for event in data.get("items", []):

        start = event.get("start", {})
        end = event.get("end", {})

        # handle both dateTime and date
        start_time = start.get("dateTime") or start.get("date")
        end_time = end.get("dateTime") or end.get("date")

        events.append({
            "title": event.get("summary"),
            "start": start_time,
            "end": end_time,
            "type": event.get("eventType", "default")
        })

    return events

from fastapi import Body

@app.post("/calendar/create")
def create_calendar_event():

    event = {
        "summary": "Test Event from Saarathi",
        "start": {
            "dateTime": "2026-03-17T10:00:00Z"
        },
        "end": {
            "dateTime": "2026-03-17T11:00:00Z"
        }
    }

    access_token = user_tokens.get("default_user")

    if not access_token:
        raise HTTPException(status_code=401, detail="User not authenticated")

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"

    response = requests.post(url, headers=headers, json=event)

    if not response.ok:
        raise HTTPException(status_code=400, detail=response.text)

    return response.json()
