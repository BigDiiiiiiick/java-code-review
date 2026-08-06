#!/usr/bin/env python3
"""
Java Code Review — 统一命令行入口

用法:
    jcr scan [options] [files...]       # 扫描文件
    jcr check [options]                 # 提交前检查
    jcr track <subcommand>              # 问题追踪
    jcr dashboard [options]             # 趋势面板
    jcr setup [options]                 # 安装 AST 依赖
    jcr init [options]                  # 为当前项目生成配置
    jcr status                          # 查看工具状态
"""

import os
import sys
import json
import argparse
import hashlib
from collections import defaultdict
from pathlib import Path

# Windows 编码兼容
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


def _find_java_files(directory, exts=None):
    """递归查找目录下的源文件"""
    if exts is None:
        exts = {'.java', '.xml', '.html', '.js'}
    files = []
    for root, _, filenames in os.walk(directory):
        for fn in filenames:
            if Path(fn).suffix.lower() in exts:
                files.append(os.path.join(root, fn))
    return files


# ============================================================
# scan — 扫描文件
# ============================================================

def cmd_scan(args):
    """扫描文件，执行代码检查"""
    from .config import load_config
    from .checkers.dispatcher import analyze_files
    from .reporters.text_reporter import generate_text_report, generate_summary_json
    from .reporters.json_reporter import output_json as output_json_report
    from .false_positives import load_rules, filter_issues
    from .vcs import get_changed_files, get_staged_files, get_changed_lines

    # 确保配置已加载
    load_config()

    # 收集文件
    files = list(args.files) if args.files else []

    if args.since:
        from .vcs import get_changed_files as gcf
        changed = gcf(args.since, vcs_override=args.vcs)
        files.extend(changed)
        if not args.quiet:
            print(f'📂 相对于 {args.since} 的变更文件: {len(changed)} 个')

    if args.staged:
        staged = get_staged_files(vcs_override=args.vcs)
        files.extend(staged)
        if not args.quiet:
            print(f'📂 暂存区文件: {len(staged)} 个')

    if args.changed:
        changed = get_changed_files(vcs_override=args.vcs)
        files.extend(changed)
        if not args.quiet:
            print(f'📂 未提交的变更文件: {len(changed)} 个')

    if args.dir:
        for d in args.dir:
            found = _find_java_files(d)
            files.extend(found)
            if not args.quiet:
                print(f'📂 目录 {d}: {len(found)} 个文件')

    if not files:
        print('❌ 未指定任何文件。用法: jcr scan <files...>')
        print('   或: jcr scan --changed')
        print('   或: jcr scan --dir src/main/java/')
        return 1

    # 去重
    files = list(dict.fromkeys(files))

    # 构建行级 diff 信息（仅 --changed/--since 且非 --full-file 时启用）
    changed_lines_map = None
    if not getattr(args, 'full_file', False) and (args.changed or args.since):
        from .vcs import get_changed_lines as gcl
        changed_lines_map = {}
        for f in files:
            lines = gcl(f, base_ref=args.since if args.since else None,
                       vcs_override=args.vcs)
            if lines is not None:
                changed_lines_map[f] = lines
        if changed_lines_map and not args.quiet:
            total_lines = sum(len(v) for v in changed_lines_map.values())
            print(f'📐 行级 diff 过滤已启用: {len(changed_lines_map)} 个文件的 {total_lines} 行变更相关行')

    # 运行正则引擎
    issues = []
    stats = {'total_files': len(files), 'checked_files': 0,
             'skipped_files': 0, 'total_issues': 0}

    if not args.ast_only:
        issues, stats = analyze_files(files, parallel=not args.no_parallel,
                                      changed_lines_map=changed_lines_map)

    # 运行 AST 引擎
    if args.with_ast or args.ast_only:
        ast_issues = _run_ast_engine(files, args.quiet)
        if ast_issues:
            if not args.quiet:
                print(f'\n📊 合并 AST 结果: {len(ast_issues)} 个问题')
            issues = _merge_issue_lists(issues, ast_issues)
            stats['total_issues'] = len(issues)

    # 误报过滤
    if not args.no_filter:
        fp_rules = load_rules(args.fp_rules)
        issues = filter_issues(issues, fp_rules, verbose=not args.quiet)
        stats['total_issues'] = len(issues)

    # --diff 模式
    if args.diff and os.path.exists(args.diff):
        issues = _diff_issues(issues, args.diff, args.quiet)
        stats['total_issues'] = len(issues)

    # 提取调用图（默认启用）
    call_graph = _extract_call_graph(files, quiet=args.quiet)

    # 输出
    if args.json_output:
        output_json_report(issues, stats, args.json_output, call_graph=call_graph)
    elif args.stats:
        from .reporters.text_reporter import generate_summary_json
        print(generate_summary_json(issues, stats))
    elif not args.quiet:
        print(generate_text_report(issues, stats))
        # 同时输出简化 JSON
        print('\n📊 LLM 消费格式 (JSON):')
        print(generate_summary_json(issues, stats))

    # 如果有 Critical 问题，返回非零退出码
    critical_count = len([i for i in issues if i['severity'] == 'critical'])
    if args.exit_code and critical_count > 0:
        return 1

    return 0


def _run_ast_engine(files, quiet=False):
    """调用 AST 引擎"""
    from .engines.setup import ensure_tools
    from .engines.pmd import run_pmd
    from .engines.spotbugs import run_spotbugs

    if not ensure_tools():
        if not quiet:
            print('⚠️  AST 引擎未安装，跳过 AST 检查')
        return []

    java_files = [f for f in files if f.endswith('.java')]
    if not java_files:
        return []

    if not quiet:
        print(f'\n🔬 AST 引擎启动（{len(java_files)} 个 Java 文件）...')

    all_issues = []

    # PMD
    if not quiet:
        print(f'  📊 PMD 扫描中...')
    pmd_issues = run_pmd(java_files)
    if not quiet:
        print(f'     PMD: {len(pmd_issues)} 个问题')
    all_issues.extend(pmd_issues)

    # SpotBugs
    if not quiet:
        print(f'  📊 SpotBugs 扫描中...')
    spotbugs_issues = run_spotbugs(java_files)
    if not quiet:
        print(f'     SpotBugs: {len(spotbugs_issues)} 个问题')
    all_issues.extend(spotbugs_issues)

    return all_issues


def _merge_issue_lists(regex_issues, ast_issues):
    """合并正则和 AST 问题，去重"""
    seen = set()
    merged = []

    for iss in regex_issues:
        key = hashlib.md5(
            f"{iss['file']}:{iss['line']}:{iss['dimension']}:{iss['title']}"
            .encode('utf-8')
        ).hexdigest()
        seen.add(key)
        merged.append(iss)

    for iss in ast_issues:
        key = hashlib.md5(
            f"{iss['file']}:{iss['line']}:{iss['dimension']}:{iss['title']}"
            .encode('utf-8')
        ).hexdigest()
        if key not in seen:
            seen.add(key)
            merged.append(iss)

    return merged


def _extract_call_graph(files, quiet=False):
    """提取 Java 文件的调用关系图（纯正则，默认启用）"""
    from .engines.callgraph import extract_call_graph

    java_files = [f for f in files if f.endswith('.java')]
    if not java_files:
        return None

    if not quiet:
        print(f'\n🔗 提取调用关系... ({len(java_files)} 个 Java 文件)')

    graph = extract_call_graph(java_files)

    if not quiet:
        method_count = len(graph.get('method_defs', {}))
        call_count = sum(len(v) for v in graph.get('callees', {}).values())
        print(f'   方法: {method_count} | 调用边: {call_count}')

    return graph


def _diff_issues(issues, baseline_path, quiet=False):
    """与历史 JSON 对比，仅保留新增问题"""
    with open(baseline_path, 'r', encoding='utf-8') as f:
        baseline = json.load(f)
    baseline_ids = set()
    for iss in baseline.get('all_issues', []):
        key = hashlib.md5(
            f"{iss['file']}:{iss['line']}:{iss['dimension']}:{iss['title']}"
            .encode('utf-8')
        ).hexdigest()
        baseline_ids.add(key)

    new_issues = []
    for iss in issues:
        key = hashlib.md5(
            f"{iss['file']}:{iss['line']}:{iss['dimension']}:{iss['title']}"
            .encode('utf-8')
        ).hexdigest()
        if key not in baseline_ids:
            new_issues.append(iss)

    fixed_count = len(issues) - len(new_issues)
    if not quiet:
        print(f'🆕 新增: {len(new_issues)} | ✅ 已修复: {fixed_count}')
    return new_issues


# ============================================================
# check — 提交前检查
# ============================================================

def cmd_check(args):
    """提交前检查（VCS 自动检测 + 阻断模式）"""
    from .vcs import detect_vcs, get_changed_files, get_changed_lines
    from .config import load_config
    from .checkers.dispatcher import analyze_files
    from .false_positives import load_rules, filter_issues

    load_config()

    if args.files:
        files = list(args.files)
        vcs = 'manual'
        print(f'📂 手动指定文件: {len(files)} 个')
    else:
        vcs = args.vcs or detect_vcs()
        if vcs is None:
            print('⚠️  未检测到 Git 或 SVN 仓库')
            print('   请使用 --files 指定检查文件，或 --vcs 手动指定')
            return 2

        print(f'🔍 检测到 {vcs.upper()} 仓库')
        files = get_changed_files(args.since, vcs_override=args.vcs or vcs)

        if not files:
            print('✅ 没有变更的文件需要检查')
            return 0

        print(f'📂 变更文件: {len(files)} 个')

    # 构建行级 diff 信息（非 --full-file 时启用）
    changed_lines_map = None
    if not getattr(args, 'full_file', False) and files:
        from .vcs import get_changed_lines as gcl
        changed_lines_map = {}
        for f in files:
            lines = gcl(f, base_ref=args.since if hasattr(args, 'since') and args.since else None,
                       vcs_override=getattr(args, 'vcs', None))
            if lines is not None:
                changed_lines_map[f] = lines
        if changed_lines_map:
            total_lines = sum(len(v) for v in changed_lines_map.values())
            print(f'📐 行级 diff 过滤已启用: {len(changed_lines_map)} 个文件的 {total_lines} 行变更相关行')

    issues, stats = analyze_files(files, parallel=True,
                                  changed_lines_map=changed_lines_map)

    # AST
    if args.with_ast:
        ast_issues = _run_ast_engine(files, quiet=False)
        if ast_issues:
            issues = _merge_issue_lists(issues, ast_issues)
            stats['total_issues'] = len(issues)

    # 误报过滤
    if not args.no_filter:
        fp_rules = load_rules()
        issues = filter_issues(issues, fp_rules)

    # 输出结果
    critical = [i for i in issues if i['severity'] == 'critical']
    major = [i for i in issues if i['severity'] == 'major']

    print()
    print('=' * 60)
    print('  📋 提交前检查结果')
    print('=' * 60)

    if not issues:
        print('  ✅ 未发现问题，可以提交')
        print('=' * 60)
        return 0

    print(f'  🔴 Critical:     {len(critical)}')
    print(f'  🟠 Major:        {len(major)}')
    print(f'  🟡 Minor:        {len([i for i in issues if i["severity"] == "minor"])}')
    print(f'  🔵 Suggestion:   {len([i for i in issues if i["severity"] == "suggestion"])}')
    print('=' * 60)

    if critical:
        print(f'\n  🚫 Critical 问题（建议修复后再提交）:')
        for iss in critical[:10]:
            print(f'     [{iss["dimension"]}] {iss["file"]}:{iss["line"]} — {iss["title"]}')
        if len(critical) > 10:
            print(f'     ... 还有 {len(critical) - 10} 个')

    if args.strict and critical:
        print(f'\n💡 提示：使用 jcr scan --changed 查看完整报告')
        return 1

    return 0


# ============================================================
# track — 问题追踪
# ============================================================

def cmd_track(args):
    """问题追踪子命令"""
    from .tracker import (
        cmd_init, cmd_scan, cmd_trends, cmd_mark, cmd_stats, load_db
    )
    from .config import load_config
    from .checkers.dispatcher import analyze_files
    from .false_positives import load_rules as load_fp, filter_issues

    db_path = args.db_path

    if args.track_command == 'init':
        cmd_init(db_path)

    elif args.track_command == 'scan':
        load_config()
        # 收集文件
        files = list(args.files) if args.files else []
        if args.dir:
            for d in args.dir:
                files.extend(_find_java_files(d))
        if args.changed:
            from .vcs import get_changed_files
            files.extend(get_changed_files())

        if not files:
            print('❌ 未指定任何文件')
            return 1

        files = list(dict.fromkeys(files))
        issues, _stats = analyze_files(files)

        if args.with_ast:
            ast_issues = _run_ast_engine(files, quiet=False)
            if ast_issues:
                issues = _merge_issue_lists(issues, ast_issues)

        fp_rules = load_fp()
        issues = filter_issues(issues, fp_rules)

        cmd_scan(issues, db_path)

    elif args.track_command == 'trends':
        cmd_trends(db_path)

    elif args.track_command == 'mark':
        cmd_mark(args.issue_id, args.status, args.reason, db_path)

    elif args.track_command == 'stats':
        cmd_stats(db_path)

    else:
        print(f'未知 track 子命令: {args.track_command}')
        return 1

    return 0


# ============================================================
# dashboard — 趋势面板
# ============================================================

def cmd_dashboard(args):
    """趋势面板"""
    from .dashboard import dashboard_from_tracker, dashboard_from_issues

    if args.issues:
        # 从 issues.json 快速查看
        issue_files = args.issues
        all_issues = []
        for f in issue_files:
            if os.path.exists(f):
                try:
                    with open(f, 'r', encoding='utf-8') as fp:
                        data = json.load(fp)
                        all_issues.extend(data.get('all_issues', []))
                except Exception:
                    pass
        dashboard_from_issues(all_issues, ', '.join(issue_files))
    else:
        report = dashboard_from_tracker()
        if report:
            print(report)
        else:
            print('⚠️  没有追踪数据。请先运行 jcr track scan')
    return 0


# ============================================================
# setup — 安装 AST 依赖
# ============================================================

def cmd_setup(args):
    """安装 AST 依赖"""
    from .engines.setup import cmd_setup as _setup
    _setup(args)
    return 0


# ============================================================
# init — 项目配置初始化
# ============================================================

def _find_skill_md():
    """查找 skill 文件内容

    按优先级尝试：
        1. 包目录下的 _skill.md（pip install 安装后）
        2. 项目根目录的 skills/code-review.md（开发模式 pip install -e .）
    """
    # 方式一：包内置文件
    pkg_dir = Path(__file__).parent
    skill_path = pkg_dir / '_skill.md'
    if skill_path.exists():
        return skill_path.read_text(encoding='utf-8')

    # 方式二：项目根目录（开发安装）
    repo_skill = pkg_dir.parent.parent / 'skills' / 'code-review.md'
    if repo_skill.exists():
        return repo_skill.read_text(encoding='utf-8')

    # 方式三：相对于 cwd
    cwd_skill = Path(os.getcwd()) / 'skills' / 'code-review.md'
    if cwd_skill.exists():
        return cwd_skill.read_text(encoding='utf-8')

    return None


def _install_skill(target_dir, force=False):
    """将 Claude Code Skill 写入目标项目

    Args:
        target_dir: 目标项目根目录
        force: 是否跳过确认直接覆盖

    Returns:
        bool: 是否实际写入了 skill 文件
    """
    skill_content = _find_skill_md()
    if skill_content is None:
        return False

    skill_dir = Path(target_dir) / '.claude' / 'skills' / 'code-review'
    skill_path = skill_dir / 'SKILL.md'

    if skill_path.exists():
        if not _confirm_overwrite(str(skill_path), force=force):
            print('   已跳过\n')
            return False

    os.makedirs(skill_dir, exist_ok=True)
    skill_path.write_text(skill_content, encoding='utf-8')
    print(f'✅ Claude Code Skill 已生成: {skill_path}')
    print(f'   在 Claude Code 中使用 /code-review 即可调用\n')
    return True


def _confirm_overwrite(path, force=False):
    """询问用户是否覆盖已存在的文件

    Args:
        path: 文件路径
        force: 已设置 --force 时直接返回 True

    Returns:
        bool: True=覆盖, False=跳过
    """
    if force:
        return True
    print(f'⚠️  文件已存在: {path}')
    try:
        answer = input('   是否覆盖? (y/N): ').strip().lower()
        return answer in ('y', 'yes')
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def cmd_init(args):
    """为当前项目生成默认配置 + Claude Code Skill 文件

    config 和 skill 独立处理——每个文件存在时单独询问是否覆盖。
    --force 跳过所有询问，直接覆盖。
    """
    cwd = os.getcwd()
    anything_done = False

    # ── 生成配置 ──
    config_path = os.path.join(cwd, '.code-review-config.json')

    if os.path.exists(config_path):
        if not _confirm_overwrite(config_path, force=args.force):
            print('   已跳过\n')
        else:
            _write_config(cwd, config_path)
            anything_done = True
    else:
        _write_config(cwd, config_path)
        anything_done = True

    # ── 生成 Skill（独立于 config）──
    skill_written = _install_skill(cwd, force=args.force)
    if skill_written:
        anything_done = True

    if not anything_done:
        print('💡 未做任何更改')

    return 0


def _write_config(cwd, config_path):
    """写入配置文件"""
    src_dir = os.path.join(cwd, 'src', 'main', 'java')
    mapper_pkg = 'mapper'
    ctrl_keyword = 'controller'
    svc_keyword = 'service'

    if os.path.exists(src_dir):
        import glob as _glob
        mapper_files = _glob.glob(os.path.join(src_dir, '**', '*Mapper.java'), recursive=True)
        if mapper_files:
            first = mapper_files[0]
            rel = os.path.relpath(first, src_dir)
            pkg = os.path.dirname(rel).replace(os.sep, '.')
            if pkg:
                mapper_pkg = pkg

    config = {
        '_comment': 'Java Code Review 配置文件 — 由 jcr init 自动生成',
        'project': {
            'name': os.path.basename(cwd),
            'java_version': '8',
        },
        'packages': {
            'mapper_pattern': mapper_pkg,
            'controller_keyword': ctrl_keyword,
            'service_keyword': svc_keyword,
        },
        'thresholds': {
            'max_file_lines': 500,
            'max_method_lines': 80,
            'max_params': 5,
        },
        'checks': {
            'controller_import_mapper': True,
            'service_missing_transactional': True,
            'return_null': True,
            'system_out_print': True,
            'hardcoded_values': True,
            'commented_code': True,
            'short_variable_names': True,
            'empty_catch': True,
            'sql_injection': True,
            'select_star': True,
            'where_one_one': True,
            'xss_th_utext': True,
            'inline_event_handler': True,
        },
        'excluded_short_names': [
            'id', 'no', 'ok', 'i', 'j', 'k', 'x', 'y', 'z',
            'sb', 'dt', 'vo', 'dto', 'bo', 'po', 'e', 'ex',
            'in', 'os', 'is', 'io',
        ],
    }

    with open(config_path, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    print(f'✅ 配置文件已生成: {config_path}')
    print(f'   自动检测:')
    print(f'     Mapper 包: {mapper_pkg}')
    print(f'     Controller 关键字: {ctrl_keyword}')
    print(f'     Service 关键字: {svc_keyword}')
    print()
    print(f'   请检查配置并根据需要修改')
    print(f'   然后运行: jcr scan --dir src/main/java/')


# ============================================================
# status — 工具状态
# ============================================================

def cmd_status(args):
    """查看工具状态"""
    from .engines.setup import status as ast_status
    from .vcs import detect_vcs
    from .config import load_config, get_config_path

    print('Java Code Review — 工具状态')
    print('=' * 50)

    # 版本
    from . import __version__
    print(f'  版本: {__version__}')

    # 配置
    cfg = load_config()
    cfg_path = get_config_path()
    if cfg_path:
        print(f'  配置: {cfg_path}')
    else:
        print(f'  配置: 使用默认值（运行 jcr init 生成项目配置）')

    print(f'  项目: {cfg["project"]["name"]} (Java {cfg["project"]["java_version"]})')

    # VCS
    vcs = detect_vcs()
    print(f'  VCS:  {vcs.upper() if vcs else "未检测到"}')

    # AST
    print()
    ast_status()

    return 0


# ============================================================
# 主入口
# ============================================================

def _add_scan_args(parser):
    """添加 scan/check 共用的参数"""
    parser.add_argument('files', nargs='*', help='要检查的文件路径')
    parser.add_argument('--dir', '-d', action='append', help='扫描整个目录')
    parser.add_argument('--changed', '-c', action='store_true',
                        help='检查 VCS 变更的文件')
    parser.add_argument('--vcs', choices=['git', 'svn'], default=None,
                        help='手动指定 VCS 类型（git 或 svn），不指定则自动检测')
    parser.add_argument('--since', metavar='REF',
                        help='检查相对于 REF 的变更文件')
    parser.add_argument('--staged', action='store_true',
                        help='检查 VCS 暂存区的变更文件')
    parser.add_argument('--full-file', action='store_true',
                        help='禁用行级 diff 过滤，扫描整个文件（仅在 --changed/--since 时有效）')
    parser.add_argument('--with-ast', action='store_true',
                        help='同时运行 AST 引擎（PMD + SpotBugs）')
    parser.add_argument('--ast-only', action='store_true',
                        help='仅运行 AST 引擎（跳过正则检查）')
    parser.add_argument('--json-output', '-o', help='JSON 报告输出路径')
    parser.add_argument('--quiet', '-q', action='store_true',
                        help='静默模式')
    parser.add_argument('--no-parallel', action='store_true',
                        help='禁用并行处理')
    parser.add_argument('--no-filter', action='store_true',
                        help='跳过误报过滤')
    parser.add_argument('--fp-rules', help='误报规则文件路径')
    parser.add_argument('--diff', metavar='BASELINE_JSON',
                        help='与历史 JSON 对比，仅输出增量')
    parser.add_argument('--stats', action='store_true',
                        help='仅输出统计摘要')
    parser.add_argument('--exit-code', action='store_true',
                        help='有 Critical 问题时返回非零退出码')


def main():
    parser = argparse.ArgumentParser(
        prog='jcr',
        description='Java Code Review — 代码质量检查工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''示例:
  jcr scan --dir src/main/java/           # 扫描整个目录
  jcr scan --changed                      # 扫描 VCS 变更文件
  jcr scan --with-ast Foo.java            # 正则 + AST 完整检查
  jcr check --strict                      # 提交前检查（阻断模式）
  jcr track init                          # 初始化问题追踪
  jcr track scan --dir src/main/java/     # 扫描并追踪变化
  jcr track trends                        # 查看趋势
  jcr dashboard                           # 趋势面板
  jcr setup                               # 安装 AST 依赖
  jcr init                                # 为当前项目生成配置
  jcr status                              # 查看工具状态
'''
    )

    sub = parser.add_subparsers(dest='command', help='子命令')

    # scan
    p_scan = sub.add_parser('scan', help='扫描文件，执行代码检查')
    _add_scan_args(p_scan)

    # check
    p_check = sub.add_parser('check', help='提交前检查（VCS 自动检测）')
    _add_scan_args(p_check)
    p_check.add_argument('--strict', '-s', action='store_true',
                         help='Strict 模式：有 Critical 问题时返回非零退出码')

    # track
    p_track = sub.add_parser('track', help='问题追踪')
    p_track.add_argument('track_command', nargs='?', default='trends',
                         choices=['init', 'scan', 'trends', 'mark', 'stats'],
                         help='追踪子命令')
    p_track.add_argument('--db-path', help='追踪数据库路径')
    p_track.add_argument('--dir', '-d', action='append', help='扫描目录')
    p_track.add_argument('--files', nargs='*', help='指定文件')
    p_track.add_argument('--changed', '-c', action='store_true', help='VCS 变更文件')
    p_track.add_argument('--with-ast', action='store_true', help='同时运行 AST')
    p_track.add_argument('--issue-id', help='mark 子命令的问题 ID')
    p_track.add_argument('--status', help='mark 子命令的目标状态')
    p_track.add_argument('--reason', '-r', help='mark 子命令的原因')

    # dashboard
    p_db = sub.add_parser('dashboard', help='趋势面板')
    p_db.add_argument('--full', '-f', action='store_true', help='完整趋势表')
    p_db.add_argument('--issues', '-i', nargs='*', help='从 issues.json 快速查看')

    # setup
    p_setup = sub.add_parser('setup', help='安装 AST 依赖（PMD + SpotBugs）')
    p_setup.add_argument('--force', '-f', action='store_true', help='强制重新下载')
    p_setup.add_argument('--status', '-s', action='store_true', help='显示安装状态')
    p_setup.add_argument('--clean', action='store_true', help='清理下载的 zip 文件')
    p_setup.add_argument('--pmd-only', action='store_true', help='仅安装 PMD')
    p_setup.add_argument('--spotbugs-only', action='store_true', help='仅安装 SpotBugs')

    # init
    p_init = sub.add_parser('init', help='为当前项目生成配置')
    p_init.add_argument('--force', '-f', action='store_true', help='强制覆盖已有配置')

    # status
    sub.add_parser('status', help='查看工具状态')

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    # 路由到对应命令
    commands = {
        'scan': cmd_scan,
        'check': cmd_check,
        'track': cmd_track,
        'dashboard': cmd_dashboard,
        'setup': cmd_setup,
        'init': cmd_init,
        'status': cmd_status,
    }

    handler = commands.get(args.command)
    if handler:
        return handler(args)
    else:
        print(f'未知命令: {args.command}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
