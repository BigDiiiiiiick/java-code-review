"""
代码质量趋势面板

纯文本输出，无外部依赖。从 tracker-db.json 读取数据。

用法:
    jcr dashboard                  # 显示最近状态
    jcr dashboard --full           # 完整趋势表
    jcr dashboard --issues         # 从 issues.json 快速查看
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime
from collections import defaultdict


def get_db_path():
    """获取追踪数据库路径"""
    return os.path.join(os.getcwd(), '.jcr-tracker-db.json')


def load_db():
    """加载追踪数据库"""
    db_path = get_db_path()
    if os.path.exists(db_path):
        try:
            with open(db_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return None


def _format_bar(value, max_val, width=20):
    """生成进度条"""
    if max_val == 0:
        return '░' * width
    ratio = min(1.0, value / max_val)
    filled = int(ratio * width)
    return '█' * filled + '░' * (width - filled)


_DIM_NAMES = {
    'D1': '规范', 'D2': '架构', 'D3': 'MyBatis', 'D4': '异常',
    'D5': '安全', 'D6': '实践', 'D7': '拼写', 'D8': '死代码',
    'D9': '逻辑', 'D10': '性能', 'D11': '线程',
}


def dashboard_from_tracker():
    """从 tracker DB 生成面板"""
    db = load_db()
    if not db or not db.get('scans'):
        return None

    scans = db['scans']
    issues = db.get('issues', {})

    lines = []
    lines.append('')
    lines.append('═' * 62)
    lines.append('  📊 代码质量趋势报告')
    lines.append('═' * 62)

    if len(scans) >= 2:
        first, last = scans[0], scans[-1]
        lines.append(f'  时间: {first["date"]} → {last["date"]}  |  扫描次数: {len(scans)}')
    else:
        lines.append(f'  时间: {scans[0]["date"]}  |  扫描次数: 1')

    lines.append('─' * 62)

    if len(scans) >= 2:
        first, last = scans[0], scans[-1]
        for sev, icon, label in [
            ('critical', '🔴', 'Critical  '),
            ('major', '🟠', 'Major     '),
            ('minor', '🟡', 'Minor     '),
            ('suggestion', '🔵', 'Suggestion'),
        ]:
            old_v, new_v = first[sev], last[sev]
            diff = new_v - old_v
            if diff < 0:
                arrow, tag = '↓', '✅'
            elif diff > 0:
                arrow, tag = '↑', '⚠️'
            else:
                arrow, tag = '→', ' —'

            pct = abs(diff) / max(old_v, 1) * 100
            lines.append(f'  {icon} {label}: {old_v:5d} → {new_v:5d} '
                         f'({arrow} {abs(diff):3d}, {pct:.0f}%)  {tag}')

        total_diff = last['total_issues'] - first['total_issues']
        lines.append(f'  📦 总计:     {first["total_issues"]:5d} → '
                     f'{last["total_issues"]:5d} ({"+" if total_diff >= 0 else ""}{total_diff})')

    open_issues = [i for i in issues.values() if i['status'] == 'open']
    fp_issues = [i for i in issues.values() if i['status'] == 'false_positive']

    lines.append('─' * 62)
    lines.append(f'  📌 当前: {len(open_issues)} 个开放问题 | '
                 f'{len(fp_issues)} 个已标记误报 | '
                 f'{len(issues)} 个历史记录')

    file_counts = defaultdict(int)
    for i in open_issues:
        file_counts[i['file']] += 1

    if file_counts:
        lines.append('─' * 62)
        lines.append('  🔍 问题最多的文件:')
        for f, c in sorted(file_counts.items(), key=lambda x: -x[1])[:5]:
            bar = _format_bar(c, max(file_counts.values()), 12)
            lines.append(f'     {c:4d}  {bar}  {f}')

    dim_counts = defaultdict(int)
    for i in open_issues:
        dim_counts[f'D{i["dimension"]}'] += 1

    if dim_counts:
        lines.append('─' * 62)
        lines.append('  📐 维度分布:')
        max_d = max(dim_counts.values())
        for d, c in sorted(dim_counts.items(), key=lambda x: -x[1]):
            name = _DIM_NAMES.get(d, '')
            bar = _format_bar(c, max_d, 15)
            lines.append(f'     {d} [{name:6s}] {c:4d}  {bar}')

    if len(scans) >= 2:
        lines.append('─' * 62)
        lines.append('  📈 历史趋势:')
        lines.append(f'     {"日期":<12s} {"总":>5s} {"🔴":>5s} {"🟠":>5s} {"🟡":>5s} {"🔵":>5s}  {"趋势":>6s}')
        for s in scans[-10:]:
            idx = scans.index(s)
            prev = scans[idx - 1] if idx > 0 else s
            trend = '—'
            if s['total_issues'] < prev['total_issues']:
                trend = '↓' + str(prev['total_issues'] - s['total_issues'])
            elif s['total_issues'] > prev['total_issues']:
                trend = '↑' + str(s['total_issues'] - prev['total_issues'])
            lines.append(f'     {s["date"]:<12s} {s["total_issues"]:5d} '
                         f'{s["critical"]:5d} {s["major"]:5d} '
                         f'{s["minor"]:5d} {s["suggestion"]:5d}  {trend:>6s}')

    lines.append('═' * 62)
    return '\n'.join(lines)


def dashboard_from_issues(issues, source_name='issues.json'):
    """从问题列表快速生成简版面板"""
    if not issues:
        print('⚠️  没有扫描数据。请先运行 jcr scan')
        return

    summary = {
        'total': len(issues),
        'critical': 0, 'major': 0, 'minor': 0, 'suggestion': 0,
        'by_dimension': defaultdict(int),
    }
    for i in issues:
        summary[i['severity']] += 1
        summary['by_dimension'][f'D{i["dimension"]}'] += 1

    print()
    print('═' * 62)
    print('  📋 最新扫描报告')
    print('═' * 62)
    print(f'  数据源: {source_name}  |  问题总数: {summary["total"]}')
    print('─' * 62)

    max_count = max(summary['by_dimension'].values()) if summary['by_dimension'] else 1
    for d, c in sorted(summary['by_dimension'].items(), key=lambda x: -x[1]):
        name = _DIM_NAMES.get(d, '')
        bar = _format_bar(c, max_count, 20)
        print(f'  [{name:6s}] {c:4d}  {bar}')

    print('─' * 62)
    print(f'  🔴 Critical:  {summary["critical"]:4d}')
    print(f'  🟠 Major:     {summary["major"]:4d}')
    print(f'  🟡 Minor:     {summary["minor"]:4d}')
    print(f'  🔵 Suggestion:{summary["suggestion"]:4d}')
    print('═' * 62)
