#!/usr/bin/env python3
"""Render selected DB-GPT evidence and document excerpts on the Huashu timeline."""

import argparse
import json
import math
from pathlib import Path
import re
import tempfile

from analyze_input import atomic_text
from build_html import WEB, build, json_for_script, read_object

THEME = {"name": "paper", "accent": "#a3422d", "accent2": "#326751"}
STYLES = {"editorial": "纸本图解", "archive": "档案调查", "chalk": "黑板推导", "keynote": "发布会简报"}
ENTRANCES = {"archive": ("pageTurn", .52), "chalk": ("push", .42),
             "keynote": ("blurPush", .48), "editorial": ("slidePush", .44)}


def compact(value):
    return " ".join(str(value).split())


def label_source(source):
    return f"{source['file']} · {source['location']}"


def pool(stats, chart):
    if chart == "grouped":
        g = stats.get("requested_group")
        if not g or not g["series"]:
            return {}
        op = "合计" if g["operation"] == "sum" else "平均"
        return {g["dimension"]: ([row["label"] for row in g["series"]],
                                 [row["value"] for row in g["series"]], f"{g['metric']}分组{op}")}
    if chart == "trend":
        items = [stats["time_series"], *stats.get("time_series_multi", [])]
        return {
            item["name"]: (item["dates"], item["values"], "有记录的各期均值")
            for item in items if item["name"] and len(item["values"]) >= 2
        }
    if chart == "groups":
        return {
            item["dimension"]: (
                [person["name"] for person in item["leaders"]],
                [person["sum"] for person in item["leaders"]],
                f"{item['metric']}分组求和",
            )
            for item in stats["segment_breakdown"] if item["leaders"]
        }
    if chart == "categories":
        return {
            name: (item["labels"], item["values"], "记录数")
            for name, item in stats["categories"].items()
        }
    if chart == "distribution":
        return {
            name: (item["bins"], item["counts"], "区间记录数")
            for name, item in stats["distributions"].items()
        }
    raise ValueError(f"未知图表类型：{chart}。可用 grouped、trend、groups、categories、distribution")


def chart_spec(shot, source, duration):
    if source["kind"] != "table":
        raise ValueError(f"{source['id']} 没有 DB-GPT 数值证据")
    chart = shot["chart"]
    stocks = pool(source["analysis"]["stats"], chart)
    column = shot.get("column") or next(iter(stocks), None)
    if column not in stocks:
        raise ValueError(f"{source['id']} 的 {chart} 没有该字段；可选：{', '.join(stocks)}")
    labels, values, unit = stocks[column]
    limit = shot.get("limit", 8)
    if type(limit) is not int or not 2 <= limit <= 12:
        raise ValueError("每镜 limit 请使用 2–12 的整数")
    if chart == "trend":
        labels, values = labels[-limit:], values[-limit:]
    elif chart == "distribution":
        if "limit" in shot and limit < len(values):
            raise ValueError("分布图应保留所有区间，请移除 limit 或提高上限")
    else:
        labels, values = labels[:limit], values[:limit]
    if not values or any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
        raise ValueError(f"{source['id']} 的 {column} 没有可绘制的有限数值")
    title = compact(shot.get("title") or f"{column} · {unit}")
    kind = "line" if chart == "trend" else "bar"
    measurement = compact(shot.get("unit", ""))
    data = {
        "title": title, "unit": f"{unit}（{measurement}）" if measurement and not unit.startswith(measurement) else unit,
        "source": f"来源：{label_source(source)}",
        "chart": kind, "decimals": 0 if chart in ("categories", "distribution") else 2,
        "series": [{"label": str(label), "value": value} for label, value in zip(labels, values)],
    }
    if chart in ("grouped", "groups", "categories"):
        data["layout"] = "ranking"
    if all(float(value).is_integer() for value in values):
        data["decimals"] = 0
    step = min(1.4, duration * .42 / max(1, len(values) - 1))
    if kind == "line":
        cues = [{"at": .45, "kind": "line", "dur": round(duration * .52, 3)}]
    else:
        cues = [{"at": round(index * step, 3), "kind": "bar", "data": {"index": index}}
                for index in range(len(values))]
    return {"grammar": "t3_finance_chart", "theme": THEME, "duration": duration,
            "data": data, "cues": cues}


def text_spec(shot, source, duration):
    location = label_source(source)
    source_label = location if len(location) <= 23 else "…" + location[-22:]
    if "quote" in shot:
        quote = shot["quote"]
        if not isinstance(quote, str) or not 1 <= len(compact(quote)) <= 80:
            raise ValueError("摘句请使用 1–80 字的原文片段")
        quote = compact(quote)
        if quote not in compact(source.get("text", "")):
            raise ValueError(f"摘句与 {source['id']} 的原文不一致")
        cue = {
            "at": 0, "kind": "point", "text": compact(shot.get("title") or "关键摘录"), "sub": quote,
            "data": {"label": f"{source['id']} · {source_label}"},
        }
    else:
        if source["kind"] != "table":
            raise ValueError(f"{source['id']} 没有表格概况")
        overview = source["analysis"]["stats"]["overview"]
        cue = {
            "at": 0.7, "kind": "number",
            "text": f"数据规模 · {overview['cols']} 列",
            "data": {"value": overview["rows"], "suffix": " 行", "label": f"{source['id']} · {source_label}"},
        }
    return {"grammar": "y5_kinetic_type", "theme": THEME, "duration": duration, "cues": [cue]}


def excerpt(source):
    """Choose a complete, traceable sentence ahead of a heading or a clipped fragment."""
    sentences = re.split(r"(?<=[。！？；])\s*|(?<=[.!?;])\s+", compact(source["text"]))
    def score(sentence):
        return (8 <= len(sentence) <= 80, bool(re.search(r"\d|建议|需要|发现|结论|完成|增长|下降", sentence)),
                min(len(sentence), 60))
    best = max(filter(None, sentences), key=score, default="")
    return best[:80].rstrip(), score(best)


def suggest(evidence, max_shots=4):
    by_file = {}
    for source in evidence:
        by_file.setdefault(source["file"], []).append(source)
    choices = []
    for sources in by_file.values():
        primary, extra, quotes = [], [], []
        for source in sources:
            if source["kind"] == "table":
                stats = source["analysis"]["stats"]
                charts = [{"source": source["id"], "chart": chart}
                          for chart in ("grouped", "trend", "groups", "categories", "distribution") if pool(stats, chart)]
                primary.append(charts[0] if charts else {"source": source["id"], "overview": True})
                extra.extend(charts[1:])
            elif source.get("text"):
                quote, rank = excerpt(source)
                if quote:
                    quotes.append((rank, {"source": source["id"], "quote": quote}))
        quotes.sort(key=lambda pair: pair[0], reverse=True)
        ranked = [shot for _, shot in quotes]
        for shot in ranked:
            shot["duration"] = min(12, max(4, round(1.0 + len(shot["quote"]) / 7.5, 1)))
        choices.append(primary[:1] + ranked[:1] + primary[1:] + ranked[1:] + extra)
    shots = []
    for index in range(max(map(len, choices), default=0)):
        for queue in choices:
            if index < len(queue):
                shots.append(queue[index])
                if len(shots) == max_shots:
                    break
        if len(shots) == max_shots:
            break
    return {"title": "文件分析 · 分镜预览", "shots": shots}


def default_style(shots):
    if any(shot.get("beats") for shot in shots):
        return "chalk"
    has_chart = any("chart" in shot or "overview" in shot for shot in shots)
    has_quote = any("quote" in shot for shot in shots)
    if has_chart:
        return "archive" if has_quote else "keynote"
    return "chalk"


def scene_data(shot, source, spec):
    if "chart" in shot:
        return {**spec["data"], "kind": "chart"}
    cue = spec["cues"][0]
    where = f"{source['id']} · {label_source(source)}"
    if "quote" not in shot:
        return {
            "kind": "quote", "title": compact(shot.get("title") or "数据规模"),
            "text": f"{cue['data']['value']} 行 · {source['analysis']['stats']['overview']['cols']} 列",
            "source": where,
        }
    beats = shot.get("beats", [])
    if not isinstance(beats, list) or len(beats) > 4 or any(not isinstance(b, str) for b in beats):
        raise ValueError("beats 请填写最多 4 个原文短语")
    phrases = [compact(beat) for beat in beats]
    if any(not 1 <= len(phrase) <= 16 for phrase in phrases):
        raise ValueError("beats 每项请使用 1–16 个字的原文短语")
    tail = cue["sub"]
    for phrase in phrases:
        _, matched, tail = tail.partition(phrase)
        if not matched:
            raise ValueError("beats 须按顺序出现在该镜的原文摘句中")
    return {"kind": "quote", "title": cue["text"], "text": cue["sub"], "source": where, "beats": phrases}


def project_for(plan, sources, scratch, style_override=None):
    by_id = {source["id"]: source for source in sources}
    project = {
        "title": plan.get("title", "文件分析动画"), "width": plan.get("width", 1280),
        "height": plan.get("height", 720), "fps": plan.get("fps", 30), "shots": [],
    }
    if "background" in plan:
        project["background"] = plan["background"]
    shots = plan.get("shots")
    if not isinstance(shots, list) or not shots or any(not isinstance(shot, dict) for shot in shots):
        raise ValueError("需要至少一个引用证据的镜头")
    preferred = style_override or plan.get("style", "auto")
    main_style = default_style(shots) if preferred == "auto" else preferred
    styled = []
    previous_style = None
    for index, shot in enumerate(shots, start=1):
        source_id = shot.get("source")
        if not isinstance(source_id, str) or source_id not in by_id:
            raise ValueError(f"第 {index} 镜找不到证据 {source_id}")
        source = by_id[source_id]
        duration = shot.get("duration", 6)
        if type(duration) not in (int, float) or not math.isfinite(duration) or not 2 <= duration <= 12:
            raise ValueError(f"第 {index} 镜的时长请使用 2–12 秒")
        if sum(key in shot for key in ("chart", "quote", "overview")) != 1:
            raise ValueError(f"第 {index} 镜需要一个 chart、quote 或 overview")
        style = main_style if style_override not in (None, "auto") else shot.get("style", main_style)
        if not isinstance(style, str) or style not in STYLES:
            raise ValueError(f"风格 {style} 无效，可用：{', '.join(STYLES)}")
        spec = chart_spec(shot, source, duration) if "chart" in shot else text_spec(shot, source, duration)
        title = spec["data"]["title"] if "chart" in shot else (shot.get("title") or "文档摘录" if "quote" in shot else "数据规模")
        if style == "editorial":
            path = scratch / f"shot-{index}.json"
            path.write_text(json.dumps(spec, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            era = {"spec": path.name}
        else:
            scene = f"finding_{index}"
            data = scene_data(shot, source, spec)
            data["duration"] = duration
            styled.append(f"window.SCENES.{scene} = window.makeFindingScene({json_for_script(style)}, {json_for_script(data)});")
            era = {"scene": scene, "script": "findings.js", "duration": duration}
        era["chapter"] = f"{STYLES[style]} · {compact(title)}"
        if "background" in shot:
            era["background"] = shot["background"]
        if index > 1:
            previous = shots[index - 2]
            same_chart = "chart" in shot and "chart" in previous and shot["source"] == previous["source"]
            effect, length = ENTRANCES[style]
            default = None if same_chart and previous_style == style else {"type": effect, "dur": length, "punch": False}
            transition = shot.get("transition", plan.get("transition", default))
            if transition is not None:
                era["transition"] = transition
        previous_style = style
        project["shots"].append(era)
    if styled:
        runtime = (WEB / "finding_scenes.js").read_text(encoding="utf-8")
        (scratch / "findings.js").write_text(runtime + "\n" + "\n".join(styled), encoding="utf-8")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path, help="analyze_input.py 生成的 analysis.json")
    parser.add_argument("--plan", type=Path, help="指定要展示的证据和编排顺序")
    parser.add_argument("--save-plan", type=Path, help="将自动生成的可编辑分镜保存为 JSON")
    parser.add_argument("--max-shots", type=int, help="自动编排时最多生成几镜，默认 4")
    parser.add_argument("--style", choices=["auto", *STYLES], help="选择整片风格，覆盖逐镜设置")
    parser.add_argument("--background", help="统一替换背景，可填预设名或 #RRGGBB")
    parser.add_argument("--audio", type=Path, help="可选的本地音轨")
    parser.add_argument("--out", type=Path, required=True, help="自包含 HTML 文件")
    args = parser.parse_args()
    try:
        out = args.out.resolve()
        if out.suffix.lower() != ".html":
            raise ValueError("--out 请以 .html 结尾")
        evidence = read_object(args.analysis)
        sources = evidence.get("sources")
        if evidence.get("schema") != 1 or not isinstance(sources, list) or not sources:
            raise ValueError("需要含有成功证据的 analysis.json")
        if args.plan and (args.save_plan or args.max_shots is not None):
            raise ValueError("--save-plan 和 --max-shots 用于自动编排，与 --plan 分开使用")
        if args.max_shots is not None and args.max_shots < 1:
            raise ValueError("--max-shots 必须是正整数")
        if args.save_plan and (args.save_plan.suffix.lower() != ".json" or
                               args.save_plan.resolve() == args.analysis.resolve()):
            raise ValueError("--save-plan 请指定与分析文件不同的 .json 路径")
        plan = read_object(args.plan) if args.plan else suggest(sources, args.max_shots or 4)
        if args.save_plan:
            if args.style:
                plan["style"] = args.style
            if args.background:
                plan["background"] = args.background
        with tempfile.TemporaryDirectory() as folder:
            scratch = Path(folder)
            project = project_for(plan, sources, scratch, args.style)
            page, duration, warnings = build(
                project, scratch, None, args.audio, background_override=args.background,
                background_base=args.plan.resolve().parent if args.plan else None,
            )
            if args.save_plan:
                atomic_text(args.save_plan.resolve(), json.dumps(plan, ensure_ascii=False, indent=2))
            atomic_text(out, page)
        selected = {shot["source"] for shot in plan["shots"]}
        selected_files = {source["file"] for source in sources if source["id"] in selected}
        omitted = list(dict.fromkeys(source["file"] for source in sources if source["file"] not in selected_files))
        print(json.dumps({
            "html": str(out), "duration_s": duration, "shots": len(project["shots"]), "warnings": warnings,
            "sources": [shot["source"] for shot in plan["shots"]], "omitted_files": omitted,
            **({"plan": str(args.save_plan.resolve())} if args.save_plan else {}),
        }, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as error:
        parser.exit(1, f"构建失败：{error}\n")


if __name__ == "__main__":
    main()
