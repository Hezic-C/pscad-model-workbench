# 05 编译、运行与证据留存

## 选择一条路径

### 路线 A：完全手工，适合第一次和 API 不可用时

1. 在空白专用工作区打开**副本** `.pswx`。检查项目和库的实际磁盘路径；若工作区引用失效，先打开副本 .pslx 再开副本 .pscx。检查资源是否缺失、引用的外部文件是否在预期目录，工作区有其他工程时只选目标 Case，不运行整个仿真集合。
2. 在工程设置核对 Duration（秒）、Time Step（常见 µs）、Channel Plot Step（常见 µs）、启动方式、单次运行、保存输出到文件及前缀。以当前界面单位为准。传统 OUT 常用 PlotType=1，API 可能显示 OUT。50 µs = 0.00005 s；若输出步长 100 µs，两步才存一次。输出间隔通常用计算步长的整数倍。仿真时长应覆盖预充、稳态、故障、清除、保持和恢复后的稳定窗口。改时间步要检查控制离散化与线路传播限制。
3. 保存**副本**。先跑未改基线并归档，再换独立目录运行修改版。选工程 Build；只对自己新建的副本使用 Clean/Rebuild，不清除用户结果。打开消息窗口，复制第一条实质错误及上下文。查看临时目录的 exe、生成代码、线路日志与源文件时间。核对生成的控制调用与参数生效，不要把“无异常”当成功。
4. 选 Run，观察 Build→Run→空闲、进度及输出时间，保留消息、输出文本和警告。看实际结束码、时间终点和文件更新。多工况逐一执行，先把本次结果独立归档再开始下一次。

### 路线 B：专用实例 + 脚本

脚本只附着，不启动、不载入、不重载、不退出。先按 A 的第 1 步打开由 case.py 做的**未编译、未修改**副本。打开后若软件自动迁移导致 dirty，检查差异，保存到编辑目录后再制干净副本。不要强制清除标志。

```powershell
python -X utf8 -c "from mhi.common import process;print(process.listener_ports_by_name('PSCAD%'))"
# 用实际专用实例的本机自动化端口替换下面的示例，不要向其他服务试发命令
$Port=18035
$C='D:\cases\edit01\Demo.pscx'
python -X utf8 "$S/scripts/run.py" --port $Port
python -X utf8 "$S/scripts/run.py" --port $Port --case $C
# 核对打印的版本、工程列表、绝对路径、dirty=False、(None,None)、临时目录
python -X utf8 "$S/scripts/run.py" --port $Port --case $C --run
```

先核实进程和端口；同一进程可能另有线路计算等监听端口，端口随会话变化，不凭上次数字猜。库和工程都应与计划一致；脚本验证目标文件及清单文件哈希，不保证加载库的内存版本、未列依赖与工况选项正确。先人工核查。禁止 `application()` 随机接入或反复启动。若需要程序载入，限自己独占的空工作区，先 `app=mhi.pscad.connect(port=port,timeout=5)`，确认 `app.projects()`，再 `app.load(str(lib.resolve()))`、`app.load(str(case.resolve()))`；不要覆盖用户工作区。

脚本只支持当前样例类 Windows 本地单工程、单次、冷启动、传统 OUT、简单输出前缀、独立临时目录和英文结束码。它要求 `stage.json`、无旧 exe/out、目录不存在 evidence，写入 `evidence/build.messages.txt`、`build.txt`、`run.messages.txt`、`run.txt`。`run()` 自身也会构建。若运行器在检查时停止，查文件和会话再决定，不自动重试。API 的 messages 可能包含历史消息，结合本轮输出判断。非标准引擎、仿真集、快照、psout、异步版本用路线 A 或按本机 API 定制，不能把脚本拒绝解释成电路故障。

### 等待与中断

短基线估计耗时，给长仿真留余量；阻塞调用在独立终端执行。预计耗时明显超出时只读检查进度、最后日志与文件变化。必要时从授权实例查询 `p.run_status()`；若 API 忙则查看 GUI。启动阶段或缓冲写盘时文件可能暂时不动。不要再按 Run。外层命令超时不代表 EMTDC 已结束。仅在确定是本任务独占作业且有权限时请求停止该作业；不要杀所有 PSCAD/Fortran 进程。停止后标记部分数据，不能作完整验收。
