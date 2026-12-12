import json, time
from . import db

def calcular():
    ini = time.time() - 7 * 86400
    with db.conn() as c:
        por = {r["channel_id"]: dict(r) for r in c.execute(
            "SELECT channel_id, SUM(estado='postado') postado, SUM(estado='estoque') estoque,"
            " SUM(estado='descartado') descartado FROM pronto WHERE ts>? GROUP BY channel_id",
            (ini,))}
        falhas = c.execute("SELECT COUNT(*) n FROM jobs WHERE status='error'").fetchone()["n"]
    try:
        alertas = json.loads(db.kv("alertas") or "[]")
    except Exception:
        alertas = []
    itens, nota = [], 100
    for cid, e in por.items():
        total = e["postado"] + e["estoque"] + e["descartado"]
        taxa = round(e["postado"] / max(total, 1) * 100)
        pts = 0 if taxa >= 70 else 15 if taxa >= 50 else 30
        nota -= pts
        itens.append({"canal": cid, "taxa": taxa, "estoque": e["estoque"],
                      "postado": e["postado"],
                      "nivel": "critico" if pts == 30 else "atencao" if pts else "ok"})
    nota -= min(20, falhas * 4)
    if any(a["tipo"] == "queda_postagem" for a in alertas):
        nota -= 15
    if any(a["tipo"] == "estoque_cheio" for a in alertas):
        nota -= 10
    return {"nota": max(0, nota), "falhas": falhas, "alertas": alertas,
            "canais": sorted(itens, key=lambda x: x["nivel"] != "critico")}

def registrar():
    n = calcular()["nota"]
    db.kv(f"saude:{time.strftime('%Y-%m-%d')}", str(n))
    return n
