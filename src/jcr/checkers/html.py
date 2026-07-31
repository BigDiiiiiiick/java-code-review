"""
HTML/Thymeleaf 文件检查器
"""

import re
from .base import BaseChecker

# 编译正则
TH_UTEXT_RE = re.compile(r'th:utext\s*=')
INLINE_EVENT_RE = re.compile(r'\bon\w+\s*=\s*["\']')


class HtmlChecker(BaseChecker):
    """HTML/Thymeleaf 文件检查器 — XSS、内联事件"""

    def check(self):
        self._check_th_utext()
        self._check_inline_events()
        return self.issues

    def _check_th_utext(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            if TH_UTEXT_RE.search(line):
                self.add_issue('html_th_utext', i + 1,
                               f'使用 th:utext 存在 XSS 风险: {line.strip()}')

    def _check_inline_events(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            if INLINE_EVENT_RE.search(line):
                self.add_issue('inline_event_handler', i + 1,
                               f'内联事件处理器: {line.strip()}')
