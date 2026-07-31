# Changelog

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
