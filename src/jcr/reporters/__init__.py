"""
报告器模块 — 多种格式的检查结果输出
"""

from .json_reporter import output_json
from .text_reporter import generate_text_report, summarize

__all__ = [
    'output_json',
    'generate_text_report',
    'summarize',
]
