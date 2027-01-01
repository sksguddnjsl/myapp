# -*- coding: utf-8 -*-
"""조합4개·A 모멘텀 신호 계산. 통합: strategy_amom.py + strategy15.py"""
import math
import sys


# ======================================================================
# 원본: strategy_amom.py
# A 모멘텀 전환 전략 순수 함수 (main_trading.py 실매매 엔진이 사용).
# 
# core.sim_A(백테스트)와 같은 규칙:
#   기준가 base = T0 이후 첫 체크 분의 KODEX200
#   체크 분마다  mom = (K200 / base - 1) * 100
#     mom < 0        -> 목표 -1 (인버스)
#     mom >= K(%)    -> 목표 +1 (KODEX200)
#     그 사이        -> 현재 포지션 유지
#   지수필터 ON 이고 목표가 +1 인데 지수 < 전일종가 -> 목표 -1
# 시각 단위: 09:00 기준 경과 분(예: 09:30 = 30).
# 프리셋: A2 = 09:30 / 3분 / K 0.2% / 필터 ON,  A1 = 09:30 / 30분 / K 1.0% / 필터 OFF
# ======================================================================
A2_PARAMS = {"t0": "09:30", "interval": 3, "k": 0.2, "idx_filter": True}
A1_PARAMS = {"t0": "09:30", "interval": 30, "k": 1.0, "idx_filter": False}
LAST_MIN = 390          # 15:30 (호출 쪽에서 15:19 로 다시 자른다)


def hhmm_to_min(s) -> int:
    """'HH:MM' -> 09:00 기준 경과 분. 형식 오류는 ValueError."""
    h, m = str(s).split(":")
    return (int(h) - 9) * 60 + int(m)


def check_minutes(first_min: int, t0: str, interval: int) -> list:
    """체크 분(09:00 기준) 목록. 첫 체크 = max(T0, 첫 표본 분), 이후 interval 분 간격. (core: c0 = max(0, t0 - m0))"""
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


# ======================================================================
# 원본: strategy15.py
# strategy15.py - 조합4개(1.개외기/수급·2.개반외기/수급·3.개반/수급·A1 균등 4분할) 신호 계산
# 2026-12-25: 4번째 레그(s15d)를 전략14 -> A1 모멘텀(09:30 · 30분 · 1.0% · 지수필터 없음)으로 교체
# 명세: 전략15_프롬프트_1530_개정14_단일본.md (2·3·11장)
# 
# main_trading.py 와 같은 폴더에 두면 봇이 불러 쓴다(주문은 main_trading.py 가 한다).
# 
# 검증(통합_일별자료.xlsx 로 명세 6장 기대값과 대조, openpyxl 필요):
#     python strategy15.py 통합_일별자료.xlsx
# ======================================================================
EVAL_FIRST = 30      # 첫 평가 분 인덱스(정상일 09:30). 대시보드 시작시각이 있으면 main_trading.py 가 대신 쓴다.
EVAL_LAST = 360      # 이후 신규 평가 없음(정상일 15:00)
EVAL_STEP = 30
COST = 0.0002        # 진입/청산 1회당 2bp (검증용 시뮬레이션)

LEG_KEYS = ("s15a", "s15b", "s15c", "s15d")
LEG_SPECS = {
    "s15a": {"label": "1.개외기/수급", "min_hold": 90, "loss_bp": 0},
    "s15b": {"label": "2.개반외기/수급", "min_hold": 90, "loss_bp": 0},
    "s15c": {"label": "3.개반/수급", "min_hold": 60, "loss_bp": 200},
    "s15d": {"label": "4.지수/1.0%", "min_hold": 0, "loss_bp": 0},
}

_NAMES = {"p": "개인", "anti": "개인반대", "f": "외국인", "o": "기관"}


def _sign(v) -> int:
    return 1 if v > 0 else (-1 if v < 0 else 0)


def _cum(g: dict, key: str, t: int) -> float:
    """t 시점 누적 순매수. 개인반대(anti)는 개인의 부호 반전."""
    return -g["p"][t] if key == "anti" else g[key][t]


def _profit(g: dict, key: str, t: int) -> float:
    """수익 = Σ F[s]·(지수[t]/지수[s] − 1), s ≤ t. F 는 누적의 1분 차분(첫 값 0)."""
    x = g["x"]
    cs1 = cs0 = 0.0
    prev = _cum(g, key, 0)
    for s in range(1, t + 1):
        cur = _cum(g, key, s)
        flow = cur - prev
        prev = cur
        cs1 += flow / x[s]
        cs0 += flow
    return x[t] * cs1 - cs0


def _best_group(g: dict, pool: tuple, t: int) -> str:
    return max(pool, key=lambda k: _profit(g, k, t))      # 동률이면 pool 앞쪽


def leg_signal(leg: str, g: dict, t: int) -> dict:
    """g = {"p": 개인 누적, "f": 외국인 누적, "o": 기관 누적, "x": 지수, "k": KODEX200(s15d 만 사용), "t0": 첫 표본 분(없으면 0)}.
    반환 {"tgt": +1(KODEX200) / -1(인버스) / 0(무포지션) / None(판단 불가), "why": 설명}. t 이하 데이터만 쓴다."""
    if t < 0 or any(len(g[k]) <= t for k in ("p", "f", "o", "x")):
        return {"tgt": None, "why": f"데이터 부족(t={t})"}
    if leg == "s15a":                                     # 1.개외기/수급
        best = _best_group(g, ("p", "f", "o"), t)
        v = _cum(g, best, t)
        return {"tgt": _sign(v), "why": f"수익그룹 {_NAMES[best]} 누적 {v:+,.0f}"}
    if leg == "s15b":                                     # 2.개반외기/수급
        best = _best_group(g, ("anti", "f", "o"), t)
        d = _cum(g, best, t) - _cum(g, best, max(0, t - 30))
        return {"tgt": _sign(d), "why": f"수익그룹 {_NAMES[best]} 30분 증감 {d:+,.0f}"}
    if leg == "s15c":                                     # 3.개반/수급
        d = _cum(g, "anti", t) - _cum(g, "anti", max(0, t - 30))
        return {"tgt": _sign(d), "why": f"개인반대 30분 증감 {d:+,.0f}"}
    if leg == "s15d":                                     # A1: 09:30 기준가 대비 30분 간격 모멘텀
        k = g.get("k")
        first = max(0, EVAL_FIRST - int(g.get("t0") or 0))     # 09:30 의 분 인덱스
        if not k or len(k) <= t or t < first or not k[first]:
            return {"tgt": None, "why": "A1 기준가 없음"}
        cur, base = 0, k[first]
        for i in range(first, t + 1, EVAL_STEP):          # 첫 평가부터 다시 따라가 유지 구간을 복원(재시작해도 같음)
            tg = target_at(k[i], base, g["x"][i], g["x"][0], cur, A1_PARAMS["k"], A1_PARAMS["idx_filter"])
            if tg is not None:
                cur = tg
        now = (k[i] / base - 1) * 100 if k[i] else 0.0
        return {"tgt": cur, "why": f"A1 09:30 대비 {now:+.2f}%"}
    raise ValueError(f"알 수 없는 레그: {leg}")


def allowed_change(cur: int, tgt: int, t: int, entry_t, min_hold: int) -> bool:
    """목표가 현재와 다르고, 보유 중이면 최소보유 분을 채웠을 때만 변경(무포지션이면 제한 없음)."""
    if tgt == cur:
        return False
    if cur == 0 or entry_t is None:
        return True
    return t - entry_t >= min_hold


def loss_hit(entry_px: float, px: float, realized: float, limit_bp: float) -> bool:
    """실현손익(진입비용 포함) + 평가손익 <= -한도 이면 True."""
    if limit_bp <= 0 or not entry_px or not px:
        return False
    return realized + (px / entry_px - 1.0) <= -limit_bp / 1e4


# ------------------------------------------------------------------
# 조합4개 레그 비교용 진입 필터(백테스트 전용, 실매매 미적용)
# ------------------------------------------------------------------
BAR_SEC, BAR_N, BB_WIDTH, VOTE_MIN = 180, 20, 2.0, 0.65
FILTER_VARIANTS = {                      # 키: (표시 이름, 적용 필터)
    "f_base": ("필터 없음", ()),
    "f_ch": ("1.채널 방향", ("ch",)),
    "f_dir": ("1+2.방향 일치", ("ch", "dir")),
    "f_flow": ("3.개인·지수 동행", ("flow",)),
    "f_vote": ("4.다수결 65%", ("vote",)),
    "f_all": ("1~4 모두", ("ch", "dir", "flow", "vote")),
    "f_bb": ("5.볼린저 방향", ("bb",)),
}
FILTER_KEYS = tuple(leg + "_" + v for leg in LEG_KEYS for v in FILTER_VARIANTS)     # 재현 기록 키

HOLD_CHOICES = (0, 30, 60, 90, 120)      # 최소보유(분) 최적화 후보. 기본값은 LEG_SPECS 의 min_hold
HOLD_KEYS = tuple("%s_h%d" % (leg, h) for leg in LEG_KEYS for h in HOLD_CHOICES if h != LEG_SPECS[leg]["min_hold"])
SIDE_KEYS = FILTER_KEYS + HOLD_KEYS      # 비교용 기록(순위·합계에서 뺀다)


def channel_states(secs: list, prices: list):
    """당일 표본 -> (3분봉 마감 시각, 채널 방향, 볼린저 방향). 방향은 반대 돌파 전까지 유지, 돌파 전은 0."""
    bars = {}
    for s, p in zip(secs, prices):
        if p and s >= 9 * 3600:
            bars[s // BAR_SEC] = p                       # 봉 안의 마지막 값 = 종가
    ends, ch, bb, closes, c, b = [], [], [], [], 0, 0
    for i in sorted(bars):
        x, prev = bars[i], closes[-BAR_N:]
        closes.append(x)
        if len(prev) == BAR_N:                           # 직전 20개 봉(현재 봉 제외)
            c = 1 if x > max(prev) else -1 if x < min(prev) else c
        last = closes[-BAR_N:]
        if len(last) == BAR_N:                           # 볼린저: 현재 봉 포함 20개, 2σ
            mid = sum(last) / BAR_N
            sd = math.sqrt(sum((v - mid) ** 2 for v in last) / BAR_N)
            b = 1 if x > mid + BB_WIDTH * sd else -1 if x < mid - BB_WIDTH * sd else b
        ends.append((i + 1) * BAR_SEC)
        ch.append(c)
        bb.append(b)
    return ends, ch, bb


def filtered_target(tgt, pos: int, ch: int, bb: int, flt):
    """레그 목표에 필터 1·2·4·5 적용(3번은 호출 쪽). 0 = 보유 안 함(청산은 최소보유 이후)."""
    if tgt is None:
        return None
    if "dir" in flt and tgt != ch:                       # 2. 방향 다름·돌파 없음
        return 0
    if tgt and tgt != pos:
        if "ch" in flt and ch and tgt != ch:             # 1. 채널 반대 방향 신규 진입 금지
            return 0
        if "bb" in flt and bb and tgt != bb:             # 5. 볼린저 반대 방향 신규 진입 금지
            return 0
        if "vote" in flt and [tgt, ch, bb].count(tgt) / 3 < VOTE_MIN:    # 4. 채널·볼린저·30분 중 2표
            return 0
    return tgt


# ------------------------------------------------------------------
# 아래는 검증 전용(봇은 사용하지 않는다)
# ------------------------------------------------------------------
def _simulate_leg(leg: str, g: dict, k: list, v: list) -> float:
    """하루 한 레그의 손익(소수). k/v = KODEX200/인버스 분 가격."""
    spec = LEG_SPECS[leg]
    n = len(g["x"])
    pos, entry_t, entry_px, realized, scanned, halted = 0, None, None, 0.0, 0, False

    def px(d, i):
        return (k if d > 0 else v)[i]

    def scan(upto):
        nonlocal pos, realized, halted
        if pos and spec["loss_bp"]:
            for i in range(max(entry_t + 1, scanned + 1), upto + 1):
                if loss_hit(entry_px, px(pos, i), realized, spec["loss_bp"]):
                    realized += px(pos, i) / entry_px - 1.0 - COST
                    pos, halted = 0, True
                    return

    for t in range(EVAL_FIRST, min(EVAL_LAST, n - 2) + 1, EVAL_STEP):
        scan(t)
        scanned = t
        if halted:
            break
        tgt = leg_signal(leg, g, t)["tgt"]
        if tgt is not None and allowed_change(pos, tgt, t, entry_t, spec["min_hold"]):
            if pos:
                realized += px(pos, t) / entry_px - 1.0 - COST
                pos = 0
            if tgt:
                pos, entry_t, entry_px = tgt, t, px(tgt, t)
                realized -= COST
    scan(n - 1)
    if pos:
        realized += px(pos, n - 1) / entry_px - 1.0 - COST
    return realized


def _load_days(path: str) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    cols = ("날짜", "시각", "개인", "외국인", "기관", "지수", "KODEX200", "인버스")
    days = {}
    for ws in wb.worksheets:
        if ws.title == "수집현황":
            continue
        rows = ws.iter_rows(values_only=True)
        head = list(next(rows, None) or [])
        if any(c not in head for c in cols):
            continue
        idx = [head.index(c) for c in cols]
        for r in rows:
            d, tm, p, f, o, x, k, v = (r[i] if i < len(r) else None for i in idx)
            if d is None or tm is None or x is None:
                continue
            tm = str(tm)
            if " " in tm:
                tm = tm.split(" ")[-1]
            parts = tm.split(":") if ":" in tm else [tm.zfill(6)[:2], tm.zfill(6)[2:4], tm.zfill(6)[4:]]
            sec = int(parts[0]) * 3600 + int(parts[1]) * 60 + (int(float(parts[2])) if len(parts) > 2 else 0)
            days.setdefault(str(d)[:10], {}).setdefault(sec, (p, f, o, x, k, v))      # 중복 시각은 첫 행
    wb.close()
    return days


def _grid(day: dict, asof_start: bool):
    """1분 격자. asof_start=False 는 명세(그 분의 마지막 값), True 는 봇 방식(분 시작 이하의 마지막 값)."""
    secs = sorted(s for s in day if 9 * 3600 <= s < 15 * 3600 + 31 * 60)
    if not secs:
        return None
    t0, end = secs[0] // 60, 15 * 60 + 30
    out = [[] for _ in range(6)]
    last = [None] * 6
    j = 0
    for m in range(t0, min(end, secs[-1] // 60) + 1):
        limit = m * 60 if asof_start else m * 60 + 59
        while j < len(secs) and (secs[j] <= limit or (asof_start and j == 0)):
            for c, val in enumerate(day[secs[j]]):
                if val is not None:
                    last[c] = float(val)
            j += 1
        for c in range(6):
            out[c].append(last[c])
    for c in range(6):                                    # 앞쪽 결측은 첫 유효값
        first = next((a for a in out[c] if a is not None), None)
        if first is None:
            return None
        out[c] = [first if a is None else a for a in out[c]]
    return {"p": out[0], "f": out[1], "o": out[2], "x": out[3], "k": out[4], "t0": t0 - 540}, out[4], out[5]


def verify(path: str, upto: str = "2026-12-04") -> None:
    days = _load_days(path)
    names = [LEG_SPECS[leg]["label"] for leg in LEG_KEYS] + ["조합4개"]
    expect = {"1.개외기/수급": 4366, "2.개반외기/수급": 4886, "3.개반/수급": 3552}      # A1 교체 후 A1·조합4개 는 기준값 없음
    for asof, title in ((False, "명세 방식(분 마지막 값)"), (True, "봇 방식(분 시작 값, 보수 기준)")):
        daily = []
        for d in sorted(days):
            if len(days[d]) < 300 or d > upto:
                continue
            built = _grid(days[d], asof)
            if built is None:
                continue
            legs = [_simulate_leg(leg, *built) * 1e4 for leg in LEG_KEYS]
            daily.append(legs + [sum(legs) / len(legs)])
        if not daily:
            print("계산할 날짜가 없습니다(컬럼명/날짜 형식을 확인하세요).")
            return
        print(f"\n[{title}] {len(daily)}거래일 (~{upto})")
        print(f"{'전략':8s} {'합계bp':>9s} {'승률':>7s} {'최악일':>7s} {'MDD':>7s} {'기대합계':>9s}")
        for i, name in enumerate(names):
            vals = [r[i] for r in daily]
            cum = peak = mdd = 0.0
            for a in vals:
                cum += a
                peak = max(peak, cum)
                mdd = min(mdd, cum - peak)
            exp = expect.get(name) if not asof else None
            win = sum(1 for a in vals if a > 0) / len(vals) * 100
            print(f"{name:8s} {sum(vals):+9,.0f} {win:6.1f}% {min(vals):+7,.0f} {mdd:+7,.0f} {(f'{exp:+,}' if exp else '-'):>9s}")
    print("\n기대값은 48거래일(2026-09-28~12-04) 기준. 허용 오차: 3.개반/수급 ±4bp, 조합4개 ±2bp, 그 외 ±1bp.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python strategy15.py 통합_일별자료.xlsx [마지막날짜 YYYY-MM-DD]")
    else:
        verify(sys.argv[1], *sys.argv[2:3])
