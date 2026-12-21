# 控制器日志审计：先判断能证明什么

在技能根目录运行；脚本只读，不打开 PSCAD。不要从任意目录自动挑同名日志。确认它与该次源文件、实际工况、构建目录、运行时间相符，记录 SHA-256 和文件时间。日志能证实状态与内部变量，不能替代求解结束码、OUT 终点或实际开关动作。示例文件不随包分发。

```powershell
python -B -X utf8 scripts/controller_log.py 'D:\run\poles.txt' --expect frt --kind 2 --end 2.0
python -B -X utf8 scripts/controller_log.py 'D:\run\active_injection_log.txt' --expect injection --kind 1 --lag 1 --end 1.6
python -B -X utf8 scripts/controller_log.py 'D:\run\poles.txt' --expect normal --end 2.1
python -B -X utf8 scripts/controller_log.py 'D:\run\active_injection_log.txt' --expect timeout
python -B -X utf8 scripts/controller_log.py 'D:\run\poles.txt' --expect inspect
```

脚本限定两份样例的单事件格式，列从 1 起。`inspect` 只供探索；`normal` 检查无状态切换；`frt` 要求 0→1→2→3→4→0；`injection` 要求 0→1→2→3→6；`timeout` 检查超时分支。`--kind` 查状态 2 以后的分类，允许状态 1 单极升级为双极。`--end` 是期望末时刻（秒），允许一采样间隔；不提供就不校验终点。即使日志尾部因缓冲缺几行，也只可报告“观测到事件”，不能判全过程通过。多故障或非冷启需分事件另审。非零退出先读 `issues` 或错误行。

|列|24 列 poles.txt|16 列 active_injection_log.txt|
|---|---|---|
|1–3|时间、mode、IFlt|时间、mode、kind|
|4–5|A 正负极电压|C 功率增量 injA、A 电压增量 injB|
|6–9|C 正负极电压，A/C 正极电流|A 正负极电压、C 正负极电压|
|10–13|alpha、power、neg、fired|A 正负极电流、C 正负极电流|
|14–16|hb_error、maxdev、arm|IFlt、IFltpp、arm|
|17–20|两站第一单元 RMS 代理、kind、IFltpp|—|
|21–24|A/C 负极电流、所有单元 RMS 代理最小/最大|—|

注意 24 列中正极按站记录而负极另列；16 列电流则按站成对排列。脚本检查均匀采样、有限值、调用计数、规定状态路径和部分控制量，**不**验证所有进入条件、定时器、安全限值及真实电流单位。统计峰值可能包含启动期，另按故障窗口复算。

## 一拍是什么意思

历史生成代码先 `hy_cmd` 后 `hy_state`。第 n 行记录的新状态到第 n+1 行才对应新的注入命令。已由代码确认后选 `--lag 1`，若调度相反则按实情选择 0。脚本在状态 3 窗及窗外逐点重建 150/200 Hz 两列，检查 8 ms 窗；`--tol` 是命令绝对误差容差。`hybi_check.py` 的 lag 是**动态记录与 PGB 之间**的偏移，不是同一个参数依据。后者限配套的 2.1 s、PTG、MW 通道和每步采样示例，见 [分极实训](../cases/08-hybi.md)。

## 应保留的证据

每个工况单独归档原始 `.inf/.infx` 与 OUT、日志、输入配置、构建消息、结束状态。使用批量 `controller_log` 字段开启逐工况归档，见 [批量字段](../simulation/workflow.md)。固定文件名必须按工况隔离，不能把最后一例的日志套给其他工况。给每次调用留出关闭/刷新文件的机会；外部例程若只在零时刻 `open`，从快照启动时尤其要查文件去向。
