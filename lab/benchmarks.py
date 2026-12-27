"""Peer standards and prospective experimental cases, stored in the local ledger."""

import json

from .core import check, digest, encode, number, required, slug, write

DIMENSIONS = {
    "benchmark": "基准代表性",
    "model": "模型代表性",
    "task": "任务真实性",
    "scale": "样本规模与独立单位",
    "baselines": "竞争方法与强简单对照",
    "transfer": "跨数据、模型或分布泛化",
    "fairness": "划分、可见信息与同预算比较",
    "statistics": "统计可靠性",
    "cost": "实际资源与额外开销",
    "claims": "逐条主张与证据",
    "boundary": "机制消融、反例及失败边界",
}
CORE = {"benchmark", "task", "scale", "baselines", "fairness", "statistics", "claims"}
PEER_FIELDS = (
    "venue location task data model baselines protocol metrics ablations transfer "
    "resources assets risks"
)
ASSET_FIELDS = "kind source version license integrity leakage fit access"
CASE_FIELDS = "asset dataset model task split baseline metric guard"
STAGES = ("pilot", "mechanism", "paper")


def latest(s, kind):
    row = s.db.execute(
        "SELECT seq,body FROM ledger WHERE kind=? ORDER BY seq DESC LIMIT 1", (kind,)
    ).fetchone()
    return (row["seq"], json.loads(row["body"])) if row else (0, None)


def current(s):
    seq, plan = latest(s, "benchmark")
    if not plan:
        return {"state": "待对标", "dimensions": DIMENSIONS}
    newer = latest(s, "route")[0] > seq
    return dict(plan, state="待重新对标" if newer else "已登记", seq=seq)


def active(s):
    plan = current(s)
    check(plan["state"] == "已登记", "请先按当前路径登记 benchmark")
    return plan


def mapping(form, name):
    items = form.get(name)
    check(isinstance(items, dict) and items, f"请填写 {name} 对象")
    for key in items:
        slug(key)
    return items


def register(s, form):
    required(form, "route claim selection")
    _, route = latest(s, "route")
    check(route and route["id"] == form["route"], "请按最近一次 route 登记对标")
    peers = mapping(form, "peers")
    for pid, peer in peers.items():
        check(
            s.db.execute("SELECT 1 FROM papers WHERE id=?", (pid,)).fetchone(),
            f"未登记来源 {pid}",
        )
        required(peer, PEER_FIELDS)
        check(
            peer.get("depth") in ("full", "abstract"), "标明同行阅读深度 full 或 abstract"
        )
        check(peer.get("relation") in ("direct", "related"), "注明 direct 或 related")
    standards = mapping(form, "standards")
    check(standards.keys() == DIMENSIONS.keys(), "请逐项对齐十一项实验标准")
    for key, item in standards.items():
        required(item, "level target why")
        level = item["level"]
        check(level in ("required", "recommended", "na"), f"{key} 标准级别有误")
        check(key not in CORE or level == "required", f"{key} 为实证主张必查项")
        refs = item.get("sources")
        check(
            isinstance(refs, list)
            and refs
            and all(isinstance(p, str) and p in peers for p in refs),
            f"{key} 须引用已对标的同行来源",
        )
    resources = form.get("resources")
    required(resources, "pilot training inference cpu gpu storage network fallback")
    for name in ("runs", "seconds", "calls"):
        n = resources.get(name)
        check(type(n) is int and n >= int(name != "calls"), f"完整实验预算 {name} 无效")
    assets = mapping(form, "assets")
    for item in assets.values():
        required(item, ASSET_FIELDS)
        check(item["access"] in ("verified", "candidate", "blocked"), "资源状态有误")
    cases = mapping(form, "cases")
    routes = {r["id"]: r["profile"]["baseline"] for r in s.events("route")}
    for key, case in cases.items():
        required(case, CASE_FIELDS)
        check(case.get("direction") in ("min", "max"), "请指定指标方向")
        check(number(case.get("min_gain")) >= 0, "最低增益不可为负")
        number(case.get("max_extra"))
        route_id = slug(case.get("route", form["route"]))
        check(
            routes.get(route_id) == case["baseline"], f"{key} 须与登记路径的 baseline 一致"
        )
        check(case["asset"] in assets, f"{key} 缺少对应资源")
        check(
            type(case.get("min_pairs")) is int and case["min_pairs"] >= 2,
            f"{key} 须预设独立配对数下限",
        )
    check(resources["runs"] >= len(cases), "完整实验次数少于必做场景数")
    previous = current(s)
    if "form" in previous and previous["form"] != form:
        required(form, "revision")
    record = dict(id="b" + digest(encode(form).encode())[:12], form=form)
    if previous["state"] != "已登记" or previous["form"] != form:
        s.log("benchmark", **record)
    return current(s)


def case_id(form, key):
    # Keep unchanged cases usable when adding other tasks, never promote old pilots.
    case = form["cases"][key]
    spec = [form["route"], key, case, form["assets"][case["asset"]]]
    return digest(encode(spec).encode())


def bind(s, p, n):
    from . import collab

    stage = p.get("stage", "pilot")
    check(stage in STAGES, "stage 须为 pilot、mechanism 或 paper")
    flow = collab.status(s)
    if flow.get("stage") and flow["mode"] == "collaborative":
        check(STAGES.index(stage) <= STAGES.index(flow["stage"]), "实验阶段超出发布范围")
    if stage != "paper":
        check("case" not in p, "仅 paper 使用 case")
        return dict(stage=stage)
    plan = active(s)
    form = plan["form"]
    if flow["mode"] == "collaborative":
        check(flow.get("stage") == "paper", "本轮未发布论文级实验")
    key = slug(p.get("case"))
    check(key in form["cases"], "未登记的论文级 case")
    if flow["mode"] == "collaborative":
        check(
            plan["id"] == flow["benchmark"] and key in flow["cases"], "场景超出本轮发布范围"
        )
    case = form["cases"][key]
    check(form["assets"][case["asset"]]["access"] == "verified", "先核实该资源")
    for field in (CASE_FIELDS + " direction min_gain max_extra").split():
        check(p.get(field) == case[field], f"{key} 与预登记 {field} 不一致")
    check(n >= case["min_pairs"], "独立配对数低于预登记规模")
    return dict(
        stage=stage,
        benchmark=plan["id"],
        case=key,
        case_id=case_id(form, key),
        route=case.get("route", form["route"]),
    )


def discovery(s, query):
    """Look only in this study. Retrieved text is a lead, never evidence of access."""
    from .papers import find

    check(query.strip(), "请给出资源关键词")
    plan = current(s).get("form", {})
    hits = [dict(id=r["id"], url=r["url"], access="unverified") for r in find(s, query)]
    assets = {
        k: v
        for k, v in plan.get("assets", {}).items()
        if query.casefold() in (k + encode(v)).casefold()
    }
    notes = {
        pid: peer["assets"]
        for pid, peer in plan.get("peers", {}).items()
        if query.casefold() in peer["assets"].casefold()
    }
    return dict(assets=assets, leads=hits, peer_notes=notes)


def render(s, result):
    plan = current(s)
    if "form" not in plan:
        return
    dest = s.dir / "quality"
    check(not dest.is_symlink(), "quality 不能是符号链接")
    dest.mkdir(exist_ok=True)
    form = plan["form"]
    write(
        dest / "benchmark_profile.json",
        json.dumps(form, ensure_ascii=False, indent=2) + "\n",
    )
    header = f"{plan['id']} · {plan['state']} · {form['claim']}"
    review = ["# 同行实验标准", "", header, "", form["selection"], ""]
    for pid, peer in form["peers"].items():
        review += [f"## {pid} · {peer['relation']} · {peer['depth']}", ""]
        review += [f"- {k}　{peer[k]}" for k in PEER_FIELDS.split()] + [""]
    review += ["## 逐项标准", ""]
    for key, label in DIMENSIONS.items():
        item = form["standards"][key]
        review.append(
            f"- {label}（{item['level']}）　{item['target']}。{item['why']} "
            + " ".join(item["sources"])
        )
    resources = ["# 探索与完整实验资源", "", header, ""]
    resources += [f"- {k}　{v}" for k, v in form["resources"].items()]
    for label, fields in (
        ("assets", ASSET_FIELDS),
        ("cases", CASE_FIELDS + " min_pairs direction min_gain max_extra"),
    ):
        for key, item in form[label].items():
            resources += ["", f"## {label} · {key}", ""]
            resources.extend(f"- {k}　{item[k]}" for k in fields.split())
    for name, lines in (
        ("benchmark_review", review),
        ("resource_plan", resources),
        ("experiment_gap", result),
    ):
        write(dest / (name + ".md"), "\n".join(lines) + "\n")
