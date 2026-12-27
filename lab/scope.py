"""Evidence review for the research question, separate from route matching."""

import json

from .core import check, required

QUESTIONS = {
    "value": "谁会因为这个结果改变什么决策，代价多大",
    "recurrence": "同一失效条件还在哪些不同机制中出现",
    "independence": "去掉起始基线及其专用操作后，问题是否仍成立",
    "transfer": "解法在另一种机制下是否仍可用，哪些假设必须保留",
    "increment": "同预算最强简单对照之后还剩多少独立贡献",
    "alignment": "实测对象、指标和成本单位能否支持目标主张",
    "novelty": "与最近工作相比新增的可检验结论是什么",
    "logic": "每一步如何改变最终决策，删掉它有什么后果",
}


def status(study):
    row = study.db.execute(
        "SELECT seq,body FROM ledger WHERE kind='scope' ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    if not row:
        return dict(state="待首评", next="先区分背景、核心问题和技术细节，执行 scope。")
    review = json.loads(row["body"])
    newer = study.db.execute(
        """SELECT kind FROM ledger WHERE seq>?
           AND kind IN ('route','card','reserve','ok','failed') ORDER BY seq DESC LIMIT 1""",
        (row["seq"],),
    ).fetchone()
    decision = study.db.execute(
        "SELECT body FROM ledger WHERE kind='decision' AND seq>? ORDER BY seq DESC LIMIT 1",
        (row["seq"],),
    ).fetchone()
    withdrawn = (
        decision
        and review["state"] == "可复验"
        and json.loads(decision["body"])["choice"] not in ("继续", "投稿准备")
    )
    if newer or withdrawn:
        return dict(
            state="待复评",
            previous=review["state"],
            change=newer["kind"] if newer else "decision",
            question=review["form"]["question"],
            next="核对新增路径、技术卡和任务结果，更新 scope 后再扩大实验。",
        )
    return review


def inspect_runs(study, form, route):
    from .probe import audit

    runs = form.get("runs")
    check(isinstance(runs, dict), "runs 应为按运行 ID 索引的对象")
    current = set()
    for job in study.db.execute("SELECT * FROM jobs WHERE kind='runs' AND state='ok'"):
        if json.loads(job["data"]).get("route") == route:
            current.add(job["id"])
    omitted = current - runs.keys()
    check(
        not omitted,
        "请覆盖当前路径的全部成功运行，包括负结果 " + ", ".join(sorted(omitted)),
    )
    summaries = {}
    for jid, entry in runs.items():
        required(entry, "role family reason")
        check(entry["role"] in ("main", "control", "boundary", "context"), "未知实验用途")
        protocol, results = audit(study, jid)
        summaries[jid] = dict(
            metric=protocol["metric"],
            gain=results["gain"],
            verdict=results["verdict"],
            current=jid in current,
        )
    return summaries


def review(study, form):
    required(form, "route background question detail claim limit next stop target")
    plans = study.events("route")
    check(plans and form["route"] == plans[-1]["id"], "请先选路并使用最近的 route ID")
    check(form["target"] in ("local", "general"), "target 需为 local 或 general")
    previous = study.events("scope")
    changes = {}
    if previous:
        old = previous[-1]["form"]
        changes = {k: old[k] for k in ("question", "claim", "target") if old[k] != form[k]}
        if changes:
            required(form, "revision")
    checks = form.get("checks")
    check(
        isinstance(checks, dict) and checks.keys() == QUESTIONS.keys(),
        "请逐项回答方向复评的八个问题",
    )
    refuted, missing, limits = [], [], []
    for key, prompt in QUESTIONS.items():
        answer = checks[key]
        required(answer, "reason")
        state = answer.get("state")
        check(state in ("yes", "no", "unknown"), f"{key} 需用 yes、no 或 unknown")
        if state == "yes":
            continue
        item = f"{prompt} → {answer['reason']}"
        if form["target"] == "local" and key in ("recurrence", "independence", "transfer"):
            limits.append(item)
        elif state == "no":
            refuted.append(item)
        else:
            missing.append(item)

    peers = form.get("peers")
    check(isinstance(peers, dict), "peers 应为来源 ID 到比较说明的映射")
    for pid in peers:
        check(isinstance(peers[pid], str) and peers[pid].strip(), "来源须附比较说明")
        check(
            study.db.execute("SELECT 1 FROM papers WHERE id=?", (pid,)).fetchone(),
            f"未登记来源 {pid}",
        )
    if not peers:
        missing.append("缺少同方向最近工作的来源与差异。")

    summaries = inspect_runs(study, form, form["route"])
    families = set()
    control = False
    for jid, summary in summaries.items():
        entry = form["runs"][jid]
        if entry["role"] not in ("main", "control"):
            continue
        verdict = summary["verdict"]
        if verdict != "值得独立复验":
            issues = missing if verdict == "证据不足" else refuted
            issues.append(f"{jid} · {verdict}，核实主比较与停止条件。")
        else:
            families.add(entry["family"].strip().casefold())
            if entry["role"] == "control" and summary["current"]:
                control = True
    if not control:
        missing.append(
            "当前路径缺少通过预设判据的强简单对照，整套流程总收益不能替代独立增益。"
        )
    if form["target"] == "general" and len(families) < 2:
        missing.append(
            "跨机制主张缺少第二类结构的正向证据。换种子、模型大小或阈值仍属原结构。"
        )
    if study.db.execute("SELECT 1 FROM jobs WHERE state='started'").fetchone():
        missing.append("存在未结算任务，先核实执行状态。")
    state = "重审" if refuted else "补证" if missing else "可复验"
    record = dict(
        state=state,
        next=form["next"],
        refuted=refuted,
        missing=missing,
        limits=limits,
        evidence=summaries,
        previous=changes,
        form=form,
    )
    study.log("scope", **record)
    return record


def check_continue(study, jid):
    from .probe import audit

    current = status(study)
    check(
        current["state"] == "可复验",
        f"方向{current['state']}。请更新 scope，或用补证、重审、收窄等记录下一步。",
    )
    for name in current["evidence"]:
        audit(study, name)
    if jid:
        check(
            jid in current["evidence"]
            and current["form"]["runs"][jid]["role"] in ("main", "control"),
            "继续须引用本次复评的主比较或强对照",
        )


def lines(review):
    out = ["## 研究方向复评 · " + review["state"], "", "建议下一步　" + review["next"], ""]
    if "form" not in review:
        if "question" in review:
            out += ["上次核心问题　" + review["question"], ""]
        return out
    form = review["form"]
    out += [
        f"- 路径　{form['route']} · {form['target']}",
        "- 研究背景　" + form["background"],
        "- 核心问题　" + form["question"],
        "- 技术细节　" + form["detail"],
        "- 拟检验主张　" + form["claim"],
        "- 现有证据边界　" + form["limit"],
        "- 停止或转向条件　" + form["stop"],
        "",
    ]
    if review["previous"]:
        labels = {"question": "核心问题", "claim": "拟检验主张", "target": "范围"}
        out.extend(f"- 原{labels[k]}　{v}" for k, v in review["previous"].items())
        out += ["- 调整依据　" + form["revision"], ""]
    for field, title in (
        ("refuted", "方向风险"),
        ("missing", "缺少证据"),
        ("limits", "局部限制"),
    ):
        if review[field]:
            out += ["### " + title, ""] + ["- " + t for t in review[field]] + [""]
    out += ["### 同行比较与实验依据", ""]
    out.extend(f"- {pid}　{note}" for pid, note in form["peers"].items())
    for jid, entry in form["runs"].items():
        verdict = review["evidence"][jid]["verdict"]
        out.append(
            f"- {jid} · {entry['role']} · {entry['family']} · {verdict}　{entry['reason']}"
        )
    out += ["", "### 逐项判断", ""]
    for key, prompt in QUESTIONS.items():
        item = form["checks"][key]
        out.append(f"- {prompt}（{item['state']}）　{item['reason']}")
    return out + [""]
