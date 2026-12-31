"""YouTube OAuth helper.

First time (on your own computer, with a browser):   python youtube_auth.py
This creates token.json. For GitHub Actions, paste the contents of token.json
into a repository secret named YT_TOKEN_JSON.
"""
import json
import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
ROOT = Path(__file__).parent
TOKEN = ROOT / "token.json"
CLIENT_SECRET = ROOT / "client_secret.json"


def get_credentials(interactive=False):
    creds = None
    from_env = bool(os.getenv("YT_TOKEN_JSON"))
    if from_env:
        creds = Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_JSON"]), SCOPES)
    elif TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)

    if creds and not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        if not from_env:
            TOKEN.write_text(creds.to_json())

    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("Not logged in to YouTube. Run:  python youtube_auth.py")
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
        creds = flow.run_local_server(port=0)
        TOKEN.write_text(creds.to_json())
    return creds


if __name__ == "__main__":
    get_credentials(interactive=True)
    print("Done. token.json saved.")
