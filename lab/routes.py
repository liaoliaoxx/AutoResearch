"""Deterministic triage. Structured observations outrank tentative text cues."""

import re

from .core import check, digest, encode, required

NAMES = {
    "transfer": "跨领域机制迁移",
    "math": "假设检验与轻量数学修正",
    "efficiency": "算法预算再分配",
}
FIELDS = {
    "transfer": {
        "gap": "定位场景失效条件",
        "donor": "寻找共享结构的外部机制",
        "adaptation": "验证直接移植还缺哪一步",
    },
    "math": {
        "formula": "还原实际更新式",
        "assumption": "明确隐含假设",
        "counterexample": "构造破坏假设的反例",
        "correction": "给出最小修正及退化条件",
    },
    "efficiency": {
        "knob": "定位可调的算法预算参数",
        "quality": "固定质量指标",
        "cost": "声明成本单位",
        "saving": "找到独立节省手段",
    },
}
NEXT = {
    "transfer": "配对比较原算法、直接移植和必要改造，检查分歧样本和无异常样本。",
    "math": "先在假设成立与破坏两组上验证推导，再用同成本简单规则挑战修正。",
    "efficiency": "先扫预算曲线，存在收益再跑原始、放宽、节省、组合四组，核算同一成本单位。",
}
STOP = {
    "transfer": "直接移植已足够，或推理时拿不到关键信息，停止增加模块。",
    "math": "反例不成立、修正恒等或简单规则同样好，撤回机制改进主张。",
    "efficiency": "组合未收回成本、质量退化越界或节省手段单独已足够，收窄主张。",
}
# Hints only. A title or a system implementation is insufficient evidence.
CUES = {
    "transfer": r"跨域|跨领域|迁移|分布偏移|场景失效|场景变化|失效场景|域偏移|domain shift|transfer|out.of.distribution",
    "math": r"归一化|标准化|投影|正交|最小二乘|近零|除零|无偏|独立同分布|方差|梯度冲突|线性假设|数值不稳|normaliz|least squares|variance|projection|ill.condition|biased estimator",
    "efficiency": r"(?:token|令牌|词元|通道|结构化|注意力|权重|层)[ -]*(?:prun|剪枝|裁剪|合并|稀疏)|稀疏注意力|词元的剪枝|动态早退|提前退出|分层跳过|低秩压缩|稀疏路由|sparse[ -]*attention|early[ -]*exit|token[ -]*merg|layer[ -]*skip|动态稀疏",
}
SYSTEM = r"算子融合|内核融合|算子优化|底层算子|显存调度|访存优化|kernel fusion|fused kernel|flash[ -]*attention|io.aware"
COSTS = ("cpu", "replay", "small", "train", "blocked")


def match(profile):
    required(profile, "baseline")
    allowed = {"baseline", "level", "pilots", "full_costs", "no_train"}.union(
        *FIELDS.values()
    )
    check(not profile.keys() - allowed, "未知基线字段，请检查 routes.md")
    no_train = profile.get("no_train", False)
    check(type(no_train) is bool, "no_train 应为布尔值")
    for k in profile.keys() - {"pilots", "full_costs", "no_train"}:
        required(profile, k)
    level = profile.get("level", "unknown")
    check(
        level in {"algorithm", "system", "unknown"},
        "level 需为 algorithm、system 或 unknown",
    )
    pilots = profile.get("pilots", {})
    check(
        isinstance(pilots, dict)
        and pilots.keys() <= NAMES.keys()
        and all(v in COSTS for v in pilots.values()),
        "pilots 路径或成本类型无效",
    )
    costs = profile.get("full_costs", {})
    check(isinstance(costs, dict) and costs.keys() <= NAMES.keys(), "full_costs 路径无效")
    for item in costs.values():
        required(item, "estimate fallback status")
        check(item["status"] in ("feasible", "unknown", "blocked"), "完整实验可行性无效")
    text = profile["baseline"].lower().replace("_", " ")
    hints = {k: bool(re.search(v, text)) for k, v in CUES.items()}
    system = level == "system" or (re.search(SYSTEM, text) and not hints["efficiency"])
    cost_labels = {
        "cpu": "CPU 试算",
        "replay": "离线回放",
        "small": "小模型推理",
        "train": "需训练",
        "blocked": "不可执行",
    }
    choices = []
    for k, fields in FIELDS.items():
        evidence = [field for field in fields if field in profile]
        missing = [step for field, step in fields.items() if field not in profile]
        pilot = pilots.get(k)
        denied = None
        if costs.get(k, {}).get("status") == "blocked":
            denied = "论文级验证超出当前约束，先核查替代方案"
        elif pilot == "blocked":
            denied = "当前没有预算内可执行的验证"
        elif no_train and pilot in (None, "train"):
            denied = "首试需训练，超出免训练约束" if pilot else "需先确认首试可以免训练"
        elif k == "efficiency":
            if system:
                denied = "纯系统实现不能作为算法效率基线"
            elif not hints[k] and not (level == "algorithm" and "knob" in evidence):
                denied = "缺少算法级效率变体或可调的算法预算"
        # Each route needs both a diagnostic and a way of testing it.
        ready = {
            "transfer": {"gap", "donor"},
            "math": {"formula", "assumption", "counterexample"},
            "efficiency": {"knob", "quality", "cost"},
        }[k].issubset(evidence)
        anchor = {
            "transfer": {"gap"},
            "math": {"formula", "counterexample"},
            "efficiency": {"knob"},
        }[k]
        if denied:
            strength = 0
        elif ready:
            strength = 3
        elif anchor.intersection(evidence):
            strength = 2
        else:
            strength = int(hints[k])
        reason = (
            denied
            or " ".join(profile[f] for f in evidence)
            or ("描述中存在初步线索，尚未核实。" if hints[k] else "暂无依据。")
        )
        choices.append(
            dict(
                key=k,
                name=NAMES[k],
                strength=strength,
                signal=hints[k],
                evidence=evidence,
                missing=missing,
                pilot=pilot,
                **({"full_cost": costs.get(k)} if costs else {}),
                excluded=denied,
                reason=reason,
                cost_label=cost_labels.get(pilot, "待估"),
            )
        )

    def feasible(row):
        return (row.get("full_cost") or {}).get("status") == "feasible"

    def rank(row):
        cost = COSTS.index(row["pilot"]) if row["pilot"] else 2.5
        # Wording alone must not break a tie between documented mechanisms.
        return (
            row["strength"],
            feasible(row),
            -cost,
            not row["missing"],
            row["strength"] == 1 and row["signal"],
        )

    choices.sort(key=rank, reverse=True)
    top = choices[0]
    key = top["key"]
    tied = [r["key"] for r in choices if rank(r) == rank(top) and top["strength"]]
    if not tied or len(tied) > 1:
        primary = None
        stage = "待区分" if tied else "待补证"
        action = (
            "比较候选的最小反例和试验开销，补充 pilots 后重选。"
            if tied
            else "先选定可复现的算法基线，补充失效样本、实际公式或可调的算法预算参数。"
        )
    else:
        primary = key
        stage = "优先验证" if top["strength"] == 3 else "初筛"
        action = top["missing"][0] + "。" if top["missing"] else NEXT[key]
        if top["pilot"] == "train":
            action = "先找离线替代，说明训练不可替代的原因与预算。" + action
    why = "现有信息不能确定唯一优先路径。"
    if primary:
        other = choices[1]
        if top["strength"] > other["strength"]:
            why = (
                "关键证据更完整。"
                if top["strength"] > 1
                else "仅基线描述提供了方向线索，请核对实现。"
            )
        elif feasible(top) and not feasible(other):
            why = "关键证据同级，优先选择已核实完整实验资源的路径。"
        elif top["pilot"] != other["pilot"]:
            why = "关键证据同级，优先选择首轮验证成本更低的路径。"
        elif not top["missing"] and other["missing"]:
            why = "证据与成本相当，首选方案的改造信息更完整。"
        else:
            why = "其余条件相当，按基线操作描述初选，需复核。"
    result = dict(
        reason=why,
        profile=profile,
        primary=primary,
        stage=stage,
        alternatives=choices,
        next=action,
        stop=STOP[primary] if primary else "证据不足时不进入昂贵实验。",
    )

    result["id"] = "r" + digest(encode(result).encode())[:12]
    return result


def select(study, profile):
    plan = match(profile if isinstance(profile, dict) else {"baseline": profile})
    history = study.events("route")
    if not history or history[-1] != plan:
        study.log("route", **plan)
    return plan


def resolve(study, baseline):
    if isinstance(baseline, str):
        for plan in reversed(study.events("route")):
            if plan["profile"]["baseline"] == baseline:
                return plan
    return select(study, baseline)


def for_run(study, baseline, card):
    if "route" in card:
        check(card["baseline"] == baseline, "实验基线与技术卡不一致，请建立修订卡")
        return card["route"]
    from . import collab

    if collab.status(study)["mode"] == "collaborative":
        check(
            any(p["profile"]["baseline"] == baseline for p in study.events("route")),
            "协作模式请使用 Gemini 已登记的基线",
        )
    return resolve(study, baseline)["id"]


def lines(plan):
    primary = plan["primary"]
    out = [
        f"### {plan['profile']['baseline']} · {plan['id']}",
        "",
        f"**{NAMES.get(primary, '暂不指定')}** · {plan['stage']}",
        "",
    ]
    if "reason" in plan:
        out.extend([plan["reason"], ""])
    for row in plan["alternatives"]:
        out.append(f"- {row['name']}（{row['cost_label']}）　{row['reason']}")
        if row.get("full_cost"):
            full = row["full_cost"]
            out.append(
                f"  - 完整实验 {full['status']} · {full['estimate']} · {full['fallback']}"
            )
    return out + ["", "下一步　" + plan["next"], "", "停止条件　" + plan["stop"], ""]
