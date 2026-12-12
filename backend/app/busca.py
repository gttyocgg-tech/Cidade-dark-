import math
from datetime import datetime, timedelta
from . import yt_api

IDIOMAS = {"pt": ("BR", "pt"), "en": ("US", "en"), "es": ("ES", "es")}

def _dias(iso):
    try:
        return max(1, (datetime.utcnow() - datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")).days)
    except Exception:
        return 999

def _monet(d):
    if d["inscritos"] >= 1000 and (d["media_dur"] >= 480 or d["max_views"] >= 3_000_000):
        return "provavel"
    return "nao" if d["inscritos"] < 500 else "indefinido"

def _score(d):
    return round(math.log10(max(d["vpd"], 1)) * 10 + (15 if d["dias_vida"] <= 21 else 0)
                 + {"provavel": 10, "indefinido": 0, "nao": -10}[d["monet"]] + d["tend"], 1)

async def canais(termo, idioma="pt", min_ins=0, max_ins=None, min_vpd=0, dias=180,
                 monet=None, ordenar="score", limite=20, token=None):
    regiao, lang = IDIOMAS.get(idioma, ("BR", "pt"))
    after = (datetime.utcnow() - timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    par = dict(part="snippet", q=termo, type="channel", maxResults=50,
               relevanceLanguage=lang, regionCode=regiao, publishedAfter=after,
               order="viewCount")
    if token:
        par["pageToken"] = token
    s = await yt_api.get("search", **par)
    ids = [i["id"]["channelId"] for i in s.get("items", []) if i.get("id", {}).get("channelId")]
    if not ids:
        return {"itens": [], "proximo": s.get("nextPageToken")}
    ch = await yt_api.get("channels", part="snippet,statistics", id=",".join(ids[:50]))
    out = []
    for c in ch.get("items", []):
        st = c["statistics"]
        insc = int(st.get("subscriberCount", 0))
        views = int(st.get("viewCount", 0))
        vids = int(st.get("videoCount", 0))
        if insc < min_ins or (max_ins and insc > max_ins) or vids == 0:
            continue
        dv = _dias(c["snippet"]["publishedAt"])
        d = {"id": c["id"], "nome": c["snippet"]["title"],
             "descricao": c["snippet"]["description"], "inscritos": insc, "views": views,
             "videos": vids, "dias_vida": dv, "vpd": round(views / max(dv, 1)),
             "media_dur": 600, "max_views": views, "tend": 0, "idioma": idioma,
             "thumb": c["snippet"]["thumbnails"]["high"]["url"],
             "url": f"https://www.youtube.com/channel/{c['id']}"}
        if d["vpd"] < min_vpd:
            continue
        d["monet"] = _monet(d)
        if monet and d["monet"] != monet:
            continue
        d["score"] = _score(d)
        out.append(d)
    if out:
        m = sum(x["vpd"] for x in out) / len(out)
        for x in out:
            x["tend"] = round((x["vpd"] / max(m, 1) - 1) * 100)
            x["score"] = _score(x)
    chaves = {"score": lambda x: -x["score"], "vpd": lambda x: -x["vpd"],
              "novos": lambda x: x["dias_vida"], "inscritos": lambda x: -x["inscritos"]}
    return {"itens": sorted(out, key=chaves.get(ordenar, chaves["score"]))[:limite],
            "proximo": s.get("nextPageToken")}

async def videos(termo, idioma="pt", dias=30, limite=20, token=None):
    regiao, lang = IDIOMAS.get(idioma, ("BR", "pt"))
    after = (datetime.utcnow() - timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    par = dict(part="snippet", q=termo, type="video", maxResults=50,
               relevanceLanguage=lang, regionCode=regiao, publishedAfter=after,
               order="viewCount")
    if token:
        par["pageToken"] = token
    s = await yt_api.get("search", **par)
    ids = [i["id"]["videoId"] for i in s.get("items", []) if i.get("id", {}).get("videoId")]
    if not ids:
        return {"itens": [], "proximo": s.get("nextPageToken")}
    v = await yt_api.get("videos", part="snippet,statistics", id=",".join(ids))
    out = []
    for x in v.get("items", []):
        dv = _dias(x["snippet"]["publishedAt"])
        views = int(x["statistics"].get("viewCount", 0))
        out.append({"id": x["id"], "titulo": x["snippet"]["title"],
                    "canal": x["snippet"]["channelTitle"], "canal_id": x["snippet"]["channelId"],
                    "views": views, "vpd": round(views / max(dv, 1)), "dias": dv,
                    "thumb": x["snippet"]["thumbnails"]["high"]["url"],
                    "url": f"https://youtu.be/{x['id']}"})
    return {"itens": sorted(out, key=lambda x: -x["vpd"])[:limite],
            "proximo": s.get("nextPageToken")}
