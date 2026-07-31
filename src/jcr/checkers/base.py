"""
检查器基类 — 所有文件类型检查器的父类
"""

from pathlib import Path
from ..issue import get_template


class BaseChecker:
    """检查器基类，提供通用的 add_issue 方法"""

    def __init__(self, filepath, lines, content):
        self.filepath = filepath
        self.lines = lines
        self.content = content
        self.ext = Path(filepath).suffix.lower()
        self.filename = Path(filepath).name
        self.issues = []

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
