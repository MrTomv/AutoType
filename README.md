<div align="center">

<img src="icon.png" width="128" alt="AutoType icon" />

# AutoType

**把文本框内容按键盘信号方式输出到其它窗口（含远程桌面）**

[![Platform](https://img.shields.io/badge/platform-Windows-blue.svg)](#)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](#)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Release](https://img.shields.io/badge/release-v1.2.0-orange.svg)](#)

</div>

---

## 这是什么

AutoType 是一个**单文件 Windows 桌面小工具**，把文本通过 Windows `SendInput` 模拟为键盘信号，按原格式（换行 / Tab / 中文 / 英文）逐字符"打"到其它窗口里。提供两种工作模式：

- **经典模式**：手动粘贴文本 → 点开始 → 倒计时 → 切到目标窗口 → 自动输出
- **监听剪贴板模式**：预先选定目标窗口 → 监听剪贴板 → 在目标窗口里按热键（默认 `Ctrl+V`）触发输出，全程不用切回 AutoType 主界面，**操作"无痕"**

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
- **两种触发方式**：
  - 经典模式：倒计时（默认 3 秒）后开始输出
  - 监听模式：在目标窗口里按热键触发，预设 `Ctrl+V` / `Ctrl+Shift+V` / `Ctrl+Alt+V` / `F8` / `F9` / `F12` 任选
- **作用域精确**：监听模式的热键**仅在选定的目标窗口为前台时**才拦截，其它任何窗口的 `Ctrl+V` 完全不受影响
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

### 经典模式

1. 在「经典模式」标签页文本框输入或粘贴要发送的内容（支持中文、换行、Tab）
2. 调整 **字符间隔** 和 **启动倒计时**
3. 选择 **行尾** 模式：
   - `VK_RETURN`：普通回车（绝大多数场景）
   - `Shift+Enter`：Teams、钉钉等聊天框的换行
   - `不发送`：把整段当一行输出
4. 点击 **「开始输出 (确认)」**
5. 在倒计时内点击目标窗口里要输入的位置（远程桌面里的输入框等）
6. 程序按文本格式逐字符模拟键盘输入
7. 中途按 `ESC` 或点「停止」可立即中断

### 监听剪贴板模式（推荐用于反复输出）

1. 切到「监听剪贴板」标签页，点 **「选择窗口…」** → 列表里选定要输入的目标窗口 A
2. 选定后点 **「开始监听」**（首次会有一次性的杀软提示）
3. 在任意 B 窗口里 `Ctrl+C` 复制内容 → AutoType 的预览区会自动更新（静默，不抢焦点）
4. 切回 A 窗口，按触发热键（默认 `Ctrl+V`）→ AutoType 立即模拟键盘输出
5. 想换内容：重复第 3、4 步即可，**不用回 AutoType 主窗口**
6. 输出中按 `ESC` 或点「中止当前输出」可立即停止
7. 点 **「停止监听」** 结束本次会话；目标窗口被关闭也会自动停止

> **作用域**：监听模式的热键拦截**只在目标窗口为前台时生效**。在其它任意窗口里 `Ctrl+V` 都是系统原生粘贴，不受影响。

---

## 往 VS / IDE 里输代码：代码模式

逐键往 Visual Studio 等 IDE 里输入代码时，编辑器的"智能"功能会破坏格式：

| IDE 智能功能 | 破坏 |
|---|---|
| **自动缩进**（按 Enter 后按上一行缩进） | 源文本自带的空格 + 编辑器加的缩进 = **缩进翻倍**，代码变阶梯状 |
| **IntelliSense 补全**（弹窗时按 Enter 会提交补全项） | 换行变成"提交建议" → 多出/替换成**错误标识符** |
| **自动补全括号 / 引号**（`{` 自动补 `}`） | 多出重复的 `}` `)` → **语法错误** |

两个标签页都有 **「代码模式」** 勾选框。勾上后，每次换行会：

1. **先发 `Esc`** —— 关掉 IntelliSense 弹窗，让 Enter 老实换行、不被吞去提交补全。
2. **换行后 `Home`,`Home` + `Shift+End`** —— 把光标拉回行首并选中编辑器自动加的缩进，随后源文本自己的字符会覆盖这段选区，**用你文本自己的缩进**，消除翻倍。

> **括号 / 引号自动补全** AutoType 不做盲删（会误伤字符串里的括号）。要 100% 保真，请在 VS 里一次性关掉：
> `工具 → 选项 → 文本编辑器 → C/C++ → 常规 →`（或对应语言）取消勾选 **"自动插入右括号 / 引号"**（Automatically complete ... / Auto-insert closing braces）。
> 关掉后配合「代码模式」即可完美还原代码。

---

## 兼容性 / 踩坑提示

| 场景 | 注意事项 |
|------|---------|
| **远程桌面（mstsc / RDP）** | 通常完美兼容 `KEYEVENTF_UNICODE`。如吞字符，把间隔调到 50 ms 以上 |
| **向日葵 / TeamViewer / Parsec** | 一般可用，建议字符间隔 ≥ 30 ms |
| **远程端开着中文输入法（IME）** | **先切到英文模式**，否则字母会被 IME 拦截成拼音 |
| **管理员权限窗口** | 如果目标是管理员权限的程序，AutoType 也需以**管理员身份运行**才能注入键盘事件（UIPI 限制） |
| **监听模式 + 杀软** | 监听模式需要 `WH_KEYBOARD_LL` 低级键盘钩子，部分杀软（360、火绒、卡巴）可能误报"键盘记录"。本程序开源可审计，加白名单即可；如完全不想用钩子，继续用经典模式 |
| **杀软误报（一般）** | PyInstaller onefile 偶被国产杀软误判，加白名单即可，或用 Nuitka 重打 |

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

### 文本输出

核心是 Windows `user32.dll` 的 `SendInput` API：

- **普通字符**：用 `KEYEVENTF_UNICODE` 模式，直接把 UTF-16 code unit 作为虚拟扫描码注入。远程桌面客户端把这类事件原样转发给远端会话，远端任意焦点输入框收到等价的 `WM_CHAR`。
- **回车 / Tab**：用 `VK_RETURN` / `VK_TAB` 虚拟键码（不走 Unicode 通道），保证表单 / 终端识别为"结构性按键"。
- **代理对**：BMP 外字符（如 emoji）按 UTF-16 surrogate pair 发两次 Unicode 事件。
- **紧急中止**：worker 线程切片轮询 `GetAsyncKeyState(VK_ESCAPE)`，避免长延迟期间无法停止。

### 监听模式

- **窗口枚举**：`EnumWindows` 列出所有可见 + 标题非空的顶层窗口，并通过 `GetWindowThreadProcessId` 过滤掉本进程自己的窗口。
- **剪贴板监听**：tkinter 主循环里 300 ms 轮询 `clipboard_get()`，内容变化时静默刷新预览（不抢焦点）。
- **热键拦截**：仅在开启监听时安装 `WH_KEYBOARD_LL` 低级键盘钩子。钩子收到按键后：
  1. 先看 `flags & LLKHF_INJECTED`，跳过我们自己 `SendInput` 注入的事件，避免回环
  2. 比对 vkCode + `GetAsyncKeyState` 检查修饰键是否匹配配置（如 `Ctrl+V` 命中但 `Ctrl+Shift+V` 不命中）
  3. 比对 `GetForegroundWindow() == target_hwnd`，只在目标窗口前台时才拦截
  4. 命中后返回 1 抑制原按键，并在 worker 线程里跑 `type_text`
- **修饰键释放**：触发后 50 ms 内，主动 `send_vk_up(Ctrl/Shift/Alt)` 把用户仍按住的修饰键"撕掉"，避免我们打的字被解释成快捷键（比如 Ctrl+A）
- **存活检查**：1 秒一次 `IsWindow(target_hwnd)`，目标窗口关掉就自动停监听
- **重入保护**：用 `threading.Lock` 保证同一时刻只有一个输出任务在跑

---

## License

[MIT](LICENSE) © 2026 MrTomv
