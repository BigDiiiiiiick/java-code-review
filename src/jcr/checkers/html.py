"""
HTML/Thymeleaf 文件检查器
"""

import re
from .base import BaseChecker

# 编译正则
# th:utext 不进行 HTML 转义，存在 XSS 风险
TH_UTEXT_RE = re.compile(r'th:utext\s*=')
# 内联事件处理器 — 排除 data-on* 自定义属性避免误报
INLINE_EVENT_RE = re.compile(r'(?<!data-)\bon\w+\s*=\s*["\']')


class HtmlChecker(BaseChecker):
    """HTML/Thymeleaf 文件检查器 — XSS、内联事件"""

    def check(self):
        in_comment = False  # 追踪 <!-- --> 注释块

        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue

            stripped = line.strip()

            # 追踪 HTML 注释块状态
            if stripped.startswith('<!--'):
                in_comment = True
            if '-->' in stripped:
                in_comment = False
                continue

            if in_comment:
                continue

            # th:utext XSS 检查
            if TH_UTEXT_RE.search(stripped):
                self.add_issue('html_th_utext', i + 1,
                               f'使用 th:utext 存在 XSS 风险: {stripped}')

            # 内联事件处理器检查
            if INLINE_EVENT_RE.search(stripped):
                self.add_issue('inline_event_handler', i + 1,
                               f'内联事件处理器: {stripped}')

        return self.issues
