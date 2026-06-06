# -*- coding: utf-8 -*-
"""
AutoType - 把文本框内容按键盘信号方式自动输出到其他窗口（含远程桌面）。
纯标准库实现：tkinter (GUI) + ctypes (SendInput)。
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


__version__ = "1.0.0"
GITHUB_URL = "https://github.com/MrTomv/AutoType"


# ---------- 配置文件 & 资源路径 ----------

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
        pass  # 写不进就算了，欢迎窗口会再弹一次而已


def resource_path(name: str) -> str:
    """开发模式和 PyInstaller onefile 模式都能找到资源文件。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# ---------- Windows SendInput 封装 ----------

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_RETURN = 0x0D
VK_TAB = 0x09
VK_ESCAPE = 0x1B

ULONG_PTR = ctypes.c_size_t  # 64 位 Windows 上指针宽度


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


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short


def _send_unicode_word(code_unit: int) -> None:
    """发送一个 UTF-16 code unit（用于普通字符或代理对的一半）。"""
    down = INPUT(type=INPUT_KEYBOARD)
    down.ki = KEYBDINPUT(0, code_unit, KEYEVENTF_UNICODE, 0, 0)
    up = INPUT(type=INPUT_KEYBOARD)
    up.ki = KEYBDINPUT(0, code_unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)
    arr = (INPUT * 2)(down, up)
    user32.SendInput(2, arr, ctypes.sizeof(INPUT))


def send_char(ch: str) -> None:
    """发送任意 Unicode 字符（含 BMP 外，例如 emoji，会用代理对）。"""
    cp = ord(ch)
    if cp > 0xFFFF:
        cp -= 0x10000
        high = 0xD800 | (cp >> 10)
        low = 0xDC00 | (cp & 0x3FF)
        _send_unicode_word(high)
        _send_unicode_word(low)
    else:
        _send_unicode_word(cp)


def send_vk(vk: int) -> None:
    """发送虚拟键（Enter/Tab 等结构性按键，用 VK 而不是 Unicode）。"""
    down = INPUT(type=INPUT_KEYBOARD)
    down.ki = KEYBDINPUT(vk, 0, 0, 0, 0)
    up = INPUT(type=INPUT_KEYBOARD)
    up.ki = KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP, 0, 0)
    arr = (INPUT * 2)(down, up)
    user32.SendInput(2, arr, ctypes.sizeof(INPUT))


def esc_pressed() -> bool:
    """检测全局 ESC 是否被按下（用于运行中紧急中止）。"""
    return (user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000) != 0


# ---------- GUI ----------

class AutoTypeApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("AutoType")
        self.root.geometry("640x520")
        self.root.minsize(520, 420)

        self._worker: threading.Thread | None = None
        self._stop_flag = threading.Event()
        self._config = load_config()

        # 应用图标（任务栏 / 标题栏左上角）
        try:
            self.root.iconbitmap(resource_path("icon.ico"))
        except Exception:
            pass

        self._build_menu()
        self._build_ui()

        # 首次启动弹出使用说明（延迟到主窗口绘制完，居中效果更好）
        if not self._config.get("hide_welcome"):
            self.root.after(200, self.show_welcome)

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="使用说明", command=self.show_welcome)
        help_menu.add_separator()
        help_menu.add_command(label="关于", command=self._show_about)
        menubar.add_cascade(label="帮助", menu=help_menu)
        self.root.config(menu=menubar)

    def show_welcome(self) -> None:
        WelcomeDialog(self.root, self._config)

    def _show_about(self) -> None:
        AboutDialog(self.root)

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}

        tk.Label(self.root, text="文本内容（保留换行/Tab，原样输出）：", anchor="w").pack(
            fill="x", **pad
        )
        self.text = scrolledtext.ScrolledText(
            self.root, wrap="word", font=("Consolas", 11), height=14, undo=True
        )
        self.text.pack(fill="both", expand=True, padx=10)

        # 参数行
        cfg = ttk.Frame(self.root)
        cfg.pack(fill="x", **pad)

        ttk.Label(cfg, text="字符间隔(ms):").grid(row=0, column=0, sticky="w")
        self.interval_var = tk.IntVar(value=30)
        ttk.Spinbox(
            cfg, from_=0, to=2000, increment=5, textvariable=self.interval_var, width=8
        ).grid(row=0, column=1, padx=(4, 20))

        ttk.Label(cfg, text="启动倒计时(秒):").grid(row=0, column=2, sticky="w")
        self.countdown_var = tk.IntVar(value=3)
        ttk.Spinbox(
            cfg, from_=0, to=30, increment=1, textvariable=self.countdown_var, width=6
        ).grid(row=0, column=3, padx=(4, 20))

        ttk.Label(cfg, text="行尾(回车):").grid(row=0, column=4, sticky="w")
        self.enter_mode = tk.StringVar(value="VK_RETURN")
        ttk.Combobox(
            cfg,
            textvariable=self.enter_mode,
            width=12,
            state="readonly",
            values=("VK_RETURN", "Shift+Enter", "不发送"),
        ).grid(row=0, column=5, padx=(4, 0))

        # 按钮行
        btns = ttk.Frame(self.root)
        btns.pack(fill="x", **pad)

        self.start_btn = ttk.Button(btns, text="开始输出 (确认)", command=self.on_start)
        self.start_btn.pack(side="left")

        self.stop_btn = ttk.Button(
            btns, text="停止 (或按 ESC)", command=self.on_stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=8)

        ttk.Button(btns, text="清空文本", command=lambda: self.text.delete("1.0", "end")).pack(
            side="left"
        )

        # 状态栏
        self.status = tk.StringVar(value="就绪。在上方输入文本，点击「开始输出」后切到目标窗口。")
        tk.Label(
            self.root,
            textvariable=self.status,
            anchor="w",
            relief="sunken",
            bd=1,
            padx=8,
        ).pack(fill="x", side="bottom")

    # ---- 控制 ----

    def on_start(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        content = self.text.get("1.0", "end-1c")
        if not content:
            messagebox.showinfo("提示", "文本框是空的。")
            return

        interval_ms = max(0, int(self.interval_var.get()))
        countdown = max(0, int(self.countdown_var.get()))
        enter_mode = self.enter_mode.get()

        self._stop_flag.clear()
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        self._worker = threading.Thread(
            target=self._run,
            args=(content, interval_ms, countdown, enter_mode),
            daemon=True,
        )
        self._worker.start()

    def on_stop(self) -> None:
        self._stop_flag.set()
        self.status.set("已请求停止…")

    # ---- 工作线程 ----

    def _set_status(self, msg: str) -> None:
        # tkinter 文档建议主线程更新 UI；StringVar.set 是线程安全的简单写法。
        self.status.set(msg)

    def _run(self, content: str, interval_ms: int, countdown: int, enter_mode: str) -> None:
        try:
            # 倒计时：让用户切到目标窗口
            for i in range(countdown, 0, -1):
                if self._stop_flag.is_set():
                    self._finish("已取消。")
                    return
                self._set_status(f"{i} 秒后开始输出，请切到目标窗口…（按 ESC 可中止）")
                time.sleep(1)

            total = len(content)
            delay = interval_ms / 1000.0
            sent = 0

            for ch in content:
                if self._stop_flag.is_set() or esc_pressed():
                    self._finish(f"已中止。已发送 {sent}/{total} 字符。")
                    return

                if ch == "\r":
                    # 通常和 \n 配对出现，跳过避免重复回车
                    continue
                if ch == "\n":
                    if enter_mode == "VK_RETURN":
                        send_vk(VK_RETURN)
                    elif enter_mode == "Shift+Enter":
                        # 部分聊天框（如 Teams/钉钉）用 Shift+Enter 换行
                        VK_SHIFT = 0x10
                        down_shift = INPUT(type=INPUT_KEYBOARD)
                        down_shift.ki = KEYBDINPUT(VK_SHIFT, 0, 0, 0, 0)
                        up_shift = INPUT(type=INPUT_KEYBOARD)
                        up_shift.ki = KEYBDINPUT(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0, 0)
                        user32.SendInput(1, (INPUT * 1)(down_shift), ctypes.sizeof(INPUT))
                        send_vk(VK_RETURN)
                        user32.SendInput(1, (INPUT * 1)(up_shift), ctypes.sizeof(INPUT))
                    # "不发送"：什么也不做
                elif ch == "\t":
                    send_vk(VK_TAB)
                else:
                    send_char(ch)

                sent += 1
                if sent % 16 == 0 or sent == total:
                    self._set_status(f"输出中… {sent}/{total}（按 ESC 中止）")

                if delay > 0:
                    # 把 sleep 切片，方便快速响应停止；
                    # 注意要在 sleep 前重算 remaining 并 clamp 非负，
                    # 否则在循环 check 与 sleep 调用之间时间漂移可能传入负值。
                    end = time.monotonic() + delay
                    while True:
                        if self._stop_flag.is_set() or esc_pressed():
                            self._finish(f"已中止。已发送 {sent}/{total} 字符。")
                            return
                        remaining = end - time.monotonic()
                        if remaining <= 0:
                            break
                        time.sleep(min(0.01, remaining))

            self._finish(f"完成。共发送 {total} 字符。")
        except Exception as e:  # 兜底，避免线程静默崩溃
            self._finish(f"出错：{e!r}")

    def _finish(self, msg: str) -> None:
        self._set_status(msg)
        # 回到主线程切按钮状态
        self.root.after(0, self._reset_buttons)

    def _reset_buttons(self) -> None:
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")


class WelcomeDialog:
    """首次启动 / 帮助菜单弹出的使用说明。"""

    STEPS = (
        "1. 在主界面文本框输入或粘贴要发送的文本（支持中文、换行、Tab）。",
        "2. 设置「字符间隔(ms)」——每个字符之间的延迟，太快可能被远程吞字符。",
        "3. 设置「启动倒计时(秒)」——留出切换到目标窗口的时间。",
        "4. 选择「行尾」模式：VK_RETURN（普通回车）/ Shift+Enter（Teams、钉钉）/ 不发送。",
        "5. 点「开始输出 (确认)」，倒计时内点击目标输入位置（如远程桌面里的某个输入框）。",
        "6. 程序按文本格式自动模拟键盘信号输出。",
        "7. 任何时候按 ESC 或点「停止」可立即中断。",
    )

    TIPS = (
        "提示：远程桌面 / 向日葵等场景，请把焦点放到目标输入框；\n"
        "如果远程端开着中文输入法，请先切到英文模式，避免被 IME 拦截。"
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
            frm, text="欢迎使用 AutoType", font=("Microsoft YaHei UI", 14, "bold")
        ).pack(anchor="w", pady=(0, 8))

        ttk.Label(
            frm,
            text="本程序把文本框内容模拟为键盘信号，按原格式输出到其它窗口（含远程桌面）。",
            wraplength=460,
            justify="left",
        ).pack(anchor="w", pady=(0, 12))

        ttk.Label(
            frm, text="使用步骤：", font=("Microsoft YaHei UI", 10, "bold")
        ).pack(anchor="w")

        for step in self.STEPS:
            ttk.Label(frm, text=step, wraplength=460, justify="left").pack(
                anchor="w", padx=(8, 0), pady=2
            )

        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=10)
        ttk.Label(
            frm, text=self.TIPS, wraplength=460, justify="left", foreground="#555"
        ).pack(anchor="w")

        # 底部：勾选框 + 确认按钮
        bottom = ttk.Frame(frm)
        bottom.pack(fill="x", pady=(14, 0))

        self.dont_show_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            bottom, text="下次启动不再显示", variable=self.dont_show_var
        ).pack(side="left")

        ttk.Button(bottom, text="我知道了", command=self._on_ok, width=12).pack(
            side="right"
        )

        # 模态 + 居中 + 键盘快捷键
        self.win.update_idletasks()
        self._center_on(parent)
        self.win.grab_set()
        self.win.focus_set()
        self.win.protocol("WM_DELETE_WINDOW", self._on_ok)
        self.win.bind("<Return>", lambda e: self._on_ok())
        self.win.bind("<Escape>", lambda e: self._on_ok())

    def _center_on(self, parent: tk.Tk) -> None:
        self.win.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 2)
        self.win.geometry(f"+{x}+{y}")

    def _on_ok(self) -> None:
        if self.dont_show_var.get():
            self.config["hide_welcome"] = True
            save_config(self.config)
        self.win.destroy()


class AboutDialog:
    """关于对话框：显示版本号、简介、可点击的 GitHub 链接。"""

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
            frm, text="AutoType", font=("Microsoft YaHei UI", 16, "bold")
        ).pack(anchor="center")
        ttk.Label(frm, text=f"v{__version__}", foreground="#666").pack(
            anchor="center", pady=(0, 12)
        )

        ttk.Label(
            frm,
            text="把文本框内容按键盘信号方式输出到其它窗口（含远程桌面）。\n"
            "纯标准库实现，零运行时依赖。",
            justify="center",
            wraplength=360,
        ).pack(anchor="center")

        ttk.Label(
            frm,
            text="运行中按 ESC 可立即中止输出。",
            foreground="#666",
        ).pack(anchor="center", pady=(8, 14))

        # 可点击的 GitHub 链接
        link = tk.Label(frm, text=GITHUB_URL, fg="#3F51B5", cursor="hand2")
        link_font = tkfont.Font(link, link.cget("font"))
        link_font.configure(underline=True)
        link.configure(font=link_font)
        link.pack(anchor="center")
        link.bind("<Button-1>", lambda e: webbrowser.open(GITHUB_URL))

        ttk.Label(frm, text="MIT License", foreground="#888").pack(
            anchor="center", pady=(4, 0)
        )

        ttk.Button(frm, text="确定", command=self.win.destroy, width=10).pack(
            pady=(16, 0)
        )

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
    # 高 DPI 适配，避免在 1080p+ 屏幕上模糊
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    root = tk.Tk()
    AutoTypeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
