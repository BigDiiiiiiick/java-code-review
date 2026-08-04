# Changelog

## [1.1.0] — 2026-08-04

### Added
- `jcr init` 自动生成 Claude Code Skill 文件（`.claude/skills/code-review/SKILL.md`）
- `--force` 选项可强制覆盖已有的 skill 文件
- 内置 `_skill.md` 随 pip 包分发，安装后无需手动下载

## [1.0.1] — 2026-08-04

### Fixed
- `HtmlChecker`: 修复 `\bon\w+` 正则误报——`data-on*` 自定义属性不再被标记为内联事件
- `dispatcher`: 修复 `.xml` 文件在预过滤和分析阶段各被打开一次 `is_mapper_xml()`，现复用检查器类避免重复 I/O

### Changed
- `HtmlChecker.check()`: 两次遍历合并为一次；新增 `<!-- -->` 注释块过滤
- `dispatcher.analyze_files()`: 提取 `_report_progress()` / `_report_done()` 统一进度报告
- `dispatcher`: `import sys` 去重（5 处 → 文件顶部 1 处）
- `dispatcher`: `future.result()` 增加异常保护，单个文件失败不影响整批扫描
- `dispatcher`: `future_map` 字典改列表（value 未被使用）

## [1.0.0] — 2026-07-31

### Added
- 正则引擎：20+ 项机械性代码检查（Java/XML/HTML/JS）
- AST 引擎：集成 PMD 6.55.0 + SpotBugs 4.7.3（自动下载）
- 11 维度评分系统 + 硬性阻断规则
- VCS 集成：Git / SVN 双支持，自动检测变更文件
- 问题生命周期追踪 + 趋势可视化面板
- 误报过滤规则（精确抑制 + glob 模式）
- 统一 CLI（`jcr`）：7 个子命令
- Claude Code Skill 集成（`skills/code-review.md`）
- JSON / 文本双格式报告输出
- 完整单元测试（58 个用例）
- `pip install` 一键安装

### Changed
- 从 pltbls 项目的 `.claude/tools/code-review/` 提取为独立项目
- 代码重构：单文件 → 17 个模块化文件
- AST 工具安装路径：`engine/bin/` → `~/.jcr/bin/`（全局共享）
- 配置管理：支持多路径自动发现 + `jcr init` 自动生成
- CLI 统一：替代原有的 `run.sh`/`run.bat` + 多个独立 argparse
