<div align="center">

<img src="icon.png" width="128" alt="AutoType icon" />

# AutoType

**把文本框内容按键盘信号方式输出到其它窗口（含远程桌面）**

[![Platform](https://img.shields.io/badge/platform-Windows-blue.svg)](#)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](#)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Release](https://img.shields.io/badge/release-v1.0.0-orange.svg)](#)

</div>

---

## 这是什么

AutoType 是一个**单文件 Windows 桌面小工具**：你把要发送的文本贴到主界面，点开始，它会在倒计时后通过 Windows `SendInput` 模拟键盘信号，按原格式（换行 / Tab / 中文 / 英文）逐字符把文本"打"到当前焦点窗口里。

**典型场景：**

- 远程桌面 / 向日葵 / Parsec / mstsc —— 剪贴板没法用，但键盘可以
- 跨虚拟机粘贴代码、配置、命令
- 给受限的终端 / 网页输入框批量输入
- 任何"只能键盘，不能粘贴"的场景

---

## 特性

- **纯 Windows 原生键盘信号**：调用 `SendInput` + `KEYEVENTF_UNICODE`，等价于真实键盘按键，**远程桌面普遍兼容**
- **支持中文 / Unicode**：UTF-16 编码逐字符发送，含 BMP 外字符（emoji 等）自动拆代理对
- **保留文本格式**：换行 → 回车键，Tab → Tab 键，可选 `Shift+Enter`（Teams / 钉钉 聊天框）
- **可调输出速度**：每字符间隔 0–2000 ms 可调
- **启动倒计时**：点开始后留时间切到目标窗口（默认 3 秒）
- **随时中止**：按 `ESC` 或点「停止」立即中断
- **零运行时依赖**：纯 Python 标准库 (tkinter + ctypes)，打包后约 11 MB 单 exe
- **首次启动有图文使用说明**，勾"下次不再显示"即可隐藏，菜单栏「帮助」可随时调回

---

## 快速开始

### 方式 A：下载 exe 直接用（推荐）

到 [Releases](https://github.com/MrTomv/AutoType/releases) 下载 `AutoType.exe`，**双击运行**即可。**目标机器不需要安装 Python**。

### 方式 B：从源码运行

```powershell
git clone https://github.com/MrTomv/AutoType.git
cd AutoType
python autotype.py
```

要求：**Python 3.10+**（用了 `X | None` 类型注解语法），Windows 10/11。无需 `pip install` 任何第三方库。

---

## 使用步骤

1. 在主界面文本框输入或粘贴要发送的内容（支持中文、换行、Tab）
2. 调整 **字符间隔** 和 **启动倒计时**
3. 选择 **行尾** 模式：
   - `VK_RETURN`：普通回车（绝大多数场景）
   - `Shift+Enter`：Teams、钉钉等聊天框的换行
   - `不发送`：把整段当一行输出
4. 点击 **「开始输出 (确认)」**
5. 在倒计时内点击目标窗口里要输入的位置（远程桌面里的输入框等）
6. 程序按文本格式逐字符模拟键盘输入
7. 中途按 `ESC` 或点「停止」可立即中断

---

## 兼容性 / 踩坑提示

| 场景 | 注意事项 |
|------|---------|
| **远程桌面（mstsc / RDP）** | 通常完美兼容 `KEYEVENTF_UNICODE`。如吞字符，把间隔调到 50 ms 以上 |
| **向日葵 / TeamViewer / Parsec** | 一般可用，建议字符间隔 ≥ 30 ms |
| **远程端开着中文输入法（IME）** | **先切到英文模式**，否则字母会被 IME 拦截成拼音 |
| **管理员权限窗口** | 如果目标是管理员权限的程序，AutoType 也需以**管理员身份运行**才能注入键盘事件（UIPI 限制） |
| **杀软误报** | PyInstaller onefile 偶被国产杀软误判，加白名单即可，或用 Nuitka 重打 |

---

## 从源码构建 exe

```powershell
# 一次性安装打包工具
pip install pyinstaller

# 之后改完源码，双击 build.bat 即可
.\build.bat
```

构建命令本质：

```powershell
python -m PyInstaller --onefile --windowed --name AutoType ^
  --icon icon.ico --add-data "icon.ico;." --clean autotype.py
```

产物：`dist\AutoType.exe`（约 11 MB）。

想重新生成图标：

```powershell
pip install pillow
python make_icon.py
```

---

## 项目结构

```
AutoType/
├── autotype.py        # 主程序（GUI + 键盘信号模拟）
├── make_icon.py       # 图标生成脚本（仅构建期用，运行时不需要）
├── build.bat          # 一键打包脚本（Windows）
├── icon.ico           # 应用图标（多分辨率）
├── icon.png           # 图标 PNG 版（README 用）
├── LICENSE            # MIT
└── README.md
```

配置文件路径：`%LOCALAPPDATA%\AutoType\config.json`
（目前只存"下次不再显示欢迎窗"这一项。删除该文件可重置。）

---

## 工作原理（简述）

核心是 Windows `user32.dll` 的 `SendInput` API：

- **普通字符**：用 `KEYEVENTF_UNICODE` 模式，直接把 UTF-16 code unit 作为虚拟扫描码注入。远程桌面客户端把这类事件原样转发给远端会话，远端任意焦点输入框收到等价的 `WM_CHAR`。
- **回车 / Tab**：用 `VK_RETURN` / `VK_TAB` 虚拟键码（不走 Unicode 通道），保证表单 / 终端识别为"结构性按键"。
- **代理对**：BMP 外字符（如 emoji）按 UTF-16 surrogate pair 发两次 Unicode 事件。
- **紧急中止**：worker 线程切片轮询 `GetAsyncKeyState(VK_ESCAPE)`，避免长延迟期间无法停止。

---

## License

[MIT](LICENSE) © 2026 MrTomv
