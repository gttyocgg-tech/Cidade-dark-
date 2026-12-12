"""Servidor MCP. Somente leitura por padrao."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from mcp.server.fastmcp import FastMCP
from app import db, office

TOKEN = os.environ["MCP_TOKEN"]
ESCRITA = os.getenv("MCP_ESCRITA") == "1"
mcp = FastMCP("fabrica")

def _g(t):
    if t != TOKEN:
        raise PermissionError("token invalido")

@mcp.tool()
def fila(tok: str) -> list:
    """Jobs em andamento, parados e com erro."""
    _g(tok)
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,channel_id,status,stage,blocked_reason FROM jobs"
            " WHERE status IN ('queued','running','waiting','error') LIMIT 40")]

@mcp.tool()
def canais(tok: str) -> list:
    """Canais ativos."""
    _g(tok)
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,name,niche,minutes FROM channels WHERE active=1")]

@mcp.tool()
def falhas(tok: str) -> list:
    """Falhas abertas."""
    _g(tok)
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id,channel_id,stage,error FROM jobs WHERE status='error' LIMIT 30")]

@mcp.tool()
def custo_hoje(tok: str) -> dict:
    """Gasto e cota."""
    _g(tok)
    ini = __import__("time").mktime(__import__("time").strptime(
        __import__("time").strftime("%Y-%m-%d"), "%Y-%m-%d"))
    with db.conn() as c:
        t = c.execute("SELECT IFNULL(SUM(usd),0) s FROM cost WHERE ts>?", (ini,)).fetchone()["s"]
    return {"usd": round(t, 4), "teto": float(os.getenv("DAILY_BUDGET_USD", "2")),
            "cabem": max(0, (10000 - db.quota_usado(1)) // 2200)}

if ESCRITA:
    @mcp.tool()
    def produzir(tok: str, channel_id: str, tema: str = "") -> dict:
        """Cria job de producao."""
        _g(tok)
        import time, uuid
        jid = uuid.uuid4().hex[:10]
        with db.conn() as c:
            c.execute("INSERT INTO jobs(id,channel_id,topic,created_at,updated_at)"
                      " VALUES(?,?,?,?,?)", (jid, channel_id, tema, time.time(), time.time()))
        office.enqueue(jid)
        return {"job": jid}

    @mcp.tool()
    def pausar(tok: str, on: bool = True) -> dict:
        """Liga ou desliga o freio."""
        _g(tok)
        db.kv("pause", "1" if on else "0")
        return {"pause": on}

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
