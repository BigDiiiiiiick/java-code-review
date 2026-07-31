"""
问题模板定义 — 所有检查项的问题类型、严重程度、维度映射
"""

# 严重程度常量
CRITICAL = 'critical'
MAJOR = 'major'
MINOR = 'minor'
SUGGESTION = 'suggestion'

# 维度名称映射
DIMENSION_NAMES = {
    1: '规范检查',
    2: '架构分层',
    3: 'MyBatis检查',
    4: '异常处理',
    5: '安全检查',
    6: '最佳实践',
    7: '拼写错误',
    8: '死代码',
    9: '逻辑错误',
    10: '严重性能',
    11: '线程安全',
}

# 维度权重
DIMENSION_WEIGHTS = {
    5: 3.0,   # 安全检查 — 致命
    9: 3.0,   # 逻辑错误 — 致命
    3: 2.0,   # MyBatis检查 — 高
    10: 2.0,  # 严重性能 — 高
    11: 2.0,  # 线程安全 — 高
    2: 1.5,   # 架构分层 — 中
    4: 1.5,   # 异常处理 — 中
    8: 1.5,   # 死代码 — 中
    1: 1.0,   # 规范检查 — 低
    6: 1.0,   # 最佳实践 — 低
    7: 1.0,   # 拼写错误 — 低
}

# 严重程度扣分规则
SEVERITY_SCORES = {
    CRITICAL: {'deduction': 15, 'cap': float('inf')},
    MAJOR: {'deduction': 8, 'cap': 40},
    MINOR: {'deduction': 3, 'cap': 30},
    SUGGESTION: {'deduction': 1, 'cap': 10},
}

# 硬性阻断规则
HARD_BLOCK_RULES = {
    'any_critical': True,
    'dimension_min_scores': {
        5: 70,   # 安全检查维度得分 < 70 → 阻断
        9: 60,   # 逻辑错误维度得分 < 60 → 阻断
    },
}

# 评分等级
GRADE_THRESHOLDS = [
    (90, '⭐ 优秀', '可直接合入'),
    (80, '✅ 良好', '建议合入，Minor/Suggestion 问题后续修复'),
    (70, '⚠️ 需改进', '修复 Major 问题后可合入'),
    (60, '🔶 较差', '必须修复所有 Major+ 问题，重新评审'),
    (0, '🔴 不合格', '拒绝合入，需全面整改'),
]

# 文件类型适用的维度
FILE_TYPE_DIMENSIONS = {
    '.java': [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
    '.xml': [1, 3, 5, 7, 8, 9],
    '.html': [1, 5, 6, 7, 8],
    '.js': [1, 5, 6, 7, 8, 9],
}


def create_issue_template(issue_id, dimension, severity, title, description):
    """创建问题模板"""
    return {
        'issue_id': issue_id,
        'dimension': dimension,
        'severity': severity,
        'title': title,
        'description': description,
    }


# ============================================================
# 问题模板注册表
# ============================================================

ISSUE_TEMPLATES = {
    # ===== 规范检查 (dimension 1) =====
    'file_too_long': create_issue_template(
        'file_too_long', 1, CRITICAL,
        '文件行数超过阈值',
        '单个类文件不应超过阈值行数，应拆分为多个类'
    ),
    'class_name_violation': create_issue_template(
        'class_name_violation', 1, MINOR,
        '类名不符合大驼峰规范',
        '类名应使用 UpperCamelCase'
    ),
    'method_name_violation': create_issue_template(
        'method_name_violation', 1, MINOR,
        '方法名不符合小驼峰规范',
        '方法名应使用 lowerCamelCase'
    ),
    'method_too_long': create_issue_template(
        'method_too_long', 1, MINOR,
        '方法超过阈值行数',
        '单个方法不应超过阈值行数，应拆分为多个方法'
    ),
    'too_many_params': create_issue_template(
        'too_many_params', 1, MINOR,
        '参数超过阈值个数',
        '方法参数不应超过阈值个数，应封装为参数对象'
    ),
    'variable_name_issue': create_issue_template(
        'variable_name_issue', 1, SUGGESTION,
        '变量命名不规范',
        '变量名应具有明确语义'
    ),
    'bad_variable_name': create_issue_template(
        'bad_variable_name', 1, SUGGESTION,
        '变量名过于简短或随意',
        '避免使用无意义的变量名'
    ),

    # ===== 架构分层 (dimension 2) =====
    'controller_import_mapper': create_issue_template(
        'controller_import_mapper', 2, CRITICAL,
        'Controller 层直接引用 Mapper',
        'Controller 不应直接调用 Mapper，应通过 Service 层调用'
    ),
    'service_missing_transactional': create_issue_template(
        'service_missing_transactional', 2, MAJOR,
        'Service 类缺少 @Transactional 注解',
        'Service 层方法应添加事务注解'
    ),

    # ===== MyBatis 检查 (dimension 3) =====
    'sql_dollar_injection': create_issue_template(
        'sql_dollar_injection', 3, CRITICAL,
        'SQL 使用 ${} 存在注入风险',
        '应使用 #{} 进行参数绑定，${} 仅用于动态表名/列名'
    ),
    'where_one_equals_one': create_issue_template(
        'where_one_equals_one', 3, MINOR,
        '使用 WHERE 1=1 反模式',
        '应使用 <where> 标签代替 WHERE 1=1'
    ),
    'select_star': create_issue_template(
        'select_star', 3, MINOR,
        '使用 SELECT * 查询',
        '应明确列出所需列名，避免查询不必要的字段'
    ),

    # ===== 异常处理 (dimension 4) =====
    'empty_catch_block': create_issue_template(
        'empty_catch_block', 4, CRITICAL,
        '空 catch 块（吞掉异常）',
        'catch 块内无任何处理逻辑，异常被静默吞掉'
    ),
    'catch_only_log': create_issue_template(
        'catch_only_log', 4, MAJOR,
        'catch 块仅记录日志但未处理',
        '应抛出业务异常或进行错误返回，不能仅记录日志后继续执行'
    ),

    # ===== 安全检查 (dimension 5) =====
    'html_th_utext': create_issue_template(
        'html_th_utext', 5, CRITICAL,
        '使用 th:utext 存在 XSS 风险',
        'th:utext 不进行 HTML 转义，可能导致 XSS 攻击'
    ),
    'inline_event_handler': create_issue_template(
        'inline_event_handler', 5, MINOR,
        'HTML 内联事件处理器',
        '应避免使用内联事件（onclick/onerror 等），使用 JS 事件绑定'
    ),

    # ===== 最佳实践 (dimension 6) =====
    'hardcoded_value': create_issue_template(
        'hardcoded_value', 6, MINOR,
        '硬编码常量值',
        '应将常量提取为类常量或配置项'
    ),
    'system_out_print': create_issue_template(
        'system_out_print', 6, MINOR,
        '使用 System.out/err 打印',
        '应使用日志框架（log.info/error）代替 System.out'
    ),
    'return_null': create_issue_template(
        'return_null', 6, MAJOR,
        '方法返回 null',
        '应返回空集合或 Optional，避免调用方 NPE'
    ),

    # ===== 死代码 (dimension 8) =====
    'commented_out_code': create_issue_template(
        'commented_out_code', 8, MINOR,
        '存在注释掉的代码',
        '注释掉的代码应删除，除非有明确保留意图的注释说明'
    ),
}


def get_template(issue_id):
    """获取问题模板"""
    return ISSUE_TEMPLATES.get(issue_id)


def calculate_dimension_score(dimension, issues):
    """计算单个维度的得分

    Args:
        dimension: 维度编号
        issues: 该维度的问题列表，每个问题有 severity 字段

    Returns:
        int: 维度得分 (0-100)
    """
    deduction = {CRITICAL: 0, MAJOR: 0, MINOR: 0, SUGGESTION: 0}

    for iss in issues:
        sev = iss['severity']
        if sev in deduction:
            deduction[sev] += SEVERITY_SCORES[sev]['deduction']

    # Major 扣分上限
    capped_major = min(deduction[MAJOR], SEVERITY_SCORES[MAJOR]['cap'])
    # Minor 扣分上限
    capped_minor = min(deduction[MINOR], SEVERITY_SCORES[MINOR]['cap'])
    # Suggestion 扣分上限
    capped_sug = min(deduction[SUGGESTION], SEVERITY_SCORES[SUGGESTION]['cap'])

    total = deduction[CRITICAL] + capped_major + capped_minor + capped_sug
    return max(0, 100 - total)


def calculate_overall_score(dimension_scores, file_type='.java'):
    """计算加权总分

    Args:
        dimension_scores: {dimension_id: score}
        file_type: 文件类型扩展名

    Returns:
        float: 加权总分 (0-100)
    """
    applicable_dims = FILE_TYPE_DIMENSIONS.get(file_type, [1, 5, 6, 7, 8, 9])

    total_weight = 0
    weighted_sum = 0

    for dim in applicable_dims:
        weight = DIMENSION_WEIGHTS.get(dim, 1.0)
        score = dimension_scores.get(dim, 100)
        total_weight += weight
        weighted_sum += score * weight

    if total_weight == 0:
        return 100.0

    return round(weighted_sum / total_weight, 1)


def get_grade(score):
    """根据分数返回等级"""
    for threshold, grade, advice in GRADE_THRESHOLDS:
        if score >= threshold:
            return grade, advice
    return GRADE_THRESHOLDS[-1][1], GRADE_THRESHOLDS[-1][2]


def check_hard_blocks(issues, dimension_scores):
    """检查是否存在硬性阻断

    Returns:
        (is_blocked: bool, reasons: list[str])
    """
    reasons = []

    # 检查任何 Critical
    critical_issues = [i for i in issues if i['severity'] == CRITICAL]
    if critical_issues:
        reasons.append(f'存在 {len(critical_issues)} 个 Critical 问题 → 阻断合入')

    # 检查维度最低分
    for dim, min_score in HARD_BLOCK_RULES['dimension_min_scores'].items():
        score = dimension_scores.get(dim, 100)
        if score < min_score:
            reasons.append(
                f'{DIMENSION_NAMES.get(dim, f"维度{dim}")} 得分 {score} < {min_score} → 阻断合入'
            )

    return len(reasons) > 0, reasons
