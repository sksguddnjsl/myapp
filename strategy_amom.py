# -*- coding: utf-8 -*-
"""A 모멘텀 전환 전략 순수 함수 (main_trading.py 실매매 엔진이 사용).

engine.sim_A(백테스트)와 같은 규칙:
  기준가 base = T0 이후 첫 체크 분의 KODEX200
  체크 분마다  mom = (K200 / base - 1) * 100
    mom < 0        -> 목표 -1 (인버스)
    mom >= K(%)    -> 목표 +1 (KODEX200)
    그 사이        -> 현재 포지션 유지
  지수필터 ON 이고 목표가 +1 인데 지수 < 전일종가 -> 목표 -1
시각 단위: 09:00 기준 경과 분(예: 09:30 = 30).
프리셋: A2 = 09:30 / 3분 / K 0.2% / 필터 ON,  A1 = 09:30 / 30분 / K 1.0% / 필터 OFF
"""
import math

A2_PARAMS = {"t0": "09:30", "interval": 3, "k": 0.2, "idx_filter": True}
A1_PARAMS = {"t0": "09:30", "interval": 30, "k": 1.0, "idx_filter": False}
LAST_MIN = 390          # 15:30 (호출 쪽에서 15:19 로 다시 자른다)


def hhmm_to_min(s) -> int:
    """'HH:MM' -> 09:00 기준 경과 분. 형식 오류는 ValueError."""
    h, m = str(s).split(":")
    return (int(h) - 9) * 60 + int(m)


def check_minutes(first_min: int, t0: str, interval: int) -> list:
    """체크 분(09:00 기준) 목록. 첫 체크 = max(T0, 첫 표본 분), 이후 interval 분 간격. (engine: c0 = max(0, t0 - m0))"""
    iv = max(int(interval), 1)
    start = int(first_min) + max(0, hhmm_to_min(t0) - int(first_min))
    return list(range(start, LAST_MIN, iv))


def target_at(k_now, base, x_now, pc, cur, kpct, filt):
    """체크 시각의 목표 포지션(+1/-1/0). 가격이 비면 None(판단 불가 -> 유지)."""
    try:
        k_now, base = float(k_now), float(base)
    except (TypeError, ValueError):
        return None
    if not (k_now > 0 and base > 0) or not math.isfinite(k_now) or not math.isfinite(base):
        return None
    mom = (k_now / base - 1.0) * 100.0
    if mom < 0:
        tg = -1
    elif mom >= float(kpct) - 1e-12:
        tg = 1
    else:
        tg = int(cur)
    if filt and tg == 1:
        try:
            if float(x_now) < float(pc):
                tg = -1
        except (TypeError, ValueError):
            pass
    return tg


def sanitize_params(raw, default=None) -> dict:
    """대시보드 값 검증(t0 09:00~15:00 HH:MM / interval 1~60 정수 / k 0~5 / idx_filter bool). 잘못된 값은 기본값(A2)."""
    out = dict(default or A2_PARAMS)
    if not isinstance(raw, dict):
        return out
    t0 = raw.get("t0")
    if isinstance(t0, str) and len(t0) == 5 and t0[2] == ":" and t0[:2].isdigit() and t0[3:].isdigit() and "09:00" <= t0 <= "15:00" and int(t0[3:]) < 60:
        out["t0"] = t0
    iv = raw.get("interval")
    if isinstance(iv, (int, float)) and not isinstance(iv, bool) and math.isfinite(iv) and int(iv) == iv and 1 <= int(iv) <= 60:
        out["interval"] = int(iv)
    k = raw.get("k")
    if isinstance(k, (int, float)) and not isinstance(k, bool) and math.isfinite(k) and 0 <= k <= 5:
        out["k"] = float(k)
    f = raw.get("idx_filter")
    if isinstance(f, bool):
        out["idx_filter"] = f
    return out
