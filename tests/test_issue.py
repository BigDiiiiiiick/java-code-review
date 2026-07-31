"""
测试 issue 模块 — 问题模板、评分系统
"""

from jcr.issue import (
    get_template, ISSUE_TEMPLATES,
    calculate_dimension_score, calculate_overall_score,
    check_hard_blocks, get_grade,
    CRITICAL, MAJOR, MINOR, SUGGESTION,
    DIMENSION_NAMES, DIMENSION_WEIGHTS,
)


class TestIssueTemplates:
    """测试问题模板"""

    def test_all_templates_exist(self):
        """所有模板应有必需的字段"""
        for issue_id, tpl in ISSUE_TEMPLATES.items():
            assert 'dimension' in tpl, f'{issue_id} 缺少 dimension'
            assert 'severity' in tpl, f'{issue_id} 缺少 severity'
            assert 'title' in tpl, f'{issue_id} 缺少 title'
            assert 'description' in tpl, f'{issue_id} 缺少 description'
            assert 1 <= tpl['dimension'] <= 11, f'{issue_id} 维度超出范围'

    def test_get_template_returns_none_for_unknown(self):
        """未知 ID 返回 None"""
        assert get_template('nonexistent_issue') is None

    def test_critical_issues(self):
        """Critical 级别的问题"""
        critical_ids = [
            'file_too_long', 'controller_import_mapper',
            'sql_dollar_injection', 'empty_catch_block',
            'html_th_utext',
        ]
        for iid in critical_ids:
            tpl = get_template(iid)
            assert tpl is not None, f'未找到模板: {iid}'
            assert tpl['severity'] == CRITICAL, f'{iid} 应为 CRITICAL 但为 {tpl["severity"]}'


class TestScoring:
    """测试评分系统"""

    def test_perfect_score(self):
        """无问题时满分 100"""
        score = calculate_dimension_score(1, [])
        assert score == 100

    def test_single_critical(self):
        """一个 Critical 扣 15 分"""
        issues = [{'severity': CRITICAL}]
        score = calculate_dimension_score(1, issues)
        assert score == 85

    def test_multiple_critical_no_cap(self):
        """Critical 无扣分上限"""
        issues = [{'severity': CRITICAL} for _ in range(7)]
        score = calculate_dimension_score(1, issues)
        assert score == 0  # 7 * 15 = 105, min 0

    def test_major_cap(self):
        """Major 扣分上限为 40"""
        issues = [{'severity': MAJOR} for _ in range(10)]
        score = calculate_dimension_score(1, issues)
        # 10 * 8 = 80, cap at 40, so score = 100 - 40 = 60
        assert score == 60

    def test_minor_cap(self):
        """Minor 扣分上限为 30"""
        issues = [{'severity': MINOR} for _ in range(15)]
        score = calculate_dimension_score(1, issues)
        # 15 * 3 = 45, cap at 30, so score = 100 - 30 = 70
        assert score == 70

    def test_suggestion_cap(self):
        """Suggestion 扣分上限为 10"""
        issues = [{'severity': SUGGESTION} for _ in range(20)]
        score = calculate_dimension_score(1, issues)
        # 20 * 1 = 20, cap at 10, so score = 100 - 10 = 90
        assert score == 90

    def test_mixed_severity(self):
        """混合严重程度的计算"""
        issues = [
            {'severity': CRITICAL},    # -15
            {'severity': CRITICAL},    # -15
            {'severity': MAJOR},       # -8
            {'severity': MINOR},       # -3
            {'severity': SUGGESTION},  # -1
        ]
        score = calculate_dimension_score(1, issues)
        assert score == 58  # 100 - 30 - 8 - 3 - 1


class TestOverallScore:
    """测试整体评分"""

    def test_all_perfect(self):
        """所有维度满分"""
        scores = {d: 100 for d in range(1, 12)}
        total = calculate_overall_score(scores)
        assert total == 100.0

    def test_java_weighted(self):
        """Java 文件使用全部 11 维度的权重"""
        scores = {d: 100 for d in range(1, 12)}
        # 降低安全检查（权重 3.0）
        scores[5] = 70
        total = calculate_overall_score(scores, '.java')
        # 总权重: 1.0*5 + 1.5*3 + 2.0*3 + 3.0*2 = 5 + 4.5 + 6 + 6 = 21.5
        # 加权得分: 100*1.0*4 (dim 1,6,7 + dim5=70) ...
        assert total < 100.0

    def test_html_dimensions(self):
        """HTML 文件只检查适用的维度"""
        scores = {
            1: 100, 5: 100, 6: 80, 7: 100, 8: 100,
            2: 50, 3: 50, 4: 50, 9: 50, 10: 50, 11: 50,
        }
        total = calculate_overall_score(scores, '.html')
        # HTML 适用维度: 1,5,6,7,8 → 权重: 1.0+3.0+1.0+1.0+1.5 = 7.5
        # 加权: 100*1.0 + 100*3.0 + 80*1.0 + 100*1.0 + 100*1.5 = 100+300+80+100+150 = 730
        # 得分: 730/7.5 = 97.3
        assert 95 < total < 100


class TestHardBlocks:
    """测试硬性阻断"""

    def test_no_issues_no_block(self):
        """无问题时不应阻断"""
        blocked, reasons = check_hard_blocks([], {})
        assert blocked is False

    def test_critical_blocks(self):
        """有 Critical 问题应阻断"""
        issues = [{'severity': CRITICAL}]
        blocked, reasons = check_hard_blocks(issues, {})
        assert blocked is True
        assert len(reasons) >= 1

    def test_low_security_score_blocks(self):
        """安全检查得分低于 70 应阻断"""
        blocked, reasons = check_hard_blocks([], {5: 50})
        assert blocked is True
        assert any('安全' in r for r in reasons)

    def test_low_logic_score_blocks(self):
        """逻辑错误得分低于 60 应阻断"""
        blocked, reasons = check_hard_blocks([], {9: 40})
        assert blocked is True
        assert any('逻辑' in r for r in reasons)


class TestGrade:
    """测试等级判定"""

    def test_excellent(self):
        grade, advice = get_grade(95)
        assert '优秀' in grade

    def test_good(self):
        grade, advice = get_grade(85)
        assert '良好' in grade

    def test_needs_improvement(self):
        grade, advice = get_grade(75)
        assert '改进' in grade

    def test_poor(self):
        grade, advice = get_grade(65)
        assert '较差' in grade

    def test_fail(self):
        grade, advice = get_grade(45)
        assert '不合格' in grade
