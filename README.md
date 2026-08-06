# Java Code Review (jcr)

独立于项目的 Java 代码质量检查平台 — 正则 + AST 双重引擎，零 Maven 依赖。

## 特性

- **零 Token 消耗的机械检查**：20+ 项正则规则覆盖命名、架构、MyBatis、异常、安全、死代码
- **AST 深度分析**：集成 PMD + SpotBugs，自动下载免配置
- **11 维度评分系统**：加权平均 + 硬性阻断规则
- **VCS 集成**：Git / SVN 双支持，自动检测变更文件
- **问题追踪**：生命周期管理 + 趋势可视化
- **调用图提取**：纯正则解析方法声明与调用关系，JSON 报告含 `call_graph` 字段
- **CI/CD 友好**：JSON 输出、退出码、--strict 模式
- **跨平台**：Windows / Linux / macOS

## 快速开始

### 安装

```bash
pip install java-code-review
```

### 基本使用

```bash
# 为当前项目生成配置
jcr init

# 完整检查（默认：正则 + AST + 调用图）
jcr scan --dir src/main/java/

# 快速检查（仅正则，适合提交前轻量自检）
jcr scan --quick --dir src/main/java/

# 仅检查 VCS 变更文件
jcr scan --changed

# 提交前阻断检查
jcr check --strict

# 安装 AST 依赖（首次执行完整检查时自动触发）
jcr setup
```

### 输出格式

```bash
# JSON 报告（供 CI/LLM 消费）
jcr scan --json-output report.json --dir src/main/java/

# 仅统计摘要
jcr scan --stats --changed

# 与历史基线对比增量
jcr scan --diff baseline.json --dir src/main/java/
```

JSON 报告包含 `call_graph` 字段，提供三种视图：

| 视图 | 说明 |
|------|------|
| `method_defs` | 方法声明 → 签名、文件位置 |
| `callees` | 方法声明 → 它调用了哪些方法 |
| `callers` | 方法声明 → 被哪些方法调用 |

供 LLM / CI 消费，用于影响范围分析，无需编译即可获取全项目调用关系。

## 命令参考

| 命令 | 说明 |
|------|------|
| `jcr scan [files]` | 扫描文件（默认正则 + AST + 调用图；`--quick` 跳过 AST） |
| `jcr check` | 提交前检查（VCS 自动检测） |
| `jcr track init` | 初始化问题追踪数据库 |
| `jcr track scan` | 扫描并追踪问题变化 |
| `jcr track trends` | 查看问题趋势 |
| `jcr dashboard` | 代码质量趋势面板 |
| `jcr setup` | 安装 AST 依赖（PMD + SpotBugs） |
| `jcr init` | 生成 .code-review-config.json + Claude Code Skill（自动） |
| `jcr status` | 查看工具状态 |

## 配置

运行 `jcr init` 生成 `.code-review-config.json`：

```json
{
  "project": { "name": "my-project", "java_version": "8" },
  "packages": {
    "mapper_pattern": "com.example.mapper",
    "controller_keyword": "controller",
    "service_keyword": "service"
  },
  "thresholds": {
    "max_params": 5
  },
  "checks": {
    "controller_import_mapper": true,
    "service_missing_transactional": true,
    "sql_injection": true,
    ...
  }
}
```

## 检查维度

| # | 维度 | 权重 | 引擎 |
|:---:|------|:---:|------|
| 1 | 规范检查 | 1.0 | Regex + PMD |
| 2 | 架构分层 | 1.5 | Regex |
| 3 | MyBatis 检查 | 2.0 | Regex |
| 4 | 异常处理 | 1.5 | Regex |
| 5 | 安全检查 | 3.0 | Regex + PMD + SpotBugs |
| 6 | 最佳实践 | 1.0 | Regex + SpotBugs |
| 7 | 拼写错误 | 1.0 | LLM |
| 8 | 死代码 | 1.5 | Regex |
| 9 | 逻辑错误 | 3.0 | PMD + SpotBugs + LLM |
| 10 | 严重性能 | 2.0 | PMD + SpotBugs + LLM |
| 11 | 线程安全 | 2.0 | SpotBugs + LLM |

## 评分等级

| 分数 | 等级 | 合入建议 |
|:---:|:---:|---------|
| 90-100 | ⭐ 优秀 | 可直接合入 |
| 80-89 | ✅ 良好 | 建议合入 |
| 70-79 | ⚠️ 需改进 | 修复 Major 问题后可合入 |
| 60-69 | 🔶 较差 | 必须修复所有 Major+ |
| <60 | 🔴 不合格 | 拒绝合入 |

## CI/CD 集成

### GitHub Actions

```yaml
- name: Code Review
  run: |
    pip install java-code-review
    jcr check --strict --since origin/main
```

### GitLab CI

```yaml
code-review:
  script:
    - pip install java-code-review
    - jcr check --strict --since origin/master
```

### Pre-commit Hook

```bash
# .git/hooks/pre-commit
jcr check --strict --staged
```

## 与 Claude Code 集成

运行 `jcr init` 即可自动生成 Claude Code Skill 文件到 `.claude/skills/code-review/SKILL.md`，无需手动操作。

之后在 Claude Code 中使用 `/code-review` 命令即可获得 LLM 深度语义分析。

如果只想单独生成 skill 文件（不生成 config）：

```bash
jcr init --force   # config 和 skill 均已存在时仍需 --force 才会覆盖
```

## 目录结构

```
java-code-review/
├── src/jcr/                    # Python 包
│   ├── checkers/               #   文件类型检查器
│   │   ├── base.py             #     检查器基类
│   │   ├── dispatcher.py       #     分发器（按扩展名路由）
│   │   ├── java.py             #     Java 检查器
│   │   ├── xml_mapper.py       #     MyBatis XML 检查器
│   │   ├── html.py             #     HTML/Thymeleaf 检查器
│   │   └── js.py               #     JavaScript 检查器
│   ├── engines/                #   AST 引擎
│   │   ├── setup.py            #     自动下载器
│   │   ├── pmd.py              #     PMD 封装
│   │   ├── spotbugs.py         #     SpotBugs 封装
│   │   └── callgraph.py        #     调用图提取（纯正则）
│   ├── reporters/              #   报告输出
│   │   ├── json_reporter.py    #     JSON 格式
│   │   └── text_reporter.py    #     终端文本格式
│   ├── config.py               #   配置管理
│   ├── issue.py                #   问题模板 + 评分模型
│   ├── false_positives.py      #   误报过滤
│   ├── vcs.py                  #   VCS 集成 (Git/SVN)
│   ├── tracker.py              #   问题追踪
│   ├── dashboard.py            #   趋势面板
│   ├── cli.py                  #   统一 CLI 入口
│   └── _skill.md               #   内置 Claude Code Skill
├── rules/                      # 工具规则文件
│   ├── pmd_rules.xml
│   ├── spotbugs_filter.xml
│   └── false-positive-patterns.json
├── skills/                     # Claude Code Skill（源文件）
│   └── code-review.md
├── tests/                      # 测试
└── docs/                       # 文档
```

## 依赖

| 依赖 | 说明 |
|------|------|
| Python 3.6+ | 运行所有脚本 |
| Java 8+ | AST 引擎（PMD/SpotBugs），可选 |
| PMD 6.55.0 | 首次运行 `--with-ast` 时自动下载 |
| SpotBugs 4.7.3 | 首次运行 `--with-ast` 时自动下载 |

## License

MIT
