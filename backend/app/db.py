import os, sqlite3, time

DB_PATH = os.getenv("DB_PATH", "farm.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels(id TEXT PRIMARY KEY,name TEXT,niche TEXT,
 lang TEXT DEFAULT 'pt-BR',voice TEXT DEFAULT 'pt-BR-AntonioNeural',minutes REAL DEFAULT 6,
 refresh_token_enc TEXT,projeto INTEGER DEFAULT 1,playlist_id TEXT,active INTEGER DEFAULT 1,
 created_at REAL);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,channel_id TEXT,topic TEXT,
 status TEXT DEFAULT 'queued',stage TEXT,progress INTEGER DEFAULT 0,error TEXT,
 video_id TEXT,payload TEXT,approved INTEGER DEFAULT 0,blocked_reason TEXT,created_at REAL,
 updated_at REAL);
CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT,job_id TEXT,msg TEXT,ts REAL);
CREATE TABLE IF NOT EXISTS quota(chave TEXT PRIMARY KEY,used INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS agents(id TEXT PRIMARY KEY,floor INTEGER,role TEXT,name TEXT,
 prompt TEXT,active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,job_id TEXT,agent_id TEXT,input TEXT,
 output TEXT,score INTEGER,ts REAL);
CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY AUTOINCREMENT,channel_id TEXT,
 fact TEXT,score INTEGER DEFAULT 1,used INTEGER DEFAULT 0,ts REAL);
CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY,job_id TEXT,kind TEXT,payload TEXT,
 status TEXT DEFAULT 'pending',note TEXT,ts REAL);
CREATE TABLE IF NOT EXISTS dna(id TEXT PRIMARY KEY,job_id TEXT,channel_id TEXT,json TEXT,ts REAL);
CREATE TABLE IF NOT EXISTS afirmacoes(id TEXT PRIMARY KEY,job_id TEXT,tipo TEXT,texto TEXT,
 veredito TEXT,correcao TEXT,url TEXT,ts REAL);
CREATE TABLE IF NOT EXISTS cost(id INTEGER PRIMARY KEY AUTOINCREMENT,agent TEXT,job_id TEXT,
 tin INTEGER,tout INTEGER,usd REAL,ts REAL);
CREATE TABLE IF NOT EXISTS variante(id TEXT PRIMARY KEY,job_id TEXT,rotulo TEXT,origem TEXT,
 video_id TEXT,arquivo TEXT,publish_at TEXT,estado TEXT,views INTEGER,likes INTEGER,
 comentarios INTEGER,nota REAL,ts REAL);
CREATE TABLE IF NOT EXISTS storage_accounts(id TEXT PRIMARY KEY,channel_id TEXT,provider TEXT,
 refresh_token_enc TEXT,active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY,v TEXT);
CREATE TABLE IF NOT EXISTS dna_cache(chave TEXT PRIMARY KEY,json TEXT,ts REAL);
CREATE TABLE IF NOT EXISTS dossie(id TEXT PRIMARY KEY,job_id TEXT,md TEXT,veredito TEXT,
 nota INTEGER,ts REAL);
"""

def conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c

def init():
    with conn() as c:
        c.executescript(SCHEMA)

def migrate():
    cols = {r["name"] for r in conn().execute("PRAGMA table_info(jobs)")}
    with conn() as c:
        for col, ddl in (("blocked_reason", "TEXT"), ("approved", "INTEGER DEFAULT 0")):
            if col not in cols:
                c.execute(f"ALTER TABLE jobs ADD COLUMN {col} {ddl}")

def log(job_id, msg):
    with conn() as c:
        c.execute("INSERT INTO logs(job_id,msg,ts) VALUES(?,?,?)", (job_id, msg, time.time()))

def kv(k, v=None):
    with conn() as c:
        if v is None:
            r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
            return r["v"] if r else None
        c.execute("INSERT OR REPLACE INTO kv(k,v) VALUES(?,?)", (k, v))

def quota_take(units, projeto=1):
    chave = f"{time.strftime('%Y-%m-%d')}:{projeto}"
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO quota(chave,used) VALUES(?,0)", (chave,))
        used = c.execute("SELECT used FROM quota WHERE chave=?", (chave,)).fetchone()["used"]
        if used + units > 10000:
            return False
        c.execute("UPDATE quota SET used=used+? WHERE chave=?", (units, chave))
        return True

def quota_usado(projeto=1):
    chave = f"{time.strftime('%Y-%m-%d')}:{projeto}"
    with conn() as c:
        r = c.execute("SELECT used FROM quota WHERE chave=?", (chave,)).fetchone()
        return r["used"] if r else 0
