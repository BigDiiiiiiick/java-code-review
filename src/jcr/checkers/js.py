"""
JavaScript 文件检查器
"""

import re
from .base import BaseChecker

COMMENTED_CODE_RE = re.compile(
    r'^\s*//\s*(if|for|while|return|throw|public|private|protected|class|try|catch)\s',
    re.MULTILINE)


class JsChecker(BaseChecker):
    """JavaScript 文件检查器 — 命名、死代码"""

    def check(self):
        self._check_variable_names()
        self._check_commented_code()
        return self.issues

    def _check_variable_names(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()
            if stripped.startswith('//') or stripped.startswith('/*') or stripped.startswith('*'):
                continue
            m = re.search(r'\b(?:var|let|const)\s+(\w{1,2})\b', stripped)
            if m and m.group(1) not in ('i', 'j', 'k', 'el', 'id', 'no', 'ok'):
                self.add_issue('variable_name_issue', i + 1,
                               f'变量名 "{m.group(1)}" 过短，应更有语义')

    def _check_commented_code(self):
        consecutive_comments = 0
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()
            if COMMENTED_CODE_RE.search(stripped):
                consecutive_comments += 1
            else:
                if consecutive_comments >= 2:
                    self.add_issue('commented_out_code', i - consecutive_comments + 1,
                                   f'连续的注释代码片段（{consecutive_comments} 行）')
                consecutive_comments = 0
