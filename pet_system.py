# -*- coding: utf-8 -*-
"""
Windows 系统集成模块：
- 高 DPI 感知 & 桌面工作区（避开任务栏）
- 全屏应用/游戏自动检测（排除桌面与普通最大化窗口，精准识别全屏游戏与全屏视频）
- 窗口鼠标穿透（WS_EX_LAYERED | WS_EX_TRANSPARENT）
- HKCU 开机自动启动注册表管理（无需管理员权限）
- 系统托盘图标（pystray，支持随时显示/隐藏、开关鼠标穿透、开机自启与退出）
"""

import ctypes
import json
import os
import shutil
import sys
import threading
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Callable, Optional, Set, Tuple

from PIL import Image

try:
    import pystray
except Exception:
    pystray = None


user32 = ctypes.windll.user32

# 64位安全签名配置
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020
MONITOR_DEFAULTTONEAREST = 0x00000002

if ctypes.sizeof(ctypes.c_void_p) == 8:
    _GetWindowLong = user32.GetWindowLongPtrW
    _SetWindowLong = user32.SetWindowLongPtrW
    _GetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int]
    _GetWindowLong.restype = ctypes.c_longlong
    _SetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_longlong]
    _SetWindowLong.restype = ctypes.c_longlong
else:
    _GetWindowLong = user32.GetWindowLongW
    _SetWindowLong = user32.SetWindowLongW
    _GetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int]
    _GetWindowLong.restype = ctypes.c_long
    _SetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _SetWindowLong.restype = ctypes.c_long


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


SHELL_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow",
    "Windows.UI.Core.CoreWindow",
    "DV2ControlHost",
}

AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_VALUE_NAME = "XiaozhiyuDesktopPet"
USER_DATA_DIR_NAME = "XiaozhiyuPet"
USER_DATA_FILES = (
    "pet_save.json",
    "pet_notes.json",
    "pet_ai_config.json",
    "pet_weibo_config.json",
)


def _read_save_affection(path: Path) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return int(data.get("affection", 0)) if isinstance(data, dict) else 0
    except Exception:
        return -1


def resolve_user_data_dir(
    app_dir: Path,
    roaming_base: Optional[Path] = None,
    legacy_dirs: Optional[Tuple[Path, ...]] = None,
) -> Path:
    """
    获取独立于程序安装目录的用户数据目录（默认 %APPDATA%\\XiaozhiyuPet）：
    - 这样无论重装、覆盖更新、先卸载再安装，还是换新目录解压便携版，好感度、便签、提醒、AI 配置与微博登录都不会清零。
    - 若用户主动在程序目录放置 portable.flag，则切换为单目录 U 盘便携隔离模式。
    - 首次升级时，自动从旧版程序目录或默认安装目录无损迁移已有存档与配置。
    """
    if (app_dir / "portable.flag").exists():
        return app_dir

    if roaming_base is not None:
        base = roaming_base
    else:
        appdata = os.environ.get("APPDATA", "").strip()
        base = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")

    data_dir = base / USER_DATA_DIR_NAME
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        # 确认目录可读可写（受限环境下自动回退到程序目录）
        probe = data_dir / ".write_probe"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
    except Exception:
        return app_dir

    # 收集可能的旧版存档目录（当前程序目录 + 旧版安装向导默认目录）
    candidates = []
    if legacy_dirs is not None:
        candidates.extend(legacy_dirs)
    else:
        candidates.append(app_dir)
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            candidates.append(Path(local_app) / USER_DATA_DIR_NAME)

    unique_legacy = []
    for d in candidates:
        try:
            rd = d.resolve()
            if rd != data_dir.resolve() and rd not in unique_legacy and rd.exists():
                unique_legacy.append(rd)
        except Exception:
            pass

    for fname in USER_DATA_FILES:
        dst = data_dir / fname
        try:
            if dst.exists():
                continue
        except Exception:
            continue
        found = [d / fname for d in unique_legacy if (d / fname).exists()]
        if not found:
            continue
        if fname == "pet_save.json" and len(found) > 1:
            found.sort(key=_read_save_affection, reverse=True)
        try:
            shutil.copy2(found[0], dst)
        except Exception:
            pass

    return data_dir


def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def get_work_area() -> Tuple[int, int, int, int]:
    """获取主显示器桌面可用区域 (left, top, right, bottom)，自动避开任务栏"""
    rect = wintypes.RECT()
    SPI_GETWORKAREA = 0x0030
    try:
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:
        pass
    return 0, 0, 1920, 1040


def get_toplevel_hwnd(tk_win) -> int:
    """获取 Tkinter 顶层窗口的真实 Win32 HWND"""
    try:
        wid = tk_win.winfo_id()
        parent = user32.GetParent(wid)
        return parent if parent else wid
    except Exception:
        return 0


def set_window_click_through(tk_win, enabled: bool):
    """开启或关闭窗口鼠标穿透（支持边玩游戏/看网页边无干扰挂机）"""
    hwnd = get_toplevel_hwnd(tk_win)
    if not hwnd:
        return
    try:
        style = _GetWindowLong(hwnd, GWL_EXSTYLE)
        if enabled:
            new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            new_style = (style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
        _SetWindowLong(hwnd, GWL_EXSTYLE, new_style)
        user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
        )
    except Exception:
        pass


def is_another_app_fullscreen(ignore_hwnds: Set[int]) -> bool:
    """
    精准检测当前前台是否有其他程序处于全屏状态（全屏游戏 / 全屏视频）。
    普通的“最大化”窗口只覆盖工作区 rcWork，不覆盖任务栏，因此不会误触发。
    """
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd in ignore_hwnds:
            return False
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return False

        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        if cls_buf.value in SHELL_CLASSES:
            return False

        wrect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(wrect)):
            return False

        mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        if not mon:
            return False
        minfo = MONITORINFO()
        minfo.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(mon, ctypes.byref(minfo)):
            return False

        m = minfo.rcMonitor
        # 容差 2px：窗口完全盖满整个显示器（含任务栏区域）即视为全屏
        tol = 2
        return (
            wrect.left <= m.left + tol
            and wrect.top <= m.top + tol
            and wrect.right >= m.right - tol
            and wrect.bottom >= m.bottom - tol
        )
    except Exception:
        return False


def get_foreground_window_title(ignore_hwnds: Set[int]) -> str:
    """获取当前前台非桌宠窗口的标题文字（仅读标题不截屏，用于「摸鱼抓包」趣味吐槽）"""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd in ignore_hwnds:
            return ""
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return ""
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        if cls_buf.value in SHELL_CLASSES:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value.strip()
    except Exception:
        return ""


def get_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, AUTOSTART_VALUE_NAME)
            return bool(val)
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_autostart_enabled(enabled: bool, app_dir: Path) -> bool:
    """设置或取消 Windows 开机自启（优先使用无黑框 .vbs 启动器）"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{Path(sys.executable).resolve()}"'
                else:
                    vbs_path = app_dir / "启动小只芋桌宠.vbs"
                    if vbs_path.exists():
                        cmd = f'wscript.exe "{vbs_path}"'
                    else:
                        py_exe = Path(sys.executable).with_name("pythonw.exe")
                        if not py_exe.exists():
                            py_exe = Path(sys.executable)
                        cmd = f'"{py_exe}" "{app_dir / "xiaozhiyu_pet.py"}"'
                winreg.SetValueEx(key, AUTOSTART_VALUE_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


class TrayController:
    """Windows 任务栏右下角系统托盘图标控制器"""

    def __init__(
        self,
        icon_image: Image.Image,
        dispatch: Callable[[Callable], None],
        on_toggle_visible: Callable[[], None],
        on_toggle_click_through: Callable[[], None],
        on_open_ai_chat: Callable[[], None],
        on_open_profile: Callable[[], None],
        on_open_notes: Callable[[], None],
        on_open_reminders: Callable[[], None],
        on_open_live: Callable[[], None],
        on_open_space: Callable[[], None],
        on_toggle_autostart: Callable[[], None],
        on_quit: Callable[[], None],
        get_state: Callable[[], dict],
        on_open_weibo: Optional[Callable[[], None]] = None,
        on_open_soundboard: Optional[Callable[[], None]] = None,
        on_toggle_quiet_mute: Optional[Callable[[], None]] = None,
        on_toggle_quiet_full_mute: Optional[Callable[[], None]] = None,
        on_toggle_quiet_no_action: Optional[Callable[[], None]] = None,
    ):
        self.dispatch = dispatch
        self.get_state = get_state
        self._icon = None

        if pystray is None:
            return

        # 裁剪上半身头像做 64x64 托盘图标，在小图标尺寸下更清晰可爱
        w, h = icon_image.size
        crop_box = (int(w * 0.12), int(h * 0.02), int(w * 0.88), int(h * 0.78))
        avatar = icon_image.crop(crop_box).resize((64, 64), Image.Resampling.LANCZOS)

        def call_ui(fn):
            return lambda _icon, _item: self.dispatch(fn)

        quiet_items = []
        if on_toggle_quiet_mute is not None and on_toggle_quiet_no_action is not None:
            sub_items = [
                pystray.MenuItem(
                    "🔇 禁言 (不主动说话)",
                    call_ui(on_toggle_quiet_mute),
                    checked=lambda _item: self.get_state().get("quiet_mute_speech", False),
                ),
            ]
            if on_toggle_quiet_full_mute is not None:
                sub_items.append(
                    pystray.MenuItem(
                        "🔕 完全禁言 (互动也不弹气泡)",
                        call_ui(on_toggle_quiet_full_mute),
                        checked=lambda _item: self.get_state().get("quiet_full_mute", False),
                    )
                )
            sub_items.append(
                pystray.MenuItem(
                    "🧍 禁动作 (仅手动互动)",
                    call_ui(on_toggle_quiet_no_action),
                    checked=lambda _item: self.get_state().get("quiet_disable_actions", False),
                )
            )
            quiet_items.append(
                pystray.MenuItem(
                    "🤫 静默模式",
                    pystray.Menu(*sub_items),
                )
            )

        menu = pystray.Menu(
            pystray.MenuItem(
                lambda _item: "👁 隐藏小只芋" if self.get_state().get("visible", True) else "👁 显示小只芋",
                call_ui(on_toggle_visible),
                default=True,
            ),
            pystray.MenuItem(
                "🖱 鼠标穿透模式",
                call_ui(on_toggle_click_through),
                checked=lambda _item: self.get_state().get("click_through", False),
            ),
            *quiet_items,
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda _item: "🔴 前往小只芋直播间 (正在直播!)" if self.get_state().get("is_live", False) else "📺 前往小只芋直播间",
                call_ui(on_open_live),
            ),
            pystray.MenuItem("🏠 前往B站『小只芋』的个人空间", call_ui(on_open_space)),
            *(
                [pystray.MenuItem("🐦 打开小只芋微博主页", call_ui(on_open_weibo))]
                if on_open_weibo is not None
                else []
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("💬 和小只芋 AI 聊天", call_ui(on_open_ai_chat)),
            pystray.MenuItem("📊 芋友档案 & 控制面板", call_ui(on_open_profile)),
            *(
                [pystray.MenuItem("🎵 小只芋声音按钮板", call_ui(on_open_soundboard))]
                if on_open_soundboard is not None
                else []
            ),
            pystray.MenuItem("⏰ 提醒与专注中心", call_ui(on_open_reminders)),
            pystray.MenuItem("📝 小只芋桌面便签", call_ui(on_open_notes)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "🚀 开机自动启动",
                call_ui(on_toggle_autostart),
                checked=lambda _item: self.get_state().get("autostart", False),
            ),
            pystray.MenuItem("👋 退出小只芋桌宠", call_ui(on_quit)),
        )

        self._icon = pystray.Icon("xiaozhiyu_pet", avatar, "小只芋桌宠 (左键显隐 / 右键菜单)", menu)
        self._running = False

    def start(self):
        if self._icon is None:
            return

        def _tray_thread():
            try:
                def _on_setup(icon):
                    self._running = True
                    icon.visible = True
                self._icon.run(setup=_on_setup)
            except Exception:
                self._running = False
            finally:
                self._running = False

        threading.Thread(target=_tray_thread, daemon=True).start()

    def update_tooltip(self, text: str):
        if self._icon is not None and self._running:
            try:
                self._icon.title = text
            except Exception:
                pass

    def stop(self):
        if self._icon is not None and self._running:
            try:
                self._icon.stop()
            except Exception:
                pass
        self._running = False
        self._icon = None
