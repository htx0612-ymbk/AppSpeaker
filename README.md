# AppSpeaker

Windows 11 上的单应用 Wi-Fi 音频转发工具。默认播放器为 Folia.exe，其他应用沿用 Windows 默认输出。支持以同样方式指定另一个桌面播放器。

**实验版。** 尚未在 Windows 实机或具体型号的音箱上验证。目标是可通过局域网发现、无需配对码的 AirPlay / RAOP 接收器。不同固件可能不兼容。暂不支持 DLNA、Chromecast 和蓝牙。建议用于听歌，网络缓冲会造成延迟。

## 使用

下载并完整解压 AppSpeaker-Win11-x64.zip，按 [中文指南](Guide.txt) 配置。源码 ZIP 需要先构建。驱动请从 [VB-Audio](https://vb-audio.com/Cable/) 单独获取，遵循其许可。

1. 安装标准 VB-CABLE 并重启，确认电视仍是默认和通信输出。
2. 仅把播放器的输出设为 CABLE Input。其他应用保持默认。
3. 运行 Start.cmd，右键蓝色托盘图标选择音箱。程序记住选择并于当前用户登录后运行。可在菜单取消自启。

## 边界和隐私

音频路径为播放器 → CABLE Input → CABLE Output → WASAPI → pyatv → Wi-Fi 音箱。程序不修改系统默认输出，不回退到麦克风或整机混音。通过 Windows 会话检查虚拟线上的活跃进程名，出现其他活跃应用时暂停。隔离依赖专用虚拟线，轮询有时间差，同名进程无法区分。请勿将其他音源也分配到这条线。

仅在可信局域网使用。设备发现使用 mDNS。选定音箱后仅将设备标识摘要和播放器文件名写入本地用户配置。登录启动项在当前用户 Run 注册表中记录程序路径。应用不保存录音，不上传诊断日志。报告问题时请遮盖设备名称、路径和网络信息。

## 构建与验证

用 Python 3.12 在项目根目录运行 `python build.py`。脚本核验官方嵌入版 Python 压缩包摘要，从 pip 获取 windows.lock 指定的 Windows x64 二进制包。打包文件保留第三方包自带的许可文件，驱动不随包分发。requirements.txt 列出直接依赖。

安装 pyatv 后使用 `python -m unittest -v` 检查筛选、队列及真实解码路径。Windows 版另含 Diagnose.cmd。实机验收包括并行播放、暂停、音箱断线重连以及重新登录。若需要取消使用，参阅指南末尾。
