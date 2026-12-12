import difflib, re, time
from . import db

def _norm(t):
    return re.sub(r"\W+", " ", t.lower()).strip()

def similar(a, b):
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()

def aberturas(canal, n=25):
    with db.conn() as c:
        rows = c.execute("SELECT output FROM tasks t JOIN jobs j ON j.id=t.job_id"
                         " WHERE t.agent_id='roteirista' AND j.channel_id=?"
                         " ORDER BY t.ts DESC LIMIT ?", (canal, n)).fetchall()
    return [r["output"].split("\n")[0] for r in rows if r["output"]]

def prompts_arte(canal, n=12):
    with db.conn() as c:
        rows = c.execute("SELECT output FROM tasks t JOIN jobs j ON j.id=t.job_id"
                         " WHERE t.agent_id='diretor_arte' AND j.channel_id=?"
                         " ORDER BY t.ts DESC LIMIT ?", (canal, n)).fetchall()
    return "\n".join(r["output"][:400] for r in rows)

def tema_usado(canal, tema, dias=45):
    if not tema:
        return None
    with db.conn() as c:
        rows = c.execute("SELECT topic FROM jobs WHERE channel_id=? AND created_at>?"
                         " AND topic IS NOT NULL",
                         (canal, time.time() - dias * 86400)).fetchall()
    for x in rows:
        if similar(x["topic"], tema) > 0.6:
            return x["topic"]
    return None

def checar(canal, script, limite=0.55):
    gancho = script.split("\n")[0]
    for antiga in aberturas(canal):
        if similar(gancho, antiga) > limite:
            return True, f"parecida com: {antiga[:70]}"
    return False, ""
