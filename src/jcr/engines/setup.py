"""
AST 引擎依赖下载器

首次运行时自动下载 PMD 和 SpotBugs 的独立分发包（CLI 版），
不依赖 Maven 插件，可在任何 Java 项目中使用。

用法:
    jcr setup              # 检查并下载缺失的工具
    jcr setup --force      # 强制重新下载
    jcr setup --status     # 查看当前状态
"""

import os
import sys
import zipfile
import shutil
import subprocess
from pathlib import Path

# ============================================================
# 路径配置
# ============================================================

# 工具安装目录：优先使用 JCR_HOME 环境变量，否则默认 ~/.jcr/
JCR_HOME = os.environ.get('JCR_HOME', os.path.join(os.path.expanduser('~'), '.jcr'))
BIN_DIR = Path(JCR_HOME) / 'bin'

# PMD: Java 8 兼容的最新版本
PMD_VERSION = '6.55.0'
PMD_DOWNLOAD_URL = (
    f'https://github.com/pmd/pmd/releases/download/'
    f'pmd_releases%2F{PMD_VERSION}/pmd-dist-{PMD_VERSION}-bin.zip'
)
PMD_DIR = BIN_DIR / f'pmd-{PMD_VERSION}'
PMD_ZIP = BIN_DIR / f'pmd-{PMD_VERSION}.zip'

# SpotBugs: Java 8 兼容的最新版本 (4.7.x)
SPOTBUGS_VERSION = '4.7.3'
SPOTBUGS_DOWNLOAD_URL = (
    f'https://github.com/spotbugs/spotbugs/releases/download/'
    f'{SPOTBUGS_VERSION}/spotbugs-{SPOTBUGS_VERSION}.zip'
)
SPOTBUGS_DIR = BIN_DIR / f'spotbugs-{SPOTBUGS_VERSION}'
SPOTBUGS_ZIP = BIN_DIR / f'spotbugs-{SPOTBUGS_VERSION}.zip'

# 规则文件路径（相对于 jcr 包）
_RULES_DIR = Path(__file__).parent.parent.parent.parent / 'rules'


def get_rules_dir():
    """获取规则文件目录"""
    if _RULES_DIR.exists():
        return str(_RULES_DIR)
    # 回退：相对于当前工作目录
    cwd_rules = Path(os.getcwd()) / 'rules'
    if cwd_rules.exists():
        return str(cwd_rules)
    return str(_RULES_DIR)


# ============================================================
# 工具函数
# ============================================================

def download_file(url, dest):
    """下载文件，带进度条"""
    try:
        from urllib.request import urlopen, Request
    except ImportError:
        from urllib2 import urlopen, Request

    print(f'  📥 下载: {url}')
    print(f'     保存到: {dest}')

    try:
        req = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        response = urlopen(req)
        total = int(response.headers.get('Content-Length', 0))
        downloaded = 0
        block_size = 8192

        with open(dest, 'wb') as f:
            while True:
                chunk = response.read(block_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    percent = min(100, downloaded * 100 // total)
                    bar = '█' * (percent // 5) + '░' * (20 - percent // 5)
                    sys.stderr.write(f'\r     [{bar}] {percent}%')
                    sys.stderr.flush()

        sys.stderr.write('\n')
        print(f'  ✅ 下载完成 ({downloaded / 1024 / 1024:.1f} MB)')
        return True
    except Exception as e:
        print(f'  ❌ 下载失败: {e}')
        return False


def extract_zip(zip_path, dest_dir):
    """解压 zip 文件"""
    print(f'  📦 解压: {Path(zip_path).name} → {Path(dest_dir).name}')
    try:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(dest_dir)
        print(f'  ✅ 解压完成')
        return True
    except Exception as e:
        print(f'  ❌ 解压失败: {e}')
        return False


# ============================================================
# 工具查找
# ============================================================

def find_pmd_jar():
    """找到 PMD 的 fat jar"""
    if not PMD_DIR.exists():
        return None
    for path in PMD_DIR.glob('**/pmd-*.jar'):
        return str(path)
    return None


def find_spotbugs_lib():
    """找到 SpotBugs 的 lib 目录"""
    if not SPOTBUGS_DIR.exists():
        return None
    lib_dir = SPOTBUGS_DIR / 'lib'
    if lib_dir.exists() and (lib_dir / 'spotbugs.jar').exists():
        return str(lib_dir)
    return None


def is_pmd_available():
    return PMD_DIR.exists() and find_pmd_jar() is not None


def is_spotbugs_available():
    return SPOTBUGS_DIR.exists() and find_spotbugs_lib() is not None


# ============================================================
# 环境检查
# ============================================================

def check_java():
    """检查 Java 是否可用"""
    try:
        result = subprocess.run(
            ['java', '-version'],
            capture_output=True, text=True, timeout=10
        )
        ver_output = result.stderr or result.stdout
        print(f'  ☕ Java: {ver_output.split(chr(10))[0].strip()}')
        return True
    except Exception:
        print('  ❌ 未找到 Java，请确认 java 在 PATH 中')
        return False


# ============================================================
# 安装逻辑
# ============================================================

def install_pmd(force=False):
    """下载并安装 PMD"""
    if PMD_DIR.exists() and not force:
        pmd_jar = find_pmd_jar()
        if pmd_jar:
            print(f'  ✅ PMD {PMD_VERSION} 已安装')
            return str(PMD_DIR), pmd_jar
        else:
            print(f'  ⚠️  PMD 目录存在但未找到可执行文件，重新下载')
            shutil.rmtree(PMD_DIR, ignore_errors=True)

    BIN_DIR.mkdir(parents=True, exist_ok=True)

    if not PMD_ZIP.exists() or force:
        if not download_file(PMD_DOWNLOAD_URL, PMD_ZIP):
            return None, None

    PMD_DIR.mkdir(parents=True, exist_ok=True)
    if not extract_zip(PMD_ZIP, PMD_DIR):
        return None, None

    pmd_jar = find_pmd_jar()
    if pmd_jar:
        print(f'  ✅ PMD {PMD_VERSION} 安装完成')
        return str(PMD_DIR), pmd_jar
    else:
        print(f'  ❌ 安装失败：找不到 PMD jar 文件')
        return None, None


def install_spotbugs(force=False):
    """下载并安装 SpotBugs"""
    if SPOTBUGS_DIR.exists() and not force:
        lib_path = find_spotbugs_lib()
        if lib_path:
            print(f'  ✅ SpotBugs {SPOTBUGS_VERSION} 已安装')
            return str(SPOTBUGS_DIR), lib_path
        else:
            print(f'  ⚠️  SpotBugs 目录存在但未找到可执行文件，重新下载')
            shutil.rmtree(SPOTBUGS_DIR, ignore_errors=True)

    BIN_DIR.mkdir(parents=True, exist_ok=True)

    if not SPOTBUGS_ZIP.exists() or force:
        if not download_file(SPOTBUGS_DOWNLOAD_URL, SPOTBUGS_ZIP):
            return None, None

    SPOTBUGS_DIR.mkdir(parents=True, exist_ok=True)
    if not extract_zip(SPOTBUGS_ZIP, SPOTBUGS_DIR):
        return None, None

    lib_path = find_spotbugs_lib()
    if lib_path:
        print(f'  ✅ SpotBugs {SPOTBUGS_VERSION} 安装完成')
        return str(SPOTBUGS_DIR), lib_path
    else:
        print(f'  ❌ 安装失败：找不到 SpotBugs jar 文件')
        return None, None


def cleanup_zips():
    """删除下载的 zip 文件释放空间"""
    for z in [PMD_ZIP, SPOTBUGS_ZIP]:
        if z.exists():
            z.unlink()
            print(f'  🗑️  清理: {z.name}')


def ensure_tools():
    """确保 PMD/SpotBugs 已安装，否则自动调用安装"""
    pmd_ready = is_pmd_available()
    spotbugs_ready = is_spotbugs_available()

    if pmd_ready and spotbugs_ready:
        return True

    print('🔧 首次使用，正在安装 AST 分析工具...')
    return _install_all()


def _install_all():
    """安装所有工具"""
    if not check_java():
        return False

    success = True

    print(f'\n--- PMD {PMD_VERSION} ---')
    _, pmd_jar = install_pmd(force=False)
    if not pmd_jar:
        success = False

    print(f'\n--- SpotBugs {SPOTBUGS_VERSION} ---')
    _, sb_lib = install_spotbugs(force=False)
    if not sb_lib:
        success = False

    cleanup_zips()

    if success:
        print('\n✅ 所有 AST 工具安装完成')
    else:
        print('\n⚠️  部分工具安装失败')

    return success


def status():
    """显示当前安装状态"""
    print('AST 引擎状态')
    print('=' * 50)
    print(f'  安装目录: {BIN_DIR}')

    check_java()

    print()
    if is_pmd_available():
        print(f'  ✅ PMD     {PMD_VERSION} — {PMD_DIR}')
    else:
        print(f'  ❌ PMD     {PMD_VERSION} — 未安装')

    if is_spotbugs_available():
        print(f'  ✅ SpotBugs {SPOTBUGS_VERSION} — {SPOTBUGS_DIR}')
    else:
        print(f'  ❌ SpotBugs {SPOTBUGS_VERSION} — 未安装')

    for z in [PMD_ZIP, SPOTBUGS_ZIP]:
        if z.exists():
            size_mb = z.stat().st_size / 1024 / 1024
            print(f'  📦 {z.name} ({size_mb:.1f} MB)')

    print('=' * 50)


def cmd_setup(args):
    """CLI 入口：安装 AST 依赖"""
    if args.status:
        status()
        return

    if args.clean:
        cleanup_zips()
        return

    if not check_java():
        print('\n❌ Java 不可用，无法运行 AST 工具。请确保 java 在 PATH 中。')
        sys.exit(1)

    success = True

    if not args.spotbugs_only:
        print(f'\n--- PMD {PMD_VERSION} ---')
        _, pmd_jar = install_pmd(force=args.force)
        if not pmd_jar:
            success = False

    if not args.pmd_only:
        print(f'\n--- SpotBugs {SPOTBUGS_VERSION} ---')
        _, sb_lib = install_spotbugs(force=args.force)
        if not sb_lib:
            success = False

    cleanup_zips()

    print()
    if success:
        print('✅ 所有 AST 工具安装完成')
    else:
        print('⚠️  部分工具安装失败，请检查网络连接后重试')
