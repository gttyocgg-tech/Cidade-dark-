import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from . import db
from .security import decrypt

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]

def _svc(ch, api="youtube"):
    p = ch["projeto"] if "projeto" in ch.keys() else 1
    creds = Credentials(token=None, refresh_token=decrypt(ch["refresh_token_enc"]),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ[f"GOOGLE_CLIENT_ID_{p}"],
        client_secret=os.environ[f"GOOGLE_CLIENT_SECRET_{p}"], scopes=SCOPES)
    return build(api, "v3", credentials=creds, cache_discovery=False)

def upload(ch, path, title, desc, tags, publish_at=None):
    body = {"snippet": {"title": title[:100], "description": desc[:4900],
                        "tags": tags, "categoryId": "27"},
            "status": {"privacyStatus": "private" if publish_at else "public",
                       "selfDeclaredMadeForKids": False}}
    if publish_at:
        body["status"]["publishAt"] = publish_at
    media = MediaFileUpload(path, chunksize=8 * 1024 * 1024, resumable=True,
                            mimetype="video/mp4")
    req = _svc(ch).videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]

def thumb(ch, vid, caminho):
    _svc(ch).thumbnails().set(videoId=vid,
        media_body=MediaFileUpload(caminho, mimetype="image/jpeg")).execute()

def legenda(ch, vid, srt):
    _svc(ch).captions().insert(part="snippet", body={"snippet": {
        "videoId": vid, "language": "pt-BR", "name": "Portugues", "isDraft": False}},
        media_body=MediaFileUpload(srt, mimetype="application/octet-stream")).execute()

def playlist_add(ch, vid):
    pid = ch["playlist_id"] if "playlist_id" in ch.keys() and ch["playlist_id"] else None
    if not pid:
        pid = _svc(ch).playlists().insert(part="snippet,status", body={
            "snippet": {"title": f"{ch['name']} serie"},
            "status": {"privacyStatus": "public"}}).execute()["id"]
        with db.conn() as c:
            c.execute("UPDATE channels SET playlist_id=? WHERE id=?", (pid, ch["id"]))
    _svc(ch).playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()

def comentar(ch, vid, texto):
    _svc(ch).commentThreads().insert(part="snippet", body={"snippet": {
        "videoId": vid, "topLevelComment": {"snippet": {"textOriginal": texto}}}}).execute()


def status(ch, vid, privacidade):
    _svc(ch).videos().update(part="status", body={"id": vid, "status": {
        "privacyStatus": privacidade, "selfDeclaredMadeForKids": False}}).execute()
