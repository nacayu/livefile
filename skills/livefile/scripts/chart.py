"""Convert local chart data to a self-contained Livefile Markdown fence."""

import argparse
import csv
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import data_charts


def number(text):
    try:
        value = Decimal(text)
        if not value.is_finite() or value.copy_abs() > 10**12 or (value and not float(value)):
            raise ValueError
        return int(value) if value == int(value) else float(value)
    except (InvalidOperation, ValueError, OverflowError) as exc:
        raise ValueError('需要可表示的有限数值，绝对值不能超过 1e12') from exc


def from_csv(args):
    if not args.type or not args.title:
        raise ValueError('CSV 需要 --type 和 --title')
    labels, groups = {}, {}
    with args.input.open(encoding='utf-8-sig', newline='') as stream:
        rows = csv.reader(stream, strict=True)
        header = next(rows, [])
        basic = ['label', 'series', 'value']
        if header not in (basic, basic + ['low', 'high']):
            raise ValueError('表头须为 label,series,value 或 label,series,value,low,high')
        for row in rows:
            if len(row) != len(header):
                raise ValueError(f'第 {rows.line_num} 行列数与表头不一致')
            label, name, *values = (v.strip() for v in row)
            labels[label] = None
            group = groups.setdefault(name, {})
            if label in group:
                raise ValueError(f'第 {rows.line_num} 行重复提供同一标签和系列')
            if len(labels) > 100 or len(groups) > 4:
                raise ValueError('最多 100 个标签、4 个系列')
            try:
                group[label] = [number(v) for v in values]
            except ValueError as exc:
                raise ValueError(f'第 {rows.line_num} 行数据有误。{exc}') from exc
    spec = {k: v for k, v in vars(args).items()
            if k in ('type', 'title', 'unit', 'link', 'baseline') and v is not None}
    spec.update(labels=list(labels), series=[])
    for name, group in groups.items():
        if group.keys() != labels.keys():
            raise ValueError(f'系列 {name} 缺少部分标签的数据')
        columns = zip(*(group[label] for label in labels))
        spec['series'].append({'name': name, **dict(zip(['values', 'low', 'high'], columns))})
    return spec


def render(args):
    suffix = args.input.suffix.lower()
    if suffix == '.csv':
        spec = from_csv(args)
    elif suffix == '.json':
        if any(v is not None for v in (args.type, args.title, args.unit, args.link, args.baseline)):
            raise ValueError('JSON 已包含完整定义，不能用 CSV 参数覆盖')
        spec = data_charts.parse(args.input.read_text(encoding='utf-8-sig'))
    else:
        raise ValueError('输入须为 .json 或 .csv 文件')
    source = json.dumps(spec, ensure_ascii=False, separators=(',', ':'))
    data_charts.parse(source)
    fence = '```lf-chart\n' + source + '\n```\n'
    if args.output is None:
        sys.stdout.write(fence)
    else:
        if args.output.suffix.lower() != '.md':
            raise ValueError('--output 必须是新的 .md 文件')
        with args.output.open('x', encoding='utf-8') as stream:
            stream.write(fence)


def check(path):
    import rich_markdown

    # Use exactly the reader's fence rules, including nested literal examples.
    results = []

    def validate(source, *args, **kwargs):
        try:
            data_charts.parse(source)
            results.append(None)
        except ValueError as exc:
            results.append(str(exc))
        return '<div></div>'

    rich_markdown.render(path.read_text(encoding='utf-8-sig'), chart_format=validate)
    if not results:
        raise ValueError('未找到 lf-chart 图表')
    if any(results):
        raise ValueError('\n'.join(f'第 {i} 张图。{err}' for i, err in enumerate(results, 1) if err))
    print(f'已检查 {len(results)} 张 lf-chart 图表，格式正确。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    convert = commands.add_parser('render', help='从完整 JSON 或长表 CSV 生成 Markdown 代码块')
    convert.add_argument('input', type=Path)
    convert.add_argument('--type', choices=['bar', 'line'])
    convert.add_argument('--title')
    convert.add_argument('--unit')
    convert.add_argument('--baseline', type=number)
    convert.add_argument('--link', help='同文档目标 ID，不含 #')
    convert.add_argument('--output', type=Path, help='新 .md 文件，默认输出到 stdout')
    commands.add_parser('check', help='检查文档内所有 lf-chart 块').add_argument('input', type=Path)
    args = parser.parse_args()
    try:
        if args.command == 'render':
            render(args)
        else:
            check(args.input)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
