import json, os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app import db, saude

db.init()
with db.conn() as c:
    itens = [dict(r) for r in c.execute(
        "SELECT id,video_id FROM pronto WHERE video_id IS NOT NULL")]

for i in itens:
    try:
        r = subprocess.run(["yt-dlp", "--skip-download", "-J",
                            f"https://youtu.be/{i['video_id']}"],
                           capture_output=True, text=True, timeout=60)
        v = json.loads(r.stdout).get("view_count") or 0
        with db.conn() as c:
            c.execute("UPDATE pronto SET views=?,sync_ts=? WHERE id=?", (v, time.time(), i["id"]))
    except Exception:
        pass

ini = time.time() - 7 * 86400
with db.conn() as c:
    rows = [dict(r) for r in c.execute(
        "SELECT channel_id,estado,COUNT(*) n,IFNULL(SUM(views),0) v FROM pronto"
        " WHERE ts>? GROUP BY channel_id,estado", (ini,))]

resumo, alertas = {}, []
for r in rows:
    e = resumo.setdefault(r["channel_id"], {"postado": 0, "agendado": 0,
                                            "descartado": 0, "estoque": 0, "views": 0})
    e[r["estado"]] = r["n"]
    e["views"] += r["v"]

for cid, e in resumo.items():
    total = sum(e[k] for k in ("postado", "agendado", "estoque", "descartado"))
    taxa = round(e["postado"] / max(total, 1) * 100)
    e["taxa"] = taxa
    if total >= 4 and taxa < 50:
        alertas.append({"tipo": "taxa_baixa", "canal": cid, "taxa": taxa, "total": total})
    if e["estoque"] >= 10:
        alertas.append({"tipo": "estoque_cheio", "canal": cid, "estoque": e["estoque"]})

serie = []
with db.conn() as c:
    for r in c.execute("SELECT v FROM kv WHERE k LIKE 'semana:%' ORDER BY k DESC LIMIT 4"):
        try:
            res = json.loads(r["v"])
        except Exception:
            continue
        p = sum(x.get("postado", 0) for x in res.values())
        t = sum(sum(x.get(k, 0) for k in ("postado", "agendado", "estoque", "descartado"))
                for x in res.values())
        serie.append(round(p / max(t, 1) * 100))
serie.reverse()
if len(serie) >= 3:
    tend, antiga = sum(serie[-3:]) / 3, sum(serie[:3]) / 3
    if tend < antiga - 8:
        alertas.append({"tipo": "queda_postagem", "canal": "todos",
                        "de": round(antiga), "para": round(tend)})

with db.conn() as c:
    for r in c.execute("SELECT channel_id, IFNULL(SUM(views),0) v FROM pronto"
                       " WHERE video_id IS NOT NULL GROUP BY channel_id").fetchall():
        db.kv(f"views:{r['channel_id']}", str(int(r["v"])))
db.kv(f"semana:{time.strftime('%Y-%m-%d')}", json.dumps(resumo, ensure_ascii=False))
db.kv("alertas", json.dumps(alertas, ensure_ascii=False))
print(f"nota {saude.registrar()} · {len(alertas)} alertas")
