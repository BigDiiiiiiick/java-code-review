"""
集成测试 — 端到端验证完整的扫描流水线
"""

import os
import json
import tempfile
import subprocess
from pathlib import Path

SRC_DIR = Path(__file__).parent.parent

# Windows 下子进程使用 UTF-8 编码
_ENV = os.environ.copy()
_ENV['PYTHONIOENCODING'] = 'utf-8'


def _run(args, **kwargs):
    """运行子进程并处理编码"""
    return subprocess.run(
        args,
        capture_output=True, text=True,
        env=_ENV,
        encoding='utf-8', errors='replace',
        **kwargs
    )


class TestEndToEnd:
    """端到端测试"""

    def test_cli_help(self):
        """CLI help 可正常执行"""
        result = _run(
            ['python', '-m', 'jcr.cli', '--help'],
            cwd=str(SRC_DIR)
        )
        assert result.returncode == 0
        assert 'jcr' in (result.stdout or '')

    def test_cli_status(self):
        """jcr status 可正常执行"""
        result = _run(
            ['python', '-m', 'jcr.cli', 'status'],
            cwd=str(SRC_DIR)
        )
        assert result.returncode == 0
        assert 'Java Code Review' in (result.stdout or '')

    def test_scan_stats(self, tmp_path):
        """扫描返回合法的 JSON stats"""
        java_file = tmp_path / 'Test.java'
        java_file.write_text('''
public class Test {
    public void foo() {
        System.out.println("test");
    }
}
''', encoding='utf-8')
        result = _run(
            ['python', '-m', 'jcr.cli', 'scan', '--stats', str(java_file)],
            cwd=str(SRC_DIR)
        )
        assert result.returncode == 0
        # --stats 输出应为有效 JSON
        output = result.stdout.strip() if result.stdout else ''
        if output:
            data = json.loads(output)
            assert 'stats' in data

    def test_scan_json_output(self, tmp_path):
        """扫描并输出 JSON 文件"""
        java_file = tmp_path / 'Test.java'
        java_file.write_text('''
public class Test {
    public void foo() {
        System.out.println("test");
    }
}
''', encoding='utf-8')
        json_file = tmp_path / 'output.json'
        result = _run(
            ['python', '-m', 'jcr.cli', 'scan', '--json-output', str(json_file),
             str(java_file)],
            cwd=str(SRC_DIR)
        )
        assert result.returncode == 0
        assert json_file.exists()
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        assert data['tool'] == 'java-code-review'
        assert len(data['all_issues']) >= 1  # System.out 应被检测

    def test_empty_scan(self, tmp_path):
        """扫描无问题的文件"""
        java_file = tmp_path / 'Clean.java'
        java_file.write_text('''
/**
 * A clean class with no issues.
 */
public class Clean {
    private String name;

    public String getName() {
        return name;
    }
}
''', encoding='utf-8')
        result = _run(
            ['python', '-m', 'jcr.cli', 'scan', '--stats', str(java_file)],
            cwd=str(SRC_DIR)
        )
        assert result.returncode == 0
