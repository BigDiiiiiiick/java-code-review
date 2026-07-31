"""
文本报告器 — 生成终端友好的可读报告
"""

from collections import defaultdict


def summarize(issues):
    """汇总统计（同 json_reporter.summarize）"""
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


def generate_text_report(issues, stats):
    """生成文本版报告（供终端查看）

    Args:
        issues: 问题列表
        stats: 统计信息

    Returns:
        str: 格式化的文本报告
    """
    if not issues:
        return '✅ 未发现机械性问题'

    summary = summarize(issues)
    lines = []
    lines.append('=' * 70)
    lines.append('  📋 代码评审预检查报告（脚本自动扫描）')
    lines.append('=' * 70)
    lines.append(f'  扫描文件: {stats["checked_files"]} 个')
    lines.append(f'  发现问题: {stats["total_issues"]} 个')
    lines.append(f'    🔴 Critical: {summary["critical"]}')
    lines.append(f'    🟠 Major:    {summary["major"]}')
    lines.append(f'    🟡 Minor:    {summary["minor"]}')
    lines.append(f'    🔵 Suggest:  {summary["suggestion"]}')
    lines.append('')

    # 按严重程度分组输出
    for sev, icon in [('critical', '🔴'), ('major', '🟠'), ('minor', '🟡'), ('suggestion', '🔵')]:
        sev_issues = [x for x in issues if x['severity'] == sev]
        if sev_issues:
            lines.append(f'  {icon} {sev.upper()} ({len(sev_issues)} 个):')
            for iss in sev_issues[:20]:
                source = f' [{iss.get("source", "")}]' if iss.get('source') else ''
                lines.append(
                    f'     [{iss["dimension"]}]{source} {iss["file"]}:{iss["line"]}'
                    f' — {iss["title"]}'
                )
                if iss.get('detail'):
                    lines.append(f'         {iss["detail"][:120]}')
            if len(sev_issues) > 20:
                lines.append(f'     ... 还有 {len(sev_issues) - 20} 个')

    lines.append('=' * 70)
    return '\n'.join(lines)


def generate_summary_json(issues, stats):
    """生成简化的 JSON 摘要（供 CI 流水线使用）

    Returns:
        str: JSON 字符串
    """
    import json
    summary = summarize(issues)
    return json.dumps({
        'stats': stats,
        'summary': summary,
        'critical_count': len([i for i in issues if i['severity'] == 'critical']),
        'major_count': len([i for i in issues if i['severity'] == 'major']),
        'hard_blocks': [
            {
                'file': i['file'],
                'line': i['line'],
                'dimension': i['dimension'],
                'title': i['title'],
            }
            for i in issues if i['severity'] == 'critical'
        ],
    }, ensure_ascii=False, indent=2)
