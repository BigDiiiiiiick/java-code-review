"""
检查器基类 — 所有文件类型检查器的父类
"""

from pathlib import Path
from ..issue import get_template


class BaseChecker:
    """检查器基类，提供通用的 add_issue 方法"""

    def __init__(self, filepath, lines, content, changed_lines=None):
        self.filepath = filepath
        self.lines = lines
        self.content = content
        self.ext = Path(filepath).suffix.lower()
        self.filename = Path(filepath).name
        self.issues = []
        self.changed_lines = changed_lines  # set[int] or None

    def is_relevant_line(self, line_num):
        """判断某行是否在变更范围内

        changed_lines 为 None 时始终返回 True（全量扫描模式）。
        changed_lines 有值时仅在集合内才返回 True（行级过滤模式）。

        Args:
            line_num: 1-indexed 行号

        Returns:
            bool
        """
        if self.changed_lines is None:
            return True
        return line_num in self.changed_lines

    def add_issue(self, issue_id, line_num, extra=''):
        """添加一个检查问题

        Args:
            issue_id: 问题模板 ID（对应 issue.py 中的 ISSUE_TEMPLATES 键）
            line_num: 行号
            extra: 额外描述信息
        """
        template = get_template(issue_id)
        if not template:
            return
        issue = {
            'file': self.filepath,
            'line': line_num,
            'dimension': template['dimension'],
            'severity': template['severity'],
            'title': template['title'],
            'description': template['description'],
            'detail': extra,
            'issue_id': issue_id,
        }
        self.issues.append(issue)

    def check(self):
        """执行检查，子类必须实现"""
        raise NotImplementedError(
            f'{self.__class__.__name__} 必须实现 check() 方法'
        )
