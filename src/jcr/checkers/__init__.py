"""
检查器模块 — 各文件类型的代码检查器
"""

from .base import BaseChecker
from .java import JavaChecker
from .xml_mapper import XmlMapperChecker
from .html import HtmlChecker
from .js import JsChecker
from .dispatcher import get_checker, is_mapper_xml, CHECKER_MAP, analyze_file

__all__ = [
    'BaseChecker',
    'JavaChecker',
    'XmlMapperChecker',
    'HtmlChecker',
    'JsChecker',
    'get_checker',
    'is_mapper_xml',
    'CHECKER_MAP',
    'analyze_file',
]
