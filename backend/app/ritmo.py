import os, time
from . import db

def marcar_publicado():
    db.kv("publicados_desde_pausa", str(int(db.kv("publicados_desde_pausa") or 0) + 1))

def checar():
    cada = int(os.getenv("PAUSA_CADA", "4"))
    mins = int(os.getenv("PAUSA_MIN", "15"))
    ate = db.kv("pausa_ate")
    if ate and float(ate) > time.time():
        return "pausado"
    if ate and float(ate) <= time.time():
        db.kv("pausa_ate", "0")
        db.kv("pause", "0")
        db.kv("publicados_desde_pausa", "0")
    if cada > 0 and int(db.kv("publicados_desde_pausa") or 0) >= cada:
        db.kv("pausa_ate", str(time.time() + mins * 60))
        db.kv("pause", "1")
        return "pausou"
    return "livre"
