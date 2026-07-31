"""
检查器分发 — 根据文件类型路由到对应的检查器
"""

import os
from pathlib import Path
from .java import JavaChecker
from .xml_mapper import XmlMapperChecker
from .html import HtmlChecker
from .js import JsChecker


# 文件扩展名 → 检查器映射
CHECKER_MAP = {
    '.java': JavaChecker,
    '.xml': XmlMapperChecker,
    '.html': HtmlChecker,
    '.js': JsChecker,
}


def is_mapper_xml(filepath):
    """判断 XML 文件是否为 MyBatis Mapper XML

    通过检查文件开头是否包含 <mapper namespace= 来判断。
    非 Mapper 的 XML 文件（如 pom.xml、logback.xml）将跳过检查。
    """
    if not filepath.endswith('.xml'):
        return False
    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            first_1000 = f.read(1000)
            return '<mapper' in first_1000 and 'namespace=' in first_1000
    except Exception:
        return False


def get_checker(filepath):
    """根据文件路径获取对应的检查器类

    Args:
        filepath: 文件路径

    Returns:
        Checker class 或 None（跳过该文件）
    """
    ext = Path(filepath).suffix.lower()
    if ext == '.xml' and not is_mapper_xml(filepath):
        return None  # 跳过非 Mapper XML
    return CHECKER_MAP.get(ext)


def analyze_file(filepath, changed_lines=None):
    """分析单个文件，返回问题列表

    Args:
        filepath: 文件路径
        changed_lines: 可选，变更行号集合（set[int]），用于行级过滤

    Returns:
        list[dict]: 问题列表
    """
    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
            lines = content.split('\n')
    except Exception as e:
        return [{
            'file': filepath, 'line': 0,
            'dimension': 0, 'severity': 'error',
            'title': '文件读取失败',
            'description': str(e),
            'detail': '',
            'issue_id': 'file_read_error',
        }]

    checker_cls = get_checker(filepath)
    if checker_cls is None:
        return []

    checker = checker_cls(filepath, lines, content, changed_lines=changed_lines)
    return checker.check()


def analyze_files(filepaths, parallel=True, show_progress=True, changed_lines_map=None):
    """批量分析文件

    Args:
        filepaths: 文件路径列表
        parallel: 是否启用并行处理（文件数 > 10 时自动启用）
        show_progress: 是否显示进度
        changed_lines_map: 可选，{filepath: set[int]} 映射，用于行级过滤

    Returns:
        (all_issues: list, stats: dict)
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    # 过滤有效文件
    valid_files = []
    skipped = 0
    for fp in filepaths:
        if not os.path.isfile(fp):
            continue
        if get_checker(fp) is None:
            skipped += 1
            continue
        valid_files.append(fp)

    all_issues = []
    total = len(valid_files)
    stats = {
        'total_files': len(filepaths),
        'checked_files': total,
        'skipped_files': skipped,
        'total_issues': 0,
    }

    if total == 0:
        return all_issues, stats

    use_parallel = parallel and total > 10
    checked = 0

    if use_parallel:
        if show_progress:
            import sys as _sys
            _sys.stderr.write(f'\r🔍 并行扫描中... 0/{total}')
            _sys.stderr.flush()

        with ThreadPoolExecutor(max_workers=min(8, total)) as executor:
            future_map = {
                executor.submit(analyze_file, fp,
                    changed_lines_map.get(fp) if changed_lines_map else None): fp
                for fp in valid_files
            }
            for future in as_completed(future_map):
                checked += 1
                issues = future.result()
                all_issues.extend(issues)
                if show_progress and checked % 5 == 0:
                    import sys as _sys
                    _sys.stderr.write(f'\r🔍 并行扫描中... {checked}/{total}')
                    _sys.stderr.flush()

        if show_progress:
            import sys as _sys
            _sys.stderr.write(f'\r✅ 扫描完成: {checked}/{total} 个文件\n')
            _sys.stderr.flush()
    else:
        for fp in valid_files:
            checked += 1
            if show_progress and total > 5 and checked % 5 == 0:
                import sys as _sys
                _sys.stderr.write(f'\r🔍 扫描中... {checked}/{total}')
                _sys.stderr.flush()
            changed_ls = changed_lines_map.get(fp) if changed_lines_map else None
            issues = analyze_file(fp, changed_lines=changed_ls)
            all_issues.extend(issues)

        if show_progress and total > 5:
            import sys as _sys
            _sys.stderr.write(f'\r✅ 扫描完成: {checked}/{total} 个文件\n')
            _sys.stderr.flush()

    stats['total_issues'] = len(all_issues)
    return all_issues, stats
