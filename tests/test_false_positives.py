"""
测试 false_positives 模块 — 误报过滤
"""

import json
import tempfile
import os
from jcr.false_positives import (
    load_rules, is_false_positive, filter_issues, suppress_issue
)


class TestLoadRules:
    """测试规则加载"""

    def test_load_nonexistent_file(self):
        """不存在的文件返回空规则"""
        rules = load_rules('/nonexistent/path.json')
        assert rules == {'patterns': [], 'suppressed': []}

    def test_load_valid_rules(self):
        """加载有效规则文件"""
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.json', delete=False, encoding='utf-8'
        ) as f:
            json.dump({
                'version': '1',
                'patterns': [
                    {'file_glob': '**/dto/**', 'issue_id': 'return_null',
                     'reason': 'DTO 返回 null 是合法的'},
                ],
                'suppressed': [
                    {'file': 'Foo.java', 'line': 42, 'issue_id': 'hardcoded_value',
                     'reason': '已确认这是配置值'},
                ],
            }, f)
            tmp_path = f.name

        try:
            rules = load_rules(tmp_path)
            assert len(rules['patterns']) == 1
            assert len(rules['suppressed']) == 1
        finally:
            os.unlink(tmp_path)


class TestFalsePositiveDetection:
    """测试误报检测"""

    def test_exact_suppression_match(self):
        """精确抑制规则应匹配"""
        rules = {
            'patterns': [],
            'suppressed': [
                {'file': 'Foo.java', 'line': 42, 'issue_id': 'hardcoded_value',
                 'reason': '测试'},
            ],
        }
        issue = {'file': 'path/to/Foo.java', 'line': 42, 'issue_id': 'hardcoded_value'}
        is_fp, reason = is_false_positive(issue, rules)
        assert is_fp is True
        assert reason == '测试'

    def test_no_match_different_line(self):
        """不同行号不应匹配"""
        rules = {
            'patterns': [],
            'suppressed': [
                {'file': 'Foo.java', 'line': 42, 'issue_id': 'hardcoded_value',
                 'reason': '测试'},
            ],
        }
        issue = {'file': 'Foo.java', 'line': 100, 'issue_id': 'hardcoded_value'}
        is_fp, _ = is_false_positive(issue, rules)
        assert is_fp is False

    def test_no_match_different_issue(self):
        """不同 issue_id 不应匹配"""
        rules = {
            'patterns': [],
            'suppressed': [
                {'file': 'Foo.java', 'line': 42, 'issue_id': 'hardcoded_value',
                 'reason': '测试'},
            ],
        }
        issue = {'file': 'Foo.java', 'line': 42, 'issue_id': 'system_out_print'}
        is_fp, _ = is_false_positive(issue, rules)
        assert is_fp is False

    def test_glob_pattern_match(self):
        """glob 模式应匹配"""
        rules = {
            'patterns': [
                {'file_glob': '**/dto/**', 'issue_id': 'return_null',
                 'reason': 'DTO 可返回 null'},
            ],
            'suppressed': [],
        }
        issue = {'file': 'src/main/java/com/example/dto/UserDTO.java',
                 'line': 10, 'issue_id': 'return_null'}
        is_fp, reason = is_false_positive(issue, rules)
        assert is_fp is True

    def test_glob_pattern_no_match(self):
        """glob 模式不匹配其他路径"""
        rules = {
            'patterns': [
                {'file_glob': '**/dto/**', 'issue_id': 'return_null',
                 'reason': 'DTO 可返回 null'},
            ],
            'suppressed': [],
        }
        issue = {'file': 'src/main/java/com/example/service/UserService.java',
                 'line': 10, 'issue_id': 'return_null'}
        is_fp, _ = is_false_positive(issue, rules)
        assert is_fp is False


class TestFilterIssues:
    """测试批量过滤"""

    def test_filter_removes_matched(self):
        """匹配的问题应被过滤"""
        rules = {
            'patterns': [],
            'suppressed': [
                {'file': 'Foo.java', 'line': 42, 'issue_id': 'hardcoded_value',
                 'reason': '测试'},
            ],
        }
        issues = [
            {'file': 'Foo.java', 'line': 42, 'issue_id': 'hardcoded_value',
             'severity': 'minor'},
            {'file': 'Bar.java', 'line': 10, 'issue_id': 'system_out_print',
             'severity': 'minor'},
        ]
        filtered = filter_issues(issues, rules)
        assert len(filtered) == 1
        assert filtered[0]['issue_id'] == 'system_out_print'

    def test_filter_no_rules(self):
        """无规则时应保留所有问题"""
        issues = [
            {'file': 'Foo.java', 'line': 1, 'issue_id': 'test', 'severity': 'minor'},
        ]
        filtered = filter_issues(issues, {'patterns': [], 'suppressed': []})
        assert len(filtered) == 1
