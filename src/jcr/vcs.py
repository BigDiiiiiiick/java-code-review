"""
VCS 集成 — Git / SVN 自动检测和变更文件获取
"""

import os
import subprocess
from pathlib import Path

from .checkers.dispatcher import CHECKER_MAP


def detect_vcs():
    """检测项目使用的版本控制系统

    当同时存在 .git 和 .svn 时，使用 _detect_best_vcs() 智能选择。

    Returns:
        'git'、'svn' 或 None
    """
    cwd = os.getcwd()

    has_git = os.path.isdir(os.path.join(cwd, '.git')) or os.path.isfile(os.path.join(cwd, '.git'))
    has_svn = os.path.isdir(os.path.join(cwd, '.svn'))

    # 两者都存在时，智能选择有实际变更的 VCS
    if has_git and has_svn:
        return _detect_best_vcs()

    if has_git:
        return 'git'

    if has_svn:
        return 'svn'

    try:
        result = subprocess.run(
            ['svn', 'info'], capture_output=True, text=True, cwd=cwd,
            timeout=5
        )
        if result.returncode == 0:
            return 'svn'
    except Exception:
        pass

    return None


def _detect_best_vcs():
    """当 .git 和 .svn 同时存在时，选择真正在使用的 VCS

    策略：分别尝试获取变更文件，返回有实际结果的那个。
    如果都有结果，优先 SVN（因为 .git 可能是工作流工具创建的）。
    """
    git_count = _count_git_changed()
    svn_count = _count_svn_changed()

    # 如果仅有 SVN 有变更，选 SVN
    if svn_count > 0 and git_count == 0:
        return 'svn'

    # 如果仅有 Git 有变更，选 Git
    if git_count > 0 and svn_count == 0:
        return 'git'

    # 都有变更或都没有变更：优先 SVN（.git 可能是工具自动创建的）
    if svn_count > 0:
        return 'svn'

    return 'svn'


def _count_git_changed():
    """快速统计 Git 变更文件数"""
    try:
        result = subprocess.run(
            ['git', 'diff', '--name-only', 'HEAD'],
            capture_output=True, text=True, cwd=os.getcwd(), timeout=10
        )
        return len([f for f in result.stdout.split('\n') if f.strip()])
    except Exception:
        return -1


def _count_svn_changed():
    """快速统计 SVN 变更文件数（含 unversioned 文件）"""
    try:
        result = subprocess.run(
            ['svn', 'status'],
            capture_output=True, text=True, cwd=os.getcwd(), timeout=10
        )
        if result.returncode != 0:
            return -1
        # 统计所有状态（包括 ? unversioned、M 修改、A 新增）
        count = 0
        for line in result.stdout.split('\n'):
            stripped = line.strip()
            if stripped and len(stripped) > 1:
                count += 1
        return count
    except Exception:
        return -1


def _filter_supported(files):
    """过滤受支持的文件类型"""
    return [f.strip() for f in files
            if f.strip() and Path(f.strip()).suffix.lower() in CHECKER_MAP]


def get_changed_files(base_ref=None, vcs_override=None):
    """获取 VCS 中变更的文件（自动适配 Git/SVN）

    Args:
        base_ref: Git 模式下的基准 ref，默认 HEAD（未提交的变更）
                  SVN 模式下为版本号字符串，如 'COMMITTED'、'1000'
                  为 None 时自动选择默认值
        vcs_override: 手动指定 VCS 类型（'git'、'svn'），为 None 时自动检测

    Returns:
        list[str]: 变更文件列表
    """
    vcs = vcs_override or detect_vcs()

    if vcs == 'git':
        return _get_git_changed(base_ref)
    elif vcs == 'svn':
        return _get_svn_changed(base_ref)
    else:
        return _get_svn_status_fallback()


def get_staged_files(vcs_override=None):
    """获取暂存区的变更文件（Git: --cached, SVN: 等同于本地修改）"""
    vcs = vcs_override or detect_vcs()

    if vcs == 'git':
        return _get_git_staged()
    elif vcs == 'svn':
        return _get_svn_status_fallback()
    else:
        return _get_svn_status_fallback()


def _get_git_changed(base_ref=None):
    """Git: 获取变更文件"""
    ref = base_ref or 'HEAD'
    try:
        result = subprocess.run(
            ['git', 'diff', '--name-only', ref],
            capture_output=True, text=True, cwd=os.getcwd(),
            timeout=30
        )
        return _filter_supported(result.stdout.split('\n'))
    except Exception:
        return []


def _get_git_staged():
    """Git: 获取暂存区文件"""
    try:
        result = subprocess.run(
            ['git', 'diff', '--cached', '--name-only'],
            capture_output=True, text=True, cwd=os.getcwd(),
            timeout=30
        )
        return _filter_supported(result.stdout.split('\n'))
    except Exception:
        return []


def _get_svn_changed(base_ref=None):
    """SVN: 获取变更文件

    优先使用 svn diff --summarize 获取已跟踪的变更文件。
    如果结果为空，回退到 svn status 获取所有变更（含 unversioned）。
    """
    files = []

    try:
        if base_ref:
            result = subprocess.run(
                ['svn', 'diff', '--summarize', '-r', f'{base_ref}:HEAD'],
                capture_output=True, text=True, cwd=os.getcwd(),
                timeout=30
            )
        else:
            result = subprocess.run(
                ['svn', 'diff', '--summarize'],
                capture_output=True, text=True, cwd=os.getcwd(),
                timeout=30
            )

        for line in result.stdout.split('\n'):
            if line.strip():
                parts = line.strip().split(None, 1)
                if len(parts) >= 2:
                    files.append(parts[1].strip())
    except Exception:
        pass

    # 如果 svn diff 没有结果，使用 svn status（包含 unversioned 文件）
    if not files:
        files = _get_svn_status_fallback(include_unversioned=True)

    return _filter_supported(files)


def get_changed_lines(filepath, base_ref=None, vcs_override=None, context=3):
    """获取指定文件在 VCS 中的变更行号集合

    解析 unified diff 输出，提取新增/修改行的行号，并扩展 context 上下文。
    用于行级 diff 过滤：checker 仅对变更行 ± context 范围内的行做行级检查。

    Args:
        filepath: 文件路径（相对于工作目录或绝对路径）
        base_ref: Git/SVN 基准 ref，默认 HEAD（Git）或本地修改（SVN）
        vcs_override: 手动指定 VCS 类型
        context: 变更行附近的上下文行数，默认 3

    Returns:
        set[int]: 变更行号集合（1-indexed），失败或文件未变更时返回 None
                  None 语义：回退到全量扫描
    """
    vcs = vcs_override or detect_vcs()
    if vcs is None:
        return None

    cwd = os.getcwd()
    try:
        if vcs == 'git':
            return _parse_git_diff_lines(filepath, base_ref, cwd, context)
        elif vcs == 'svn':
            return _parse_svn_diff_lines(filepath, base_ref, cwd, context)
    except Exception:
        pass

    return None


def _parse_hunk_line_ranges(hunk_header):
    """解析 unified diff hunk header: '@@ -old_start,old_count +new_start,new_count @@'

    Returns:
        (new_start: int, new_count: int) 或 None
    """
    import re
    m = re.search(r'@@\s+-\d+(?:,\d+)?\s+\+(\d+)(?:,(\d+))?\s+@@', hunk_header)
    if m:
        start = int(m.group(1))
        count = int(m.group(2)) if m.group(2) else 1
        return start, count
    return None


def _parse_git_diff_lines(filepath, base_ref, cwd, context):
    """Git: 解析 diff 输出获取变更行号"""
    ref = base_ref or 'HEAD'
    result = subprocess.run(
        ['git', 'diff', ref, '--', filepath],
        capture_output=True, text=True, cwd=cwd, timeout=30
    )
    return _parse_unified_diff(result.stdout, context)


def _parse_svn_diff_lines(filepath, base_ref, cwd, context):
    """SVN: 解析 diff 输出获取变更行号"""
    if base_ref:
        result = subprocess.run(
            ['svn', 'diff', '-r', f'{base_ref}:HEAD', '--', filepath],
            capture_output=True, text=True, cwd=cwd, timeout=30
        )
    else:
        result = subprocess.run(
            ['svn', 'diff', '--', filepath],
            capture_output=True, text=True, cwd=cwd, timeout=30
        )
    return _parse_unified_diff(result.stdout, context)


def _parse_unified_diff(diff_text, context):
    """解析 unified diff 文本，提取新增/修改行的行号

    只关注新增行（+）和上下文行（空格前缀），忽略删除行（-）。
    最终结果扩展 ±context 行。

    Returns:
        set[int] 或 None
    """
    if not diff_text or not diff_text.strip():
        return None

    changed_lines = set()
    lines = diff_text.split('\n')
    current_new_start = 0
    current_new_line = 0

    for line in lines:
        if line.startswith('@@'):
            parsed = _parse_hunk_line_ranges(line)
            if parsed:
                current_new_start = parsed[0]
                current_new_line = current_new_start
            continue

        if current_new_start == 0:
            continue

        ch = line[0] if line else ''
        if ch == '+':
            changed_lines.add(current_new_line)
            current_new_line += 1
        elif ch == '-':
            # 删除行不计入新文件行号
            pass
        elif ch == ' ':
            current_new_line += 1
        # 其他行（如 \ No newline）跳过

    if not changed_lines:
        return None

    # 扩展 context 上下文行
    if context > 0:
        expanded = set()
        for ln in changed_lines:
            for offset in range(-context, context + 1):
                neighbor = ln + offset
                if neighbor > 0:
                    expanded.add(neighbor)
        return expanded

    return changed_lines


def _get_svn_status_fallback(include_unversioned=False):
    """通过 svn status 获取修改文件

    Args:
        include_unversioned: 为 True 时也包含 ? (unversioned) 状态的文件
    """
    try:
        result = subprocess.run(
            ['svn', 'status'],
            capture_output=True, text=True, cwd=os.getcwd(),
            timeout=30
        )
        files = []
        for line in result.stdout.split('\n'):
            if line.strip():
                status_char = line[0] if len(line) > 0 else ''
                # 过滤掉忽略的文件（状态为 I）
                if status_char == 'I':
                    continue
                # 当 include_unversioned=True 时才包含 ? 文件
                if not include_unversioned and status_char == '?':
                    continue
                parts = line.strip().split(None, 1)
                if len(parts) >= 2:
                    files.append(parts[1].strip())
        return _filter_supported(files)
    except Exception:
        return []
