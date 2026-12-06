# -*- coding: utf-8 -*-
"""
B站直播间开播实时监测模块（小只芋直播间 25252667）：
- 后台异步轻量轮询 B 站公开接口，不阻塞桌面宠物动画
- 开播瞬间回调通知主线程（亮起 🔴 LIVE 徽章 + 弹出直播标题气泡 + 播放开播提示音/语音）
- 内置小只芋专属「10 点早播迟到大王」彩蛋（周一至周六 10:05~10:35 未开播时每日触发一次调侃）
"""

import datetime
import json
import threading
import urllib.request
from typing import Callable, Optional

BILIBILI_UID = 375191059
BILIBILI_ROOM_ID = 25252667
BILIBILI_SPACE_URL = f"https://space.bilibili.com/{BILIBILI_UID}"
BILIBILI_LIVE_URL = f"https://live.bilibili.com/{BILIBILI_ROOM_ID}"
LIVE_API_URL = f"https://api.live.bilibili.com/room/v1/Room/get_info?room_id={BILIBILI_ROOM_ID}"


class BilibiliLiveMonitor:
    """后台异步检测小只芋 B 站直播间状态"""

    def __init__(
        self,
        dispatch: Callable[[Callable], None],
        on_status_update: Callable[[bool, str, str, bool, bool], None],
        on_late_egg: Callable[[], None],
    ):
        """
        on_status_update(is_live, title, area, just_went_live, is_manual)
        """
        self.dispatch = dispatch
        self.on_status_update = on_status_update
        self.on_late_egg = on_late_egg

        self.is_live: bool = False
        self.live_title: str = ""
        self.live_area: str = ""
        self.last_ok: bool = False
        self._first_check_done: bool = False
        self._checking: bool = False
        self._late_egg_date: Optional[str] = None

    def check_async(self, manual: bool = False):
        if self._checking and not manual:
            return
        self._checking = True
        threading.Thread(target=self._worker, args=(manual,), daemon=True).start()

    def _worker(self, manual: bool):
        try:
            req = urllib.request.Request(
                LIVE_API_URL,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                    ),
                    "Referer": "https://live.bilibili.com/",
                },
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
            payload = json.loads(raw)
            if payload.get("code") == 0 and isinstance(payload.get("data"), dict):
                data = payload["data"]
                live_now = int(data.get("live_status", 0)) == 1
                title = str(data.get("title", "")).strip()
                area = str(data.get("area_name", "")).strip()

                prev_live = self.is_live
                just_went_live = live_now and (not prev_live)

                self.is_live = live_now
                self.live_title = title
                self.live_area = area
                self.last_ok = True
                self._first_check_done = True

                self.dispatch(
                    lambda: self.on_status_update(live_now, title, area, just_went_live, manual)
                )

                # 周一至周六 10:05 ~ 10:09 若确认未开播，触发每日一次「早播迟到大王」彩蛋（10:10 起交由自动查微博逻辑接管）
                if not live_now:
                    now = datetime.datetime.now()
                    today_s = now.date().isoformat()
                    if (
                        now.weekday() < 6
                        and now.hour == 10
                        and 5 <= now.minute < 10
                        and self._late_egg_date != today_s
                    ):
                        self._late_egg_date = today_s
                        self.dispatch(self.on_late_egg)
                return
        except Exception:
            self.last_ok = False
            if manual:
                self.dispatch(lambda: self.on_status_update(self.is_live, "", "__ERROR__", False, True))
        finally:
            self._checking = False
