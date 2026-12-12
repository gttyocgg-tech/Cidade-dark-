"""Chaves de IA guardadas (criptografadas) no cofre; valem no lugar das variaveis do Railway."""
import os, time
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
_orig = {}

def _tabela():
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS segredos(nome TEXT PRIMARY KEY,valor_enc TEXT,ts REAL)")

def carregar():
    _tabela()
    with db.conn() as c:
        for r in c.execute("SELECT nome,valor_enc FROM segredos"):
            if r["nome"] in NOMES or r["nome"] in CUSTOM:
                try:
                    _orig.setdefault(r["nome"], os.environ.get(r["nome"]))
                    os.environ[r["nome"]] = decrypt(r["valor_enc"])
                except Exception:
                    pass

def estado():
    _tabela()
    with db.conn() as c:
        noCofre = {r["nome"] for r in c.execute("SELECT nome FROM segredos")}
    return [{"nome": n, "rotulo": t,
             "origem": "cofre" if n in noCofre else ("railway" if os.environ.get(n) else "")}
            for n, t in NOMES.items()]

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
