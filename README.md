# pscad-model-workbench

PSCAD 5.x（EMTDC）模型与控制验证工作台 —— 一个 Agent Skill。用于在 PSCAD 5.x 中读懂、复制和修改工程，调试 MMC / 混合桥控制器与 Fortran，实现故障穿越或主动注入试验，运行 EMTDC，扫描故障参数，校核行波、功率和仿真数据。

- 适用范围：`.pscx` / `.pswx` 实作、PSCAD 技巧、论文策略向模型迁移
- 不适用：纯文献综述、通用绘图、PSCAD 4 自动化
- 版本：3.0.0（见 `SKILL.md` 元数据）

## 安装

将整个目录放入 Agent 的技能目录即可，例如：

```bash
# WorkBuddy（用户级）
~/.workbuddy/skills/pscad-model-workbench/
# Claude Code
~/.claude/skills/pscad-model-workbench/
```

确保 `SKILL.md` 位于该目录根部。

## 目录结构

| 路径 | 内容 |
|---|---|
| `SKILL.md` | 技能入口与按任务查阅索引 |
| `references/basic/` | 入门、盘点与副本、读图与元件、PSCAD V5 操作卡 |
| `references/controller/` | 通用控制改造、控制器架构、混合桥调制、论文复现 |
| `references/protection/` | 故障穿越状态机、主动注入 |
| `references/cases/` | 混合桥分极功率、主动注入实训、四端行波案例 |
| `references/simulation/` | 运行、批跑、模型映射、改造、PSCAD API、快照 |
| `references/analysis/` | 波形验收、控制器日志 |
| `references/debugging/` | 编译/运行排错、控制器诊断、常见坑 |
| `assets/` | 案例配置、Fortran 模板、交接单与交付单模板 |
| `scripts/` | 自检、批跑、探针、波形与控制日志分析脚本 |
| `agents/openai.yaml` | 技能代理元数据 |

## 快速自检

```bash
python -B -X utf8 scripts/check_skill.py   # 不启动 PSCAD
```

## 备注

运行 `scripts/` 下的探针与仿真脚本需要本机安装 PSCAD 5.x 及有效许可证；批跑结果默认导出为 Excel。
