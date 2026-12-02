"""Shared offline table parsing and basic statistics when DB-GPT is unavailable."""

import csv
from collections import Counter, defaultdict
from itertools import chain, islice
import math
import re

NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
IDENTIFIER = re.compile(r"(?:编号|编码|单号|货号|手机号|邮编|邮政编码|身份证号|(?:^|[^a-z])(?:id|sku|code|zip)(?:$|[^a-z]))", re.I)


def csv_rows(path, encoding, delimiter, header_row):
    with path.open(encoding=encoding, newline="") as stream:
        if not delimiter:
            sample = stream.read(65536)
            stream.seek(0)
            lines = sample.splitlines(keepends=True)[header_row - 1:header_row + 16]
            try:
                delimiter = csv.Sniffer().sniff("".join(lines), delimiters=",;\t|").delimiter
            except csv.Error:
                delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        try:
            yield from csv.reader(stream, delimiter=delimiter, strict=True)
        except csv.Error as error:
            raise ValueError(f"分隔表解析失败：{error}") from error


def workbook_header(rows, explicit):
    if explicit is not None:
        return explicit, rows
    rows = iter(rows)
    preview = list(islice(rows, 20))
    occupied = [(i, [v for v in row if v not in (None, "")])
                for i, row in enumerate(preview, 1) if any(v not in (None, "") for v in row)]
    first = occupied[0][0] if occupied else 1
    if len(occupied) >= 3 and len(occupied[0][1]) == 1:
        for (index, cells), (_, following) in zip(occupied[1:], occupied[2:]):
            if (len(cells) >= 2 and len(following) >= 2 and len(set(cells)) == len(cells)
                    and all(isinstance(v, str) and v.strip() for v in cells)):
                first = index
                break
            if len(cells) > 1:
                break
    return first, chain(preview, rows)


def normalize(rows, header_row):
    rows = iter(rows)
    header = list(next(islice(rows, header_row - 1, None), []))
    while header and header[-1] in (None, ""):
        header.pop()
    if not header:
        raise ValueError("表头为空，请检查 --header-row")
    names = [str(value).strip() if value not in (None, "") else f"Unnamed: {i}" for i, value in enumerate(header)]
    if len(set(names)) != len(names):
        raise ValueError("表头有重名，请为每列指定唯一名称")
    body = []
    for i, row in enumerate(rows, header_row + 1):
        if not any(cell not in ("", None) for cell in row):
            continue
        if any(cell not in ("", None) for cell in row[len(names):]):
            raise ValueError(f"第 {i} 行的字段超过表头宽度，请核对分隔符或表头")
        values = [None if cell == "" else cell for cell in row[:len(names)]]
        body.append(values + [None] * (len(names) - len(values)))
    if not body:
        raise ValueError("所选表中没有可分析的数据行")
    measures = []
    for index, name in enumerate(names):
        data = [row[index] for row in body if row[index] is not None]
        if not data:
            continue
        if name.endswith(("Id", "ID")) or IDENTIFIER.search(name) or any(isinstance(v, str) and re.fullmatch(r"[+-]?0\d+", v.strip()) for v in data):
            for row in body:
                if row[index] is not None:
                    row[index] = str(row[index])
            continue
        if all(type(v) in (float, int) or isinstance(v, str) and NUMBER.fullmatch(v.strip()) for v in data):
            measures.append(index)
            for row in body:
                value = row[index]
                if isinstance(value, str):
                    row[index] = int(value) if re.fullmatch(r"[+-]?\d+", value.strip()) else float(value)
                if row[index] is not None and not math.isfinite(row[index]):
                    raise ValueError(f"列「{name}」的数值超出范围")
    return names, body, measures


def grouped_result(names, body, measures, dimension, metric, operation):
    if dimension not in names or metric not in names:
        raise ValueError(f"找不到指定的分组字段或指标「{dimension} / {metric}」，可用：{', '.join(names)}")
    group, value = names.index(dimension), names.index(metric)
    if value not in measures or group == value:
        raise ValueError("请选择一个分组字段和另一个数值指标；请核对列中是否混有单位或文字")
    buckets = defaultdict(list)
    excluded = 0
    for row in body:
        if row[group] is None or row[value] is None:
            excluded += 1
        else:
            buckets[str(row[group])].append(row[value])
    result = []
    for label, values in buckets.items():
        total = sum(values) if all(type(v) is int for v in values) else math.fsum(values)
        aggregate = total if operation == "sum" else total / len(values)
        result.append({"label": label, "value": aggregate, "count": len(values)})
    result.sort(key=lambda item: (-item["value"], item["label"]))
    return {"dimension": dimension, "metric": metric, "operation": operation,
            "excluded_rows": excluded, "series": result}


def basic(names, body, measures):
    missing = sum(row.count(None) for row in body)
    overview = {"rows": len(body), "cols": len(names), "missing_cells": missing,
                "duplicate_rows": len(body) - len({tuple(row) for row in body})}
    metrics, categories, groups = {}, {}, []
    for col in measures:
        values = [row[col] for row in body if row[col] is not None]
        total = sum(values) if all(type(v) is int for v in values) else math.fsum(values)
        metrics[names[col]] = {"count": len(values), "sum": total, "mean": total / len(values),
                               "min": min(values), "max": max(values)}
    for i, name in enumerate(names):
        if i in measures:
            continue
        counts = Counter(str(row[i]) for row in body if row[i] is not None)
        if not counts or len(counts) > 50:
            continue
        top = counts.most_common(10)
        categories[name] = {"labels": [key for key, _ in top], "values": [n for _, n in top]}
        if not measures or IDENTIFIER.search(name):
            continue
        col = measures[0]
        by_group = defaultdict(list)
        for row in body:
            if row[i] is not None and row[col] is not None:
                by_group[str(row[i])].append(row[col])
        leaders = [{"name": key, "sum": sum(vals), "count": len(vals)} for key, vals in by_group.items()]
        if leaders:
            groups.append({"dimension": name, "metric": names[col],
                           "leaders": sorted(leaders, key=lambda item: -item["sum"])[:5]})
    stats = {"overview": overview, "metrics": metrics, "categories": categories, "segment_breakdown": groups,
             "distributions": {}, "time_series": {"name": "", "dates": [], "values": []}}
    lines = [f"{len(body)} 行 × {len(names)} 列，缺失 {missing} 格，重复 {overview['duplicate_rows']} 行。"]
    lines += [f"{name}：有效 {m['count']} 项，合计 {m['sum']}，最小 {m['min']}，最大 {m['max']}。"
              for name, m in metrics.items()]
    return {"engine": "offline-basic", "stats": stats, "summary": "\n".join(lines),
            "warnings": ["当前环境缺少可用的 NumPy/pandas，使用基础统计；相关性、异常检测和时间趋势需 DB-GPT。"]}


def workbook_rows(path, selected):
    if path.suffix.lower() == ".xls":
        import xlrd
        book = xlrd.open_workbook(str(path), on_demand=True)

        def rows(sheet):
            for index in range(sheet.nrows):
                yield [xlrd.xldate_as_datetime(cell.value, book.datemode) if cell.ctype == xlrd.XL_CELL_DATE
                       else bool(cell.value) if cell.ctype == xlrd.XL_CELL_BOOLEAN
                       else None if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR)
                       else cell.value for cell in sheet.row(index)]
        try:
            for name in dict.fromkeys(selected or book.sheet_names()):
                yield name, rows(book.sheet_by_name(name)) if name in book.sheet_names() else None
        finally:
            book.release_resources()
    else:
        from openpyxl import load_workbook
        book = load_workbook(path, data_only=True, read_only=True, keep_links=False)
        try:
            sheets = {sheet.title: sheet for sheet in book.worksheets}
            for name in dict.fromkeys(selected or sheets):
                if name not in sheets:
                    yield name, None
                    continue
                # Read the actual XML rows even when an exporter wrote an incorrect dimension.
                sheet = sheets[name]
                sheet.reset_dimensions()
                def values(worksheet):
                    for row in worksheet.rows:
                        result = []
                        for cell in row:
                            v = cell.value
                            if type(v) is int and re.fullmatch(r"0{2,}", cell.number_format or ""):
                                v = str(v).zfill(len(cell.number_format))
                            result.append(None if cell.data_type == "e" else v)
                        yield result
                yield name, values(sheet)
        finally:
            book.close()
