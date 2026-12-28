import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import ssl
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("AR_HOME", ROOT / "projects")).resolve()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def slug(name):
    check(
        isinstance(name, str) and re.fullmatch(r"[\w-]{1,64}", name),
        "标识只允许文字、数字、_ 和 -，最长 64 位",
    )
    return name


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, text):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        f.write(text)
    os.replace(f.name, path)


def story_lines(folder, workflow):
    """Point research owners to their notes without treating them as evidence."""
    if workflow["mode"] == "autonomous":
        hint = "技术明确后比较候选，正式验证前选定主线，写作前核对证据。"
    elif workflow["phase"] == "planning":
        hint = "Gemini 规划时比较候选，论文级实验发布前明确主线，执行条件写入任务单。"
    elif workflow["phase"] == "review":
        hint = "Gemini 按原预测复评主线，记录反例与取舍，写作前核对证据。"
    else:
        return []
    note = folder / "story.md"
    if not note.is_symlink() and note.is_file():
        hint += " [选择记录](story.md)"
    return ["", "### 论文主线与应用场景", "", hint + " 参见仓库 `docs/story.md`。", ""]


def records(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        if Path(path).suffix.lower() == ".csv":
            reader = csv.DictReader(f)
            check(
                reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames),
                "CSV 列名缺失或重复",
            )
            rows = list(reader)
        else:
            rows = [json.loads(s) for s in f if s.strip()]
    check(
        rows and all(isinstance(r, dict) and None not in r for r in rows),
        "需要非空 CSV 或逐行 JSON 对象",
    )
    return rows


def required(row, keys):
    check(isinstance(row, dict), "需要 JSON 对象")
    for key in keys.split():
        check(
            isinstance(row.get(key), str) and row[key].strip(),
            f"字段 {key} 需要非空字符串",
        )


def number(x):
    check(type(x) in (int, float) and math.isfinite(x), "数值必须有限")
    return x


def clean(src, out, key):
    seen = {}
    rows = records(src)
    for row in rows:
        row = {k: v.strip() if isinstance(v, str) else v for k, v in row.items()}
        required(row, key)
        idx = row[key]
        check(idx not in seen or seen[idx] == row, f"同一 {idx} 存在冲突，先复核原数据")
        seen[idx] = row
    content = "".join(encode(row) + "\n" for row in seen.values())
    with Path(out).open("x", encoding="utf-8") as f:
        f.write(content)
    return dict(
        input=len(rows),
        retained=len(seen),
        duplicates=len(rows) - len(seen),
        sha256=digest(content.encode()),
    )


class Study:
    def __init__(self, name, init=None, *, readonly=False):
        check(not (init and readonly), "只读模式不能建立课题")
        self.dir = HOME / slug(name)
        check(not self.dir.is_symlink(), "请使用工作区内的实际课题目录")
        path = self.dir / "study.sqlite"
        if init is not None:
            check(init.topic.strip(), "研究意图不能为空")
            check(init.calls >= 0 and init.runs >= 0 and init.seconds > 0, "预算无效")
            self.dir.mkdir(parents=True, exist_ok=False)
            (self.dir / "runs").mkdir()
        else:
            check(path.is_file(), "课题尚未建立，先运行 <课题> init")
        if readonly:
            check(not path.is_symlink(), "只读盘点跳过符号链接")
            self.db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=15)
        else:
            self.db = sqlite3.connect(path, timeout=15)
        self.db.row_factory = sqlite3.Row
        if init is not None:
            self.db.executescript("""
                CREATE TABLE ledger(seq INTEGER PRIMARY KEY, time TEXT, kind TEXT, body TEXT);
                CREATE TABLE papers(id TEXT PRIMARY KEY, title TEXT, url TEXT, abstract TEXT, source TEXT);
                CREATE TABLE jobs(id TEXT PRIMARY KEY, kind TEXT, state TEXT, data TEXT);
            """)
            self.log(
                "init",
                topic=init.topic,
                calls=init.calls,
                runs=init.runs,
                seconds=init.seconds,
            )
            self.db.commit()
        self.config = self.events("init")[0]
        for change in self.events("budget"):
            self.config.update(change["limits"])

    def budget(self, args):
        limits = {
            k: getattr(args, k)
            for k in ("runs", "seconds", "calls")
            if getattr(args, k) is not None
        }
        check(limits and args.reason.strip(), "需要给出新上限和理由")
        check(limits.get("seconds", 1) > 0, "超时须为正")
        for k in ("runs", "calls"):
            check(k not in limits or limits[k] >= self.count(k), "不能低于已使用量")
        self.log("budget", limits=limits, reason=args.reason)
        self.config.update(limits)
        return self.status()

    def log(self, kind, **data):
        self.db.execute(
            "INSERT INTO ledger(time,kind,body) VALUES(?,?,?)",
            (now(), kind, encode(data)),
        )

    def events(self, kind):
        return [
            json.loads(r[0])
            for r in self.db.execute(
                "SELECT body FROM ledger WHERE kind=? ORDER BY seq", (kind,)
            )
        ]

    def job(self, jid):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        return dict(row) if row else None

    def reserve(self, jid, kind, meta):
        from . import collab

        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            collab.guard(self, "run" if kind == "runs" else "calls")
            check(not self.job(jid), "已有同名任务。请检查记录，禁止重复执行")
            updates = self.events("budget")
            for update in updates:
                self.config.update(update["limits"])
            used = self.count(kind)
            check(used < self.config[kind], f"{kind} 预算已用完（含失败及中断）")
            self.db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?)", (jid, kind, "started", encode(meta))
            )
            self.log("reserve", job=jid, category=kind)

    def finish(self, jid, state, data):
        with self.db:
            self.db.execute(
                "UPDATE jobs SET state=?,data=? WHERE id=?", (state, encode(data), jid)
            )
            self.log(state, job=jid)

    def count(self, kind):
        return self.db.execute(
            "SELECT count(*) FROM jobs WHERE kind=?", (kind,)
        ).fetchone()[0]

    def status(self):
        from . import collab, readiness, scope

        plans = self.events("route")
        decisions = self.events("decision")
        return dict(
            project=self.dir.name,
            workflow=collab.status(self),
            topic=self.config["topic"],
            timeout=self.config["seconds"],
            papers=self.db.execute("SELECT count(*) FROM papers").fetchone()[0],
            cards=len(self.events("card")),
            last_route=plans[-1] if plans else None,
            last_decision=decisions[-1] if decisions else None,
            scope=scope.status(self),
            readiness=readiness.status(self),
            remaining={k: self.config[k] - self.count(k) for k in ("runs", "calls")},
            jobs=[dict(r) for r in self.db.execute("SELECT id,kind,state FROM jobs")],
        )

    def snapshot(self):
        from . import benchmarks, collab, readiness, routes, scope

        status = self.status()
        collab.snapshot(self, status)
        quality = readiness.lines(status.pop("readiness"))
        benchmarks.render(self, quality)
        plan = status.pop("last_route")
        review = status.pop("scope")
        lines = [
            "# " + self.config["topic"],
            "",
            "自动生成。手写内容请另存为 notes.md。",
            "",
            "## 当前进度",
            "",
            encode(status),
            "",
            "## 研究历史",
            "",
        ]
        if self.events("decision"):
            d = self.events("decision")[-1]
            lines[6:6] = [
                "",
                "### 最近一次决策 · " + d["choice"],
                "",
                d["reason"],
                "",
                d["next"],
                "",
            ]
        if status["workflow"]["mode"] == "autonomous":
            lines[6:6] = story_lines(self.dir, status["workflow"])
        lines[6:6] = quality + scope.lines(review)
        if plan:
            lines[-2:-2] = ["## 最近选择的基线（选路时记录）", "", *routes.lines(plan)]
        for r in self.db.execute("SELECT * FROM ledger ORDER BY seq"):
            lines += [f"- {r['seq']} · {r['time']} · {r['kind']}　{r['body']}"]
        lines += ["", "## 文献索引", ""]
        for r in self.db.execute("SELECT * FROM papers ORDER BY id"):
            lines += [f"- {r['id']} · {r['url']}"]
        write(self.dir / "progress.md", "\n".join(lines) + "\n")


def tls():
    context = ssl.create_default_context()
    ca = Path("/etc/ssl/cert.pem")
    if not context.get_ca_certs() and ca.is_file() and not os.getenv("SSL_CERT_FILE"):
        context.load_verify_locations(cafile=str(ca))
    return context
