"""
配置管理 — 加载和合并项目配置

配置文件位置（按优先级）:
    1. 命令行 --config 指定的路径
    2. 当前目录的 .code-review-config.json
    3. 当前目录的 .claude/tools/code-review/config.json
    4. 内置默认值
"""

import os
import re
import json


# 默认配置
DEFAULTS = {
    'project': {
        'name': 'unknown',
        'java_version': '8',
    },
    'packages': {
        'mapper_pattern': 'mapper',
        'controller_keyword': 'controller',
        'service_keyword': 'service',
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
        'in', 'os', 'is', 'io', 'p0', 'p1', 'k1', 'v1',
    ],
}

# 可能的配置文件路径（按优先级）
CONFIG_CANDIDATES = [
    '.code-review-config.json',
    '.claude/tools/code-review/config.json',
]

_config_cache = None
_config_path = None
MAPPER_IMPORT_RE = None


def _deep_merge(base, override):
    """深度合并两个字典"""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(config_path=None):
    """加载配置（带缓存）

    Args:
        config_path: 显式指定的配置文件路径

    Returns:
        dict: 合并后的配置
    """
    global _config_cache, _config_path, MAPPER_IMPORT_RE

    if _config_cache is not None and config_path is None:
        return _config_cache

    config = DEFAULTS.copy()

    # 确定配置文件路径
    if config_path:
        paths = [config_path]
    else:
        paths = [os.path.join(os.getcwd(), c) for c in CONFIG_CANDIDATES]

    for path in paths:
        if os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                for section in ['packages', 'thresholds', 'checks']:
                    if section in user_config:
                        config[section].update(user_config[section])
                if 'excluded_short_names' in user_config:
                    config['excluded_short_names'] = user_config['excluded_short_names']
                if 'project' in user_config:
                    config['project'].update(user_config['project'])
                _config_path = path
                break
            except Exception:
                pass

    _config_cache = config

    # 构建 Mapper import 正则
    mapper_pkg = config['packages'].get('mapper_pattern', 'mapper')
    escaped_pkg = re.escape(mapper_pkg)
    MAPPER_IMPORT_RE = re.compile(
        r'import\s+' + escaped_pkg + r'\.\w+;'
    )

    return _config_cache


def reset_config():
    """重置配置缓存（测试用）"""
    global _config_cache, _config_path
    _config_cache = None
    _config_path = None


def get_config_path():
    """返回当前使用的配置文件路径"""
    return _config_path


def is_check_enabled(check_name):
    """检查某个规则是否启用"""
    cfg = load_config()
    checks = cfg.get('checks', {})
    return checks.get(check_name, True)


def get_package_dir():
    """返回 jcr 包的安装目录"""
    return os.path.dirname(os.path.abspath(__file__))
