"""
测试 reporters 模块 — JSON 和文本报告输出
"""

import json
import tempfile
import os
from jcr.reporters.json_reporter import output_json, summarize
from jcr.reporters.text_reporter import generate_text_report, generate_summary_json


SAMPLE_ISSUES = [
    {
        'file': 'Foo.java', 'line': 42, 'dimension': 9,
        'severity': 'critical', 'title': 'if 条件逻辑反转',
        'description': '条件判断可能有问题', 'detail': '详情',
        'issue_id': 'test_critical', 'source': 'regex',
    },
    {
        'file': 'Foo.java', 'line': 58, 'dimension': 10,
        'severity': 'major', 'title': '循环内数据库查询',
        'description': '循环内调用 mapper', 'detail': '',
        'issue_id': 'test_major', 'source': 'regex',
    },
    {
        'file': 'Bar.java', 'line': 15, 'dimension': 1,
        'severity': 'minor', 'title': '缺少类 Javadoc',
        'description': '添加类注释', 'detail': '',
        'issue_id': 'test_minor', 'source': 'regex',
    },
    {
        'file': 'Bar.java', 'line': 20, 'dimension': 1,
        'severity': 'suggestion', 'title': '变量名过长但可接受',
        'description': '', 'detail': '',
        'issue_id': 'test_suggestion', 'source': 'regex',
    },
]

SAMPLE_STATS = {
    'total_files': 2, 'checked_files': 2,
    'skipped_files': 0, 'total_issues': 4,
}


class TestSummarize:
    """测试统计汇总"""

    def test_count_by_severity(self):
        summary = summarize(SAMPLE_ISSUES)
        assert summary['critical'] == 1
        assert summary['major'] == 1
        assert summary['minor'] == 1
        assert summary['suggestion'] == 1

    def test_count_by_dimension(self):
        summary = summarize(SAMPLE_ISSUES)
        by_dim = summary['by_dimension']
        assert by_dim[9] == 1
        assert by_dim[10] == 1
        assert by_dim[1] == 2

    def test_count_by_file(self):
        summary = summarize(SAMPLE_ISSUES)
        by_file = summary['by_file']
        assert by_file['Foo.java'] == 2
        assert by_file['Bar.java'] == 2


class TestJsonReporter:
    """测试 JSON 输出"""

    def test_output_json_structure(self):
        json_str = output_json(SAMPLE_ISSUES, SAMPLE_STATS)
        data = json.loads(json_str)

        assert data['tool'] == 'java-code-review'
        assert data['stats'] == SAMPLE_STATS
        assert len(data['hard_blocks']) == 1
        assert data['hard_blocks'][0]['severity'] == 'critical'
        assert 'issues_by_dimension' in data
        assert len(data['all_issues']) == 4

    def test_output_json_to_file(self):
        with tempfile.NamedTemporaryFile(
            suffix='.json', delete=False, mode='w', encoding='utf-8'
        ) as f:
            tmp_path = f.name

        try:
            output_json(SAMPLE_ISSUES, SAMPLE_STATS, tmp_path)
            with open(tmp_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            assert data['tool'] == 'java-code-review'
        finally:
            os.unlink(tmp_path)

    def test_empty_issues(self):
        json_str = output_json([], {'total_files': 0, 'checked_files': 0,
                                     'skipped_files': 0, 'total_issues': 0})
        data = json.loads(json_str)
        assert len(data['hard_blocks']) == 0
        assert len(data['all_issues']) == 0


class TestTextReporter:
    """测试文本报告"""

    def test_generate_text_report(self):
        text = generate_text_report(SAMPLE_ISSUES, SAMPLE_STATS)
        assert 'Foo.java:42' in text
        assert 'Critical' in text
        assert 'if 条件逻辑反转' in text

    def test_empty_report(self):
        text = generate_text_report([], {'checked_files': 1, 'total_issues': 0,
                                          'total_files': 1, 'skipped_files': 0})
        assert '未发现' in text

    def test_generate_summary_json(self):
        json_str = generate_summary_json(SAMPLE_ISSUES, SAMPLE_STATS)
        data = json.loads(json_str)
        assert data['critical_count'] == 1
        assert data['major_count'] == 1
        assert len(data['hard_blocks']) == 1
