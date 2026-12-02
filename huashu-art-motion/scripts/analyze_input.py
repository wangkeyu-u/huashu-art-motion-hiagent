#!/usr/bin/env python3
"""Extract traceable evidence from local files and run DB-GPT on tabular data."""

import argparse
from collections import Counter
from functools import lru_cache
import codecs
from contextlib import redirect_stdout
import io
import json
import re
from pathlib import Path
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from analysis import tables

VENDOR = Path(__file__).resolve().parent / "analysis/vendor"
sys.path.insert(0, str(VENDOR))
pdf_library = VENDOR / "pypdf.zip"
if pdf_library.is_file():
    sys.path.insert(0, str(pdf_library))
sys.path.append(str(VENDOR / "excel-reader.zip"))
WORKBOOKS = {".xlsx", ".xlsm", ".xls"}
DELIMITED = {".csv", ".tsv"}
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
START = "###CHART_DATA_JSON_START###"
END = "###CHART_DATA_JSON_END###"


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        draft = Path(temp) / path.name
        draft.write_text(text, encoding="utf-8")
        draft.replace(path)


def dependency_state():
    statuses = {}
    for name in ("numpy", "pandas", "openpyxl", "xlrd", "pypdf"):
        try:
            module = __import__(name)
            statuses[name] = {"available": True, "version": module.__version__}
        except (ImportError, OSError, ValueError) as error:
            statuses[name] = {"available": False, "message": str(error)}
    return statuses


@lru_cache(maxsize=1)
def pandas_module():
    try:
        import numpy
        import pandas
        return pandas
    except (ImportError, OSError, ValueError):
        return None


def db_gpt(frame, name):
    pd = pandas_module()
    from analysis.dbgpt import analyze_csv

    frame.columns = [str(column) for column in frame]
    if not frame.columns.is_unique:
        raise ValueError("列名转成文本后有重名，请调整表头")
    if not len(frame) or not len(frame.columns) or frame.isna().all().all():
        raise ValueError("所选表中没有可分析的数据行，请检查表头行或工作表")
    nonfinite = [float("inf"), float("-inf")]
    invalid = int(frame.isin(nonfinite).sum().sum())
    if invalid:
        frame = frame.replace(nonfinite, float("nan"))
        if frame.isna().all().all():
            raise ValueError("表中只有空值或非有限数值")

    buf = io.StringIO()
    with redirect_stdout(buf):
        analyze_csv(name, frame=frame)
    raw = json.loads(buf.getvalue())["chunks"][0]["content"]
    before, marker, rest = raw.partition(f"\n{START}\n")
    encoded, close, _ = rest.partition(f"\n{END}")
    if not marker or not close:
        raise ValueError(raw.splitlines()[0] if raw else "DB-GPT 未返回分析结果")
    charts = json.loads(encoded, parse_constant=lambda _: None)
    summary = before.rsplit("==================================================", 1)[0].strip()
    summary = re.sub(r"(?<=[= ])nan(?=[%,，)\s]|$)", "未定义", summary)
    warnings = [f"{invalid} 个无穷值按缺失值统计"] if invalid else []
    return {"engine": "DB-GPT csv-data-analysis", "stats": charts, "summary": summary, "warnings": warnings}


def file_encoding(path, explicit):
    if explicit:
        codecs.lookup(explicit)
        return explicit
    with path.open("rb") as source:
        prefix = source.read(4)
    if prefix.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    return "utf-8-sig"


def text_file(path, encoding):
    try:
        return path.read_text(encoding=file_encoding(path, encoding))
    except UnicodeError as error:
        raise ValueError("文本解码失败，可用 --encoding 指定文件的实际编码") from error


def analyze_table(names, body, measures, options, file_name):
    pd = pandas_module()
    result = (tables.basic(names, body, measures) if pd is None
              else db_gpt(pd.DataFrame(body, columns=names), file_name))
    if options.group_by:
        group = tables.grouped_result(names, body, measures, options.group_by, options.metric, options.agg)
        result["stats"]["requested_group"] = group
        op = "合计" if options.agg == "sum" else "平均"
        ranked = "、".join(f"{row['label']} {row['value']}" for row in group["series"][:5])
        result["summary"] += (f"\n{options.metric} 按 {options.group_by} {op}（降序，前 5 组）：{ranked or '无有效记录'}。"
                              f"跳过字段缺失的 {group['excluded_rows']} 行。全部分组和样本量见 requested_group。")
    return result


def read_delimited(path, options):
    encoding = file_encoding(path, options.encoding)
    def read(codec):
        rows = tables.csv_rows(path, codec, options.delimiter, options.header_row or 1)
        return analyze_table(*tables.normalize(rows, options.header_row or 1), options, path.name)
    try:
        return read(encoding)
    except UnicodeError as error:
        if options.encoding or encoding != "utf-8-sig":
            raise ValueError("表格解码失败，请用 --encoding 指定实际编码") from error
        return read("gb18030")


def read_workbook(path, options):
    for name, rows in tables.workbook_rows(path, options.sheet):
        location = f"工作表「{name}」"
        try:
            if rows is None:
                raise ValueError("找不到指定工作表")
            header, rows = tables.workbook_header(rows, options.header_row)
            analysis = analyze_table(*tables.normalize(rows, header), options, path.name)
            if options.header_row is None and header > 1:
                analysis["warnings"].append(f"自动识别第 {header} 行表头，可用 --header-row 覆盖")
            yield {"kind": "table", "location": location, "sheet": name, "header_row": header, "analysis": analysis}
        except (ValueError, TypeError, IndexError, KeyError, OverflowError) as error:
            yield {"kind": "error", "location": location, "message": str(error)}


def paragraph_text(element):
    parts = []
    for node in element.iter():
        if node.tag == WORD_NS + "t" and node.text:
            parts.append(node.text)
        elif node.tag == WORD_NS + "tab":
            parts.append("\t")
        elif node.tag in (WORD_NS + "br", WORD_NS + "cr"):
            parts.append("\n")
    return "".join(parts).strip()


def word_table(element, index, path, options):
    location = f"表格 {index}"
    rows = [
        ["\n".join(filter(None, map(paragraph_text, cell.findall(WORD_NS + "p"))))
         for cell in row.findall(WORD_NS + "tc")]
        for row in element.findall(WORD_NS + "tr")
    ]
    if not any(any(row) for row in rows):
        return None
    text = "\n".join("\t".join(row) for row in rows)
    source = {"kind": "text", "location": location, "text": text, "rows": rows}
    merged = any(next(element.iter(WORD_NS + name), None) is not None for name in ("gridSpan", "vMerge"))
    header = [value.strip() for value in rows[0]]
    if merged or len(rows) <= 1 or any(len(row) != len(header) for row in rows):
        return source
    if not all(header) or len(header) != len(set(header)):
        return source
    try:
        names, body, measures = tables.normalize(rows, 1)
        if measures:
            analysis = analyze_table(names, body, measures, options, path.name)
            return {**source, "kind": "table", "analysis": analysis, "header_row": 1}
    except (ValueError, TypeError, ImportError, OverflowError) as error:
        source["warning"] = f"表格原文已提取，统计未生成：{error}"
    return source


def read_word(path, options):
    with ZipFile(path) as package:
        root = ElementTree.fromstring(package.read("word/document.xml"))
    body = root.find(WORD_NS + "body")
    if body is None:
        raise ValueError("找不到 DOCX 正文")
    paragraphs = tables = 0
    def blocks(container):
        for child in container:
            if child.tag in (WORD_NS + "p", WORD_NS + "tbl"):
                yield child
            elif child.tag in {WORD_NS + tag for tag in ("sdt", "sdtContent", "customXml", "ins")}:
                yield from blocks(child)

    for element in blocks(body):
        if element.tag == WORD_NS + "p":
            paragraphs += 1
            text = paragraph_text(element)
            if text:
                yield {"kind": "text", "location": f"正文段落 {paragraphs}", "text": text}
        elif element.tag == WORD_NS + "tbl":
            tables += 1
            source = word_table(element, tables, path, options)
            if source:
                if "warning" in source:
                    yield {"kind": "error", "location": source["location"], "message": source.pop("warning")}
                yield source


def unreadable_text(text):
    if re.search(r"[\x00-\x08\x0e-\x1f]", text):
        return True
    compact = "".join(text.split())
    placeholders = sum(compact.count(char) for char in ("·", "•", "�", "□"))
    return (compact.count("�") >= 3 or
            placeholders >= 5 and placeholders > len(compact) / 2 and not any(c.isalpha() for c in compact))


def read_pdf(path):
    from pypdf import PdfReader
    with path.open("rb") as stream:
        reader = PdfReader(stream, strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("PDF 已加密，请上传可读取的版本")
        for index, page in enumerate(reader.pages, start=1):
            location = f"第 {index} 页"
            try:
                content = (page.extract_text() or "").strip()
            except Exception as error:
                yield {"kind": "error", "location": location, "message": f"该页提取失败：{error}"}
                continue
            if unreadable_text(content):
                yield {"kind": "error", "location": location, "message": "文本层含无法可靠解码的字符或占位符，请使用本地 OCR 或提供转写。"}
            elif content:
                yield {"kind": "text", "location": location, "page": index, "text": content}
            else:
                yield {"kind": "error", "location": location, "message": "没有可提取的文本层。扫描页需要 OCR 或已有转写。"}


def sources_from(path, options):
    suffix = path.suffix.lower()
    if suffix in WORKBOOKS:
        yield from read_workbook(path, options)
    elif suffix in DELIMITED:
        yield {"kind": "table", "location": "数据表", "header_row": options.header_row or 1,
               "analysis": read_delimited(path, options)}
    elif suffix == ".docx":
        yield from read_word(path, options)
    elif suffix == ".pdf":
        yield from read_pdf(path)
    elif suffix in {".txt", ".md"}:
        for index, paragraph in enumerate(text_file(path, options.encoding).split("\n\n"), 1):
            if paragraph.strip():
                yield {"kind": "text", "location": f"第 {index} 段", "text": paragraph.strip()}
    else:
        raise ValueError("支持 XLSX、XLSM、XLS、CSV、TSV、PDF、DOCX、TXT、MD。旧版 DOC 请另存为 DOCX。")


def analyze(paths, options):
    evidence = {"schema": 1, "sources": [], "errors": []}
    counts = Counter(path.name for path in paths)
    for index, path in enumerate(paths, start=1):
        name = path.name if counts[path.name] == 1 else f"{path.name}（附件 {index}）"
        before = len(evidence["sources"]) + len(evidence["errors"])
        try:
            for source in sources_from(path, options):
                source["file"] = name
                if source["kind"] == "error":
                    evidence["errors"].append(source)
                else:
                    source["id"] = f"S{len(evidence['sources']) + 1}"
                    evidence["sources"].append(source)
            if len(evidence["sources"]) + len(evidence["errors"]) == before:
                raise ValueError("文件中没有可分析的内容")
        except (OSError, ValueError, TypeError, ImportError, OverflowError, LookupError, BadZipFile, ElementTree.ParseError) as error:
            evidence["errors"].append({"file": name, "location": "文件", "message": str(error)})
        except Exception as error:
            # PDF parser errors can also come from malformed pages or container structures.
            evidence["errors"].append({"file": name, "location": "文件", "message": f"{type(error).__name__}: {error}"})
    return evidence


def synopsis(evidence):
    lines = ["# 文件分析证据", ""]
    if evidence["errors"]:
        lines += [f"已提取 {len(evidence['sources'])} 项，有 {len(evidence['errors'])} 项未能提取，详见文末。", ""]
    for source in evidence["sources"]:
        lines.extend([f"## {source['id']} · {source['file']} · {source['location']}", ""])
        if source["kind"] == "table":
            analysis = source["analysis"]
            lines.extend(analysis["warnings"])
            lines.extend([analysis["summary"], ""])
        else:
            text = " ".join(source["text"].split())
            if len(text) > 200:
                text = text[:200].rstrip() + "…（全文见证据 JSON）"
            lines.extend([text, ""])
            if "warning" in source:
                lines.extend([source["warning"], ""])
    if evidence["errors"]:
        lines.extend(["## 未提取的内容", ""])
        lines.extend(f"- {item['file']} · {item['location']} · {item['message']}" for item in evidence["errors"])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--out-dir", type=Path, help="保存 analysis.json 和 analysis.md")
    parser.add_argument("--sheet", action="append", help="可重复指定工作表，默认逐张分析")
    parser.add_argument("--header-row", type=int, help="从 1 开始；Excel 默认识别标题后的表头")
    parser.add_argument("--encoding", help="CSV/TSV/TXT/MD 的实际文本编码")
    parser.add_argument("--delimiter", help="CSV/TSV 分隔字符，默认自动识别逗号、分号、制表符或竖线")
    parser.add_argument("--group-by", help="需要汇总的分组列名")
    parser.add_argument("--metric", help="需要求和或平均的数值列名")
    parser.add_argument("--agg", choices=("sum", "mean"), help="指定分组统计口径，默认 sum")
    parser.add_argument("--check", action="store_true", help="检查本机的离线文件分析能力")
    args = parser.parse_args()
    if args.check:
        print(json.dumps({"python": sys.version.split()[0], "packages": dependency_state()}, ensure_ascii=False, indent=2))
        return 0
    if not args.files or not args.out_dir:
        parser.error("需要至少一个输入文件和 --out-dir")
    if (args.header_row is not None and args.header_row < 1) or (args.delimiter is not None and len(args.delimiter) != 1):
        parser.error("--header-row 必须为正整数，--delimiter 必须是一个字符")

    if bool(args.group_by) != bool(args.metric) or (args.agg and not args.metric):
        parser.error("--group-by 和 --metric 必须配对，--agg 用于该组指标")
    args.agg = args.agg or "sum"
    evidence = analyze(args.files, args)
    json_path, md_path = (args.out_dir.resolve() / f"analysis.{ext}" for ext in ("json", "md"))
    atomic_text(json_path, json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False))
    atomic_text(md_path, synopsis(evidence))
    print(json.dumps({
        "evidence": str(json_path), "summary": str(md_path),
        "status": ("failed" if not evidence["sources"] else "partial" if evidence["errors"] else "ok"),
        "engines": sorted({s["analysis"]["engine"] for s in evidence["sources"] if s["kind"] == "table"}),
        "tables": sum(item["kind"] == "table" for item in evidence["sources"]),
        "text_blocks": sum(item["kind"] == "text" for item in evidence["sources"]),
        "errors": evidence["errors"],
    }, ensure_ascii=False))
    return 0 if evidence["sources"] else 1


if __name__ == "__main__":
    sys.exit(main())
