import html
import json
import re
import time
import unicodedata
import urllib.parse as url
import urllib.request
import xml.etree.ElementTree as ET

from .core import HOME, check, digest, required, slug, tls


def query(provider, text, limit):
    check(1 <= limit <= 50 and text.strip(), "检索数量须为 1–50，检索词不能为空")
    if provider == "arxiv":
        target = "https://export.arxiv.org/api/query?" + url.urlencode(
            dict(search_query=text, start=0, max_results=limit)
        )
        stamp = HOME / ".arxiv"
        if stamp.exists():
            time.sleep(max(0, min(3.1, stamp.stat().st_mtime + 3.1 - time.time())))
        stamp.touch()
    else:
        target = "https://api.crossref.org/works?" + url.urlencode(
            {"query.bibliographic": text, "rows": limit, "select": "DOI,title,abstract"}
        )
    req = urllib.request.Request(target, headers={"User-Agent": "AutoResearchLab/0.1"})
    with urllib.request.urlopen(req, timeout=30, context=tls()) as res:
        data = res.read()
    return parse(provider, data)


def parse(provider, data):
    if provider == "arxiv":
        out = []
        for row in ET.fromstring(data).findall("{*}entry"):
            title = row.findtext("{*}title") or ""
            check(title.strip().lower() != "error", "arXiv 拒绝查询，请检查语法")
            out.append(
                dict(
                    title=title,
                    url=row.findtext("{*}id"),
                    abstract=row.findtext("{*}summary") or "",
                )
            )
        return out
    return [
        dict(
            title=r["title"][0],
            url="https://doi.org/" + r["DOI"],
            abstract=html.unescape(re.sub("<[^>]*>", "", r.get("abstract", ""))),
        )
        for r in json.loads(data)["message"]["items"]
        if r.get("title") and r.get("DOI")
    ]


def add(study, rows, source, text):
    ids = []
    for r in rows:
        required(r, "title url")
        title = " ".join(r["title"].split())
        uri = r["url"].strip()
        ident = re.sub(r"^https?://(www\.)?", "", uri, flags=re.I).rstrip("/")
        pid = "p" + digest(unicodedata.normalize("NFKC", ident).encode())[:12]
        check(isinstance(r.get("abstract") or "", str), "摘要需要文本")
        abstract = " ".join((r.get("abstract") or "").split())
        old = study.db.execute("SELECT * FROM papers WHERE id=?", (pid,)).fetchone()
        if old:
            check(old["title"].casefold() == title.casefold(), f"来源 {uri} 题名冲突")
            if not old["abstract"] and abstract:
                study.db.execute("UPDATE papers SET abstract=? WHERE id=?", (abstract, pid))
        else:
            study.db.execute(
                "INSERT INTO papers VALUES(?,?,?,?,?)",
                (pid, title, uri, abstract, source),
            )
        ids.append(pid)
    study.log("search", source=source, query=text, ids=ids)
    return list(dict.fromkeys(ids))


def find(study, text):
    needle = text.casefold()
    return [
        dict(r)
        for r in study.db.execute("SELECT * FROM papers ORDER BY title")
        if needle in " ".join(r).casefold()
    ]


def card(study, r):
    required(
        r,
        "id paper location mechanism assumption failure adaptation question rival test stop",
    )
    slug(r["id"])
    check(
        not any(x["id"] == r["id"] for x in study.events("card")),
        "卡片已存在，请另建修订版",
    )
    check(
        study.db.execute("SELECT id FROM papers WHERE id=?", (r["paper"],)).fetchone(),
        "文献未登记",
    )
    check(
        r.get("depth") in ("abstract", "full", "example"),
        "阅读层级应为 abstract、full 或 example",
    )
    check("kind" not in r, "kind 为保留字段")
    for other in r.get("references", []):
        required(other, "paper role location")
        check(
            study.db.execute(
                "SELECT id FROM papers WHERE id=?", (other["paper"],)
            ).fetchone(),
            "关联文献未登记",
        )
    check("route" not in r, "route 为程序生成字段")
    if "baseline" in r:
        from . import routes

        plan = routes.resolve(study, r["baseline"])
        r = dict(r, baseline=plan["profile"]["baseline"], route=plan["id"])
    study.log("card", **r)
    return r
