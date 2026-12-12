import time
import httpx
from . import db
from .security import decrypt

BASE = "https://www.googleapis.com/youtube/v3"

class SemChave(RuntimeError):
    pass

def _dia():
    return time.strftime("%Y-%m-%d")

def _zera():
    with db.conn() as c:
        c.execute("UPDATE yt_keys SET usado=0, dia=? WHERE dia<>?", (_dia(), _dia()))

def proxima():
    _zera()
    with db.conn() as c:
        r = c.execute("SELECT * FROM yt_keys WHERE ativo=1 AND cool_ate<? AND dia=?"
                      " ORDER BY usado ASC LIMIT 1", (time.time(), _dia())).fetchone()
    if not r:
        raise SemChave("chaves em cooldown ou esgotadas")
    return r

def gastar(kid, u):
    with db.conn() as c:
        c.execute("UPDATE yt_keys SET usado=usado+? WHERE id=?", (u, kid))

def queimar(kid):
    from datetime import datetime, timedelta
    amanha = (datetime.now() + timedelta(days=1)).replace(hour=0, minute=5)
    with db.conn() as c:
        c.execute("UPDATE yt_keys SET cool_ate=?, usado=99999 WHERE id=?",
                  (amanha.timestamp(), kid))

async def get(rota, **params):
    erros = []
    for _ in range(6):
        try:
            k = proxima()
        except SemChave:
            break
        p = {"key": decrypt(k["key_enc"]), **params}
        async with httpx.AsyncClient(timeout=30) as cli:
            r = await cli.get(f"{BASE}/{rota}", params=p)
        gastar(k["id"], 100 if rota == "search" else 1)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (403, 429) and "quota" in r.text.lower():
            queimar(k["id"])
            erros.append("quota")
            continue
        erros.append(str(r.status_code))
    raise SemChave("busca falhou: " + ",".join(erros))
