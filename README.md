# Codex MiniBar

Windows 上的非官方 Codex 桌面状态条。它贴在输入框下方，跟随前台窗口和明暗主题，切换到其他应用时自动隐藏。安装后立即运行，以后每次登录 Windows 自动启动。

![深浅主题下的 Pro 和 Plus 状态条，使用模拟数据](preview.png)

## 把这句话发给你的 Agent

> 请在我的 Windows 电脑上安装 https://github.com/PhenolBlue/codex-minibar ，阅读 README.md 和 AGENTS.md，检查源码和依赖，运行自检，再为当前用户安装、启动并验证登录自启。

需要 Windows 10/11 x64、桌面版 Codex、Windows PowerShell 5.1、系统 .NET Framework 编译器和 Python 3.11+。只用 Python 标准库，无需管理员权限或 API Key。

## 手动安装

在 PowerShell 中运行以下命令。也可以下载仓库 ZIP，解压后在项目目录运行最后两行。

```powershell
git clone https://github.com/PhenolBlue/codex-minibar.git
cd codex-minibar
powershell.exe -NoProfile -File .\install.ps1 -CheckOnly
powershell.exe -NoProfile -File .\install.ps1
```

自检在临时目录编译并用模拟数据测试，成功后再安装。安装位置为 `%LOCALAPPDATA%\Programs\CodexMiniBar`，会添加开始菜单和当前用户启动文件夹快捷方式。加 `-NoAutoStart` 可取消登录自启，`-NoStart` 仅跳过本次启动。

## 如何读数

| 指标 | 含义 |
| --- | --- |
| TPS | 当前轮次中有可用时长的正输出 Token 总数，除以这些样本的总秒数。只统计日志中的 output_tokens，不重复加上推理数 |
| 输入 | 当前会话累计输入，包含缓存命中和多次请求重复使用的内容 |
| 缓存 | 累计缓存输入占累计输入的比例 |
| 额度 | 当前会话所属账号的本地快照。仅明确标注 Plus 时显示 5 小时和每周剩余比例，其他套餐及未知套餐只显示每周。缺失、超过 30 分钟或已重置显示 — |

TPS 使用请求完成后的事件时间估算。已识别的工具结束、审批响应和上下文压缩会重置计时起点。缺乏事件标记的等待、服务排队和网络延迟仍可能计入。零输出样本、已结束轮次的迟到记录和已统计的重复响应 ID 不计入。有效样本累计不足 0.5 秒、速率为零或达到 2000 tok/s 时显示 —，后者是异常值显示阈值。

从 SQLite 查找同账号最近更新的会话，每轮最多检查 16 个其他文件，必要时下一轮继续。完成一轮查询后缓存约 10 秒。没有账号标识时只用本会话。账号归属基于 threads.creator_account_id，无法确认当前客户端登录身份。

窗口匹配依赖标题。优先选择唯一的未归档主会话，没有时才使用唯一的归档主会话。同一优先级有多个匹配时隐藏。若正在查看与活跃会话同名的归档记录，可能显示活跃会话的数据，建议给它们不同的标题。切换会话有轮询延迟。Python 读取超时（8 秒）或退出时，状态条会隐藏并退避重试。

打开已有对话并完成一次请求。若没有显示，请检查托盘、前台窗口、输入框附近空间和会话标题是否唯一。支持识别中英文界面中的特定控件，Codex 界面、数据库或日志格式变化可能影响显示。

## 隐私与卸载

独立进程通过 Windows UI Automation 匹配窗口和会话，取色判断主题。只读访问 `CODEX_HOME`（默认 `~/.codex`）的 `state_5.sqlite` 和会话 JSONL 文件，这些文件可能包含对话内容。统计在本机完成，无网络上传，不修改 Codex。安装目录会保存解释器路径和布局诊断信息。

右键托盘图标退出。更新时退出后用新版源码重新安装，没有后台自动更新。卸载时先退出，再运行以下命令，安装脚本创建的快捷方式也会移除。

```powershell
powershell.exe -NoProfile -File "$env:LOCALAPPDATA\Programs\CodexMiniBar\uninstall.ps1"
```
