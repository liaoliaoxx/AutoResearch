"""AutoResearch · local research desk"""

import argparse
import csv
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from xml.etree.ElementTree import ParseError

from lab import benchmarks, collab, model, papers, probe, readiness, routes, scope
from lab.core import HOME, Study, check, clean, encode, records, slug


def arguments():
    parser = argparse.ArgumentParser(
        description="python3 ar.py <课题ID> <动作>；列出课题用 python3 ar.py list"
    )
    parser.add_argument("study")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("init", help="建立课题及预算")
    p.add_argument("topic")
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--calls", type=int, default=0)
    p = sub.add_parser("collab", help="在共享目录登记人工交接")
    p.add_argument("step", choices=collab.STEPS)
    p.add_argument("round", type=int, help="start 为起始轮次，其他操作为当前轮次")
    p.add_argument("--outcome", choices=["complete", "partial", "blocked"])
    p.add_argument("--stage", choices=benchmarks.STAGES, help="publish 指定实验阶段")
    p.add_argument("--case", action="append", help="paper 轮必做场景，可多次指定，默认全部")
    p.add_argument("--pilot-reason", help="尚未对标时发布探索任务的原因")
    p.add_argument("--result", choices=readiness.RESULTS, help="finish 指定结题层次")
    p = sub.add_parser("route", help="选择基线并自动匹配科研路径")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("baseline", nargs="?", help="基线的操作与约束")
    source.add_argument("--file", type=Path, help="结构化基线画像 JSON")
    p = sub.add_parser("budget", help="按已批准的研究计划调整累计上限")
    p.add_argument("reason")
    for name in ("calls", "runs", "seconds"):
        p.add_argument("--" + name, type=int)
    p = sub.add_parser("scope", help="查看研究方向复评或提交新的复评 JSON")
    p.add_argument("file", nargs="?", type=Path)
    for name in ("benchmark", "readiness"):
        sub.add_parser(name, help="查看或登记同行标准 / 实证复评").add_argument(
            "file", nargs="?", type=Path
        )
    sub.add_parser("gaps", help="核对实验缺口与资源")
    sub.add_parser("assets", help="在课题内检索资源和文献线索").add_argument("query")
    sub.add_parser("tech").add_argument("query", nargs="?", default="")
    for name in ("status", "report", "history"):
        sub.add_parser(name)
    for name in ("import", "card", "run"):
        sub.add_parser(name).add_argument("file", type=Path)
    p = sub.add_parser("search")
    p.add_argument("query")
    p.add_argument("--via", choices=["local", "crossref", "arxiv"], default="local")
    p.add_argument("--limit", type=int, default=10)
    p = sub.add_parser("clean")
    p.add_argument("file")
    p.add_argument("output")
    p.add_argument("--key", default="id")
    for name in ("audit", "show"):
        sub.add_parser(name).add_argument("id")
    p = sub.add_parser("decide")
    p.add_argument(
        "decision", choices=["继续", "收窄", "补证", "放弃", "修复", "重审", "投稿准备"]
    )
    p.add_argument("reason")
    p.add_argument("next")
    p.add_argument("--run")
    p = sub.add_parser("api")
    p.add_argument("file")
    p.add_argument("--model", required=True)
    p.add_argument("--mode", choices=model.ROLES, default="review")
    p.add_argument("--tokens", type=int, default=800)
    p.add_argument("--send", action="store_true")
    return parser.parse_args()


def execute(s, a):
    op = a.action
    if op == "collab":
        return collab.transition(s, a)
    if op not in ("scope", "benchmark", "readiness") or a.file:
        collab.guard(s, op)
    if op in ("status", "init"):
        return s.status()
    if op == "benchmark":
        if a.file:
            return benchmarks.register(s, json.loads(a.file.read_bytes()))
        return benchmarks.current(s)
    if op == "assets":
        return benchmarks.discovery(s, a.query)
    if op in ("readiness", "gaps"):
        if op == "readiness" and a.file:
            return readiness.review(s, json.loads(a.file.read_bytes()))
        result = readiness.status(s)
        if op == "gaps":
            return result
        return dict(result, last_review=benchmarks.latest(s, "readiness")[1])
    if op == "route":
        profile = json.loads(a.file.read_bytes()) if a.file else a.baseline
        return routes.select(s, profile)
    if op == "budget":
        return s.budget(a)
    if op == "scope":
        if a.file:
            return scope.review(s, json.loads(a.file.read_bytes()))
        return scope.status(s)
    if op == "tech":
        return [c for c in s.events("card") if a.query.casefold() in encode(c).casefold()]
    if op == "import":
        return papers.add(s, records(a.file), "local", str(a.file))
    if op == "search":
        check(a.limit > 0, "limit 必须为正")
        if a.via == "local":
            return papers.find(s, a.query)[: a.limit]
        ids = papers.add(s, papers.query(a.via, a.query, a.limit), a.via, a.query)
        return [
            dict(s.db.execute("SELECT * FROM papers WHERE id=?", (i,)).fetchone())
            for i in ids
        ]
    if op == "card":
        return papers.card(s, json.loads(a.file.read_bytes()))
    if op == "clean":
        res = clean(a.file, a.output, a.key)
        s.log("clean", source=a.file, target=a.output, **res)
        return res
    if op == "run":
        return probe.run(s, a.file)
    if op == "audit":
        return probe.audit(s, a.id)
    if op == "show":
        job = s.job(slug(a.id))
        check(job, "未知任务")
        job["data"] = json.loads(job["data"])
        return job
    if op == "api":
        return model.batch(s, a)
    if op == "decide":
        check(a.reason.strip() and a.next.strip(), "需要理由和下一步")
        if a.run:
            probe.audit(s, a.run)
        if a.decision == "投稿准备":
            readiness.require(s, "submission")
        if a.decision == "继续" or (a.decision == "投稿准备" and a.run):
            scope.check_continue(s, a.run)
        s.log("decision", choice=a.decision, reason=a.reason, next=a.next, run=a.run)
        return s.status()
    if op == "history":
        return [
            dict(seq=r["seq"], time=r["time"], kind=r["kind"], data=json.loads(r["body"]))
            for r in s.db.execute("SELECT * FROM ledger ORDER BY seq")
        ]
    if op == "report":
        return probe.report(s)
    raise ValueError(op)


def portfolio():
    rows = []
    for db in sorted(HOME.glob("*/study.sqlite")):
        name = db.parent.name
        try:
            study = Study(name, readonly=True)
            with closing(study.db):
                flow = collab.status(study)
                state = readiness.status(study)
                rows.append(
                    dict(
                        project=name,
                        phase=flow.get("phase", "autonomous"),
                        result=flow.get("result"),
                        state=state["state"],
                        ready=state["ready"],
                        gaps=len(state["gaps"]),
                        next=state["next"],
                    )
                )
        except (ValueError, OSError, sqlite3.Error, KeyError, IndexError, TypeError) as exc:
            rows.append(dict(project=name, error=str(exc)))
    return rows


def main():
    if sys.argv[1:] == ["portfolio"]:
        print(json.dumps(portfolio(), ensure_ascii=False, indent=2))
        return
    if sys.argv[1:] == ["list"]:
        print(encode(sorted(p.parent.name for p in HOME.glob("*/study.sqlite"))))
        return
    args = arguments()
    s = Study(args.study, args if args.action == "init" else None)
    with closing(s.db):
        try:
            result = execute(s, args)
            s.db.commit()
        finally:
            s.db.rollback()
            s.snapshot()
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
        ParseError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        csv.Error,
    ) as e:
        sys.exit(f"未完成 · {e}")
