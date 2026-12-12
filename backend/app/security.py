import os
from cryptography.fernet import Fernet

def _f():
    return Fernet(os.environ["FERNET_KEY"].encode())

def encrypt(t):
    return _f().encrypt(t.encode()).decode()

def decrypt(t):
    return _f().decrypt(t.encode()).decode()
