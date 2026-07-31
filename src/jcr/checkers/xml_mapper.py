"""
MyBatis Mapper XML 文件检查器
"""

import re
from .base import BaseChecker

# 编译正则
SQL_DOLLAR_RE = re.compile(r'\$\{[^}]+\}')
WHERE_1_1_RE = re.compile(r'(WHERE|where)\s+1\s*=\s*1', re.IGNORECASE)
SELECT_STAR_RE = re.compile(r'\bSELECT\s+\*\s+FROM\b', re.IGNORECASE)


class XmlMapperChecker(BaseChecker):
    """MyBatis Mapper XML 文件检查器 — SQL 注入、反模式"""

    def check(self):
        self._check_sql_injection()
        self._check_where_one_one()
        self._check_select_star()
        return self.issues

    def _check_sql_injection(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            if SQL_DOLLAR_RE.search(line):
                self.add_issue('sql_dollar_injection', i + 1,
                               f'SQL 中使用 ${{}} 可能存在注入风险: {line.strip()}')

    def _check_where_one_one(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            if WHERE_1_1_RE.search(line):
                self.add_issue('where_one_equals_one', i + 1,
                               f'使用 WHERE 1=1 反模式: {line.strip()}')

    def _check_select_star(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            if SELECT_STAR_RE.search(line):
                self.add_issue('select_star', i + 1,
                               f'使用 SELECT *: {line.strip()}')
