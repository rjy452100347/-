# 谎言探测仪 · 画面预警

Windows 游戏窗口画面监控工具。检测到测谎说明窗或小游戏窗口时循环响铃，并可自动录制 30 秒无声视频。验证由用户手动完成；程序不发送游戏按键、不读取游戏内存、不上传画面。

## 下载并直接运行

到 [Releases](https://github.com/rjy452100347/little_game_alert/releases/latest) 下载：

- **LieDetectorMonitor-standalone.exe**：单文件版，下载到可写目录后双击运行，无需安装 Python。首次启动需要解压内置运行库，可能稍慢。
- **LieDetectorMonitor-portable.zip**：免安装文件夹版。完整解压后双击 `LieDetectorMonitor.exe`，必须保留 `_internal` 和其他文件。
- **LieDetectorMonitor-source.zip**：源码及测试。
- **SHA256SUMS.txt**：文件校验值。

适用于支持 Windows Graphics Capture 的 Windows 10/11 x64。程序未进行数字签名。源码版和两个发行版使用相同的检测与录像逻辑。

## 使用步骤

1. 启动游戏，保持游戏窗口正常显示。
2. 在工具中点击“刷新窗口”，明确选择游戏窗口；相同标题可通过 HWND 区分。
3. 确认“测谎触发后自动录制 30 秒”开关和录像目录，按需更改。
4. 点击“运行自检”；点击“测试声音”，听到后点击“已听到测试声音”。
5. 点击“开始监控”。发现验证后警报持续响起，点击“本次静音”后自行处理游戏验证。
6. 通过“打开录像目录”查看视频，“查看日志”或“导出日志”排查问题。

工具自身最小化仍继续监控；关闭预览不停止识别或录像。关闭程序会停止监控并保存已经录制的片段。

## 提醒规则与识别明细

- 每秒最多捕获 15 帧，检测约 10 次，预览最多刷新 5 次；只保留最新画面。
- 使用 OpenCV 匹配标题和对应固定说明内容或底部提示条，同时校验相对位置；两个默认阈值均为 0.78。
- 连续两张不同的新鲜画面命中后报警。说明窗切换到小游戏大窗视为同一次验证。
- 静音后，同一次验证不反复报警。有效画面连续至少 1 秒没有验证后，下一次验证可重新报警。
- 已开始的声音不会因验证消失自动停止，需手动静音、停止监控或退出。
- 游戏最小化、关闭或画面超过 0.75 秒不更新时显示暂停或不可用，不把断帧误判为验证消失。
- 窗口关闭后需要停止监控，刷新并重新选择窗口。

展开“逐项校验与识别明细”可查看窗口、画面、模板、声音、日志、录像目录与编码检查，以及帧龄、尺寸、阶段、匹配分数、阈值和两帧确认进度。未执行的匹配显示“未检查”；正常游戏中的“未命中”不是软件故障。

自检捕获最多等待 3 秒，监控期间复用现有捕获器。声音接口调用成功与人工试听分别记录；自检不会自动发声或打断报警。录像、日志检查失败时仍可继续识别报警，但应按提示处理保存问题。

## 自动录像

- 测谎事件确认后从当前画面开始录制 30 秒，不包含触发前画面。
- 只保存所选窗口原始画面，不录系统声音或麦克风，不叠加识别框。
- 默认保存在程序旁的 `recordings` 目录，可在监控开始前更改。录像不自动删除。
- 静音、关闭预览、验证提前消失均不提前停止录像。
- 同一次验证只录一次；录制期间的新事件关联到当前片段，不重复开文件、不延长结束时间。
- 最小化、关闭、断帧、停止监控或退出会保存已有短片并记录原因；恢复后不为同一次事件补录。
- 目标 10 FPS，画面尺寸变化时等比例缩放并补黑边。编码线程只接收最新帧，避免积压影响识别。
- 默认 MP4（mp4v），不可用时尝试 AVI（MJPG）；两者均失败会显示错误。编码检查包括短片写入和回读。
- 剩余空间低于 1 GB 时拒绝或停止录像，不静默改换保存位置。
- 文件名包含本地时间、监控会话与事件编号；`.unfinished` 文件表示未成功完成保存。

## 日志与设置

默认目录：`%LOCALAPPDATA%\LieDetectorMonitor`。

| 文件 | 用途 |
|---|---|
| `config.json` | 阈值、预览、自动录像和保存目录设置 |
| `monitor.log` | 运行日志 |
| `events.jsonl` | 每行一个 JSON 事件，包括校验、识别、静音、录像与错误 |
| `last_checks.json` | 最近一次自检结果 |

两类日志各按 5 MB 轮转、保留 5 个备份；周期识别明细最多每秒一条。日志后台写入，有界队列拥堵时优先省略周期明细并记录丢弃数量。通过 `session` 和 `event_id` 关联事件与录像。

“导出日志”生成 ZIP，包含已有日志、最近自检结果、版本和配置摘要，不包含录像。目录不可写、空间不足或编码失败时，界面显示错误，检测与声音提醒继续运行。

## 源码运行

使用 Windows x64、Python 3.12。在项目目录的 PowerShell 中运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe main.py
```

现有环境已经安装依赖时，直接运行最后一条命令。

```powershell
# 自动测试
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m pytest tests -q
Remove-Item Env:QT_QPA_PLATFORM

# 离线检测视频：输出首次命中、事件数和逐帧分数，不播放声音
.\.venv\Scripts\python.exe -m monitor.replay 'D:\测试视频' --output reports\replay.json

# 原生窗口捕获与 30 秒录像集成测试，需要原始参考 1.mp4
.\.venv\Scripts\python.exe -m tools.recording_smoke --video-dir 'D:\测试视频' --output-dir reports\recording_test

# 构建文件夹版和单文件版，再创建源码 ZIP 和 SHA256SUMS
powershell -ExecutionPolicy Bypass -File build.ps1
.\.venv\Scripts\python.exe tools\package_source.py
```

视频目录不随仓库发布。正常运行只需要仓库中的模板，不需要原始参考视频。`tools/build_assets.py` 可在原始素材可用时重建模板，来源文件名、时间及哈希保存在模板配置中。

构建脚本将依赖许可附带在文件夹版 `licenses` 内，并嵌入单文件版。项目保留原窗口捕获与预览逻辑的来源声明，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 验证范围

见 [发布验证记录](reports/RELEASE_VALIDATION.md)。内置模板来自提供的参考视频，支持一定范围的等比例缩放；游戏更新、字体、主题或验证布局明显改变时，需要更新模板。

现有测试不能证明长期误报率达标，仍需正常游戏长时间实测。首版以保持可见的单个游戏窗口为条件，不承诺最小化或独占全屏下仍能持续采集。

## 实现结构

- `monitor/capture.py`：精确选择 HWND、捕获和最新帧。
- `monitor/detector.py`、`monitor/core.py`：固定图案识别、报警状态机。
- `monitor/worker.py`：检测循环、录像触发和状态发布。
- `monitor/recording.py`：后台录像、编码与磁盘检查。
- `monitor/checks.py`、`monitor/journal.py`：逐项自检、事件日志与导出。
- `monitor/ui.py`、`monitor/sound.py`：中文界面和提示声音。
