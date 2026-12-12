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
def nome_ok(n):
    """Nome livre digitado pelo dono (letras, numeros e _). Os personalizados vao para o
    ambiente com prefixo CK_, para nunca colidir com variaveis do sistema."""
    return (n in NOMES or n in CUSTOM or bool(re.fullmatch(r"[A-Z][A-Z0-9_]{1,50}", n)))

def envkey(n):
    return n if (n in NOMES or n in CUSTOM) else "CK_" + n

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
                    k = envkey(r["nome"])
                    _orig.setdefault(k, os.environ.get(k))
                    os.environ[k] = decrypt(r["valor_enc"])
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
    k = envkey(nome)
    _orig.setdefault(k, os.environ.get(k))
    with db.conn() as c:
        c.execute("INSERT OR REPLACE INTO segredos(nome,valor_enc,ts) VALUES(?,?,?)",
                  (nome, encrypt(valor), time.time()))
    os.environ[k] = valor

def apagar(nome):
    _tabela()
    with db.conn() as c:
        c.execute("DELETE FROM segredos WHERE nome=?", (nome,))
    k = envkey(nome)
    antigo = _orig.pop(k, None)
    if antigo: os.environ[k] = antigo
    else: os.environ.pop(k, None)
