"""
调用图提取 — 纯正则分析 Java 源码中的方法声明和调用关系

无需编译、无需 AST 解析器，正则直接处理源码文本。
结果追加到 JSON 报告的 call_graph 字段，供 LLM 进行影响范围分析。
"""

import re
import os
from collections import defaultdict

# ── 预编译正则 ─────────────────────────────────────────────

_PACKAGE_RE = re.compile(r'^\s*package\s+([\w.]+)\s*;')

_CLASS_RE = re.compile(
    r'(?:public\s+|protected\s+|private\s+)?'
    r'(?:abstract\s+|final\s+|static\s+)*'
    r'class\s+(\w+)',
)

# 方法签名：修饰符 + 返回类型 + name(params) + throws? + {
_METHOD_HEADER_RE = re.compile(
    r'(?:public|protected|private)\s+'
    r'(?:static\s+|final\s+|synchronized\s+|abstract\s+|native\s+)*'
    r'(?:<?\w+(?:\[\])?(?:<[^>]*>)?(?:\s*\.\s*\w+)*\s+)+'
    r'(\w+)\s*\(([^)]*)\)\s*(?:throws\s+[\w\s,]+)?\s*\{',
)

# 方法调用：(obj.)?name(...)
# 关键字排除用后置过滤处理，避免变长 look-behind
_CALL_RE = re.compile(r'(?:[\w.]+\.)?(\w+)\s*\(')

# Java 关键字（它们不可能作为方法调用名）
_JAVA_KEYWORDS = frozenset({
    'if', 'for', 'while', 'switch', 'catch', 'return', 'throw', 'new',
    'assert', 'synchronized', 'case', 'else', 'do', 'try', 'finally',
    'class', 'interface', 'enum', 'extends', 'implements', 'import',
    'package', 'super', 'this', 'instanceof', 'volatile', 'transient',
})


# ── 大括号匹配 ──────────────────────────────────────────────

def _find_closing_brace(lines, start_line):
    """从 start_line 开始，找到配对的 } 行号

    正确处理字符串字面量、字符字面量、行注释、块注释中的大括号。

    Returns:
        int: 闭合大括号所在行号（0-indexed），未找到返回 -1
    """
    depth = 0
    found_open = False
    in_string = False
    in_char = False
    in_line_comment = False
    in_block_comment = False

    for j in range(start_line, len(lines)):
        line = lines[j]
        i = 0
        while i < len(line):
            ch = line[i]

            if in_line_comment:
                break
            if in_block_comment:
                if ch == '*' and i + 1 < len(line) and line[i + 1] == '/':
                    in_block_comment = False
                    i += 2
                    continue
                i += 1
                continue
            if ch == '"' and not in_char:
                in_string = not in_string
                i += 1
                continue
            if in_string:
                if ch == '\\' and i + 1 < len(line):
                    i += 2
                    continue
                i += 1
                continue
            if ch == "'" and not in_string:
                in_char = not in_char
                i += 1
                continue
            if in_char:
                if ch == '\\' and i + 1 < len(line):
                    i += 2
                    continue
                i += 1
                continue
            if ch == '/' and i + 1 < len(line):
                if line[i + 1] == '/':
                    in_line_comment = True
                    break
                elif line[i + 1] == '*':
                    in_block_comment = True
                    i += 2
                    continue

            if ch == '{':
                found_open = True
                depth += 1
            elif ch == '}':
                depth -= 1
                if found_open and depth == 0:
                    return j

            i += 1

        in_line_comment = False

    return -1


def _get_body_range(lines, header_line):
    """获取方法/类体的大括号范围

    Returns:
        (open_line, close_line) 或 None
    """
    for j in range(header_line, min(header_line + 3, len(lines))):
        if '{' in lines[j]:
            close = _find_closing_brace(lines, j)
            if close >= 0:
                return (j, close)
    return None


# ── 注释/字符串去除 ─────────────────────────────────────────

def _strip_comments_and_strings(line):
    """去除行内的字符串字面量和注释，返回干净的代码文本"""
    result = []
    in_string = False
    in_char = False
    i = 0

    while i < len(line):
        ch = line[i]

        if ch == '/' and i + 1 < len(line):
            if line[i + 1] == '/':
                break  # 行注释 → 截断
            elif line[i + 1] == '*':
                # 块注释 → 跳到闭合
                i += 2
                while i < len(line):
                    if line[i] == '*' and i + 1 < len(line) and line[i + 1] == '/':
                        i += 2
                        break
                    i += 1
                continue

        if ch == '"' and not in_char:
            in_string = not in_string
            result.append(' ')
            i += 1
            continue
        if in_string:
            if ch == '\\' and i + 1 < len(line):
                i += 2
                continue
            result.append(' ')
            i += 1
            continue

        if ch == "'" and not in_string:
            in_char = not in_char
            result.append(' ')
            i += 1
            continue
        if in_char:
            if ch == '\\' and i + 1 < len(line):
                i += 2
                continue
            result.append(' ')
            i += 1
            continue

        result.append(ch)
        i += 1

    return ''.join(result)


# ── 方法调用提取 ────────────────────────────────────────────

def _extract_calls(lines, start_line, end_line):
    """从指定行范围内提取所有方法调用

    Returns:
        list[str]: 被调用的方法名列表（去重、排序）
    """
    calls = set()
    for j in range(start_line, end_line + 1):
        clean = _strip_comments_and_strings(lines[j])
        for m in _CALL_RE.finditer(clean):
            name = m.group(1)
            # 排除关键字和构造函数调用（new 后紧跟空格+类名+(）
            if name in _JAVA_KEYWORDS:
                continue
            # 检查是否紧跟在 new 后面
            prefix = clean[:m.start()].rstrip()
            if prefix.endswith('new'):
                continue
            calls.add(name)
    return sorted(calls)


# ── 参数解析 ────────────────────────────────────────────────

def _parse_params(param_str):
    """解析参数字符串，返回参数类型名列表"""
    if not param_str or param_str.strip() == '':
        return []
    params = []
    cleaned = _strip_generics(param_str)
    for p in cleaned.split(','):
        p = p.strip()
        if p:
            parts = p.split()
            if parts:
                type_parts = [x for x in parts if not x[0].islower() or x == '...']
                if type_parts:
                    params.append(type_parts[-1].rstrip('.'))
                elif parts:
                    params.append(parts[0])
    return params


def _strip_generics(text):
    """去除泛型参数中的逗号，避免 split(',') 误分割"""
    result = []
    depth = 0
    for ch in text:
        if ch == '<':
            depth += 1
            result.append(ch)
        elif ch == '>':
            depth -= 1
            result.append(ch)
        elif ch == ',' and depth > 0:
            result.append(';')
        else:
            result.append(ch)
    return ''.join(result)


# ── 主入口 ──────────────────────────────────────────────────

def extract_call_graph(files):
    """从 Java 文件列表中提取调用图

    Args:
        files: Java 源码文件路径列表

    Returns:
        dict: {
            'method_defs': {qname: {file, line, params}},
            'callees': {qname: [callee_name, ...]},
            'callers': {callee_name: [caller_qname, ...]},
        }
    """
    method_defs = {}
    callees = defaultdict(set)
    callers = defaultdict(set)

    for filepath in files:
        if not filepath.endswith('.java'):
            continue
        if not os.path.isfile(filepath):
            continue

        try:
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read().lstrip('﻿')
                lines = content.split('\n')
        except Exception:
            continue

        # 提取 package
        package = ''
        for line in lines[:20]:
            m = _PACKAGE_RE.match(line)
            if m:
                package = m.group(1)
                break

        classes = _find_classes(lines)

        for cls_info in classes:
            class_name = cls_info['name']
            fq_class = f'{package}.{class_name}' if package else class_name

            cls_body = cls_info.get('body_range')
            if not cls_body:
                continue

            cls_methods = _find_methods_in_class(
                lines, cls_body[0], cls_body[1], fq_class, class_name, filepath,
            )

            for m_info in cls_methods:
                qname = m_info['qualified_name']
                method_defs[qname] = {
                    'file': filepath,
                    'line': m_info['line'],
                    'params': m_info['params'],
                }
                for callee in m_info['calls']:
                    callees[qname].add(callee)
                    callers[callee].add(qname)

    return {
        'method_defs': {k: method_defs[k] for k in sorted(method_defs)},
        'callees': {k: sorted(v) for k, v in sorted(callees.items())},
        'callers': {k: sorted(v) for k, v in sorted(callers.items())},
    }


def _find_classes(lines):
    """找出文件中所有顶层类"""
    classes = []
    for i, line in enumerate(lines):
        clean = _strip_comments_and_strings(line)
        m = _CLASS_RE.search(clean)
        if not m:
            continue
        class_name = m.group(1)
        body = _get_body_range(lines, i)
        if body:
            classes.append({
                'name': class_name,
                'line': i,
                'body_range': body,
            })
    return classes


def _find_methods_in_class(lines, cls_open_line, cls_close_line, fq_class, class_name, filepath):
    """在类体范围内找出所有方法"""
    methods = []

    for i in range(cls_open_line + 1, cls_close_line):
        line = lines[i]
        clean = _strip_comments_and_strings(line)

        m = _METHOD_HEADER_RE.search(clean)
        if not m:
            continue

        method_name = m.group(1)
        params_str = m.group(2)

        if method_name in _JAVA_KEYWORDS:
            continue

        body = _get_body_range(lines, i)
        if not body:
            continue

        calls = _extract_calls(lines, body[0] + 1, body[1] - 1)
        params = _parse_params(params_str)
        qualified_name = f'{fq_class}.{method_name}'

        methods.append({
            'name': method_name,
            'qualified_name': qualified_name,
            'line': i + 1,
            'params': params,
            'calls': calls,
        })

    return methods
