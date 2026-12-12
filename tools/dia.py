import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app import db, saude
db.init()
n = saude.registrar()
print(f"nota registrada: {n}")
if n < 40:
    db.kv("alerta:saude", "1")
