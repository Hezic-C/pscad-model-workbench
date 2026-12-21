# 配置速查：参数、分组与复现

## 最小案例

以 [TwoEndCableOHLai](../../assets/cases.example.json) 为例，D 从架空线与电缆接点沿 Tline1 算起，不是从 Utb1 算起；未改的电缆取源文件值。以下为相同模型的扫描写法：

```json
{
  "project":"TwoEndCableOHLai.pscx", "output_dir":"batch_results", "mode":"safe",
  "channels":["Utb1","Usb1"], "components":{"fault_location":370408280}, "rf_global":"Rf",
  "sweeps":[{"name":"pilot_PG3","location":5,"rf":20,
    "distance":{"var":"Tline1","complement":"Tline2","total":200,"list":[50,120]}}]
}
```

展开应得 `50+150`、`120+80` km，各 20 Ω、档位 5；两个通道、一个工作簿。JSON 用双引号、路径用正斜线或双反斜线、不写注释。所有数字需有物理意义，设置前核实单位。

|字段|写法与陷阱|
|---|---|
|`project` / `output_dir`|必填；相对配置文件。`work_copy` 只作命名前缀；`workspace` 不自动加载。`port` 可被命令行覆盖，本机仅一个候选端口时仍应先确认。|
|`components.fault_location`|**原理图**元件 ID；`location` 是整数档位，不是公里数。Selector 按 1..NDP，位置→输出值还要查 F1..Fn。`components.selector` 可显式指定面板 ID。|
|`components.slider`|仅针对用 `master:var` 充当离散档位的工程，值为**面板** Slider ID，配合 `fault_location` 使用。Min/Max 外拒绝。缺少显式映射自动走 safe。不是通用连续滑块扫描入口。|
|`rf_global` / `rf`|前者为全局变量名，后者为每个工况的 Ω 数；或直接填 `globals.Rf`，不要双写。未指定时只在检测到故障开关 `ROn` 直接引用 `$(Rf)` 时尝试推断。`components.rf` 是旧电阻滑块的原理图 ID，只走 safe。|
|`cases`|用 `cases_name` 定组名；每项有唯一 `name`，可配 `location`、`rf`、`globals`、`params`。**显式 cases 中 distance 仅是记录，不会自动改线长**。多维组合逐项列出，不会自动做笛卡尔积。|
|`sweeps`|每个元素是一个组，含组名、固定 `location`、`rf` 等，以及 `distance.list`。`var` 写距离变量，`complement` 与 `total` 产生互补段。禁止零长段；还应核对最小传播延时。若不用变量，必须给 `params` 中的 `{distance}` 占位符。|
|`globals` / `params`|前者例 `{"CLR":0.15}`，后者例 `{"1381484196":{"Length":"120 [km]"}}`。直接字段需要 safe；字面量会替换变量引用，避免同时走两路。未填写的已扫描字段回到本批源工程值，不沿用上一工况。|
|`gs_verify_map`|仅用于长度变量→实际线路日志名（不含 `.log`），例如 `{"Tline3":"Tline4_1"}`。自动识别不到的表达式另核对，不要误将变量名当物理线路名。|
|`channels` / `sheet`|建议显式列出通道，缺省为 Ub1；可用 `Group:Desc` 或 `PGB(11)`。指定 `sheet` 仅影响单通道。组名唯一且适合作 Windows 文件名；组内案例名唯一。|

`cases` 和 `sweeps` 可并存，先展开各扫描组，再展开显式组。`--only` 是组名子串筛选；空组拒绝。`--mode` 优先于 JSON，两处均未指定时默认 fast。fast 默认跳过线路日志核验，需要时可加 `--verify-lines`。`--attach-only` 只为旧命令兼容，本版本来就仅附着。`--keep-going` 只用于已确认可独立继续的工况，且前次已停止并写出运行记录；仍返回非零，不是自动恢复。

每次新建 `output_dir/run_日期时间_标识/`，保存配置、进度、原始数据和 Excel；成功才自动保存及卸载自己新建的副本。不要在运行中编辑副本。大批量按组拆分，预估内存和磁盘，Excel 每张表包括时间列与统计区；不支持并行或自动快照复用。详见 [完整流程](09-batch.md)。

## 两开关控制器与逐例归档

[HyBi 穿越模板](../../assets/hybi.cases.json) 复制到已验收的工程目录后使用 `python -B -X utf8 scripts/pscad_case_runner.py 'D:\run\hybi.cases.json' --dry-run`。模板对应 `bi_frt.f90` 与 PTG 1047274560、PTP 402003913，`profile: hybi-frt` 检查源名、开关名/类型、每例显式赋值及互斥；不能代替图纸连线、真实故障电流验证。模板固定 50 Ω 是本例全局量，须另查每个故障元件是否实际引用。按无故障→正极接地→极间→无故障顺序，先做首例再扩展；前后无故障波形应一致。只接收 safe 或自动降至 safe。新模型 ID 变化需重新探查、重建映射和互锁，不能盲套。

`controller_log` 为可选的单个文件名，仅允许 `poles.txt` 或 `active_injection_log.txt`。运行前把**专用副本构建目录内**的同名旧文件移到独立子目录；运行后只接收本轮新写入的非空普通文件，复制到 `g..._c...`，在 `progress.json` 留下大小、SHA-256 与 `raw-only`。缺失即报错，不从原件目录或其他轮次补找。先在隔离副本确认相对路径实际落点；若控制器输出到共享目录或绝对路径，先隔离、修复再批跑。`fortran_sha256` 仅覆盖本工程目录内可解析且启用的 `.f/.for/.f90` 源资源，空值须人工核查；不覆盖库、工作区引用或间接 include。

归档并不自动验收控制策略。首尾例用 `--expect normal`，中间两例分别用 `--expect frt --kind 1` 和 `--expect frt --kind 2`，都按实际设计时长指定 `--end`，见 [日志审计](../analysis/controller-logs.md)。再按六路功率和故障支路核验；高阻未启动等场景需事先定义独立预期，不能为了通过而改预期。
