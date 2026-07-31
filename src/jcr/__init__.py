"""
Java Code Review — 独立于项目的 Java 代码质量检查平台

用法:
    jcr scan --dir src/main/java/          # 扫描目录
    jcr scan --changed                     # 扫描 VCS 变更文件
    jcr scan --with-ast Foo.java           # 正则 + AST 完整检查
    jcr check --strict                     # 提交前检查（阻断模式）
    jcr track init                         # 初始化问题追踪
    jcr track scan --dir src/main/java/    # 扫描并追踪变化
    jcr track trends                       # 查看趋势
    jcr dashboard                          # 趋势面板
    jcr setup                              # 安装 AST 依赖
    jcr init                               # 为当前项目生成配置
"""

__version__ = "1.0.0"
