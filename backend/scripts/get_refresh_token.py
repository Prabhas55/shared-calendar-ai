"""One-time: authorise the calendar owner account and print a refresh token.
Run from backend/:  python scripts/get_refresh_token.py
Requires http://localhost:8080/ in the OAuth client's Authorized redirect URIs."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from google_auth_oauthlib.flow import InstalledAppFlow
from app.config import env
from app.calendar_service import SCOPES

cfg = {"web": {
    "client_id": env("GOOGLE_CLIENT_ID"), "client_secret": env("GOOGLE_CLIENT_SECRET"),
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token",
    "redirect_uris": ["http://localhost:8080/"],
}}
flow = InstalledAppFlow.from_client_config(cfg, SCOPES)
creds = flow.run_local_server(port=8080, access_type="offline", prompt="consent")
print("\nGOOGLE_REFRESH_TOKEN=" + creds.refresh_token)
