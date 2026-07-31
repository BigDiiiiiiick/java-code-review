"""
误报过滤 — 加载和管理误报规则

规则文件位置: rules/false-positive-patterns.json

支持两种过滤模式:
    1. patterns: glob 模式匹配（file_glob + issue_id）
    2. suppressed: 精确 file + line + issue_id 匹配
"""

import os
import json
import fnmatch


def get_default_rules_path():
    """获取默认规则文件路径"""
    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    # 从 jcr/ 向上找到项目根目录下的 rules/
    for _ in range(2):
        pkg_dir = os.path.dirname(pkg_dir)
    return os.path.join(pkg_dir, 'rules', 'false-positive-patterns.json')


def load_rules(rules_path=None):
    """加载误报过滤规则

    Args:
        rules_path: 规则文件路径，为 None 时使用默认路径

    Returns:
        dict: {'patterns': [...], 'suppressed': [...]}
    """
    if rules_path is None:
        rules_path = get_default_rules_path()

    if not os.path.exists(rules_path):
        return {'patterns': [], 'suppressed': []}

    try:
        with open(rules_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data
    except Exception:
        return {'patterns': [], 'suppressed': []}


def is_false_positive(issue, fp_rules):
    """检查问题是否匹配误报规则

    Args:
        issue: {'file': 'path/to/Foo.java', 'line': N, 'issue_id': 'return_null'}
        fp_rules: load_rules() 返回的规则字典

    Returns:
        (is_fp: bool, reason: str)
    """
    # 检查精确抑制规则
    for sup in fp_rules.get('suppressed', []):
        if (issue.get('file', '').endswith(sup.get('file', '')) and
                sup.get('line') == issue.get('line', 0) and
                sup.get('issue_id') == issue.get('issue_id', '')):
            return True, sup.get('reason', '已标记为误报')

    # 检查模式规则
    for pat in fp_rules.get('patterns', []):
        file_glob = pat.get('file_glob', '')
        if file_glob and not fnmatch.fnmatch(issue.get('file', ''), file_glob):
            continue

        if pat.get('issue_id') and pat.get('issue_id') != issue.get('issue_id', ''):
            continue

        return True, pat.get('reason', '匹配误报规则')

    return False, None


def filter_issues(issues, fp_rules, verbose=False):
    """过滤问题列表中的误报

    Args:
        issues: 问题列表
        fp_rules: 规则字典
        verbose: 是否打印过滤统计

    Returns:
        list: 过滤后的问题列表
    """
    filtered = []
    fp_count = 0
    for iss in issues:
        is_fp, _reason = is_false_positive(iss, fp_rules)
        if is_fp:
            fp_count += 1
        else:
            filtered.append(iss)

    if fp_count > 0 and verbose:
        print(f'🔇 已过滤 {fp_count} 个误报')

    return filtered


def suppress_issue(rules_path, file_path, line, issue_id, reason):
    """添加一条精确抑制规则

    Args:
        rules_path: 规则文件路径
        file_path: 文件路径（可使用相对于项目根目录的路径）
        line: 行号
        issue_id: 问题类型 ID
        reason: 抑制原因
    """
    rules = load_rules(rules_path)

    rules['suppressed'].append({
        'file': file_path,
        'line': line,
        'issue_id': issue_id,
        'reason': reason,
    })

    os.makedirs(os.path.dirname(rules_path), exist_ok=True)
    with open(rules_path, 'w', encoding='utf-8') as f:
        json.dump(rules, f, ensure_ascii=False, indent=2)


def add_pattern(rules_path, file_glob, issue_id, reason):
    """添加一条模式规则

    Args:
        rules_path: 规则文件路径
        file_glob: 文件匹配 glob（如 '**/dto/**'）
        issue_id: 问题类型 ID（可选，不指定则匹配所有）
        reason: 添加原因
    """
    rules = load_rules(rules_path)

    rules['patterns'].append({
        'file_glob': file_glob,
        'issue_id': issue_id,
        'reason': reason,
    })

    os.makedirs(os.path.dirname(rules_path), exist_ok=True)
    with open(rules_path, 'w', encoding='utf-8') as f:
        json.dump(rules, f, ensure_ascii=False, indent=2)
