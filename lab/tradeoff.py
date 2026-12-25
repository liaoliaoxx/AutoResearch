"""Check a budget trade-off using four matched conditions in a single cost unit."""

import statistics

from .core import check, number, required


def validate(spec):
    required(spec, "relax saving")
    check(number(spec.get("max_loss")) >= 0, "允许的质量损失不可为负")


def compare(p, rows, summary):
    spec = p["factorial"]
    validate(spec)
    sign = 1 if p["direction"] == "max" else -1
    arms = {}
    for name in ("base", "relaxed", "saving", "candidate"):
        q = [number(r.get(name)) for r in rows]
        cost = [number(r.get("cost_" + name)) for r in rows]
        check(min(cost) >= 0, "四组成本必须非负")
        arms[name] = dict(quality=statistics.fmean(q), cost=statistics.fmean(cost))
    base, a, b, ab = arms.values()
    extra = a["cost"] - base["cost"]
    recovered = a["cost"] - ab["cost"]
    loss = sign * (a["quality"] - ab["quality"])
    issues = []
    if extra <= 0 or sign * (a["quality"] - base["quality"]) <= 0:
        issues.append("放宽预算未呈现增耗换质")
    if ab["cost"] > base["cost"]:
        issues.append("组合未完全收回额外成本")
    if loss > spec["max_loss"]:
        issues.append("组合相对放宽组的质量损失过大")
    if b["cost"] <= ab["cost"] and sign * (b["quality"] - ab["quality"]) >= 0:
        issues.append("单用节省手段已不差于组合")
    if summary["verdict"] != "值得独立复验":
        issues.append("主比较未通过复验门槛")
    return dict(arms=arms, added=extra, recovered=recovered, loss=loss, issues=issues)


def lines(p, result):
    spec = p["factorial"]
    labels = ["原始", spec["relax"], spec["saving"], "组合"]
    rows = ["#### 四组对照", "", f"|条件|{p['metric']}|{p['guard']}|", "|---|---:|---:|"]
    for label, name in zip(labels, ("base", "relaxed", "saving", "candidate")):
        arm = result["arms"][name]
        rows.append(f"|{label}|{arm['quality']:.6g}|{arm['cost']:.6g}|")
    rows.extend(
        [
            "",
            f"放宽新增 {result['added']:.6g}，组合收回 {result['recovered']:.6g}。相对放宽组质量损失 {result['loss']:.6g}，容忍上限 {spec['max_loss']}。",
            "",
            "按样本均值筛查，"
            + "、".join(result["issues"] or ["建议独立复验，暂不能断言无损或有协同效应"])
            + "。",
            "",
        ]
    )
    return rows
