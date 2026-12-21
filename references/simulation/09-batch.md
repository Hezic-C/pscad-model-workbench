# 09 从工程改造到批量验证

**目标**：使每一列波形都可以回答「哪份模型、哪个故障、何处、何时、多少 Ω、哪个测点、有什么证据」。本流程内置原批量 v4.0.0 的控制与导出逻辑，不要求另装该技能。只要解释、盘点或空跑时，不接管 PSCAD。

```text
磁盘 .pscx ──只读探查──► 端口/变量/支路/通道可驱动吗？
                              ├─否─► 建模副本改造 → 单工况验证 → 再探查
                              └─是─► JSON → dry-run → safe 小样本
                                                     ├─只能 safe → 串行全量
                                                     └─可 fast → 同工况逐点对照
                                                                   ↓
            交付 ◄── 原始分片 + 配置 + Excel + 失败项 ◄── 确认实际支路再扩大
```

默认速度优先。核对新模型的参数和输出通道后，在专用实例直接运行全量 fast。以下空跑、pilot、safe 对照和波形验收是排错或专项验证路径。需要对照实际线路日志时加 `--verify-lines`。

## A. 先盘点，不要接到别人的会话

从技能根目录运行。只读操作不改工程，不要求已开 PSCAD。离线环境见 [01](../basic/01-start.md)。如果曾改结构，先用 [02](../basic/02-copy.md) 和 [05](05-run.md) 验收副本；转交给批量程序的始终是已核实的磁盘 `.pscx`，不是工作区名、`.psmx` 或 `.gf46`。

```powershell
$S=(Get-Location).Path
$P='D:\work\FourBoutest.pscx'  # 替换为已确认的工程路径
$C='D:\work\pilot.json'         # 替换为复制、核对过的配置
python -X utf8 "$S/scripts/pscad_probe.py" $P --assess
python -X utf8 "$S/scripts/pscad_probe.py" $P --json
# 可选：仅在确认生成代码与当前工程一致后
python -X utf8 "$S/scripts/pscad_probe.py" $P --fortran 'D:\work\FourBoutest.gf46\Main.f' --all
```

`--assess` 是启发式诊断。模块库中未实例化的开关也可能被计数；有 `.psmx` 不代表有当轮数据，缺少它也不代表没有 PGB。把探查的候选项与原理图和生成代码交叉核对。建立如下表，未知项不猜：

|目标|应找到什么|验证办法|
|---|---|---|
|档位 / 故障类型|原理图 ID → 面板 Control.link → 译码 → 目标开关与实际节点|只变档位；对比各支路导通量、故障电流和时刻，不能仅看互异的列名|
|故障电阻|有效支路的 `ROn` 引用 `$(Rf)`，或明确旧滑块/固定字段|只变 Rf，核对生成值，必要时在导通稳态用支路压降/电流复算；排除并联路径|
|距离|距离原点、目标线段、互补段、总长和实际日志名|只变距离；看两段 `Segment length` 和首波到达时间，不能只查全局变量表|
|信号|正负极、方向、单位、故障分量还是总量、通道号|打开本次 .inf/.infx；比对故障前基线和一次独立复算|

查 [映射详例](model-mapping.md)。如果确实写死，先按 [改造指南](model-retrofit.md) 改副本；若只需固定故障点，不必为扫电阻重建译码。

## B. 配置 → 空跑

从 [双端示例](../../assets/cases.example.json)、[四端简化示例](../../assets/fourboutest.cases.json) 或 [完整模型冷启动示例](../../assets/ttfault.cases.json) 选一个，复制到相应工程旁再改。后者有[专门的前置步骤](../cases/11-ttfault.md)。不要把示例原样用于别的工程。路径按 **JSON 文件位置** 解析。字段、去重和单位看 [配置详情](workflow.md)。

```powershell
python -X utf8 "$S/scripts/pscad_case_runner.py" $C --dry-run
python -X utf8 "$S/scripts/pscad_case_runner.py" $C --only pilot --mode safe --dry-run
python -X utf8 "$S/scripts/pscad_case_runner.py" $C --only pilot --mode fast --dry-run
```

第一条检查全量；`--only` 按组名子串筛选，不是工况名。核对展开总数、首末距离、两段之和、返程工况和档位。空跑不会开启求解器或证明通道存在、许可有效、线路可解或保护动作。**若工程由快照启动，或将写快照，或启用了内部多次运行，程序拒绝执行**。不要把启动标志改为 0 就开始跑；核对总时长、故障时间和初始化状态。

## C. 实机小样本和全量

只在用户要求实跑后执行。确认专用实例已打开、依赖库已载入、许可和编译器可用、没有未保存或在跑的项目。批量脚本不启动 PSCAD，不自动打开 `.pswx`。若需独立目录，先隔离全部依赖；外部文件写入的是不是固定绝对路径也要看。脚本默认在输入工程旁新建随机名工作副本及独立编译目录，原件不写；与原工程共享的外部资源不自动隔离。

```powershell
python -X utf8 "$S/scripts/pscad_case_runner.py" --check-env
$Port=18035  # 示例！换成本次确认的专用端口
python -X utf8 "$S/scripts/pscad_case_runner.py" $C --port $Port --mode safe --only pilot
# 先查 safe 波形；只有 fast 空跑支持且基准正确才继续
python -X utf8 "$S/scripts/pscad_case_runner.py" $C --port $Port --mode fast --verify-lines --only pilot
```

|模式|实际操作|边界|
|---|---|---|
|`safe`|从同一份 XML 模板出发，按 ID 和字段逐项写入并回读；重载、显式 build、run|可直接改元件；命名不是安全认证，仍须验证本次真实激励|
|`fast`|默认全局变量按差异写入回读，面板 Selector 用 `position()`，明确映射的档位 Slider 用 `value()`，再 `run()`|仍可能自动编译；不接受直接元件 `params`、旧 Rf 滑块或不唯一面板；Slider 快速路径先实机与 safe 对照|
|`auto`|运行前按整批结构选一种模式；无法快速控制就选 safe|不会验证物理正确性，也不会在运行错误后自动切换重跑|

小样本按 A→B→A′，基准与返回应一致，中间一次只改变一个因素。若计划扫距离也要试近端、远端；示例的 `pilot` 不包含另一个扫描组，先为距离另取小样本。比较两次的原始数据，不要比较四舍五入后的 Excel 极值。先按仪器分辨率、信号量纲和研究判据设容差：

```powershell
# 示例要求逐点相同；非零容差按同量纲信号另定，不能盲目放宽
python -X utf8 "$S/scripts/compare_batches.py" 'D:\results\run_safe' 'D:\results\run_fast' --atol 0 --rtol 0
# 参数和时序均验收后再跑全量；若 fast 不成立就显式用 safe
python -X utf8 "$S/scripts/pscad_case_runner.py" $C --port $Port --mode auto
python -X utf8 "$S/scripts/pscad_check_result.py" 'D:\results\run_actual\pilot.xlsx' --sheet Ub1
```

## D. 确认没有漏跑

1. 核对本次 `spec.json`、`progress.json`、各 `gNNN_cNNNNN` 子目录、运行日志和线路日志，按组名与工况名（不是顺序）对应原始波形；统计计划、已开始、成功、失败、未执行。`status=ok` 只证明计算与提取通过。
2. 检查各组 Excel，单通道一表，多通道每通道一表。时间列为秒，`exports` 保留通道→表名映射。默认极值筛查只看一个表；指定 `--sheet` 逐张查。极值几乎相同可提示复核，但不能单独判断参数失效。提取细节见 [API 与输出](pscad-api.md)。
3. 失败时按 [恢复清单](../debugging/pitfalls.md)；不得用上次波形填补。本工具不自动续跑。通过单独 JSON 补跑失败项，保留新旧结果索引。依 [交付单](../../assets/report.md) 汇报。没有正式仿真就明确写“仅结构检查/空跑/历史数据回读”。
