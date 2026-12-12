import os
import httpx

class SemFonte(RuntimeError):
    pass

CONFIAVEIS = (".gov", ".edu", ".org", "wikipedia.org", "archive.org", "britannica.com")
BLOQUEADOS = ("pinterest.", "quora.", "facebook.", "tiktok.", "youtube.com",
              "x.com", "twitter.com", "medium.")

def _peso(url):
    return 2 if any(d in url for d in CONFIAVEIS) else 1

async def wikipedia(termo, idioma="pt"):
    try:
        async with httpx.AsyncClient(timeout=25) as c:
            r = await c.get(f"https://{idioma}.wikipedia.org/w/api.php",
                            params={"action": "query", "list": "search", "srsearch": termo,
                                    "format": "json", "srlimit": 3})
        return [{"titulo": x["title"],
                 "url": f"https://{idioma}.wikipedia.org/wiki/{x['title'].replace(' ', '_')}",
                 "trecho": x["snippet"], "peso": 2} for x in r.json()["query"]["search"]]
    except Exception:
        return []

async def tavily(termo):
    if not os.getenv("TAVILY_KEY"):
        return []
    try:
        async with httpx.AsyncClient(timeout=40) as c:
            r = await c.post("https://api.tavily.com/search",
                             json={"api_key": os.environ["TAVILY_KEY"], "query": termo,
                                   "max_results": 5, "include_answer": False})
        return [{"titulo": x["title"], "url": x["url"], "trecho": x.get("content", "")[:600],
                 "peso": _peso(x["url"])} for x in r.json().get("results", [])]
    except Exception:
        return []

async def ddgs(termo):
    try:
        from ddgs import DDGS
        with DDGS() as d:
            return [{"titulo": x["title"], "url": x["href"], "trecho": x["body"][:400],
                     "peso": _peso(x["href"])} for x in d.text(termo, max_results=6)]
    except Exception:
        return []

async def url_ok(url):
    if any(b in url for b in BLOQUEADOS):
        return False
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=True) as c:
            r = await c.head(url)
            if r.status_code >= 400:
                r = await c.get(url, headers={"Range": "bytes=0-2048"})
            return r.status_code < 400
    except Exception:
        return False

async def buscar(termo, job_id=None):
    r = []
    for fonte in (tavily, ddgs):
        r = await fonte(termo)
        if r:
            break
    r += await wikipedia(termo)
    r = [x for x in r if x.get("url")]
    if not r:
        raise SemFonte(f"sem resultados: {termo}")
    return sorted(r, key=lambda x: -x["peso"])[:8]
