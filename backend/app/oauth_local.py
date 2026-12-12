import http.server, os, socketserver, threading, urllib.parse
from google_auth_oauthlib.flow import Flow
from . import db
from .security import encrypt

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]
ESTADO = {}

def _flow(projeto=1):
    return Flow.from_client_config({"installed": {
        "client_id": os.environ[f"GOOGLE_CLIENT_ID_{projeto}"],
        "client_secret": os.environ[f"GOOGLE_CLIENT_SECRET_{projeto}"],
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": ["http://127.0.0.1:8080/"]}}, SCOPES,
        redirect_uri="http://127.0.0.1:8080/")

def iniciar(channel_id, projeto=1):
    f = _flow(projeto)
    url, _ = f.authorization_url(access_type="offline", prompt="consent")
    ESTADO[channel_id] = {"estado": "aguardando", "flow": f}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in q:
                f.fetch_token(code=q["code"][0])
                with db.conn() as c:
                    c.execute("UPDATE channels SET refresh_token_enc=? WHERE id=?",
                              (encrypt(f.credentials.refresh_token), channel_id))
                ESTADO[channel_id]["estado"] = "conectado"
                corpo = b"<h2>Conectado. Feche.</h2>"
            else:
                ESTADO[channel_id]["estado"] = "negado"
                corpo = b"<h2>Negado.</h2>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(corpo)

        def log_message(self, *a):
            pass

    def servir():
        with socketserver.TCPServer(("127.0.0.1", 8080), H) as srv:
            srv.timeout = 180
            srv.handle_request()

    threading.Thread(target=servir, daemon=True).start()
    return url
