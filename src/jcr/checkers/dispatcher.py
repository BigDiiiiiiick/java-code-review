"""
检查器分发 — 根据文件类型路由到对应的检查器
"""

import os
import sys as _sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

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


def analyze_file(filepath, changed_lines=None, checker_cls=None):
    """分析单个文件，返回问题列表

    Args:
        filepath: 文件路径
        changed_lines: 可选，变更行号集合（set[int]），用于行级过滤
        checker_cls: 可选，预确定的检查器类。传入则跳过 get_checker()，
                     避免对 .xml 文件重复调用 is_mapper_xml()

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

    if checker_cls is None:
        checker_cls = get_checker(filepath)
    if checker_cls is None:
        return []

    checker = checker_cls(filepath, lines, content, changed_lines=changed_lines)
    return checker.check()


def _report_progress(checked, total, prefix='扫描中'):
    """刷新进度条到 stderr（原地覆盖）"""
    _sys.stderr.write(f'\r🔍 {prefix}... {checked}/{total}')
    _sys.stderr.flush()


def _report_done(checked, total):
    """输出完成行"""
    _sys.stderr.write(f'\r✅ 扫描完成: {checked}/{total} 个文件\n')
    _sys.stderr.flush()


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
    # 过滤有效文件 —— 同时记录对应的 checker_cls，避免 analyze_file
    # 内部对 .xml 文件再次调用 is_mapper_xml() 造成重复 I/O
    valid_entries = []  # [(filepath, checker_cls), ...]
    skipped = 0
    for fp in filepaths:
        if not os.path.isfile(fp):
            continue
        cls = get_checker(fp)
        if cls is None:
            skipped += 1
            continue
        valid_entries.append((fp, cls))

    all_issues = []
    total = len(valid_entries)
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
            _report_progress(0, total, '并行扫描中')

        with ThreadPoolExecutor(max_workers=min(8, total)) as executor:
            futures = [
                executor.submit(
                    analyze_file, fp,
                    changed_lines_map.get(fp) if changed_lines_map else None,
                    cls,
                )
                for fp, cls in valid_entries
            ]
            for future in as_completed(futures):
                checked += 1
                try:
                    issues = future.result()
                    all_issues.extend(issues)
                except Exception:
                    pass
                if show_progress and checked % 5 == 0:
                    _report_progress(checked, total, '并行扫描中')

        if show_progress:
            _report_done(checked, total)
    else:
        for fp, cls in valid_entries:
            checked += 1
            if show_progress and total > 5 and checked % 5 == 0:
                _report_progress(checked, total)
            changed_ls = changed_lines_map.get(fp) if changed_lines_map else None
            issues = analyze_file(fp, changed_lines=changed_ls, checker_cls=cls)
            all_issues.extend(issues)

        if show_progress and total > 5:
            _report_done(checked, total)

    stats['total_issues'] = len(all_issues)
    return all_issues, stats
