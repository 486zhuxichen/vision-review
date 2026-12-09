"""Read paired evaluation runs and compute an equal-weight mean across seeds."""

import csv
import hashlib
import io
import json
import re
from statistics import fmean

METRICS = ("recall", "single_view_recall", "fpr")
COLUMNS = ("seed", "method", *METRICS)
MAX_BYTES = 1024 * 1024
MAX_ROWS = 10_000
MAX_METHODS = 12
METHOD_NAME = re.compile(r"[\w][\w .()+-]{0,79}")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def parse_row(fields: dict[str, str], line: int) -> dict:
    method = fields["method"]
    if not METHOD_NAME.fullmatch(method):
        raise ValueError(
            f"第 {line} 行的 method 应以文字、数字或下划线开头，最多 80 个字符，"
            "还可使用空格、点、括号、加号和减号。"
        )
    seed = fields["seed"]
    # JavaScript must be able to display the exact same integer in the review.
    if not re.fullmatch(r"[0-9]{1,16}", seed) or int(seed) > 2**53 - 1:
        raise ValueError(f"第 {line} 行的 seed 应为 0 到 9007199254740991 的整数。")
    row = {"seed": int(seed), "method": method}
    for name in METRICS:
        value = fields[name]
        if not NUMBER.fullmatch(value) or not 0 <= float(value) <= 1:
            raise ValueError(f"第 {line} 行的 {name} 应为 0 到 1 之间的数值，例如 0.85。")
        row[name] = float(value)
    return row


def read_runs(content: bytes) -> tuple[list[dict], list[dict]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("请将 CSV 文件另存为 UTF-8 编码后重试。") from exc

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows = []
    by_method = {}
    try:
        header = [field.strip() for field in next(reader, [])]
        if sorted(header) != sorted(COLUMNS):
            raise ValueError(f"CSV 表头应恰好包含这五列：{', '.join(COLUMNS)}。")
        for values in reader:
            if not values:
                continue
            if len(values) != len(header):
                raise ValueError(f"第 {reader.line_num} 行的列数与表头不一致。")
            if len(rows) >= MAX_ROWS:
                raise ValueError(f"一个文件最多可导入 {MAX_ROWS} 行评测数据。")
            fields = {name: value.strip() for name, value in zip(header, values)}
            row = parse_row(fields, reader.line_num)
            runs = by_method.setdefault(row["method"], {})
            if len(by_method) > MAX_METHODS:
                raise ValueError(f"一个文件最多可比较 {MAX_METHODS} 个方案。")
            if row["seed"] in runs:
                raise ValueError(f"第 {reader.line_num} 行的 method 和 seed 组合重复。")
            runs[row["seed"]] = row
            rows.append(row)
    except csv.Error as exc:
        raise ValueError(f"第 {reader.line_num} 行 CSV 格式有误，请检查分隔符和引号。") from exc

    if len(by_method) < 2:
        raise ValueError("请至少提供两个不同方案的评测数据。")
    seeds = next(iter(by_method.values())).keys()
    methods = []
    for method, runs in by_method.items():
        if runs.keys() != seeds:
            raise ValueError(f"方案「{method}」与首个方案的 seed 集合不一致，请补齐后再比较。")
        averages = {name: fmean(row[name] for row in runs.values()) for name in METRICS}
        methods.append({"method": method, **averages})
    return rows, methods


def dataset_id(rows: list[dict]) -> str:
    # The same runs may be exported in a different order, with a BOM or a new filename.
    ordered = sorted(rows, key=lambda row: (row["method"], row["seed"]))
    return hashlib.sha256(json.dumps(ordered, sort_keys=True).encode()).hexdigest()
