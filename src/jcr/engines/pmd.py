"""
PMD 静态分析引擎封装

直接调用 PMD CLI，解析 XML 输出并转换为标准 issues 格式。
工作在源码上，无需编译。
"""

import os
import sys
import json
import tempfile
import subprocess
from pathlib import Path

from .setup import find_pmd_jar, is_pmd_available, get_rules_dir, PMD_VERSION


def is_available():
    """检查 PMD 是否可用"""
    return is_pmd_available()


def get_rules_path():
    """获取 PMD 规则文件路径"""
    rules_dir = get_rules_dir()
    path = os.path.join(rules_dir, 'pmd_rules.xml')
    if os.path.exists(path):
        return path

    # 回退：尝试旧路径
    old_path = os.path.join(os.getcwd(), '.claude', 'tools', 'code-review', 'engine', 'pmd_rules.xml')
    if os.path.exists(old_path):
        return old_path

    return path


def run_pmd(files, rules_path=None, timeout=120):
    """对指定文件列表运行 PMD CLI

    Args:
        files: Java 源码文件路径列表
        rules_path: PMD 规则文件路径，为 None 时自动查找
        timeout: 超时秒数

    Returns:
        list[dict]: PMD 问题列表（标准 issues 格式）
    """
    if not files:
        return []

    pmd_jar = find_pmd_jar()
    if not pmd_jar:
        print('⚠️  PMD 未安装，跳过 PMD 检查', file=sys.stderr)
        return []

    if rules_path is None:
        rules_path = get_rules_path()

    if not os.path.exists(rules_path):
        print(f'⚠️  PMD 规则文件不存在: {rules_path}', file=sys.stderr)
        return []

    # 创建临时文件存放文件列表
    filelist_fd, filelist = tempfile.mkstemp(suffix='.txt', prefix='pmd_files_')
    with os.fdopen(filelist_fd, 'w', encoding='utf-8') as f:
        for fp in files:
            f.write(fp + '\n')

    # 创建临时 XML 输出
    xml_fd, xml_output = tempfile.mkstemp(suffix='.xml', prefix='pmd_output_')
    os.close(xml_fd)

    try:
        cmd = [
            'java', '-cp', pmd_jar,
            'net.sourceforge.pmd.PMD',
            '--file-list', filelist,
            '--format', 'xml',
            '--rulesets', rules_path,
            '--no-cache',
            '--report-file', xml_output,
        ]

        result = subprocess.run(
            cmd,
            capture_output=True, text=True,
            timeout=timeout
        )

        issues = _parse_xml(xml_output)

        if result.returncode != 0 and result.stderr:
            stderr = result.stderr.strip()
            if stderr and 'WARNING' not in stderr:
                print(f'⚠️  PMD 警告: {stderr[:200]}', file=sys.stderr)

        return issues

    except subprocess.TimeoutExpired:
        print(f'⚠️  PMD 执行超时（{timeout}s）', file=sys.stderr)
        return []
    except Exception as e:
        print(f'⚠️  PMD 执行失败: {e}', file=sys.stderr)
        return []
    finally:
        try:
            os.unlink(filelist)
            os.unlink(xml_output)
        except Exception:
            pass


def _parse_xml(xml_path):
    """解析 PMD XML 输出为标准 issues 格式"""
    try:
        import xml.etree.ElementTree as ET
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as e:
        print(f'⚠️  PMD XML 解析失败: {e}', file=sys.stderr)
        return []

    issues = []
    for file_elem in root.findall('file'):
        filename = file_elem.get('name', '')
        try:
            filename = str(Path(filename).resolve().relative_to(Path.cwd()))
        except ValueError:
            pass

        for violation in file_elem.findall('violation'):
            rule = violation.get('rule', '')
            ruleset = violation.get('ruleset', '')
            priority = int(violation.get('priority', '3'))
            beginline = int(violation.get('beginline', '1'))
            description = (violation.text or '').strip()

            severity_map = {1: 'critical', 2: 'major', 3: 'minor', 4: 'suggestion', 5: 'suggestion'}
            severity = severity_map.get(priority, 'suggestion')

            dimension = _map_ruleset_to_dimension(ruleset)

            issues.append({
                'file': filename,
                'line': beginline,
                'dimension': dimension,
                'severity': severity,
                'title': f'[{rule}] {description[:100]}',
                'description': description,
                'detail': f'PMD/{ruleset}/{rule}',
                'issue_id': f'pmd_{rule}',
                'source': 'pmd',
            })

    return issues


def _map_ruleset_to_dimension(ruleset):
    """PMD 规则分类 → 审查维度"""
    ruleset_lower = ruleset.lower()
    mapping = {
        'errorprone': 9,
        'security': 5,
        'performance': 10,
        'design': 1,
        'bestpractices': 6,
        'codestyle': 1,
        'documentation': 1,
        'multithreading': 11,
    }
    for key, dim in mapping.items():
        if key in ruleset_lower:
            return dim
    return 6


def get_status():
    """获取 PMD 状态信息"""
    return {
        'name': 'PMD',
        'version': PMD_VERSION,
        'available': is_available(),
        'jar_path': find_pmd_jar(),
        'rules_path': get_rules_path(),
    }
