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
