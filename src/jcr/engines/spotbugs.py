"""
SpotBugs 静态分析引擎封装

直接调用 SpotBugs CLI，解析 XML 输出并转换为标准 issues 格式。
工作在字节码上，需要 target/classes/ 存在。
"""

import os
import sys
import tempfile
import subprocess
from pathlib import Path

from .setup import find_spotbugs_lib, is_spotbugs_available, get_rules_dir, SPOTBUGS_VERSION


def is_available():
    """检查 SpotBugs 是否可用"""
    return is_spotbugs_available()


def get_filter_path():
    """获取 SpotBugs 过滤规则文件路径"""
    rules_dir = get_rules_dir()
    path = os.path.join(rules_dir, 'spotbugs_filter.xml')
    if os.path.exists(path):
        return path
    return None


def run_spotbugs(files, project_root=None, timeout=300):
    """对指定文件列表运行 SpotBugs CLI

    SpotBugs 需要字节码。需要先编译项目（mvn compile / javac）。

    Args:
        files: Java 源码文件路径列表
        project_root: 项目根目录（用于查找 target/classes/）
        timeout: 超时秒数

    Returns:
        list[dict]: SpotBugs 问题列表（标准 issues 格式）
    """
    if not files:
        return []

    spotbugs_lib = find_spotbugs_lib()
    if not spotbugs_lib:
        print('⚠️  SpotBugs 未安装，跳过 SpotBugs 检查', file=sys.stderr)
        return []

    root = Path(project_root or os.getcwd())
    class_dirs = _find_class_dirs(root)

    if not class_dirs:
        print('⚠️  未找到 target/classes/ 目录，跳过 SpotBugs 检查（需要先编译）', file=sys.stderr)
        return []

    issues = []

    try:
        spotbugs_jar = os.path.join(spotbugs_lib, 'spotbugs.jar')
        filter_path = get_filter_path()

        for class_dir in class_dirs:
            if not os.path.isdir(class_dir):
                continue

            xml_fd, xml_output = tempfile.mkstemp(suffix='.xml', prefix='spotbugs_output_')
            os.close(xml_fd)

            try:
                aux_cp = _build_aux_classpath(root)

                cmd = [
                    'java', '-jar', spotbugs_jar,
                    '-textui',
                    '-xml:withMessages',
                    '-output', xml_output,
                    '-low',
                ]

                if filter_path and os.path.exists(filter_path):
                    cmd.extend(['-include', filter_path])

                if aux_cp:
                    cmd.extend(['-auxclasspath', aux_cp])

                cmd.append(class_dir)

                result = subprocess.run(
                    cmd,
                    capture_output=True, text=True,
                    timeout=timeout
                )

                parsed = _parse_xml(xml_output)
                issues.extend(parsed)

            except subprocess.TimeoutExpired:
                print(f'⚠️  SpotBugs 执行超时（{timeout}s）', file=sys.stderr)
            except Exception as e:
                print(f'⚠️  SpotBugs 执行失败: {e}', file=sys.stderr)
            finally:
                try:
                    os.unlink(xml_output)
                except Exception:
                    pass

    except Exception as e:
        print(f'⚠️  SpotBugs 分析异常: {e}', file=sys.stderr)

    return issues


def _find_class_dirs(project_root):
    """查找项目编译输出目录"""
    candidates = [
        project_root / 'target' / 'classes',
        project_root / 'build' / 'classes',
        project_root / 'out' / 'production',
    ]
    found = []
    for d in candidates:
        if d.exists() and any(d.glob('**/*.class')):
            found.append(str(d.resolve()))
    return found


def _build_aux_classpath(project_root):
    """构建辅助 classpath（项目依赖）"""
    parts = []
    target_dir = project_root / 'target'
    if target_dir.exists():
        for jar in target_dir.glob('**/*.jar'):
            parts.append(str(jar.resolve()))

    webinf_lib = project_root / 'src' / 'main' / 'webapp' / 'WEB-INF' / 'lib'
    if webinf_lib.exists():
        for jar in webinf_lib.glob('*.jar'):
            parts.append(str(jar.resolve()))

    return os.pathsep.join(parts) if parts else None


def _parse_xml(xml_path):
    """解析 SpotBugs XML 输出为标准 issues 格式"""
    try:
        import xml.etree.ElementTree as ET
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception:
        return []

    issues = []
    for bug_instance in root.findall('.//BugInstance'):
        bug_type = bug_instance.get('type', 'Unknown')
        category = bug_instance.get('category', '')
        priority = int(bug_instance.get('priority', '3'))

        severity_map = {1: 'critical', 2: 'major', 3: 'minor'}
        severity = severity_map.get(priority, 'suggestion')

        dimension = _map_category_to_dimension(category)

        source_line = bug_instance.find('SourceLine')
        if source_line is None:
            continue

        filename = source_line.get('sourcepath', '')
        start_line = int(source_line.get('start', '1'))
        classname = source_line.get('classname', '')

        long_msg = bug_instance.find('LongMessage')
        short_msg = bug_instance.find('ShortMessage')
        message = (long_msg.text if long_msg is not None else
                   short_msg.text if short_msg is not None else bug_type)

        bug_type_name = bug_type.replace('_', ' ')

        issues.append({
            'file': filename,
            'line': start_line,
            'dimension': dimension,
            'severity': severity,
            'title': f'{bug_type_name}: {message[:100] if message else ""}',
            'description': message or bug_type,
            'detail': f'SpotBugs/{category}/{bug_type} (class: {classname})',
            'issue_id': f'spotbugs_{bug_type}',
            'source': 'spotbugs',
        })

    return issues


def _map_category_to_dimension(category):
    """SpotBugs 类别 → 审查维度"""
    mapping = {
        'CORRECTNESS': 9,
        'SECURITY': 5,
        'PERFORMANCE': 10,
        'MT_CORRECTNESS': 11,
        'BAD_PRACTICE': 6,
        'MALICIOUS_CODE': 5,
        'DODGY_CODE': 9,
        'I18N': 1,
        'EXPERIMENTAL': 6,
    }
    return mapping.get(category, 6)


def get_status():
    """获取 SpotBugs 状态信息"""
    return {
        'name': 'SpotBugs',
        'version': SPOTBUGS_VERSION,
        'available': is_available(),
        'lib_path': find_spotbugs_lib(),
        'filter_path': get_filter_path(),
    }
