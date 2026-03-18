import os
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse

load_dotenv(override=True)

app = FastAPI()

# Google OAuth URLs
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
def read_emails():

    access_token = user_tokens.get("default_user")

    if not access_token:
        raise HTTPException(status_code=401, detail="User not authenticated")

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    # Step 1: get list of messages
    list_url = "https://gmail.googleapis.com/gmail/v1/users/me/messages?q=newer_than:30d"

    res = requests.get(list_url, headers=headers).json()

    emails = []

    for msg in res.get("messages", []):

        msg_id = msg["id"]

        # Step 2: fetch message details
        detail_url = f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg_id}"

        msg_data = requests.get(detail_url, headers=headers).json()

        headers_data = msg_data["payload"]["headers"]

        subject = next(
            (h["value"] for h in headers_data if h["name"] == "Subject"), None
        )

        sender = next(
            (h["value"] for h in headers_data if h["name"] == "From"), None
        )

        date = next(
            (h["value"] for h in headers_data if h["name"] == "Date"), None
        )

        emails.append({
            "id": msg_id,
            "subject": subject,
            "from": sender,
            "date": date
        })

    return emails