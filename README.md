# NetBox · 局域网文件传输与网络诊断

本项目对应网络编程课程选题（一）“网络应用的具体实例”。一台电脑运行 NetBox，手机通过浏览器访问，文件保存在电脑本地。另有一台运行 NetBox 的电脑时，可以演示 UDP 设备发现。案例正文和截图清单见 [实践报告](REPORT.md)。

## 第一次使用

只在自己的可信局域网中演示。程序监听所有 IPv4 接口，使用明文 HTTP，没有登录或访问控制。同网能连到服务的设备可以读取共享文件、上传文件并调用电脑端诊断。只用无敏感内容的测试文件，不向公网开放，测试结束关闭程序。

**方式一 · Windows 成品**

1. 把 `dist/NetBox.exe` 单独复制到一个可写的空文件夹，再双击运行。这样演示不会带出以往文件和历史记录。首次使用需要 Windows 的 WebView2 运行环境。
2. 确保本机 TCP 5000 空闲。如有防火墙提示，仅在可信专用网络允许。桌面窗口会加载本机首页，关闭窗口结束程序。
3. 手机和电脑连接同一个允许设备互访的 Wi-Fi。用手机扫码或输入页面显示的局域网地址。手机无需安装 Python 或 NetBox。手机上的 127.0.0.1 指向手机自身。

**方式二 · 从源码启动**

在项目目录打开 PowerShell。以下命令以 Windows 和 Python 3.11 为例，首次装依赖需要联网。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe start.py
```

启动器在 TCP 5000 到 5005 中选择可用端口并打开浏览器。按 Ctrl+C 停止。需要固定抓包端口或避免自动打开网页时可改用以下命令。

```powershell
.\.venv\Scripts\python.exe start.py --port 5000 --no-browser
```

此时手动访问 http://127.0.0.1:5000/ 。已配置好 python 的 Windows 环境也可双击 start.bat。Linux 可先运行 `python3 -m pip install -r requirements.txt`，再执行 `bash start.sh`，建议在虚拟环境中安装。直接运行 app.py 默认监听 5000，不自动打开浏览器。同一电脑一次运行一个实例。

### Windows 桌面源码及重新打包

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe desktop.py
# 关闭窗口后，如需重新生成 dist/NetBox.exe 再执行下一条
.\.venv\Scripts\python.exe -m PyInstaller NetBox.spec
```

## 一次完整的实践

### 1. 准备文件

在 Windows PowerShell 中运行。命令在临时目录新建唯一的样本文件夹并打开它。三个二进制文件为零填充，另有两份内容不同的文本。可用数据线将样本复制到手机，或在第二台电脑浏览器中使用。

```powershell
$dir = Join-Path $env:TEMP ("NetBox-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $dir | Out-Null
foreach ($m in 1,10,50) {
    $f = [IO.File]::Create((Join-Path $dir "$m-MiB.bin"))
    try { $f.SetLength($m * 1MB) } finally { $f.Dispose() }
}
Set-Content -LiteralPath (Join-Path $dir '样本.txt') -Value 'NetBox A' -Encoding utf8
Set-Content -LiteralPath (Join-Path $dir '改动副本.txt') -Value 'NetBox B' -Encoding utf8
Get-ChildItem $dir -File | Get-FileHash -Algorithm SHA256
explorer.exe $dir
```

### 2. 文件传输与校验

1. 手机访问首页，上传样本.txt。记录源文件和服务器的完整 SHA-256，确认页面的比较结果。再上传一次同名文件，观察列表中有无两行。多选两个文件可测试批量上传。
2. 打开文件列表，对目标行点“校验服务器文件”。这会重新读取电脑中的文件，与上传时记录比较。
3. 点“下载”，保存在独立目录。点同一行“比对本地文件”，选择刚下载的副本，记录摘要。再选择改动副本.txt，预期提示不一致。比对只在浏览器中读取，不会重新上传。修改副本不影响服务器文件。
4. 分别单独上传 1、10、50 MiB 文件，每种重复三次，按 REPORT.md 记录结果。使用同一客户端与同一网络。查看“历史记录”，重启相同版本后检查记录是否保留。

### 3. 网络诊断与发现

- DNS 可输入 www.example.com，记录解析结果和耗时。解析依赖系统设置，可能使用缓存。
- 端口和 TCP 连接耗时测试可输入 127.0.0.1 与本机实际服务端口。若有第二台自有电脑，启动其 NetBox 后改填对方局域网 IP 和端口，再比较。只测试自己有权使用的服务。所有诊断均由服务端电脑执行，手机只是发起网页请求。
- 设备发现使用 UDP 50505。两台电脑各运行一个实例，在其中一台打开网络诊断页，执行设备发现。等待约 2 至 3 秒，核对另一台的主机名、地址及端口。单机可能只发现自己。手机仅打开网页不会变成响应端。

### 4. 可选的 Wireshark 观察

在服务端电脑上选择连接该局域网的网卡，先开始捕获，再让手机新开页面并传输小文本。操作结束立即停止。显示过滤器可用 `tcp.port == 5000` 和 `udp.port == 50505`，实际 HTTP 端口变化时同步修改。只查看自己实验设备的通信。不要提交含私人数据的完整捕获文件。截图建议见报告第 5 节。

## 指标解释

- 1 MiB 等于 1,048,576 字节。进度条和请求体平均发送速度由浏览器上传进度事件估算，包含表单开销。请求总耗时从准备发送请求到收到响应，不含预先计算源文件摘要的时间。
- 保存速度只统计服务器从表单文件流读取、计算摘要并写文件的阶段。列表中的平均值为各文件保存速度的算术平均。数据库沿用旧字段 upload_speed_mbps，实际单位为 MiB/s。
- TCP 测试默认尝试 3 次，成功样本参与耗时统计。域名输入可能包含解析时间。失败率表示连接尝试失败占比，不能直接解释为丢包率。
- SHA-256 用于发现内容差异。明文 HTTP 中的摘要不能证明对端身份。

## 目录与数据

| 文件 | 用途 |
|---|---|
| app.py | Flask 路由、文件处理、SQLite、Socket 诊断、UDP 发现 |
| start.py、start.bat、start.sh | 浏览器模式启动器及平台脚本 |
| desktop.py、NetBox.spec | 桌面窗口与打包设置 |
| templates/ | 首页、文件列表、网络诊断、历史记录 |
| static/ | 分块计算摘要的脚本与 js-sha256 0.11.1（MIT，附许可证） |
| requirements.txt、requirements-desktop.txt | 浏览器模式和桌面打包依赖 |
| uploads/、netbox.db | 运行后生成的文件、元数据及 SQLite 记录 |

源码运行时数据位于项目根目录，EXE 运行时位于 EXE 所在目录。切换版本时两边数据独立。提交源码应包含 static 和 NetBox.spec，另附新版 EXE 即可。排除虚拟环境、build、数据库及自己上传的文件。

## 常见问题

- 手机打不开时，先检查电脑本机页面，再核对 Wi-Fi、端口、专用网络防火墙与设备隔离。多网卡或 VPN 可能使二维码地址不正确，可用 ipconfig 查看实际 Wi-Fi 的 IPv4 地址后手动输入。
- 只能发现自己时，确认另一台电脑也启动了 NetBox，网络允许两端 UDP 50505 通信。HTTP 可访问并不能保证广播能到达。
- 页面提示本地校验失败时，确认 static 文件齐全，刷新页面，使用支持 Blob.arrayBuffer 的现代浏览器。磁盘空间不足或目录不可写也会影响上传。
- 项目采用 Flask 开发服务器，适合受控课堂演示。程序没有配置用户配额或自动清理，测试后自行管理样本。
