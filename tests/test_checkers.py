"""
测试 checkers 模块 — 各文件类型检查器
"""

import os
from jcr.checkers.dispatcher import analyze_file, is_mapper_xml, get_checker
from jcr.checkers.java import JavaChecker
from jcr.checkers.xml_mapper import XmlMapperChecker
from jcr.checkers.html import HtmlChecker


class TestJavaChecker:
    """测试 Java 检查器"""

    def test_sample_bad_file(self, sample_java):
        """SampleBad.java 应检测到多种问题"""
        issues = analyze_file(sample_java)
        issue_ids = {i['issue_id'] for i in issues}

        # 应检测到的问题
        assert 'too_many_params' in issue_ids, f'应检测到参数过多, 但只发现: {issue_ids}'
        assert 'system_out_print' in issue_ids, f'应检测到 System.out, 但只发现: {issue_ids}'
        assert 'return_null' in issue_ids, f'应检测到 return null, 但只发现: {issue_ids}'
        assert 'empty_catch_block' in issue_ids, f'应检测到空 catch, 但只发现: {issue_ids}'
        assert 'hardcoded_value' in issue_ids, f'应检测到硬编码, 但只发现: {issue_ids}'
        assert 'method_name_violation' in issue_ids, f'应检测到方法命名问题, 但只发现: {issue_ids}'
        assert 'commented_out_code' in issue_ids, f'应检测到注释掉的代码, 但只发现: {issue_ids}'

    def test_severity_levels(self, sample_java):
        """验证严重程度正确"""
        issues = analyze_file(sample_java)

        severity_map = {i['issue_id']: i['severity'] for i in issues}

        assert severity_map.get('empty_catch_block') == 'critical'
        assert severity_map.get('too_many_params') == 'minor'
        assert severity_map.get('system_out_print') == 'minor'
        assert severity_map.get('return_null') == 'major'
        assert severity_map.get('method_name_violation') == 'minor'

    def test_dimension_assignment(self, sample_java):
        """验证维度分配正确"""
        issues = analyze_file(sample_java)

        dim_map = {i['issue_id']: i['dimension'] for i in issues}

        assert dim_map.get('empty_catch_block') == 4  # 异常处理
        assert dim_map.get('return_null') == 6  # 最佳实践
        assert dim_map.get('too_many_params') == 1  # 规范检查
        assert dim_map.get('system_out_print') == 6  # 最佳实践

    def test_controller_import_mapper(self, user_controller):
        """Controller 引用 Mapper 应被检测"""
        issues = analyze_file(user_controller)
        issue_ids = {i['issue_id'] for i in issues}
        assert 'controller_import_mapper' in issue_ids

    def test_service_missing_transactional(self, user_service):
        """Service 缺少 @Transactional 应被检测"""
        issues = analyze_file(user_service)
        issue_ids = {i['issue_id'] for i in issues}
        assert 'service_missing_transactional' in issue_ids

    def test_nonexistent_file(self):
        """不存在的文件应返回错误"""
        issues = analyze_file('/nonexistent/file.java')
        assert len(issues) == 1
        assert issues[0]['severity'] == 'error'

    def test_empty_python_file(self, tmp_path):
        """非 Java 文件应被跳过"""
        py_file = tmp_path / 'test.py'
        py_file.write_text('print("hello")')
        issues = analyze_file(str(py_file))
        assert len(issues) == 0


class TestXmlMapperChecker:
    """测试 XML Mapper 检查器"""

    def test_sql_injection_detected(self, user_mapper_xml):
        """${} 应被检测"""
        issues = analyze_file(user_mapper_xml)
        issue_ids = {i['issue_id'] for i in issues}

        assert 'sql_dollar_injection' in issue_ids
        assert 'where_one_equals_one' in issue_ids

        # SELECT * 在 searchWithOneEqualsOne 和 findByDynamicColumn 中都有
        select_star_issues = [i for i in issues if i['issue_id'] == 'select_star']
        assert len(select_star_issues) >= 2

    def test_is_mapper_xml(self, user_mapper_xml):
        """应正确识别 Mapper XML"""
        assert is_mapper_xml(user_mapper_xml) is True

    def test_non_mapper_xml_skipped(self, tmp_path):
        """非 Mapper XML 应被跳过"""
        pom = tmp_path / 'pom.xml'
        pom.write_text('<project></project>')
        assert is_mapper_xml(str(pom)) is False
        checker = get_checker(str(pom))
        assert checker is None


class TestHtmlChecker:
    """测试 HTML 检查器"""

    def test_th_utext_detected(self, sample_html):
        """th:utext 应被检测"""
        issues = analyze_file(sample_html)
        issue_ids = {i['issue_id'] for i in issues}

        assert 'html_th_utext' in issue_ids
        assert 'inline_event_handler' in issue_ids

    def test_xss_is_critical(self, sample_html):
        """XSS 问题应为 Critical"""
        issues = analyze_file(sample_html)
        utext_issues = [i for i in issues if i['issue_id'] == 'html_th_utext']
        assert len(utext_issues) > 0
        assert utext_issues[0]['severity'] == 'critical'


class TestFileLineInfo:
    """测试行号信息"""

    def test_issue_has_file_info(self, sample_java):
        """每个问题应有文件和行号信息"""
        issues = analyze_file(sample_java)
        for issue in issues:
            assert 'file' in issue
            assert 'line' in issue
            assert isinstance(issue['line'], int)
