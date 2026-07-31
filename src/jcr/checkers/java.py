"""
Java 文件检查器 — 正则级别的机械性检查
"""

import re
from .base import BaseChecker
from .. import config as jcr_config


# 编译正则
CLASS_NAME_RE = re.compile(r'\bclass\s+([A-Z][a-zA-Z0-9]*)\b')
SERVICE_CLASS_RE = re.compile(r'@Service')
TRANSACTIONAL_RE = re.compile(r'@Transactional')
RETURN_NULL_RE = re.compile(r'\breturn\s+null\s*;')
SYSTEM_OUT_RE = re.compile(r'\bSystem\.(out|err)\.print')
COMMENTED_CODE_RE = re.compile(
    r'^\s*//\s*(if|for|while|return|throw|public|private|protected|class|try|catch)\s',
    re.MULTILINE)


class JavaChecker(BaseChecker):
    """Java 文件检查器 — 命名、架构、异常、硬编码等"""

    # 排除的变量名单词
    EXCLUDED_SHORT_NAMES = {
        'id', 'no', 'ok', 'i', 'j', 'k', 'x', 'y', 'z',
        'sb', 'dt', 'vo', 'dto', 'bo', 'po', 'e', 'ex',
        'in', 'os', 'is', 'io', 'p0', 'p1', 'k1', 'v1',
    }

    def _find_method_boundaries(self):
        """查找方法边界，返回 [(start_line, end_line, method_name, param_count), ...]"""
        methods = []
        depth = 0
        method_start = None
        method_name = None
        start_depth = 0

        for i, line in enumerate(self.lines):
            stripped = line.strip()
            depth += line.count('{') - line.count('}')

            m = re.search(
                r'\b(public|protected|private)\s+(static\s+)?'
                r'(\w+(?:<[^>]*>)?)\s+(\w+)\s*\(([^)]*)\)\s*(?:throws\s+\w+(?:\s*,\s*\w+)*)?\s*\{',
                stripped
            )
            if m and method_start is None:
                method_name = m.group(4)
                params = m.group(5).strip()
                # param_count 仅在后续 _check_methods 中使用
                method_start = i
                start_depth = depth

            if method_start is not None and depth == start_depth - 1:
                methods.append((method_start + 1, i + 1, method_name, 0))
                method_start = None
                method_name = None

        return methods

    def check(self):
        self._check_file_length()
        self._check_class_name()
        self._check_methods()
        self._check_empty_catch()
        self._check_controller_import_mapper()
        self._check_service_transactional()
        self._check_return_null()
        self._check_system_out()
        self._check_hardcoded_values()
        self._check_commented_code()
        self._check_bad_variable_names()
        return self.issues

    def _check_file_length(self):
        cfg = jcr_config.load_config()
        limit = cfg['thresholds'].get('max_file_lines', 500)
        if len(self.lines) > limit:
            self.add_issue('file_too_long', 1,
                           f'文件共 {len(self.lines)} 行，超过 {limit} 行阈值，建议拆分')

    def _check_class_name(self):
        m = re.search(r'\bpublic\s+class\s+(\w+)', self.content)
        if m:
            name = m.group(1)
            if not name[0].isupper():
                self.add_issue('class_name_violation', 1,
                               f'类名 "{name}" 首字母应大写')

    def _check_methods(self):
        cfg = jcr_config.load_config()
        max_params = cfg['thresholds'].get('max_params', 5)
        max_ml = cfg['thresholds'].get('max_method_lines', 80)

        # 方法声明级别的检查
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()
            m = re.search(
                r'\b(public|protected|private)\s+'
                r'(\w+(?:<[^>]*>)?)\s+(\w+)\s*\(([^)]*)\)',
                stripped
            )
            if m:
                method_name = m.group(3)
                params = m.group(4).strip()
                return_type = m.group(2)

                # 构造方法跳过命名检查
                if stripped.startswith('//'):
                    pass
                elif return_type == '' and method_name[0].isupper():
                    pass
                elif not method_name[0].islower() and method_name[0] != '_' and method_name[0] != '$':
                    self.add_issue('method_name_violation', i + 1,
                                   f'方法名 "{method_name}" 应以小写字母开头')

                # 参数个数检查
                if params and params != '':
                    param_parts = params.split(',')
                    if len(param_parts) > max_params:
                        self.add_issue('too_many_params', i + 1,
                                       f'方法 "{method_name}" 有 {len(param_parts)} 个参数，超过 {max_params} 个')

        # 方法长度检查
        for start, end, name, _params in self._find_method_boundaries():
            method_lines = end - start
            if method_lines > max_ml:
                self.add_issue('method_too_long', start,
                               f'方法 "{name}" 共 {method_lines} 行，超过 {max_ml} 行阈值')

    def _check_empty_catch(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()
            if stripped.startswith('catch') and '{' in stripped:
                catch_lines = []
                j = i + 1
                depth = 1
                while j < len(self.lines) and depth > 0:
                    depth += self.lines[j].count('{') - self.lines[j].count('}')
                    if depth > 0:
                        catch_lines.append(self.lines[j].strip())
                    j += 1

                meaningful = [l for l in catch_lines
                              if l and not l.startswith('//') and not l.startswith('/*')
                              and not l.startswith('*')]

                if not meaningful:
                    self.add_issue('empty_catch_block', i + 1,
                                   'catch 块内无任何处理代码')
                elif (len(meaningful) == 1 and
                      (meaningful[0].startswith('log.') or
                       meaningful[0] == 'e.printStackTrace();')):
                    self.add_issue('catch_only_log', i + 1,
                                   f'catch 块仅包含日志/堆栈输出: {meaningful[0]}')

    def _check_controller_import_mapper(self):
        if not jcr_config.is_check_enabled('controller_import_mapper'):
            return
        cfg = jcr_config.load_config()
        ctrl_keyword = cfg['packages'].get('controller_keyword', 'controller')
        if ctrl_keyword in self.filepath.lower():
            # 确保 MAPPER_IMPORT_RE 已初始化
            jcr_config.load_config()
            for i, line in enumerate(self.lines):
                if not self.is_relevant_line(i + 1):
                    continue
                if jcr_config.MAPPER_IMPORT_RE and jcr_config.MAPPER_IMPORT_RE.search(line):
                    self.add_issue('controller_import_mapper', i + 1,
                                   f'Controller 直接导入 Mapper: {line.strip()}')

    def _check_service_transactional(self):
        if not jcr_config.is_check_enabled('service_missing_transactional'):
            return
        cfg = jcr_config.load_config()
        svc_keyword = cfg['packages'].get('service_keyword', 'service')
        if svc_keyword in self.filepath.lower():
            is_service = False
            has_transactional = False
            for line in self.lines:
                if SERVICE_CLASS_RE.search(line):
                    is_service = True
                if TRANSACTIONAL_RE.search(line):
                    has_transactional = True

            if is_service and not has_transactional:
                self.add_issue('service_missing_transactional', 1,
                               'Service 类未添加 @Transactional 注解')

    def _check_return_null(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()
            if stripped.startswith('//') or stripped.startswith('/*') or stripped.startswith('*'):
                continue
            if RETURN_NULL_RE.search(stripped):
                self.add_issue('return_null', i + 1,
                               f'方法返回 null: {stripped}')

    def _check_system_out(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            if SYSTEM_OUT_RE.search(line):
                self.add_issue('system_out_print', i + 1,
                               f'使用 System.out/err: {line.strip()}')

    def _check_hardcoded_values(self):
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()
            m = re.search(r'(?<![=\-+*/<>&|!(])\s(\d{3,})\s*(?![a-zA-Z0-9_])', stripped)
            if m and not stripped.startswith('//') and not stripped.startswith('*'):
                if not stripped.startswith('import') and not stripped.startswith('package') \
                        and not stripped.startswith('@'):
                    self.add_issue('hardcoded_value', i + 1,
                                   f'可能存在硬编码数值: {line.strip()}')

    def _check_commented_code(self):
        in_block_comment = False
        consecutive_comment_lines = 0

        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()

            if stripped.startswith('/*'):
                in_block_comment = True
            if '*/' in stripped:
                in_block_comment = False

            if COMMENTED_CODE_RE.search(stripped) and not in_block_comment:
                consecutive_comment_lines += 1
            else:
                if consecutive_comment_lines >= 2:
                    self.add_issue('commented_out_code', i - consecutive_comment_lines + 1,
                                   f'连续的注释代码片段（{consecutive_comment_lines} 行）')
                consecutive_comment_lines = 0

    def _check_bad_variable_names(self):
        cfg = jcr_config.load_config()
        excluded = set(cfg.get('excluded_short_names', self.EXCLUDED_SHORT_NAMES))
        for i, line in enumerate(self.lines):
            if not self.is_relevant_line(i + 1):
                continue
            stripped = line.strip()
            if stripped.startswith('//') or stripped.startswith('*') or stripped.startswith('import'):
                continue

            m = re.search(
                r'\b(?:String|int|long|double|float|boolean|'
                r'List|Map|Set|ArrayList|HashMap|BigDecimal|Date)\s*'
                r'(?:<[^>]*>)?\s+(\w+)\s*[=;]', stripped)
            if m:
                name = m.group(1)
                if name in excluded:
                    continue
                if len(name) <= 2 and name not in excluded:
                    self.add_issue('variable_name_issue', i + 1,
                                   f'变量名 "{name}" 过短（{len(name)} 个字符），应更有语义')
