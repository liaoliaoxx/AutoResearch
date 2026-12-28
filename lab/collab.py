"""Manual handoffs. No model calls, background processes or command execution."""

import json

from . import benchmarks, paper_team, readiness
from .core import check, digest, story_lines, write

# action -> allowed source phases, destination
STEPS = {
    "start": (("off", "finished"), "planning"),
    "publish": (("planning",), "ready"),
    "take": (("ready",), "executing"),
    "deliver": (("executing",), "review"),
    "next": (("review",), "planning"),
    "finish": (("planning", "review"), "finished"),
    "solo": (("planning", "ready", "executing", "review", "finished"), "off"),
}
PHASES = {
    "off": ("autonomous", "自主研究"),
    "planning": ("planner", "Gemini 读取交接资料，规划并发布任务"),
    "ready": ("executor", "Codex 读取 planner/task.md，领取任务"),
    "executing": ("executor", "Codex 按原任务续做，合并交付结果"),
    "review": ("planner", "Gemini 读取执行结果，复评后开下一轮或结束"),
    "finished": ("user", "协作已结束，等待用户决定是否重启"),
}
GUIDES = {
    "planner": {
        "research_analysis": "核心问题、现有证据、相邻工作、三条路径、主线与场景取舍",
        "hypothesis": "假设、适用范围与可推翻的预测",
        "mathematical_derivation": "符号、假设与推导",
        "experiment_design": "数据、可见信息、协议、对照及停止条件",
        "task": "目标与步骤、输入路径、固定参数、指标、预算、失败分支、交付及验收",
    },
    "executor": {
        "implementation": "实现位置、环境及参数",
        "execution_report": "逐项执行状态、运行编号、实际消耗、产物路径及未完成项",
        "observations": "按任务指定口径报告原始统计与图表",
        "issues": "仅记录实际执行故障、处理与尚未完成的步骤",
        "reproduce": "工作目录、环境、命令、输入、种子及输出位置",
    },
    "review": {
        "result_analysis": "证据解读、原预测与反例、归因及局限",
        "scope_review": "研究方向复评与范围变化",
        "research_decision": "决定、证据、理由及下一步",
        "next_plan": "下一轮问题、资源条件或结题计划",
    },
}
REQUIRED = {
    "planner": ["task"],
    "executor": ["execution_report", "reproduce"],
    "review": ["research_decision"],
}


def status(s):
    row = s.db.execute(
        "SELECT seq,body FROM ledger WHERE kind='collab' ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    if not row:
        return {"mode": "autonomous"}
    last = json.loads(row["body"])
    phase = last["phase"]
    owner, hint = PHASES[phase]
    return dict(
        mode="autonomous" if phase == "off" else "collaborative",
        phase=phase,
        owner=owner,
        next=hint,
        round=last["round"],
        folder=last["folder"],
        outcome=last.get("outcome"),
        stage=last.get("stage"),
        benchmark=last.get("benchmark"),
        cases=last.get("cases", []),
        result=last.get("result"),
        seq=row["seq"],
        **({"evidence_folder": last["evidence_folder"]} if "evidence_folder" in last else {}),
    )


def guard(s, action):
    info = status(s)
    if info["mode"] == "autonomous":
        return
    if action in ("run", "calls"):
        check(info["phase"] == "executing", "协作模式须先由 Codex 领取已发布的任务")
        verify(s, s.dir / info["folder"], "planner")
    if action in ("route", "scope", "card", "decide", "benchmark", "readiness"):
        check(
            info["owner"] == "planner", "协作模式下研究决策由 Gemini 在规划或复评阶段完成"
        )


def template(role, name):
    return f"# {GUIDES[role][name]}\n\n"


def prepare(folder):
    check(not folder.parent.is_symlink(), "轮次目录不可使用符号链接")
    folder.mkdir(parents=True, exist_ok=False)
    for role, names in GUIDES.items():
        base = folder / role
        base.mkdir()
        for name in names:
            write(base / (name + ".md"), template(role, name))
    for part in ("code", "results", "figures"):
        (folder / "executor" / part).mkdir()


def manifest(folder, role):
    base = folder / role
    check(not folder.is_symlink() and not folder.parent.is_symlink(), "无效轮次目录")
    check(base.is_dir() and not base.is_symlink(), f"无效目录 {role}")
    files = {}
    for f in sorted(base.rglob("*")):
        check(not f.is_symlink(), f"交接文件不能是符号链接 {f}")
        if f.is_dir() or "__pycache__" in f.parts or f.name == ".DS_Store":
            continue
        check(f.is_file(), f"需要普通文件 {f}")
        files[f.relative_to(folder).as_posix()] = digest(f.read_bytes())
    for name in REQUIRED[role]:
        path = base / (name + ".md")
        check(
            path.is_file()
            and path.read_text(encoding="utf8")
            .replace(template(role, name).strip(), "")
            .strip(),
            f"请完成 {role}/{name}.md",
        )
    return files


def verify(s, folder, role):
    event = next(
        (
            e
            for e in reversed(s.events("collab"))
            if e["folder"] == folder.relative_to(s.dir).as_posix() and role in e
        ),
        None,
    )
    check(event, f"缺少 {role} 交接记录")
    check(manifest(folder, role) == event[role], f"{role} 交付文件已变化，请恢复原件")


def verify_evidence(s, relative):
    folder = s.dir / relative
    for role in ("planner", "executor", "review"):
        verify(s, folder, role)


def adopt_review(s):
    """Append a writing-only review, never synthesize a publish or deliver event."""
    info = status(s)
    check(info.get("phase") == "finished" and info.get("result") == "empirical"
          and info.get("stage") == "paper", "仅接管已按 empirical 结题的 paper 协作课题")
    check(not s.db.execute("SELECT 1 FROM jobs WHERE state='started'").fetchone(),
          "仍有未结算任务，请先核实")
    current = readiness.require(s, "empirical")
    check(current["benchmark"] == info["benchmark"], "结题对标已变化")
    verify_evidence(s, info["folder"])
    number = info["round"] + 1
    folder = f"rounds/round_{number:03d}"
    s.log("collab", action="adopt", phase="review", round=number, folder=folder,
          evidence_folder=info["folder"], source_seq=info["seq"], stage="paper",
          benchmark=info["benchmark"])
    return info


def collect(s, seq):
    from .probe import audit

    jobs = []
    for row in s.db.execute(
        "SELECT body FROM ledger WHERE kind='reserve' AND seq>?", (seq,)
    ):
        jid = json.loads(row["body"])["job"]
        job = s.job(jid)
        entry = {k: job[k] for k in ("id", "kind", "state")}
        if job["kind"] == "runs" and job["state"] == "ok":
            audit(s, jid)
            meta = json.loads(job["data"])
            if meta.get("stage") == "paper":
                entry["case"] = meta["case"]
        jobs.append(entry)
    return jobs


def publish(s, args):
    stage = args.stage or "pilot"
    if args.pilot_reason is not None:
        check(
            stage == "pilot" and args.pilot_reason.strip(), "仅探索可暂缓对标，请给出理由"
        )
        return dict(stage=stage, pilot_reason=args.pilot_reason)
    plan = benchmarks.active(s)
    event = dict(stage=stage, benchmark=plan["id"])
    if stage == "paper":
        form = plan["form"]
        cases = args.case or list(form["cases"])
        check(len(cases) == len(set(cases)), "重复发布场景")
        for key in cases:
            check(key in form["cases"], f"未登记场景 {key}")
            asset = form["cases"][key]["asset"]
            check(form["assets"][asset]["access"] == "verified", f"{key} 资源尚未核实")
        event["cases"] = cases
    return event


def transition(s, args):
    s.db.execute("BEGIN IMMEDIATE")
    info = status(s)
    op, number = args.step, args.round
    allowed, phase = STEPS[op]
    check(info.get("phase", "off") in allowed, "当前阶段不能进行该交接，请查看 status")
    check(args.outcome is None or op == "deliver", "只有 deliver 可指定 outcome")
    check(
        not (args.stage or args.pilot_reason) or op == "publish",
        "仅 publish 可指定实验阶段或例外原因",
    )
    check(
        not args.case or (op == "publish" and args.stage == "paper"),
        "仅 paper 发布可指定场景",
    )
    check(not args.result or op == "finish", "仅 finish 可指定结题层次")
    if op == "start":
        check(number > info.get("round", 0), "请使用新的正整数轮次")
        check(
            "phase" in info or not (s.dir / "STATUS.md").exists(),
            "已有 STATUS.md，请先保留原件并改名",
        )
    else:
        check(number == info["round"], "轮次不符，请查看 status")
    base = s.dir / "rounds" / f"round_{number:03d}"
    check(not base.parent.is_symlink() and not base.is_symlink(), "无效轮次目录")
    event = dict(
        action=op, phase=phase, round=number, folder=base.relative_to(s.dir).as_posix()
    )
    if op == "publish":
        event["planner"] = manifest(base, "planner")
        event.update(publish(s, args))
    if op in ("take", "deliver", "finish"):
        event.update(
            stage=info.get("stage"),
            benchmark=info.get("benchmark"),
            cases=info.get("cases", []),
        )
    if info.get("evidence_folder") and op in ("next", "finish"):
        verify_evidence(s, info["evidence_folder"])
        if op == "finish":
            event["evidence_folder"] = info["evidence_folder"]
    elif op in ("take", "deliver", "next", "finish") and info["phase"] != "planning":
        verify(s, base, "planner")
    if op == "deliver":
        event["jobs"] = collect(s, info["seq"])
        event["outcome"] = args.outcome or "complete"
        if event["outcome"] == "complete":
            check(
                all(j["state"] != "started" for j in event["jobs"]),
                "本轮有未结算任务，核实中断后请用 partial 或 blocked 如实交付",
            )
            missing = set(info["cases"]) - {job.get("case") for job in event["jobs"]}
            check(
                not missing,
                "本轮缺少正式运行，请补齐或按实交付 partial / blocked · "
                + ", ".join(sorted(missing)),
            )
        event["executor"] = manifest(base, "executor")
    if op in ("next", "finish"):
        if info["phase"] == "review" and not info.get("evidence_folder"):
            verify(s, base, "executor")
        event["review"] = manifest(base, "review")
        check(
            s.db.execute(
                "SELECT 1 FROM ledger WHERE kind='decision' AND seq>?", (info["seq"],)
            ).fetchone(),
            "请先用 decide 登记本轮研究决策",
        )
        if info.get("benchmark") and args.result not in ("stopped", "resource"):
            review_seq = benchmarks.latest(s, "readiness")[0]
            check(
                review_seq > max(info["seq"], benchmarks.latest(s, "benchmark")[0])
                and benchmarks.latest(s, "decision")[0] > review_seq
                and readiness.status(s)["state"]
                not in ("待重新复评", "待重新对标", "证据异常"),
                "请由 Gemini 按本轮结果更新 readiness 后登记 decide，保留未解决缺口",
            )
    if op == "finish":
        check(args.result, "请用 --result 说明结题层次，提前结束可用 stopped 或 resource")
        if args.result in ("empirical", "submission"):
            check(info.get("outcome") not in ("partial", "blocked"), "本轮未完整交付")
        state = readiness.require(s, args.result)
        if args.result == "submission":
            paper_team.check_submission(s, info)
            check(
                s.events("decision")[-1]["choice"] == "投稿准备", "请先登记 decide 投稿准备"
            )
        event.update(result=args.result, readiness=state)
    if op == "next":
        event["previous"] = event["folder"]
        base = base.with_name(f"round_{number + 1:03d}")
        event.update(round=number + 1, folder=base.relative_to(s.dir).as_posix())
    if phase == "planning":
        path = s.dir / "paper"
        check(
            not path.is_symlink() and (not path.exists() or path.is_dir()), "无效目录 paper"
        )
        prepare(base)
        if op == "start":
            for key, heading in {
                "research_context": "研究背景、约束与输入位置",
                "research_questions": "核心研究问题",
                "contributions": "已证与候选贡献",
                "decisions": "历史决策",
                "failures": "失败记录与停止条件",
            }.items():
                path = s.dir / (key + ".md")
                if not path.exists() and not path.is_symlink():
                    write(path, "# " + heading + "\n")
            (s.dir / "paper").mkdir(exist_ok=True)
    s.log("collab", **event)
    return status(s)


def snapshot(s, state):
    info = state["workflow"]
    if "phase" not in info:
        return
    root = info["folder"]
    evidence = info.get("evidence_folder", root)
    lines = [
        f"# {s.dir.name} · 第 {info['round']} 轮",
        "",
        f"模式 {info['mode']} · 阶段 {info['phase']} · 当前负责方 **{info['owner']}**",
        "",
        info["next"],
        "",
        f"本轮目录 `{root}/`",
        f"剩余本地运行 {state['remaining']['runs']} 次，外部调用 {state['remaining']['calls']} 次。单次上限 {state['timeout']} 秒。",
        "",
        "本页由账本生成。以实时 status 为准。",
    ]
    lines += [
        "",
        f"实验阶段 {info.get('stage') or '待定'} · 对标 {info.get('benchmark') or '待核对'}",
    ]
    if info.get("cases"):
        lines += ["", "本轮正式场景　" + "、".join(info["cases"])]
    if info.get("result"):
        lines += ["", "结题层次　" + readiness.RESULTS[info["result"]]]
    lines += ["", *readiness.lines(state["readiness"])]
    if info["mode"] == "collaborative":
        lines += story_lines(s.dir, info)
        if (s.dir / "onboarding").is_dir():
            lines += ["", "首次接手请按编号读 [交接资料](onboarding/)。"]
        if (s.dir / "research_context.md").is_file():
            lines += ["", "[研究上下文](research_context.md)"]
        lines += [
            "",
            f"[任务单]({evidence}/planner/task.md) · [执行报告]({evidence}/executor/execution_report.md) · [复现]({evidence}/executor/reproduce.md) · [决定]({root}/review/research_decision.md)",
            "",
            "## 最近交接",
            "",
        ]
        for e in s.events("collab")[-6:]:
            lines.append(f"- {e['folder']} · {e['action']} {e.get('outcome', '')}".rstrip())
            if "previous" in e:
                lines.append(f"  - [上轮复评]({e['previous']}/review/research_decision.md)")
            for job in e.get("jobs", []):
                lines.append(f"  - {job['id']} · {job['kind']} · {job['state']}")
    write(s.dir / "STATUS.md", "\n".join(lines) + "\n")
