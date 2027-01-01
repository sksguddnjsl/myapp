# -*- coding: utf-8 -*-
"""계산 중에는 화면이 꺼지거나 다른 앱을 써도 계속 계산하게 하는 Thread.
WakeLock + 포그라운드 서비스(java/org/quant/btapp/KeepAliveService.java). 안드로이드가 아니면 일반 Thread 와 같다."""
import threading
import time
import traceback

_lock = None
_svc = None
_fg_count = 0
_fg_lock = threading.Lock()


def _foreground(start):
    """계산 스레드가 여럿이어도 서비스는 하나만 켜고, 마지막 계산이 끝나면 끈다. 실패해도 계산은 계속한다.
    켤 때는 화면 스레드에서 불러야 한다(작업 스레드에서는 앱 클래스를 찾지 못한다)."""
    global _fg_count
    with _fg_lock:                  # 개수 변경과 켜기·끄기를 한 번에(끝나는 계산이 새 계산의 서비스를 끄지 않게)
        _fg_count = max(0, _fg_count + (1 if start else -1))
        if (start and _fg_count == 1) or (not start and _fg_count == 0):
            _service(start)


def _service(start):
    global _svc
    try:
        from kivy.utils import platform
        if platform != "android":
            return
        if start:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            intent = autoclass("android.content.Intent")(act, autoclass("org.quant.btapp.KeepAliveService"))
            _svc = (act, intent)
            if autoclass("android.os.Build$VERSION").SDK_INT >= 26:
                act.startForegroundService(intent)
            else:
                act.startService(intent)
        elif _svc is not None:
            _svc[0].stopService(_svc[1])
    except Exception:
        traceback.print_exc()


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

    def start(self):
        _foreground(True)               # 화면 스레드에서 켠다
        try:
            super().start()
        except Exception:
            _foreground(False)
            raise

    def run(self):
        held = False
        t0 = time.time()
        try:
            if self._wake is not None:
                try:
                    self._wake.acquire()
                    held = True
                except Exception:
                    traceback.print_exc()           # 권한이 없으면 계산만 한다
            super().run()
        finally:
            if held:
                try:
                    self._wake.release()
                except Exception:
                    traceback.print_exc()
            time.sleep(max(0.0, 5 - (time.time() - t0)))   # 서비스가 뜨기도 전에 끄면 앱이 종료될 수 있다
            _foreground(False)
            if self._wake is not None:
                try:
                    from jnius import detach        # 자바 호출을 모두 끝낸 뒤 마지막에
                    detach()
                except Exception:
                    traceback.print_exc()
