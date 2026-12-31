# -*- coding: utf-8 -*-
"""계산 중에는 화면이 꺼져도 CPU 가 잠들지 않게 하는 Thread (안드로이드 WakeLock).
buildozer.spec 의 android.permissions 에 WAKE_LOCK 필요. 안드로이드가 아니면 일반 Thread 와 같다."""
import os
import threading
import time
import traceback

_lock = None
_fg_count = 0
_fg_lock = threading.Lock()


_log_file = None


def _log(msg):
    """계산 진단 기록. 앱 외부 저장소(Android/data/org.quant.btapp/files/calc_log.txt)에 남긴다."""
    global _log_file
    line = "%s %s\n" % (time.strftime("%H:%M:%S"), msg)
    if _log_file is None:
        # 파일 관리자에서 바로 보이도록 다운로드 폴더를 먼저 쓴다(모든 파일 접근 권한 필요).
        # 권한이 없으면 앱 전용 폴더로 바꾼다.
        _log_file = "/storage/emulated/0/Download/calc_log.txt"
        try:
            with open(_log_file, "a", encoding="utf-8") as f:
                f.write("")
        except Exception:
            try:
                from jnius import autoclass
                act = autoclass("org.kivy.android.PythonActivity").mActivity
                _log_file = os.path.join(act.getExternalFilesDir(None).getAbsolutePath(), "calc_log.txt")
            except Exception:
                _log_file = "calc_log.txt"
    try:
        with open(_log_file, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        print(line, end="")


def _importance():
    """이 프로세스의 중요도. 100=화면 앞, 125=포그라운드 서비스, 200 이상=백그라운드."""
    try:
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        am = act.getSystemService("activity")
        procs = am.getRunningAppProcesses()
        for i in range(procs.size()):
            p = procs.get(i)
            if p.pid == os.getpid():
                return p.importance
    except Exception:
        return None
    return None


def _monitor(stop, t0):
    while not stop.wait(20):
        _log("경과 %.0f초 중요도=%s" % (time.time() - t0, _importance()))
    try:
        from jnius import detach
        detach()
    except Exception:
        pass


def _foreground(start):
    """계산 스레드가 여럿이어도 서비스는 하나만 켜고, 마지막 계산이 끝나면 끈다. 실패해도 계산은 계속한다."""
    global _fg_count
    with _fg_lock:
        _fg_count = max(0, _fg_count + (1 if start else -1))
        n = _fg_count
    if (start and n != 1) or (not start and n != 0):
        return
    try:
        from kivy.utils import platform
        if platform != "android":
            return
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        svc = autoclass("org.quant.btapp.ServiceCalc")     # buildozer.spec 의 services = Calc:... 에 대응
        if start:
            svc.start(act, "")
            _log("포그라운드 서비스 시작 요청 완료")
        else:
            svc.stop(act)
            _log("포그라운드 서비스 중지")
    except Exception as e:
        _log("포그라운드 서비스 실패: %s" % e)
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

    def run(self):
        held = False
        t0 = time.time()
        stop = threading.Event()
        threading.Thread(target=_monitor, args=(stop, t0), daemon=True).start()
        _log("계산 시작 절전잠금=%s 중요도=%s" % (self._wake is not None, _importance()))
        _foreground(True)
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
            _foreground(False)
            stop.set()
            _log("계산 끝 %.1f초 중요도=%s" % (time.time() - t0, _importance()))
