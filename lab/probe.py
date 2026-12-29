"""Run a reviewed Python probe on matched tasks, then recheck the evidence from disk."""

import html
import json
import os
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

from . import benchmarks, readiness, routes, scope, tradeoff
from .core import check, digest, encode, number, records, required, slug, write


def validate(p):
    required(p, "id card script data metric guard scope baseline change stop")
    slug(p["id"])
    check(
        type(p.get("require_same_output", False)) is bool, "require_same_output 应为布尔值"
    )
    full = p.get("require_full_answer", False)
    admissible = p.get("require_admissible", False)
    check(
        type(admissible) is bool and not (admissible and p.get("require_same_output")),
        "require_admissible 须为布尔值，与 require_same_output 互斥",
    )
    check(
        type(full) is bool and (not full or p.get("require_same_output") is True),
        "require_full_answer 须为布尔值，启用时需要 require_same_output",
    )
    if "answer_count" in p:
        check(
            p.get("require_same_output") is True
            and type(p["answer_count"]) is int
            and p["answer_count"] > 0,
            "answer_count 需要启用 require_same_output 并指定正整数",
        )
    if "factorial" in p:
        tradeoff.validate(p["factorial"])
    check(p.get("direction") in ("max", "min"), "direction 应为 max 或 min")
    for k in ("max_extra", "min_gain"):
        number(p.get(k))
    if "max_item_cost" in p:
        check(number(p["max_item_cost"]) >= 0, "max_item_cost 不可为负")
    check(p["min_gain"] >= 0, "min_gain 不可为负")
    check(type(p.get("seed")) is int, "需要整数 seed")


def index(rows):
    result = {}
    for row in rows:
        required(row, "id")
        name = row["id"]
        check(name not in result, f"重复实验单位 {name}")
        result[name] = row
    check(len(result) >= 2, "至少需要两个独立实验单位")
    return result


def compare_answers(paired, expected=None, full=False):
    changes = 0
    total = 0
    base_errors = candidate_errors = 0
    fields = ["base_answer", "candidate_answer"]
    if full:
        fields.append("full_answer")
    for task, row in paired.items():
        answers = []
        for key in fields:
            check(key in row, f"{task} 缺少 {key}")
            value = row[key]
            seq = value if isinstance(value, list) else [value]
            check(
                seq and all(x is None or isinstance(x, str) for x in seq),
                f"{task} 的 {key} 需为字符串、null 或相应的非空数组",
            )
            answers.append(seq)
        a, b = answers[:2]
        check(
            all(
                isinstance(row[k], list) == isinstance(row["base_answer"], list)
                for k in fields
            )
            and all(len(seq) == len(a) for seq in answers),
            f"{task} 配对答案结构不一致",
        )
        check(
            expected is None or len(a) == expected,
            f"{task} 应输出 {expected} 对答案，实得 {len(a)} 对",
        )
        changes += sum(x != y for x, y in zip(a, b))
        if full:
            base_errors += sum(x != ref for x, ref in zip(a, answers[2]))
            candidate_errors += sum(y != ref for y, ref in zip(b, answers[2]))
        total += len(a)
    result = {"compared": total, "changed": changes}
    if full:
        result.update(base_errors=base_errors, candidate_errors=candidate_errors)
    return result


def check_admissible(paired):
    """One decision per task, with possibly several valid alternatives."""
    base_errors = candidate_errors = changes = 0
    for task, row in paired.items():
        required(row, "base_answer candidate_answer")
        allowed = row.get("allowed_answers")
        check(
            isinstance(allowed, list)
            and allowed
            and all(isinstance(x, str) and x.strip() for x in allowed)
            and len(set(allowed)) == len(allowed),
            f"{task} 需要非空且不重复的字符串列表 allowed_answers",
        )
        base_errors += row["base_answer"] not in allowed
        candidate_errors += row["candidate_answer"] not in allowed
        changes += row["base_answer"] != row["candidate_answer"]
    return dict(
        compared=len(paired),
        changed=changes,
        base_errors=base_errors,
        candidate_errors=candidate_errors,
    )


def summarize(p, inputs, outputs):
    source, paired = index(inputs), index(outputs)
    check(source.keys() == paired.keys(), "输入和输出的任务集合不一致，不能排除失败任务")
    values = {}
    for k in ("base", "candidate", "cost_base", "cost_candidate"):
        values[k] = [number(paired[i].get(k)) for i in sorted(source)]
    a, b, c, d = values.values()
    check(min(c + d) >= 0, "代价不能为负")
    sign = 1 if p["direction"] == "max" else -1
    delta = [sign * (y - x) for x, y in zip(a, b)]
    mean = statistics.fmean
    gain, extra = mean(delta), mean(d) - mean(c)
    rng = random.Random(p["seed"])
    boot = sorted(mean(rng.choices(delta, k=len(delta))) for _ in range(1000))
    low, high = boot[24], boot[974]
    if extra > p["max_extra"]:
        verdict = "超过代价上限"
    elif high < p["min_gain"]:
        verdict = "未达到预设增益"
    elif low > p["min_gain"]:
        verdict = "值得独立复验"
    else:
        verdict = "证据不足"
    summary = dict(
        n=len(delta),
        base=mean(a),
        candidate=mean(b),
        gain=gain,
        interval=[low, high],
        extra=extra,
        cost_base=mean(c),
        cost_candidate=mean(d),
        verdict=verdict,
        wins=sum(v > 0 for v in delta),
        ties=delta.count(0),
        losses=sum(v < 0 for v in delta),
    )
    if p.get("require_same_output"):
        counts = compare_answers(
            paired, p.get("answer_count"), p.get("require_full_answer")
        )
        summary["answers"] = counts
        if counts.get("base_errors") or counts.get("candidate_errors"):
            summary["verdict"] = "与完整回放不一致"
        elif counts["changed"]:
            summary["verdict"] = "逐项输出不一致"
    if p.get("require_admissible"):
        counts = check_admissible(paired)
        summary["admissible"] = counts
        if counts["base_errors"] or counts["candidate_errors"]:
            summary["verdict"] = "决策超出允许集合"
    if "max_item_cost" in p:
        cap = p["max_item_cost"]
        violations = sum(cost > cap for cost in d)
        summary["item_cost"] = dict(limit=cap, maximum=max(d), violations=violations)
        if violations and summary["verdict"] == "值得独立复验":
            summary["verdict"] = "候选逐项代价超限"
    if "factorial" in p:
        comparison = tradeoff.compare(p, outputs, summary)
        summary["four_way"] = comparison
        if comparison["issues"] and summary["verdict"] == "值得独立复验":
            summary["verdict"] = "四组对照未通过"
    return summary


def plot(p, s):
    labels = [
        ("Baseline", s["base"], "#536783"),
        ("Candidate", s["candidate"], "#007c72"),
    ]
    left = min(0, s["base"], s["candidate"])
    span = max(0, s["base"], s["candidate"]) - left or 1

    def x(v):
        return 145 + 365 * (v - left) / span

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="660" height="205" viewBox="0 0 660 205">',
        '<rect width="100%" height="100%" rx="12" fill="#f4f7fb"/>',
        '<g font-family="sans-serif" fill="#152c43">',
        f'<text x="22" y="32" font-size="17">{html.escape(p["metric"][:40])} · n = {s["n"]}</text>',
    ]
    for y, (label, v, color) in zip([60, 112], labels):
        parts.append(
            f'<text x="22" y="{y + 20}">{label}</text>'
            f'<rect x="{min(x(0), x(v))}" y="{y}" width="{abs(x(v) - x(0))}" height="28" rx="3" fill="{color}"/>'
            f'<text x="530" y="{y + 20}">{v:.5g}</text>'
        )
    parts.append(
        f'<text x="22" y="180">Gain {s["gain"]:+.5g}    ·    Paired 95% CI [{s["interval"][0]:.5g}, {s["interval"][1]:.5g}]</text></g></svg>'
    )
    return "\n".join(parts)


def hashes(folder):
    return {
        name: digest((folder / name).read_bytes())
        for name in ("protocol.json", "probe.py", "input.jsonl", "pairs.jsonl")
    }


def compute(folder):
    return summarize(
        json.loads((folder / "protocol.json").read_text(encoding="utf8")),
        records(folder / "input.jsonl"),
        records(folder / "pairs.jsonl"),
    )


def run(study, path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    p = json.loads(raw)
    validate(p)
    jid = slug(p["id"])
    card = next((x for x in study.events("card") if x["id"] == p["card"]), None)
    check(card, "需先提交所引用的研究卡")
    if "parent" in p:
        audit(study, p["parent"])
    data = records(path.parent / p["data"])
    index(data)
    payload = "".join(encode(row) + "\n" for row in data).encode()
    script = (path.parent / p["script"]).read_bytes()
    meta = dict(
        protocol=digest(raw),
        script=digest(script),
        input=digest(payload),
        python=sys.version.split()[0],
        timeout=study.config["seconds"],
    )
    folder = study.dir / "runs" / jid
    check(not folder.exists(), "已有同名实验目录，请检查旧记录")
    with study.db:
        meta.update(benchmarks.bind(study, p, len(data)))
        route = routes.for_run(study, p["baseline"], card)
        check(meta.get("route", route) == route, "论文级实验须绑定场景预登记路径")
        meta["route"] = route
    study.reserve(jid, "runs", meta)
    try:
        folder.mkdir()
        (folder / "protocol.json").write_bytes(raw)
        (folder / "probe.py").write_bytes(script)
        (folder / "input.jsonl").write_bytes(payload)
        env = {
            "PATH": os.defpath,
            "PYTHONIOENCODING": "utf-8",
            "AR_SEED": str(p["seed"]),
        }
        with (
            (folder / "pairs.jsonl").open("wb") as out,
            (folder / "stderr.log").open("wb") as err,
        ):
            start = time.monotonic()
            result = subprocess.run(
                [sys.executable, "-I", "probe.py", "input.jsonl"],
                cwd=folder,
                check=False,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                timeout=meta["timeout"],
            )
        meta["elapsed_seconds"] = time.monotonic() - start
        check(result.returncode == 0, f"执行失败，详见 {folder}/stderr.log")
        h = hashes(folder)
        check(
            [h[k] for k in ("protocol.json", "probe.py", "input.jsonl")]
            == [meta[k] for k in ("protocol", "script", "input")],
            "运行期间协议、代码或输入被修改",
        )
        summary = compute(folder)
        meta.update(hashes=h, summary=summary)
        write(folder / "summary.json", encode(summary) + "\n")
        write(folder / "comparison.svg", plot(p, summary))
        study.finish(jid, "ok", meta)
        return summary
    except Exception as exc:
        study.finish(jid, "failed", dict(meta, error=str(exc)))
        raise


def verify(study, jid):
    """Verify the frozen files without bootstrapping again on every status read."""
    job = study.job(slug(jid))
    check(job and job["state"] == "ok" and job["kind"] == "runs", "引用的实验未成功完成")
    folder = study.dir / "runs" / jid
    check(not folder.parent.is_symlink() and not folder.is_symlink()
          and all(not (folder / name).is_symlink() for name in
          ('protocol.json', 'probe.py', 'input.jsonl', 'pairs.jsonl', 'summary.json', 'comparison.svg')),
          f'{jid} 运行快照不能是链接')
    meta = json.loads(job["data"])
    check(hashes(folder) == meta["hashes"], f"{jid} 文件已改变，停止引用")
    summary = meta["summary"]
    check(
        summary == json.loads((folder / "summary.json").read_text(encoding="utf8")),
        f"{jid} 摘要已改变",
    )
    p = json.loads((folder / "protocol.json").read_bytes())
    check(
        plot(p, summary) == (folder / "comparison.svg").read_text(encoding="utf8"),
        "图表已改变",
    )
    return p, summary


def audit(study, jid):
    protocol, summary = verify(study, jid)
    check(summary == compute(study.dir / "runs" / jid), f"{jid} 重算不一致")
    return protocol, summary


def report_material(study, state):
    """Render the report and retain its audited measurements without writing files."""
    audited = {}
    lines = [
        "# " + study.config["topic"],
        "",
        "自动生成的证据清单，解释和论文正文另存。",
        "",
        *readiness.lines(state["readiness"]),
        *scope.lines(state["scope"]),
    ]
    plans = {x["id"]: x for x in study.events("route")}
    if plans:
        lines += ["## 基线与路径选择（选路时记录）", ""]
        for plan in plans.values():
            lines += routes.lines(plan)
    for c in study.events("card"):
        paper = study.db.execute(
            "SELECT * FROM papers WHERE id=?", (c["paper"],)
        ).fetchone()
        lines += [
            f"## 假设 · {c['id']}",
            "",
            c["question"],
            "",
            f"- 来源　{paper['id']} · {paper['url']} · {c['location']} · {c['depth']}",
            "- 可借操作　" + c["mechanism"],
            "- 成立条件　" + c["assumption"],
            "- 失效边界　" + c["failure"],
            "- 迁移设想　" + c["adaptation"],
            "- 验证计划　" + c["test"],
            "- 竞争解释　" + c["rival"],
            "- 放弃条件　" + c["stop"],
            "",
        ]
        for ref in c.get("references", []):
            source = study.db.execute(
                "SELECT * FROM papers WHERE id=?", (ref["paper"],)
            ).fetchone()
            lines += [
                f"- {ref['role']}　{source['id']} · {source['url']} · {ref['location']}"
            ]
        lines += [""]
    lines += ["## 实验与反例", ""]
    completed = 0
    for job in state["jobs"]:
        if job["kind"] != "runs":
            continue
        jid = job["id"]
        if job["state"] != "ok":
            lines += [f"- {jid} · {job['state']} · 无有效测量", ""]
            continue
        p, s = audit(study, jid)
        meta = json.loads(study.job(jid)["data"])
        check(p['id'] == jid, f'{jid} 运行编号与协议不一致')
        audited[jid] = (p, s, meta)
        selected = meta.get("route", "旧版未记录")
        completed += 1
        lo, hi = s["interval"]
        lines += [f"### {jid} · {p['card']} · {s['verdict']}", ""]
        stage = meta.get("stage", "旧版未分级")
        if "case" in meta:
            stage += f" · {meta['case']} · {meta['benchmark']}"
        lines += [f"阶段 {stage}", ""]
        if "elapsed_seconds" in meta:
            lines += [
                f"脚本墙钟时间 {meta['elapsed_seconds']:.4g} 秒（含启动与输入输出）。",
                "",
            ]
        lines += [
            f"路径记录 {selected}。{p['scope']}",
            "",
            f"{p['baseline']} → {p['change']}。主指标 {p['metric']}（{p['direction']}）。",
            "",
            "|配对数|基线|候选|方向校正增益|95% 配对自助区间|胜 / 平 / 负|",
            "|---:|---:|---:|---:|---:|---:|",
            f"|{s['n']}|{s['base']:.6g}|{s['candidate']:.6g}|{s['gain']:+.6g}|[{lo:.6g}, {hi:.6g}]|{s['wins']} / {s['ties']} / {s['losses']}|",
            "",
            f"{p['guard']} 均值变化 {s['extra']:+.6g}，上限 {p['max_extra']}。最低目标增益 {p['min_gain']}。",
            "",
            f"![均值比较](runs/{jid}/comparison.svg)",
            "",
            f"[协议](runs/{jid}/protocol.json) · [配对明细](runs/{jid}/pairs.jsonl) · [实现](runs/{jid}/probe.py)",
            "",
        ]
        if "item_cost" in s:
            item = s["item_cost"]
            lines += [
                f"候选逐项代价上限 {item['limit']}，最大值 {item['maximum']}，"
                f"超限 {item['violations']} / {s['n']}。",
                "",
            ]
        if "answers" in s:
            counts = s["answers"]
            lines += [
                f"逐项输出核验　{counts['compared']} 对答案中有 {counts['changed']} 对不同。",
                "",
            ]
            if "base_errors" in counts:
                lines += [
                    f"与完整回放核对　基线有 {counts['base_errors']} 项不同，候选有 {counts['candidate_errors']} 项不同。",
                    "",
                ]
        if "admissible" in s:
            counts = s["admissible"]
            lines += [
                f"允许集合核验　{counts['compared']} 项中有 {counts['changed']} 项选择不同。"
                f"基线越界 {counts['base_errors']} 项，候选越界 {counts['candidate_errors']} 项。",
                "",
            ]
        if "four_way" in s:
            lines.extend(tradeoff.lines(p, s["four_way"]))
    if not completed:
        lines += ["暂无可报告的实验数据。", ""]
    lines += [
        "按独立任务配对重采样 1000 次。区间只用于探索，不能据此证明机制或外推。",
        "",
        "## 研究者决策",
        "",
    ]
    for item in study.events("decision"):
        suffix = f"（{item['run']}）" if item.get("run") else ""
        lines += [
            f"- **{item['choice']}**{suffix}　{item['reason']}。下一步，{item['next']}。"
        ]
    return "\n".join(lines) + "\n", audited


def report(study):
    text, _ = report_material(study, study.status())
    path = study.dir / "report.md"
    write(path, text)
    return str(path)
