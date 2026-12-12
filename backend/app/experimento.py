import math, os, random, statistics, time
from datetime import datetime, timedelta
from . import db

ABERTOS = {"agendada", "medida", "empate", "inconclusivo", "exposicao_desigual", "amostra_pequena"}
PERFIS = [
    {"nome": "A", "gancho": "pergunta direta", "duracao_plano": 0.0,
     "estrutura": "gancho > prova > virada > corte"},
    {"nome": "B", "gancho": "afirmacao polemica", "duracao_plano": 1.6,
     "estrutura": "cena final primeiro > gancho > explicacao"},
    {"nome": "C", "gancho": "primeira pessoa", "duracao_plano": 0.7,
     "estrutura": "gancho > tres beats > pergunta aberta"},
]
JANELA = os.getenv("PUBLISH_WINDOW", "11:00,17:00,21:00")

def slots(n=3):
    horas = [h.strip() for h in JANELA.split(",") if h.strip()][:n]
    agora, out = datetime.now(), []
    for i, h in enumerate(horas):
        hh, mm = map(int, h.split(":"))
        d = (agora + timedelta(days=i // len(horas))).replace(hour=hh, minute=mm,
                                                              second=0, microsecond=0)
        if d > agora + timedelta(minutes=20):
            out.append(d)
    while len(out) < n:
        out.append((out[-1] if out else agora) + timedelta(days=1))
    return out

def iso_utc(d):
    return (d - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

def abertos(canal=None):
    q = ("SELECT DISTINCT v.job_id, j.channel_id FROM variante v JOIN jobs j ON j.id=v.job_id"
         " WHERE v.estado IN (%s)" % ",".join("?" * len(ABERTOS)))
    with db.conn() as c:
        rows = c.execute(q, tuple(ABERTOS)).fetchall()
    return [r for r in rows if not canal or r["channel_id"] == canal]

def pode_abrir(canal):
    if len(abertos()) >= int(os.getenv("EXP_MAX_GLOBAL", "2")):
        return False, "orcamento global cheio"
    if len(abertos(canal)) >= int(os.getenv("EXP_MAX_ABERTOS", "1")):
        return False, "ja existe experimento aberto"
    return True, ""

def sortear(canal, k=3):
    with db.conn() as c:
        rows = c.execute("SELECT rotulo, COUNT(*) n FROM variante v JOIN jobs j ON j.id=v.job_id"
                         " WHERE j.channel_id=? AND v.estado='campea' GROUP BY rotulo",
                         (canal,)).fetchall()
    v = {r["rotulo"]: r["n"] for r in rows}
    total = sum(v.values())
    pesos = {}
    for p in PERFIS:
        pesos[p["nome"]] = (1.0 if total < 3
                            else max((v.get(p["nome"], 0) + 0.5) / (total + 1.5), 0.2 / 3))
    restantes, out = list(PERFIS), []
    for _ in range(min(k, len(PERFIS))):
        e = random.choices(restantes, weights=[pesos[x["nome"]] for x in restantes])[0]
        restantes.remove(e)
        out.append(e)
    return out

def estatistica(vs):
    notas = [v["nota"] or 0 for v in vs]
    views = [v["views"] or 0 for v in vs]
    media = statistics.mean(notas)
    desvio = statistics.pstdev(notas) or 0.001
    c = max(vs, key=lambda r: r["nota"] or 0)
    return {"z": (c["nota"] - media) / desvio, "cv": desvio / media if media else 9,
            "paridade": max(views) / max(min(views), 1), "campea": c}

def decidir(job_id):
    with db.conn() as c:
        vs = [dict(r) for r in c.execute("SELECT * FROM variante WHERE job_id=?"
                                         " AND estado='medida'", (job_id,))]
    if len(vs) < 3:
        return "aguardando"
    if min(v["views"] or 0 for v in vs) < 50:
        return "amostra_pequena"
    e = estatistica(vs)
    if e["paridade"] > 4:
        return "exposicao_desigual"
    if e["cv"] > 0.6:
        return "inconclusivo"
    if e["z"] < 2:
        return "empate"
    with db.conn() as c:
        for v in vs:
            c.execute("UPDATE variante SET estado=? WHERE id=?",
                      ("campea" if v["id"] == e["campea"]["id"] else "descartada", v["id"]))
        c.execute("UPDATE jobs SET status='done', stage='experimento_concluido' WHERE id=?",
                  (job_id,))
    return "campea"
