import json, os
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]
cfg = {"installed": {"client_id": os.environ["GOOGLE_CLIENT_ID_1"],
                     "client_secret": os.environ["GOOGLE_CLIENT_SECRET_1"],
                     "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                     "token_uri": "https://oauth2.googleapis.com/token",
                     "redirect_uris": ["http://127.0.0.1:8080/"]}}
flow = InstalledAppFlow.from_client_config(cfg, SCOPES)
creds = flow.run_local_server(port=8080, host="127.0.0.1", open_browser=True)
print(json.dumps({"refresh_token": creds.refresh_token}))
