# -*- coding: utf-8 -*-
"""
AutoType - 把文本框 / 剪贴板内容按键盘信号方式输出到其它窗口（含远程桌面）。

两种工作模式：
  1) 经典模式：手动粘贴文本 → 点开始 → 倒计时 → 切到目标窗口 → 自动输出
  2) 监听剪贴板模式：选定目标窗口 A，在任意 B 窗口里 Ctrl+C 复制内容，
     切回 A 后按触发热键（默认 Ctrl+V）→ AutoType 拦截并自动逐字符输出

纯标准库实现：tkinter (GUI) + ctypes
  · SendInput  → 模拟键盘信号
  · EnumWindows → 列出桌面窗口供选择
  · WH_KEYBOARD_LL → 仅在监听模式下安装，只识别目标窗口 + 配置的热键，
                     其它键全部透传；LLKHF_INJECTED 用于跳过我们自己注入的事件。
"""

import ctypes
from ctypes import wintypes
import json
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
from tkinter import font as tkfont


__version__ = "1.2.0"
GITHUB_URL = "https://github.com/MrTomv/AutoType"


# ========== 配置 & 资源 ==========

CONFIG_PATH = (
    Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AutoType" / "config.json"
)


def load_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# ========== Win32 常量 / 结构 ==========

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_RETURN = 0x0D
VK_TAB = 0x09
VK_ESCAPE = 0x1B
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_HOME = 0x24
VK_END = 0x23
VK_DELETE = 0x2E

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
HC_ACTION = 0
LLKHF_INJECTED = 0x10

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTunion(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


LowLevelKeyboardProc = ctypes.CFUNCTYPE(
    ctypes.c_long, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
)

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


# ========== user32 / kernel32 绑定 ==========

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.VkKeyScanW.argtypes = (wintypes.WCHAR,)
user32.VkKeyScanW.restype = ctypes.c_short
user32.GetForegroundWindow.argtypes = ()
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindow.argtypes = (wintypes.HWND,)
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = (
    wintypes.HWND,
    ctypes.POINTER(wintypes.DWORD),
)
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.SetWindowsHookExW.argtypes = (
    ctypes.c_int,
    LowLevelKeyboardProc,
    wintypes.HINSTANCE,
    wintypes.DWORD,
)
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.UnhookWindowsHookEx.argtypes = (ctypes.c_void_p,)
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = (
    ctypes.c_void_p,
    ctypes.c_int,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
user32.CallNextHookEx.restype = ctypes.c_long

kernel32.GetCurrentProcessId.argtypes = ()
kernel32.GetCurrentProcessId.restype = wintypes.DWORD


# ========== 低层发送 ==========

def _make_kbd_input(vk: int, scan: int, flags: int) -> INPUT:
    e = INPUT(type=INPUT_KEYBOARD)
    e.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return e


def _send_inputs(*events: INPUT) -> None:
    n = len(events)
    if n == 0:
        return
    arr = (INPUT * n)(*events)
    user32.SendInput(n, arr, ctypes.sizeof(INPUT))


def _send_unicode_word(code_unit: int) -> None:
    """KEYEVENTF_UNICODE 路径：发一个 UTF-16 code unit。"""
    _send_inputs(
        _make_kbd_input(0, code_unit, KEYEVENTF_UNICODE),
        _make_kbd_input(0, code_unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP),
    )


def _send_ascii_via_vk(ch: str) -> bool:
    """对可打印 ASCII（不含字母）用 VkKeyScan + 修饰键发送"真"按键事件。

    背景：KEYEVENTF_UNICODE 走 VK_PACKET (0xE7) 通道，少数远程桌面 / IME /
    安全沙箱只识别键盘上"有专门键位"的真按键事件，会吞掉个别字符。最常见
    受害者是 C++ `->` 里的 `-`（其码点 0x2D 正好等于 VK_INSERT）。

    走 VK + 修饰键能复现一次真实按键，几乎所有输入层都识别。
    字母（A-Z, a-z）不走这条路径以避免 Caps Lock 锁定时反转大小写。

    成功返回 True；当前键盘布局无对应映射时返回 False，调用方回退 Unicode。
    """
    result = user32.VkKeyScanW(ch) & 0xFFFF  # 转无符号比较
    if result == 0xFFFF:
        return False
    vk = result & 0xFF
    shift_state = (result >> 8) & 0xFF
    need_shift = bool(shift_state & 1)
    need_ctrl = bool(shift_state & 2)
    need_alt = bool(shift_state & 4)

    seq: list[INPUT] = []
    if need_shift:
        seq.append(_make_kbd_input(VK_SHIFT, 0, 0))
    if need_ctrl:
        seq.append(_make_kbd_input(VK_CONTROL, 0, 0))
    if need_alt:
        seq.append(_make_kbd_input(VK_MENU, 0, 0))
    seq.append(_make_kbd_input(vk, 0, 0))
    seq.append(_make_kbd_input(vk, 0, KEYEVENTF_KEYUP))
    # 修饰键按相反顺序释放
    if need_alt:
        seq.append(_make_kbd_input(VK_MENU, 0, KEYEVENTF_KEYUP))
    if need_ctrl:
        seq.append(_make_kbd_input(VK_CONTROL, 0, KEYEVENTF_KEYUP))
    if need_shift:
        seq.append(_make_kbd_input(VK_SHIFT, 0, KEYEVENTF_KEYUP))
    _send_inputs(*seq)
    return True


def send_char(ch: str) -> None:
    """发送任意 Unicode 字符。

    分流策略：
      · 字母（A-Z, a-z）→ Unicode 通道（避免 Caps Lock 反转）
      · 数字 / 符号 / 空格 等可打印 ASCII → 优先 VK + 修饰键（兼容性最好）
      · 非 ASCII / 映射失败 → Unicode 通道（含 BMP 外字符的代理对）
    """
    cp = ord(ch)
    is_letter = (0x41 <= cp <= 0x5A) or (0x61 <= cp <= 0x7A)

    if 0x20 <= cp <= 0x7E and not is_letter:
        if _send_ascii_via_vk(ch):
            return

    if cp > 0xFFFF:
        cp -= 0x10000
        _send_unicode_word(0xD800 | (cp >> 10))
        _send_unicode_word(0xDC00 | (cp & 0x3FF))
    else:
        _send_unicode_word(cp)


def send_vk(vk: int) -> None:
    """发送虚拟键（Enter / Tab 等结构性按键）。"""
    _send_inputs(
        _make_kbd_input(vk, 0, 0),
        _make_kbd_input(vk, 0, KEYEVENTF_KEYUP),
    )


def send_vk_up(vk: int) -> None:
    """单独发一次 key-up；监听模式触发后用于"释放"用户仍按着的修饰键。"""
    _send_inputs(_make_kbd_input(vk, 0, KEYEVENTF_KEYUP))


def send_vk_combo(mod_vk: int, key_vk: int) -> None:
    """发送"修饰键 + 主键"组合（如 Shift+End），按下顺序相反释放。"""
    _send_inputs(
        _make_kbd_input(mod_vk, 0, 0),
        _make_kbd_input(key_vk, 0, 0),
        _make_kbd_input(key_vk, 0, KEYEVENTF_KEYUP),
        _make_kbd_input(mod_vk, 0, KEYEVENTF_KEYUP),
    )


def send_shift_enter() -> None:
    _send_inputs(
        _make_kbd_input(VK_SHIFT, 0, 0),
        _make_kbd_input(VK_RETURN, 0, 0),
        _make_kbd_input(VK_RETURN, 0, KEYEVENTF_KEYUP),
        _make_kbd_input(VK_SHIFT, 0, KEYEVENTF_KEYUP),
    )


def esc_pressed() -> bool:
    return (user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000) != 0


def is_key_down(vk: int) -> bool:
    return (user32.GetAsyncKeyState(vk) & 0x8000) != 0


# ========== 窗口枚举 ==========

def enumerate_windows(exclude_pid: int = 0) -> list[tuple[int, str]]:
    """列出所有可见且标题非空的顶层窗口 (HWND, title)，可选排除某 PID。"""
    results: list[tuple[int, str]] = []

    @WNDENUMPROC
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        if exclude_pid:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == exclude_pid:
                return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        if title:
            results.append((hwnd, title))
        return True

    user32.EnumWindows(cb, 0)
    return results


# ========== 输出核心（两模式共用） ==========

def type_text(
    content: str,
    interval_ms: int,
    enter_mode: str,
    stop_event: threading.Event,
    on_progress=None,
    code_mode: bool = False,
) -> tuple[int, str]:
    """阻塞执行：把 content 按字符模拟键盘信号打出。返回 (已发送字符数, 状态文本)。

    code_mode（面向 VS / IDE）：换行时额外做两件事对抗编辑器的"智能"：
      · 换行前发 Esc → 关掉 IntelliSense 弹窗，避免 Enter 被吞去提交补全项。
      · 换行后 Home,Home + Shift+End 选中编辑器自动加的缩进，
        随后源文本自己的字符会覆盖掉这段选区 → 消除缩进翻倍（阶梯代码）。
    """
    total = len(content)
    delay = interval_ms / 1000.0
    sent = 0
    sends_newline = enter_mode in ("VK_RETURN", "Shift+Enter")
    try:
        for ch in content:
            if stop_event.is_set() or esc_pressed():
                return sent, f"已中止。已发送 {sent}/{total} 字符。"
            if ch == "\r":
                continue
            if ch == "\n":
                if code_mode and sends_newline:
                    send_vk(VK_ESCAPE)  # 关闭 IntelliSense，避免 Enter 被吞去补全
                if enter_mode == "VK_RETURN":
                    send_vk(VK_RETURN)
                elif enter_mode == "Shift+Enter":
                    send_shift_enter()
                # "不发送"：什么也不做
                if code_mode and sends_newline:
                    # 回到行首并选中编辑器自动缩进；下一批字符会覆盖这段选区。
                    send_vk(VK_HOME)
                    send_vk(VK_HOME)
                    send_vk_combo(VK_SHIFT, VK_END)
            elif ch == "\t":
                send_vk(VK_TAB)
            else:
                send_char(ch)
            sent += 1
            if on_progress and (sent % 16 == 0 or sent == total):
                on_progress(sent, total)
            if delay > 0:
                # 注意要在 sleep 前重算 remaining 并 clamp 非负，否则 race condition
                # 会传入负数 → ValueError('sleep length must be non-negative')。
                end = time.monotonic() + delay
                while True:
                    if stop_event.is_set() or esc_pressed():
                        return sent, f"已中止。已发送 {sent}/{total} 字符。"
                    remaining = end - time.monotonic()
                    if remaining <= 0:
                        break
                    time.sleep(min(0.01, remaining))
        return total, f"完成。共发送 {total} 字符。"
    except Exception as e:
        return sent, f"出错：{e!r}"


# ========== 键盘钩子 ==========

class KeyboardHook:
    """安装 / 卸载 WH_KEYBOARD_LL。

    predicate(vk_code) -> bool: 命中即视为触发候选
    on_trigger() -> bool: 真正决定是否抑制（返回 True 抑制原按键）
    """

    def __init__(self, predicate, on_trigger):
        self.predicate = predicate
        self.on_trigger = on_trigger
        self._proc = LowLevelKeyboardProc(self._hook_proc)
        self._hook_id: int | None = None

    def install(self) -> None:
        if self._hook_id:
            return
        self._hook_id = user32.SetWindowsHookExW(
            WH_KEYBOARD_LL, self._proc, None, 0
        )
        if not self._hook_id:
            raise OSError(
                f"SetWindowsHookExW failed: WinError {ctypes.get_last_error()}"
            )

    def uninstall(self) -> None:
        if self._hook_id:
            user32.UnhookWindowsHookEx(self._hook_id)
            self._hook_id = None

    def _hook_proc(self, nCode, wParam, lParam):
        try:
            if nCode == HC_ACTION and wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                kbd = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                # 跳过 SendInput 注入的事件，防止我们自己打的字反过来触发钩子
                if not (kbd.flags & LLKHF_INJECTED):
                    if self.predicate(kbd.vkCode):
                        if self.on_trigger():
                            return 1  # 抑制原按键
        except Exception:
            # 钩子里抛异常会被 Windows 直接卸钩子；宁可吃掉
            pass
        return user32.CallNextHookEx(None, nCode, wParam, lParam)


# ========== 热键预设 ==========

# value: (modifiers_set, vk_code)
HOTKEY_PRESETS: dict[str, tuple[set[str], int]] = {
    "Ctrl+V":       ({"CTRL"}, 0x56),
    "Ctrl+Shift+V": ({"CTRL", "SHIFT"}, 0x56),
    "Ctrl+Alt+V":   ({"CTRL", "ALT"}, 0x56),
    "F8":           (set(), 0x77),
    "F9":           (set(), 0x78),
    "F12":          (set(), 0x7B),
}


def make_hotkey_predicate(name: str):
    mods, vk = HOTKEY_PRESETS[name]

    def predicate(pressed_vk: int) -> bool:
        if pressed_vk != vk:
            return False
        # 必须按下的修饰键
        if "CTRL" in mods and not is_key_down(VK_CONTROL):
            return False
        if "SHIFT" in mods and not is_key_down(VK_SHIFT):
            return False
        if "ALT" in mods and not is_key_down(VK_MENU):
            return False
        # 不该按下的修饰键（避免 Ctrl+V 被 Ctrl+Shift+V 误触）
        if "CTRL" not in mods and is_key_down(VK_CONTROL):
            return False
        if "SHIFT" not in mods and is_key_down(VK_SHIFT):
            return False
        if "ALT" not in mods and is_key_down(VK_MENU):
            return False
        return True

    return predicate


# ========== 经典模式标签页 ==========

class ClassicTab(ttk.Frame):
    def __init__(self, parent: ttk.Notebook, app: "AutoTypeApp") -> None:
        super().__init__(parent)
        self.app = app
        self._worker: threading.Thread | None = None
        self._stop_flag = threading.Event()
        self._build()

    def _build(self) -> None:
        pad = {"padx": 10, "pady": 6}

        tk.Label(self, text="文本内容（保留换行/Tab，原样输出）：", anchor="w").pack(
            fill="x", **pad
        )
        self.text = scrolledtext.ScrolledText(
            self, wrap="word", font=("Consolas", 11), height=12, undo=True
        )
        self.text.pack(fill="both", expand=True, padx=10)

        cfg = ttk.Frame(self)
        cfg.pack(fill="x", **pad)
        ttk.Label(cfg, text="字符间隔(ms):").grid(row=0, column=0, sticky="w")
        self.interval_var = tk.IntVar(value=30)
        ttk.Spinbox(
            cfg, from_=0, to=2000, increment=5,
            textvariable=self.interval_var, width=8,
        ).grid(row=0, column=1, padx=(4, 20))
        ttk.Label(cfg, text="启动倒计时(秒):").grid(row=0, column=2, sticky="w")
        self.countdown_var = tk.IntVar(value=3)
        ttk.Spinbox(
            cfg, from_=0, to=30, increment=1,
            textvariable=self.countdown_var, width=6,
        ).grid(row=0, column=3, padx=(4, 20))
        ttk.Label(cfg, text="行尾(回车):").grid(row=0, column=4, sticky="w")
        self.enter_mode = tk.StringVar(value="VK_RETURN")
        ttk.Combobox(
            cfg, textvariable=self.enter_mode, width=12, state="readonly",
            values=("VK_RETURN", "Shift+Enter", "不发送"),
        ).grid(row=0, column=5, padx=(4, 0))

        self.code_mode_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            cfg, text="代码模式（适配 VS/IDE 自动缩进）",
            variable=self.code_mode_var,
        ).grid(row=1, column=0, columnspan=6, sticky="w", pady=(6, 0))

        btns = ttk.Frame(self)
        btns.pack(fill="x", **pad)
        self.start_btn = ttk.Button(btns, text="开始输出 (确认)", command=self.on_start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(
            btns, text="停止 (或按 ESC)", command=self.on_stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=8)
        ttk.Button(
            btns, text="清空文本",
            command=lambda: self.text.delete("1.0", "end"),
        ).pack(side="left")

    def on_start(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        content = self.text.get("1.0", "end-1c")
        if not content:
            messagebox.showinfo("提示", "文本框是空的。")
            return
        interval = max(0, int(self.interval_var.get()))
        countdown = max(0, int(self.countdown_var.get()))
        em = self.enter_mode.get()
        code_mode = bool(self.code_mode_var.get())
        self._stop_flag.clear()
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self._worker = threading.Thread(
            target=self._run,
            args=(content, interval, countdown, em, code_mode),
            daemon=True,
        )
        self._worker.start()

    def on_stop(self) -> None:
        self._stop_flag.set()
        self.app.set_status("已请求停止…")

    def _run(
        self, content: str, interval: int, countdown: int,
        enter_mode: str, code_mode: bool,
    ) -> None:
        for i in range(countdown, 0, -1):
            if self._stop_flag.is_set():
                self._finish("已取消。")
                return
            self.app.set_status(f"{i} 秒后开始输出，请切到目标窗口…（ESC 中止）")
            time.sleep(1)
        sent, msg = type_text(
            content, interval, enter_mode, self._stop_flag,
            on_progress=lambda s, t: self.app.set_status(
                f"输出中… {s}/{t}（ESC 中止）"
            ),
            code_mode=code_mode,
        )
        self._finish(msg)

    def _finish(self, msg: str) -> None:
        self.app.set_status(msg)
        self.app.root.after(0, self._reset_buttons)

    def _reset_buttons(self) -> None:
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")


# ========== 监听剪贴板标签页 ==========

class MonitorTab(ttk.Frame):
    """选定目标窗口 + 监听剪贴板 + 在目标窗口里按热键自动输出。"""

    POLL_MS = 300         # 剪贴板轮询间隔
    HWND_CHECK_MS = 1000  # 目标窗口存活检查间隔

    def __init__(self, parent: ttk.Notebook, app: "AutoTypeApp") -> None:
        super().__init__(parent)
        self.app = app
        self._target_hwnd: int = 0
        self._target_title: str = ""
        self._monitoring = False
        self._last_clipboard = ""
        self._hook: KeyboardHook | None = None
        self._typing_lock = threading.Lock()
        self._worker_stop = threading.Event()
        self._build()

    def _build(self) -> None:
        pad = {"padx": 10, "pady": 6}

        # ---- 目标窗口 ----
        row1 = ttk.Frame(self)
        row1.pack(fill="x", **pad)
        ttk.Label(row1, text="目标窗口:").pack(side="left")
        self.target_var = tk.StringVar(value="<未选择>")
        ttk.Label(
            row1, textvariable=self.target_var, foreground="#3F51B5",
            width=58, anchor="w",
        ).pack(side="left", padx=(6, 6))
        self.pick_btn = ttk.Button(row1, text="选择窗口…", command=self._open_picker)
        self.pick_btn.pack(side="left")

        # ---- 触发热键 / 间隔 / 行尾 ----
        row2 = ttk.Frame(self)
        row2.pack(fill="x", **pad)
        ttk.Label(row2, text="触发热键:").pack(side="left")
        self.hotkey_var = tk.StringVar(value="Ctrl+V")
        self.hotkey_combo = ttk.Combobox(
            row2, textvariable=self.hotkey_var, width=14, state="readonly",
            values=tuple(HOTKEY_PRESETS.keys()),
        )
        self.hotkey_combo.pack(side="left", padx=(6, 20))
        ttk.Label(row2, text="字符间隔(ms):").pack(side="left")
        self.interval_var = tk.IntVar(value=30)
        ttk.Spinbox(
            row2, from_=0, to=2000, increment=5,
            textvariable=self.interval_var, width=8,
        ).pack(side="left", padx=(4, 20))
        ttk.Label(row2, text="行尾:").pack(side="left")
        self.enter_mode = tk.StringVar(value="VK_RETURN")
        ttk.Combobox(
            row2, textvariable=self.enter_mode, width=12, state="readonly",
            values=("VK_RETURN", "Shift+Enter", "不发送"),
        ).pack(side="left", padx=(4, 0))
        self.code_mode_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row2, text="代码模式", variable=self.code_mode_var,
        ).pack(side="left", padx=(16, 0))

        # ---- 剪贴板预览 ----
        ttk.Label(
            self, text="剪贴板预览（只读，监听期间自动更新）：", anchor="w",
        ).pack(fill="x", **pad)
        self.preview = scrolledtext.ScrolledText(
            self, wrap="word", font=("Consolas", 11), height=9, state="disabled"
        )
        self.preview.pack(fill="both", expand=True, padx=10)

        # ---- 按钮 ----
        btns = ttk.Frame(self)
        btns.pack(fill="x", **pad)
        self.start_btn = ttk.Button(btns, text="开始监听", command=self._start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(
            btns, text="停止监听", command=self._stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=8)
        self.cancel_typing_btn = ttk.Button(
            btns, text="中止当前输出 (ESC)",
            command=self._cancel_current_typing, state="disabled",
        )
        self.cancel_typing_btn.pack(side="left")

        ttk.Label(
            self,
            text="提示：在 B 窗口里复制内容 → 切回 A 窗口 → 按下触发热键即可自动输出。\n"
                 "热键只在目标窗口为前台时拦截，其它窗口的 Ctrl+V 不受影响。",
            foreground="#666", justify="left",
        ).pack(anchor="w", padx=10, pady=(0, 6))

    # ---- 选择窗口 ----

    def _open_picker(self) -> None:
        dlg = WindowPickerDialog(self.winfo_toplevel())
        self.wait_window(dlg.win)
        if dlg.selected:
            self._target_hwnd, self._target_title = dlg.selected
            shown = (
                self._target_title if len(self._target_title) < 60
                else self._target_title[:57] + "..."
            )
            self.target_var.set(f"{shown}  (HWND: 0x{self._target_hwnd:X})")

    # ---- 启停监听 ----

    def _start(self) -> None:
        if self._monitoring:
            return
        if not self._target_hwnd or not user32.IsWindow(self._target_hwnd):
            messagebox.showinfo("提示", "请先选择一个有效的目标窗口。")
            return

        # 首次启用时给一次性提醒
        if not self.app.config.get("hide_hook_warning"):
            ok = messagebox.askokcancel(
                "键盘钩子提示",
                "监听模式需要安装低级键盘钩子 (WH_KEYBOARD_LL)。\n\n"
                f"钩子仅在你按下触发热键 [{self.hotkey_var.get()}] 时检测，\n"
                "其它按键全部原样透传、不读取也不记录。\n\n"
                "本程序开源可审计：\n"
                f"  {GITHUB_URL}\n\n"
                "部分杀软可能会提示\"键盘记录\"类警告，可忽略或加白名单。\n\n"
                "是否继续？",
            )
            if not ok:
                return
            self.app.config["hide_hook_warning"] = True
            save_config(self.app.config)

        try:
            self._hook = KeyboardHook(
                predicate=make_hotkey_predicate(self.hotkey_var.get()),
                on_trigger=self._on_hotkey,
            )
            self._hook.install()
        except OSError as e:
            messagebox.showerror("错误", f"安装键盘钩子失败：{e}")
            return

        self._monitoring = True
        self._last_clipboard = ""
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.pick_btn.config(state="disabled")
        self.hotkey_combo.config(state="disabled")
        self.app.set_status(
            f"监听中：[{self._target_title}]，"
            f"在目标窗口按 [{self.hotkey_var.get()}] 触发输出"
        )
        self.after(self.POLL_MS, self._poll_clipboard)
        self.after(self.HWND_CHECK_MS, self._check_target)

    def _stop(self) -> None:
        if not self._monitoring:
            return
        self._monitoring = False
        if self._hook:
            self._hook.uninstall()
            self._hook = None
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.pick_btn.config(state="normal")
        self.hotkey_combo.config(state="readonly")
        self.app.set_status("已停止监听。")

    # ---- 剪贴板轮询 ----

    def _poll_clipboard(self) -> None:
        if not self._monitoring:
            return
        try:
            text = self.app.root.clipboard_get()
        except tk.TclError:
            text = ""
        if text != self._last_clipboard:
            self._last_clipboard = text
            self._update_preview(text)
        self.after(self.POLL_MS, self._poll_clipboard)

    def _update_preview(self, text: str) -> None:
        self.preview.config(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", text)
        self.preview.config(state="disabled")

    # ---- 目标窗口存活 ----

    def _check_target(self) -> None:
        if not self._monitoring:
            return
        if not user32.IsWindow(self._target_hwnd):
            self.app.set_status("目标窗口已关闭，请重选。")
            self._stop()
            self._target_hwnd = 0
            self._target_title = ""
            self.target_var.set("<未选择>")
            return
        self.after(self.HWND_CHECK_MS, self._check_target)

    # ---- 热键触发（钩子线程 = 主线程）----

    def _on_hotkey(self) -> bool:
        """返回 True 抑制原按键。"""
        if user32.GetForegroundWindow() != self._target_hwnd:
            return False  # 不在目标窗口，放行
        if not self._typing_lock.acquire(blocking=False):
            return True   # 正在输出中，吞掉重复触发，但不再启动新任务
        text = self._last_clipboard
        if not text:
            self._typing_lock.release()
            return False  # 没东西可打，放行原 Ctrl+V
        self._worker_stop.clear()
        self.cancel_typing_btn.config(state="normal")
        threading.Thread(
            target=self._do_typing, args=(text,), daemon=True
        ).start()
        return True

    def _do_typing(self, text: str) -> None:
        try:
            time.sleep(0.05)  # 让钩子先返回 + 给用户一点时间松键
            # 强制释放仍按住的修饰键，避免我们打的字被解释成快捷键
            for vk in (VK_CONTROL, VK_SHIFT, VK_MENU):
                if is_key_down(vk):
                    send_vk_up(vk)

            interval = max(0, int(self.interval_var.get()))
            em = self.enter_mode.get()
            code_mode = bool(self.code_mode_var.get())
            sent, msg = type_text(
                text, interval, em, self._worker_stop,
                on_progress=lambda s, t: self.app.set_status(
                    f"监听模式输出中… {s}/{t}（ESC 中止）"
                ),
                code_mode=code_mode,
            )
            tail = (
                f"  监听中：[{self._target_title}]"
                if self._monitoring else ""
            )
            self.app.set_status(msg + tail)
        finally:
            self._typing_lock.release()
            self.app.root.after(
                0, lambda: self.cancel_typing_btn.config(state="disabled")
            )

    def _cancel_current_typing(self) -> None:
        self._worker_stop.set()
        self.app.set_status("已请求停止当前输出…")


# ========== 窗口选择对话框 ==========

class WindowPickerDialog:
    def __init__(self, parent: tk.Misc) -> None:
        self.selected: tuple[int, str] | None = None
        self.win = tk.Toplevel(parent)
        self.win.title("选择目标窗口")
        self.win.transient(parent)
        self.win.geometry("640x440")
        try:
            self.win.iconbitmap(resource_path("icon.ico"))
        except Exception:
            pass

        frm = ttk.Frame(self.win, padding=10)
        frm.pack(fill="both", expand=True)

        ttk.Label(
            frm,
            text="桌面上当前可见的窗口（双击选中，或选中后点确定）：",
        ).pack(anchor="w", pady=(0, 6))

        listfrm = ttk.Frame(frm)
        listfrm.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(
            listfrm, font=("Consolas", 10), activestyle="dotbox"
        )
        self.listbox.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(
            listfrm, orient="vertical", command=self.listbox.yview
        )
        sb.pack(side="right", fill="y")
        self.listbox.config(yscrollcommand=sb.set)
        self.listbox.bind("<Double-Button-1>", lambda e: self._on_ok())

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="刷新", command=self._refresh).pack(side="left")
        ttk.Button(btns, text="取消", command=self._on_cancel).pack(side="right")
        ttk.Button(btns, text="确定", command=self._on_ok).pack(
            side="right", padx=(0, 6)
        )

        self._items: list[tuple[int, str]] = []
        self._refresh()

        self.win.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.win.bind("<Escape>", lambda e: self._on_cancel())
        self.win.bind("<Return>", lambda e: self._on_ok())
        self.win.grab_set()
        self.win.focus_set()

    def _refresh(self) -> None:
        own_pid = kernel32.GetCurrentProcessId()
        self._items = enumerate_windows(exclude_pid=own_pid)
        self.listbox.delete(0, "end")
        for hwnd, title in self._items:
            shown = title if len(title) < 80 else title[:77] + "..."
            self.listbox.insert("end", f"0x{hwnd:08X}   {shown}")

    def _on_ok(self) -> None:
        sel = self.listbox.curselection()
        if not sel:
            return
        self.selected = self._items[sel[0]]
        self.win.destroy()

    def _on_cancel(self) -> None:
        self.selected = None
        self.win.destroy()


# ========== 主应用 ==========

class AutoTypeApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("AutoType")
        self.root.geometry("760x640")
        self.root.minsize(640, 520)
        self.config = load_config()

        try:
            self.root.iconbitmap(resource_path("icon.ico"))
        except Exception:
            pass

        self._build_menu()
        self._build_ui()

        if not self.config.get("hide_welcome"):
            self.root.after(200, self.show_welcome)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="使用说明", command=self.show_welcome)
        help_menu.add_separator()
        help_menu.add_command(label="关于", command=self._show_about)
        menubar.add_cascade(label="帮助", menu=help_menu)
        self.root.config(menu=menubar)

    def _build_ui(self) -> None:
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        self.classic_tab = ClassicTab(nb, self)
        self.monitor_tab = MonitorTab(nb, self)
        nb.add(self.classic_tab, text=" 经典模式 ")
        nb.add(self.monitor_tab, text=" 监听剪贴板 ")

        self.status_var = tk.StringVar(value="就绪。")
        tk.Label(
            self.root, textvariable=self.status_var, anchor="w",
            relief="sunken", bd=1, padx=8,
        ).pack(fill="x", side="bottom")

    def set_status(self, msg: str) -> None:
        self.status_var.set(msg)

    def show_welcome(self) -> None:
        WelcomeDialog(self.root, self.config)

    def _show_about(self) -> None:
        AboutDialog(self.root)

    def _on_close(self) -> None:
        # 关窗前确保钩子卸载，否则进程退出后系统句柄会残留一会儿
        try:
            if self.monitor_tab._hook:
                self.monitor_tab._hook.uninstall()
        except Exception:
            pass
        self.root.destroy()


# ========== 欢迎对话框 ==========

class WelcomeDialog:
    STEPS_CLASSIC = (
        "1. 在「经典模式」标签页粘贴/输入文本（支持中文、换行、Tab）。",
        "2. 设置字符间隔、启动倒计时、行尾模式。",
        "3. 点「开始输出」后倒计时内点击目标输入位置。",
    )
    STEPS_MONITOR = (
        "1. 切到「监听剪贴板」标签页，点「选择窗口…」选定目标窗口 A。",
        "2. 选好后点「开始监听」（首次会有一次性的杀软提示）。",
        "3. 在任意 B 窗口里 Ctrl+C 复制内容 → 预览区会自动更新。",
        "4. 切回 A 窗口，按触发热键（默认 Ctrl+V）即可自动输出。",
        "5. 输出过程中按 ESC 或点「中止当前输出」可立即停止。",
        "6. 点「停止监听」结束本次会话；目标窗口被关闭会自动停止。",
    )
    TIPS = (
        "提示：远程桌面 / 向日葵等场景请把焦点放到目标输入框；\n"
        "远程端开着中文输入法时，请切到英文模式避免 IME 拦截。\n"
        "往 VS / IDE 里输代码时，勾上「代码模式」可消除自动缩进导致的格式错乱。"
    )

    def __init__(self, parent: tk.Tk, config: dict) -> None:
        self.config = config
        self.win = tk.Toplevel(parent)
        self.win.title("使用说明")
        self.win.transient(parent)
        self.win.resizable(False, False)
        try:
            self.win.iconbitmap(resource_path("icon.ico"))
        except Exception:
            pass

        frm = ttk.Frame(self.win, padding=16)
        frm.pack(fill="both", expand=True)

        ttk.Label(
            frm, text="欢迎使用 AutoType",
            font=("Microsoft YaHei UI", 14, "bold"),
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(
            frm,
            text="把文本框/剪贴板内容模拟为键盘信号，"
                 "输出到其它窗口（含远程桌面）。",
            wraplength=540, justify="left",
        ).pack(anchor="w", pady=(0, 10))

        ttk.Label(
            frm, text="经典模式：", font=("Microsoft YaHei UI", 10, "bold"),
        ).pack(anchor="w")
        for s in self.STEPS_CLASSIC:
            ttk.Label(frm, text=s, wraplength=540, justify="left").pack(
                anchor="w", padx=(8, 0), pady=1
            )

        ttk.Label(
            frm, text="监听剪贴板模式：",
            font=("Microsoft YaHei UI", 10, "bold"),
        ).pack(anchor="w", pady=(8, 0))
        for s in self.STEPS_MONITOR:
            ttk.Label(frm, text=s, wraplength=540, justify="left").pack(
                anchor="w", padx=(8, 0), pady=1
            )

        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=10)
        ttk.Label(
            frm, text=self.TIPS, wraplength=540, justify="left",
            foreground="#555",
        ).pack(anchor="w")

        bottom = ttk.Frame(frm)
        bottom.pack(fill="x", pady=(14, 0))
        self.dont_show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            bottom, text="下次启动不再显示", variable=self.dont_show_var,
        ).pack(side="left")
        ttk.Button(
            bottom, text="我知道了", command=self._on_ok, width=12,
        ).pack(side="right")

        self.win.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 2)
        self.win.geometry(f"+{x}+{y}")
        self.win.grab_set()
        self.win.focus_set()
        self.win.protocol("WM_DELETE_WINDOW", self._on_ok)
        self.win.bind("<Return>", lambda e: self._on_ok())
        self.win.bind("<Escape>", lambda e: self._on_ok())

    def _on_ok(self) -> None:
        if self.dont_show_var.get():
            self.config["hide_welcome"] = True
            save_config(self.config)
        self.win.destroy()


# ========== 关于对话框 ==========

class AboutDialog:
    def __init__(self, parent: tk.Tk) -> None:
        self.win = tk.Toplevel(parent)
        self.win.title("关于 AutoType")
        self.win.transient(parent)
        self.win.resizable(False, False)
        try:
            self.win.iconbitmap(resource_path("icon.ico"))
        except Exception:
            pass

        frm = ttk.Frame(self.win, padding=20)
        frm.pack(fill="both", expand=True)
        ttk.Label(
            frm, text="AutoType", font=("Microsoft YaHei UI", 16, "bold"),
        ).pack(anchor="center")
        ttk.Label(
            frm, text=f"v{__version__}", foreground="#666",
        ).pack(anchor="center", pady=(0, 12))
        ttk.Label(
            frm,
            text="经典模式 + 监听剪贴板模式。\n纯标准库实现，零运行时依赖。",
            justify="center", wraplength=360,
        ).pack(anchor="center")
        ttk.Label(
            frm, text="运行中按 ESC 可立即中止输出。", foreground="#666",
        ).pack(anchor="center", pady=(8, 14))

        link = tk.Label(frm, text=GITHUB_URL, fg="#3F51B5", cursor="hand2")
        link_font = tkfont.Font(link, link.cget("font"))
        link_font.configure(underline=True)
        link.configure(font=link_font)
        link.pack(anchor="center")
        link.bind("<Button-1>", lambda e: webbrowser.open(GITHUB_URL))

        ttk.Label(frm, text="MIT License", foreground="#888").pack(
            anchor="center", pady=(4, 0)
        )
        ttk.Button(
            frm, text="确定", command=self.win.destroy, width=10,
        ).pack(pady=(16, 0))

        self.win.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        self.win.geometry(
            f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}"
        )
        self.win.grab_set()
        self.win.focus_set()
        self.win.bind("<Return>", lambda e: self.win.destroy())
        self.win.bind("<Escape>", lambda e: self.win.destroy())


def main() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    AutoTypeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
