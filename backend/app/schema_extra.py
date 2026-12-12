SCHEMA_EXTRA = """
CREATE TABLE IF NOT EXISTS achados(id TEXT PRIMARY KEY,job_id TEXT,codigo TEXT,
 gravidade TEXT,onde TEXT,descricao TEXT,agente TEXT,estado TEXT,ts REAL);
CREATE TABLE IF NOT EXISTS pronto(id TEXT PRIMARY KEY,job_id TEXT,channel_id TEXT,
 arquivo TEXT,thumb TEXT,meta TEXT,estado TEXT DEFAULT 'estoque',video_id TEXT,
 views INTEGER,sync_ts REAL,ts REAL);
CREATE TABLE IF NOT EXISTS prefs(channel_id TEXT PRIMARY KEY,privacidade TEXT DEFAULT 'private',
 hora TEXT DEFAULT '11:00',auto INTEGER DEFAULT 0,intervalo_min INTEGER DEFAULT 120,
 janela TEXT DEFAULT '11:00,17:00,21:00',atualizado REAL);
CREATE TABLE IF NOT EXISTS yt_keys(id TEXT PRIMARY KEY,nome TEXT,key_enc TEXT,
 usado INTEGER DEFAULT 0,dia TEXT,cool_ate REAL DEFAULT 0,ativo INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS mcp_tokens(id TEXT PRIMARY KEY,nome TEXT,token_enc TEXT,
 criado REAL,ativo INTEGER DEFAULT 1,usos INTEGER DEFAULT 0);
"""

def migrate_extra():
    from . import db
    with db.conn() as c:
        c.executescript(SCHEMA_EXTRA)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(channels)")}
        for col, ddl in (("estilo", "TEXT"), ("ref_video", "TEXT"),
                         ("ref_capa", "TEXT"), ("origem", "TEXT DEFAULT 'zero'"),
                         ("yt_id", "TEXT")):
            if col not in cols:
                c.execute(f"ALTER TABLE channels ADD COLUMN {col} {ddl}")
