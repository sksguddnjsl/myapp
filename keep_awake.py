# -*- coding: utf-8 -*-
"""계산 중에는 화면이 꺼져도 CPU 가 잠들지 않게 하는 Thread (안드로이드 WakeLock).
buildozer.spec 의 android.permissions 에 WAKE_LOCK 필요. 안드로이드가 아니면 일반 Thread 와 같다."""
import threading
import traceback

_lock = None


def _wake_lock():
    """처음 한 번 만든다. 앱 클래스 조회가 필요해 화면 스레드에서 부른다."""
    global _lock
    if _lock is None:
        try:
            from kivy.utils import platform
            if platform != "android":
                return None
            from jnius import autoclass
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            power = activity.getSystemService("power")
            _lock = power.newWakeLock(1, "backtest:calc")      # 1 = PARTIAL_WAKE_LOCK
        except Exception:
            traceback.print_exc()
    return _lock


class Thread(threading.Thread):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._wake = _wake_lock()

    def run(self):
        held = False
        try:
            if self._wake is not None:
                try:
                    self._wake.acquire()
                    held = True
                except Exception:
                    traceback.print_exc()           # 권한이 없으면 계산만 한다
            super().run()
        finally:
            if self._wake is not None:
                try:
                    if held:
                        self._wake.release()
                    from jnius import detach
                    detach()
                except Exception:
                    traceback.print_exc()
