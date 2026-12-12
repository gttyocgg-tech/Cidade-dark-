"""Chaves de IA guardadas (criptografadas) no cofre; valem no lugar das variaveis do Railway."""
import os, re, time
from . import db
from .security import encrypt, decrypt

NOMES = {
    "GROQ_API_KEY": "Texto · Groq",
    "GEMINI_API_KEY": "Texto · Gemini",
    "VENICE_API_KEY": "Texto/imagem · Venice (opcional)",
    "CF_TOKEN": "Imagem · Cloudflare (token)",
    "CF_ACC": "Imagem · Cloudflare (ID da conta)",
    "TAVILY_KEY": "Pesquisa · Tavily",
}
CUSTOM = ("CUSTOM_LLM_URL", "CUSTOM_LLM_MODEL", "CUSTOM_LLM_KEY")
_SUF = ("KEY", "TOKEN", "SECRET", "ID", "ACC")
_PROIBIDO = {"API_KEY", "FERNET_KEY", "MCP_TOKEN", "SECRET_KEY"}

def nome_ok(n):
    """Nome livre digitado pelo dono: MAIUSCULAS_COM_UNDERLINE terminando em KEY/TOKEN/SECRET/ID/ACC."""
    return (n in NOMES or n in CUSTOM or
            (bool(re.fullmatch(r"[A-Z][A-Z0-9_]{2,50}", n)) and n not in _PROIBIDO
             and n.rsplit("_", 1)[-1] in _SUF))
_orig = {}

def _tabela():
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS segredos(nome TEXT PRIMARY KEY,valor_enc TEXT,ts REAL)")

def carregar():
    _tabela()
    with db.conn() as c:
        for r in c.execute("SELECT nome,valor_enc FROM segredos"):
            if nome_ok(r["nome"]):
                try:
                    _orig.setdefault(r["nome"], os.environ.get(r["nome"]))
                    os.environ[r["nome"]] = decrypt(r["valor_enc"])
                except Exception:
                    pass

def estado():
    _tabela()
    with db.conn() as c:
        noCofre = {r["nome"] for r in c.execute("SELECT nome FROM segredos")}
    out = [{"nome": n, "rotulo": t,
            "origem": "cofre" if n in noCofre else ("railway" if os.environ.get(n) else "")}
           for n, t in NOMES.items()]
    for n in sorted(noCofre - set(NOMES) - set(CUSTOM)):
        if nome_ok(n):
            out.append({"nome": n, "rotulo": "Personalizada · " + n, "origem": "cofre"})
    return out

def salvar(nome, valor):
    _tabela()
    _orig.setdefault(nome, os.environ.get(nome))
    with db.conn() as c:
        c.execute("INSERT OR REPLACE INTO segredos(nome,valor_enc,ts) VALUES(?,?,?)",
                  (nome, encrypt(valor), time.time()))
    os.environ[nome] = valor

def apagar(nome):
    _tabela()
    with db.conn() as c:
        c.execute("DELETE FROM segredos WHERE nome=?", (nome,))
    antigo = _orig.pop(nome, None)
    if antigo: os.environ[nome] = antigo
    else: os.environ.pop(nome, None)
