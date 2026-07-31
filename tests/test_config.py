"""
测试 config 模块 — 配置加载、合并、缓存
"""

import os
import json
import tempfile
from jcr.config import load_config, reset_config, is_check_enabled, DEFAULTS


class TestConfigLoading:
    """测试配置加载"""

    def test_load_defaults(self):
        """无配置文件时使用默认值"""
        reset_config()
        cfg = load_config()
        assert cfg['thresholds']['max_file_lines'] == 500
        assert cfg['thresholds']['max_method_lines'] == 80
        assert cfg['packages']['mapper_pattern'] == 'mapper'

    def test_config_caching(self):
        """配置应被缓存"""
        reset_config()
        cfg1 = load_config()
        cfg2 = load_config()
        assert cfg1 is cfg2  # 同一个对象引用

    def test_is_check_enabled_default(self):
        """默认所有检查启用"""
        reset_config()
        assert is_check_enabled('sql_injection') is True
        assert is_check_enabled('empty_catch') is True

    def test_load_custom_config(self):
        """自定义配置文件"""
        reset_config()
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.json', delete=False, encoding='utf-8'
        ) as f:
            json.dump({
                'packages': {'mapper_pattern': 'com.custom.mapper'},
                'thresholds': {'max_file_lines': 300},
                'checks': {'sql_injection': False},
            }, f)
            tmp_path = f.name

        try:
            cfg = load_config(tmp_path)
            assert cfg['packages']['mapper_pattern'] == 'com.custom.mapper'
            assert cfg['thresholds']['max_file_lines'] == 300
            assert cfg['checks']['sql_injection'] is False
            # 未指定的保持默认
            assert cfg['checks']['empty_catch'] is True
        finally:
            os.unlink(tmp_path)

    def test_excluded_short_names(self):
        """排除的短变量名"""
        reset_config()
        cfg = load_config()
        excluded = cfg['excluded_short_names']
        assert 'id' in excluded
        assert 'i' in excluded
        assert 'dto' in excluded
