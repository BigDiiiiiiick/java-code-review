"""
JSON 报告器 — 输出 LLM 友好的结构化 JSON
"""

import os
import json
from collections import defaultdict


def output_json(issues, stats, filepath=None, call_graph=None):
    """输出 LLM 友好的 JSON 格式

    Args:
        issues: 问题列表
        stats: 统计信息
        filepath: 输出文件路径（可选，不指定则返回 JSON 字符串）
        call_graph: 调用图数据（可选），包含 method_defs/callees/callers

    Returns:
        str: JSON 字符串
    """
    summary = summarize(issues)

    # 按维度分组，便于 LLM 快速定位
    by_dimension = defaultdict(list)
    for iss in issues:
        by_dimension[iss['dimension']].append({
            'file': iss['file'],
            'line': iss['line'],
            'severity': iss['severity'],
            'title': iss['title'],
            'detail': iss.get('detail', ''),
            'issue_id': iss.get('issue_id', ''),
            'source': iss.get('source', 'regex'),
        })

    output = {
        'tool': 'java-code-review',
        'version': '1.0',
        'stats': stats,
        'summary': summary,
        'hard_blocks': [iss for iss in issues if iss['severity'] == 'critical'],
        'issues_by_dimension': {str(k): v for k, v in sorted(by_dimension.items())},
        'all_issues': issues,
        'call_graph': call_graph if call_graph is not None else {
            'method_defs': {}, 'callees': {}, 'callers': {},
        },
    }

    json_str = json.dumps(output, ensure_ascii=False, indent=2)

    if filepath:
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(json_str)
        print(f'✅ JSON 报告已输出到: {filepath}')

    return json_str


def summarize(issues):
    """汇总统计

    Args:
        issues: 问题列表

    Returns:
        dict: 统计信息
    """
    summary = {
        'critical': 0,
        'major': 0,
        'minor': 0,
        'suggestion': 0,
        'by_dimension': defaultdict(int),
        'by_file': defaultdict(int),
    }
    for issue in issues:
        summary[issue['severity']] += 1
        summary['by_dimension'][issue['dimension']] += 1
        summary['by_file'][issue['file']] += 1

    summary['by_dimension'] = dict(summary['by_dimension'])
    summary['by_file'] = dict(summary['by_file'])
    return summary
