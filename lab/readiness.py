"""Empirical coverage is independent of execution success and scope review."""

import hashlib
import json
from pathlib import Path

from . import benchmarks as bm
from . import scope
from .core import check, required, slug

RESULTS = {
    "stopped": "停止研究",
    "pilot": "初步验证",
    "mechanism": "机制验证",
    "resource": "资源受限",
    "empirical": "完成论文级实证",
    "submission": "已完成投稿前复核",
}


def fingerprint(s, name):
    check(isinstance(name, str) and name.strip(), "需要课题内证据路径")
    path = Path(name)
    check(not path.is_absolute() and ".." not in path.parts, "请用课题内相对路径")
    target = s.dir
    for part in path.parts:
        target = target / part
        check(not target.is_symlink(), "证据不能是符号链接")
    check(target.is_file() and target.stat().st_size, f"证据缺失或为空 {name}")
    h = hashlib.sha256()
    with target.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def references(item):
    refs = item.get("runs", [])
    files = item.get("files", [])
    check(isinstance(refs, list) and isinstance(files, list), "runs 和 files 应为列表")
    return refs, files


def review(s, form):
    from .probe import audit

    plan = bm.active(s)
    required(form, "benchmark stage next risk")
    check(form["benchmark"] == plan["id"], "请引用当前 benchmark 编号")
    check(form["stage"] in bm.STAGES, "实验阶段有误")
    checks = bm.mapping(form, "checks")
    check(checks.keys() == bm.DIMENSIONS.keys(), "请复评十一项实证要求")
    runs, files = set(), {}
    for key, item in checks.items():
        required(item, "state reason")
        level = plan["form"]["standards"][key]["level"]
        state = item["state"]
        check(state in ("yes", "no", "unknown", "na"), f"{key} 复评状态有误")
        check((state == "na") == (level == "na"), f"{key} 须遵守预设适用范围")
        refs, paths = references(item)
        if state == "yes":
            check(refs or paths, f"{key} 缺少运行或证据文件")
        for jid in refs:
            runs.add(slug(jid))
        for path in paths:
            files[path] = fingerprint(s, path)
    if "review_file" in form:
        path = form["review_file"]
        files[path] = fingerprint(s, path)
        if Path(path).match('paper/edition-*/review.md') and (s.dir / 'commander/state.json').exists():
            items = ['draft.md', 'paper.md', 'response.md', 'main.tex']
            if (s.dir / path).with_name('figure-brief.md').exists():
                items += ['figure-brief.md', 'method.svg', 'method.png']
            for item in items:
                artifact = str(Path(path).with_name(item))
                files[artifact] = fingerprint(s, artifact)
        required(form, "response")
    for jid in runs:
        audit(s, jid)
    s.log("readiness", form=form, files=files)
    return status(s)


def coverage(s, plan):
    cases = {k: [] for k in plan["cases"]}
    for row in s.db.execute("SELECT id,data FROM jobs WHERE kind='runs' AND state='ok'"):
        data = json.loads(row["data"])
        key = data.get("case")
        if (
            data.get("stage") == "paper"
            and key in cases
            and data.get("case_id") == bm.case_id(plan, key)
        ):
            cases[key].append(row["id"])
    return cases


def status(s):
    from .probe import verify

    plan = bm.current(s)
    gaps, optional = [], []
    result = dict(
        state=plan["state"],
        stage="pilot",
        ready=False,
        empirical=False,
        gaps=gaps,
        recommendations=optional,
        cases={},
        next="查阅同行原文，登记 benchmark 与完整实验资源。",
    )
    if plan["state"] != "已登记":
        gaps.append(plan["state"] + "。低成本验证可以继续，论文级实证尚未核对。")
        return result
    standards = plan["form"]
    result["benchmark"] = plan["id"]
    direction = scope.status(s)
    cases = coverage(s, standards)
    result["cases"] = cases
    missing = [k for k, jobs in cases.items() if not jobs]
    blocked = []
    for key in missing:
        spec = standards["cases"][key]
        asset = standards["assets"][spec["asset"]]
        if asset["access"] != "verified":
            blocked.append(f"{key} · {spec['asset']} {asset['access']}")
        gaps.append(
            f"{key} 缺少正式实验 "
            f"· {spec['dataset']} / {spec['model']} ≥ {spec['min_pairs']} 对"
        )
    budget = standards["resources"]
    if missing:
        for unit in ("runs", "calls", "seconds"):
            left = s.config[unit] - (0 if unit == "seconds" else s.count(unit))
            need = len(missing) if unit == "runs" else budget[unit]
            if need > left:
                blocked.append(f"{unit} 需 {need}，现有 {left}，请核对剩余需求")
    result["resource_alerts"] = blocked
    if blocked:
        result["fallback"] = budget["fallback"]
    direct = {
        pid
        for pid, peer in standards["peers"].items()
        if peer["relation"] == "direct" and peer["depth"] == "full"
    }
    if not direct:
        gaps.append("尚未核对直接竞争工作全文。")
    elif not direct.intersection(standards["standards"]["baselines"]["sources"]):
        gaps.append("强基线选择缺少直接竞争工作依据。")
    elif direction["state"] == "可复验" and not direct.intersection(
        direction["form"]["peers"]
    ):
        gaps.append("scope 尚未定位直接竞争工作的实质差异。")
    if direction["state"] != "可复验":
        gaps.append("研究方向" + direction["state"] + "，请先复核 scope。")
    elif direction["form"]["claim"] != standards["claim"]:
        gaps.append("scope 主张已改变，请重新对标。")
    roles = direction.get("form", {}).get("runs", {})
    primary = {jid for jid, entry in roles.items() if entry["role"] in ("main", "control")}
    for key, jobs in cases.items():
        if set(jobs) - primary:
            gaps.append(f"{key} 请复核 scope 的主比较或强对照，保留负结果。")
    last_delivery = next(
        (
            event
            for event in reversed(s.events("collab"))
            if event["action"] in ("deliver", "solo")
        ),
        None,
    )
    if last_delivery and last_delivery.get("outcome") in ("partial", "blocked"):
        gaps.append("本轮交付不完整，请补齐或明确收窄后再验证。")
    seq, record = bm.latest(s, "readiness")
    if not record or seq < plan["seq"]:
        result.update(
            state="待实证复评", next="对照缺口准备验证，提交 readiness 逐项复评。"
        )
        gaps.append("当前标准缺少逐项实证复评。")
    else:
        form = record["form"]
        result.update(stage=form["stage"], risk=form["risk"], next=form["next"])
        newer = next(
            (
                row
                for row in s.db.execute(
                    """SELECT kind,body FROM ledger WHERE seq>? AND
               kind IN ('scope','card','reserve','ok','failed','search','collab')
               ORDER BY seq DESC""",
                    (seq,),
                )
                if row["kind"] != "collab" or json.loads(row["body"])["action"] == "deliver"
            ),
            None,
        )
        if newer:
            result.update(state="待重新复评", next="核对新增证据并更新 readiness。")
            gaps.append("复评后出现新记录 " + newer["kind"])
        else:
            result["state"] = "实证待补"
            try:
                for path, expected in record["files"].items():
                    check(fingerprint(s, path) == expected, f"证据已变化 {path}")
                refs = {
                    jid for item in form["checks"].values() for jid in references(item)[0]
                }
                for jid in refs | direction.get("evidence", {}).keys():
                    verify(s, jid)
            except (
                OSError,
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                OverflowError,
            ) as exc:
                gaps.append(f"证据复核失败 · {exc}")
                result.update(state="证据异常", next="恢复或重新核对原始结果。")
            claim_runs = set(references(form["checks"]["claims"])[0])
            for key, jobs in cases.items():
                if set(jobs) - claim_runs:
                    gaps.append(f"claims 未引用 {key} 对应的全部正式运行。")
            if form["stage"] != "paper":
                gaps.append("本次仅为探索或机制验证。")
    for key, label in bm.DIMENSIONS.items():
        item = standards["standards"][key]
        if item["level"] == "na":
            continue
        entry = record["form"]["checks"][key] if result["state"] == "实证待补" else {}
        if entry.get("state") != "yes":
            items = optional if item["level"] == "recommended" else gaps
            items.append(f"{label} · {item['target']} · " + entry.get("reason", "待核对"))
    if not gaps:
        result["empirical"] = True
        if "review_file" in record["form"]:
            result.update(ready=True, state=RESULTS["submission"])
        else:
            result.update(state=RESULTS["empirical"], next="完成模拟审稿并记录意见和回应。")
    elif direction["state"] == "重审" and result["state"] in ("实证待补", "待实证复评"):
        result.update(state="重审", next=direction["next"])
    elif blocked and result["state"] in ("实证待补", "待实证复评"):
        result.update(state=RESULTS["resource"], next=budget["fallback"])
    return result


def require(s, result):
    state = status(s)
    if result in ("empirical", "submission"):
        check(
            state["empirical"] and (result == "empirical" or state["ready"]),
            f"尚未{RESULTS[result]}，请用 gaps 核对缺口",
        )
        scope.check_continue(s, None)
    if result == "mechanism":
        _, last = bm.latest(s, "readiness")
        check(
            last
            and last["form"]["checks"]["boundary"]["state"] == "yes"
            and state["stage"] in ("mechanism", "paper")
            and state["state"] not in ("待重新复评", "证据异常"),
            "请先完成本轮机制复评",
        )
    return state


def lines(result):
    out = ["## 实证复评 · " + result["state"], "", result["next"], ""]
    for key, title in (
        ("resource_alerts", "资源提醒"),
        ("gaps", "待解决"),
        ("recommendations", "可选增强"),
    ):
        if result.get(key):
            out += ["### " + title, ""] + ["- " + v for v in result[key]] + [""]
    if any(result["cases"].values()):
        out += ["### 已登记的正式运行", ""]
    for key, jobs in result["cases"].items():
        if jobs:
            out.append(f"- {key} · 正式运行 " + ", ".join(jobs))
    if "risk" in result:
        out += ["主要审稿风险　" + result["risk"], ""]
    return out
