# -*- coding: utf-8 -*-
"""
엑셀 백테스트 엔진 (순수 파이썬, pandas/numpy 없음 -> 안드로이드 APK 빌드용)

전략
  B   = (1.개외기/수급 + 2.개반외기/수급 + 3.개반/수급 + A1) / 4              (기본, 항상 실행)
  1   = (①) 전일 B 일손익 < 0 이면 당일 0.5*A2 + 0.5*B
  2   = (②) B에 추격금지 100bp 적용 (지수[t]/지수[0]-1 >= +1% 이고 신호가 KODEX200이면 신규매수 차단)
  1+2 = (①+②) 2 적용 B 위에 1을 적용
  A2  = 모멘텀 전환 (09:30 / 3분 / K 0.2% / 지수필터 ON)
  D   = 종가 매수 -> 익일 시가 매도 (외+기 추종, 마지막 30분 반대) 균등
  A1  = 모멘텀 전환 (09:30 / 30분 / K 1.0% / 지수필터 OFF)
  D2  = D에서 규칙1·규칙2가 모두 신호인데 방향이 다르면 매수금지
  D2x1 = D2와 같고 한 규칙만 신호인 날은 투자금 전액(1배)으로 진입
  규칙1 = D-외기 규칙만 단독 1.0배, 규칙2 = D-30분 규칙만 단독 1.0배 (D = (규칙1+규칙2)/2)
  pce = (v38 후보) 개인 수급 반대 3창(W30·45·60) 다수결. 원본 표본 기준, 10분 평가·1분 위험관리, 불리 체결 (§2-2)
  최적 = 직접 고른 전략들의 일손익 균등 평균 (100만원 기준)
         + (자동) 후보 전략 중 수익극대화/손실최소화/균등 기준으로 최적 구성을 찾아 같은 방식으로 평균
  B+1+2+D2 = 1+2(장중) + D2(종가 매수->익일 시가) 일손익 합. 시간이 안 겹쳐 100만원 재사용

단위: 원, 100만원 기준, 수수료 편도 0.0037%, 세금 없음.
"""
import json
import os, re
import tempfile
import threading
import time
from datetime import datetime

FEE = 0.000037          # 편도 0.0037%
CAPITAL = 1_000_000
B_SLEEVE = 250_000      # B 하위 전략 1개당 25만원
PARTS = ("전반", "중반", "후반")   # (v48) 분석 기간의 거래일 3등분 (화면의 1/3 구간 버튼과 같은 나누기)
CELL_KEYS = tuple(p + "·" + u for p in PARTS for u in ("상승", "하락"))
SPLIT_KEYS = ("상승", "하락") + PARTS + CELL_KEYS
SLIP_TICKS = 0          # 한 번 체결당 불리한 호가 수 (run_backtest가 설정)
MIN_END = 915 * 60      # 15:15 전에 끝난 날은 덜 끝난 날로 보고 제외
# (v47) 실매매 체결 규칙. 세 값을 False / True / None 으로 두면 v46 과 같은 결과
HALT_FILL = True        # 거래정지 중 주문은 재개 시각 가격에 체결(신호는 평가 시각 자료 그대로)
CLOSE_SLIP = False      # 장 마감 청산(15:30 종가 단일가)에 호가 슬리피지를 적용할지
B4_A1 = True            # B 의 4번째 하위 전략 = A1 모멘텀. False 면 전략14(기준값 재현용)
A_LAST_CLOCK = 919      # A 모멘텀 마지막 평가 15:19 (main_trading AMOM_LAST_EVAL_SEC)
HALT_HOLD_SAMPLES = 3                       # 아래 3개는 main_trading.py 와 같은 값
HALT_FROM_SEC = 9 * 3600 + 300
HALT_BEFORE_SEC = 15 * 3600 + 19 * 60 + 30


def cost(px, fee=FEE):
    """편도 비용률 = 수수료 + 슬리피지. ETF 호가단위: 2,000원 미만 1원, 이상 5원"""
    return fee + SLIP_TICKS * (1 if px < 2000 else 5) / px


def _open_px(rows):
    """첫 유효 ETF 가격. 10:10 뒤에 시작하면 시가로 보지 않음(수능일 10시 개장 허용)"""
    for r in sorted(rows, key=lambda r: r[0]):
        if r[4] is not None and r[5] is not None and r[6] is not None:
            return (r[5], r[6]) if r[0] <= 610 * 60 else None
    return None

def halt_spans(rows):
    """거래정지 의심 구간 [[시작 초, 재개 초 또는 None]] (main_trading._rb_halt_spans 와 같은 규칙).
    rows = [(초, 개인, 외국인, 기관, 지수, K200, 인버스)] 시각순."""
    spans, streak, halted, prev = [], 0, False, None
    for r in rows:
        t = r[0]
        same = (prev is not None and r[4] is not None and r[1:7] == prev[1:7]
                and HALT_FROM_SEC <= prev[0] and t < HALT_BEFORE_SEC)
        if same:
            streak += 1
            if not halted and streak >= HALT_HOLD_SAMPLES:
                halted = True
                spans.append([t, None])
        else:
            if halted:
                halted = False
                spans[-1][1] = t
            streak = 0
        if t >= HALT_BEFORE_SEC and halted:
            halted = False
            spans[-1][1] = t
        prev = r
    return spans


def _in_halt(day, t):
    """분 인덱스 t 가 정지 구간 안인가."""
    sec = (day["m0"] + t) * 60
    return HALT_FILL and any(a <= sec < (b if b is not None else 10 ** 9) for a, b in day.get("halts", ()))


def _fill_min(day, t):
    """분 t 에 낸 주문이 실제 체결되는 분(정지 중이면 재개 분)."""
    if HALT_FILL:
        sec = (day["m0"] + t) * 60
        for a, b in day.get("halts", ()):
            if b is not None and a <= sec < b:
                return min(b // 60 - day["m0"], day["n"] - 1)
    return t


# ------------------------------------------------------------------ 로딩

def _to_sec(v):
    if v is None:
        return None
    if isinstance(v, str):
        p = v.split(":")
        return int(p[0]) * 3600 + int(p[1]) * 60 + int(float(p[2]) if len(p) > 2 else 0)
    if hasattr(v, "hour"):
        return v.hour * 3600 + v.minute * 60 + getattr(v, "second", 0)
    if isinstance(v, (int, float)):      # 엑셀 시간(하루 대비 비율)
        return int(round(v * 86400))
    return None


def _to_date(v):
    if v is None:
        return None
    if isinstance(v, str):
        return v[:10]
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    return str(v)[:10]


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


COLS = ["날짜", "시각", "개인", "외국인", "기관", "지수", "KODEX200", "인버스"]

# (v45) 종가 기준: True 면 '일별종가' 시트의 공식 종가를 쓴다(15:30 청산가·D 매수가·지수 종가/전일 종가).
# (v45) 공식 시가도 쓴다: D 매도가 = 시트의 open_k200·open_inv(10-14 이후 48일, 값이 없는 날은 자료의 첫 유효 행).
# False 면 v44까지의 구 기준(자료의 15:30 마지막 행, 첫 유효 행 시가). 시트가 없는 엑셀은 자동으로 구 기준이 된다.
OFFICIAL_CLOSE = True
# (v45) 개장 순연일은 자료가 15:30 에 끝나는데 공식 종가는 16:30 값이라 ETF·지수 종가는 격자 마지막 값을 쓴다(시가만 공식 값).
SHIFT_NO_CLOSE = ("2026-11-19", "2027-11-18")
CLOSE_SHEET = "일별종가"
# (12-22) 개장 순연일(10:00 개장)과 평일 휴장일. 새 일정이 공지되면 여기에 더한다.
OPEN_SHIFT_DAYS = ("2026-11-19", "2027-01-04", "2027-11-18")
# main_trading.py 의 EXTRA_HOLIDAYS 와 같은 날짜(2026-12-25 이후). 갱신할 때 함께 고친다.
HOLIDAYS = (
    "2026-12-25", "2026-12-31", "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-01",
    "2027-05-03", "2027-05-05", "2027-05-13", "2027-07-19", "2027-08-16", "2027-09-14",
    "2027-09-15", "2027-09-16", "2027-10-04", "2027-10-11", "2027-12-27", "2027-12-31",
)
SKIP_SHEETS = ("수집현황", CLOSE_SHEET)
MONTH_SHEET = re.compile(r"^\d{4}-\d{2}$")      # (v46) 월별 자료 시트 이름


class Raw(dict):
    """{날짜: 행 목록}. closes = {날짜: {'idx','k','inv'}} 는 '일별종가' 시트의 공식 종가(없으면 빈 dict)."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.closes = {}
        self.opens = {}        # (v45) {날짜: {'k','inv'}} = 시트의 공식 시가
        self.prev_idx = {}     # (12-22) {날짜: 시트의 전일 지수 종가} = 날짜 누락 점검용


def load_excel(path, progress=None):
    """엑셀 -> {날짜: [(초, 개인, 외국인, 기관, 지수, K200, 인버스), ...]}
    월별 시트(이름이 YYYY-MM 인 시트)만 읽는다. 앞 8개 컬럼만 사용.
    (v44) '일별종가' 시트는 days.closes 로 따로 읽는다."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    days = Raw()
    sheets = [ws for ws in wb.worksheets if MONTH_SHEET.match(ws.title.strip())]   # (v46) YYYY-MM 시트만 읽는다(메모·집계 시트가 있어도 오류 없음)
    for si, ws in enumerate(sheets):
        it = ws.iter_rows(min_row=1, max_col=8, values_only=True)
        header = next(it, None)
        if header is None:
            continue
        pos = {}
        for i, h in enumerate(header):
            if h in COLS:
                pos[h] = i
        if len(pos) < len(COLS):
            raise ValueError("시트 %s 에 필요한 컬럼이 없습니다: %s" % (ws.title, [c for c in COLS if c not in pos]))
        n = 0
        for r in it:
            d = _to_date(r[pos["날짜"]])
            s = _to_sec(r[pos["시각"]])
            if d is None or s is None:
                continue
            days.setdefault(d, []).append((
                s,
                _num(r[pos["개인"]]), _num(r[pos["외국인"]]), _num(r[pos["기관"]]),
                _num(r[pos["지수"]]), _num(r[pos["KODEX200"]]), _num(r[pos["인버스"]]),
            ))
            n += 1
            if progress and n % 4000 == 0:
                progress("%s 읽는 중... %d행" % (ws.title, n))
        if progress:
            progress("%s 완료 (%d/%d 시트)" % (ws.title, si + 1, len(sheets)))
    if CLOSE_SHEET in wb.sheetnames:
        it = wb[CLOSE_SHEET].iter_rows(values_only=True)
        header = next(it, None) or ()
        pos = {h: i for i, h in enumerate(header) if h}
        need = ("날짜", "close_idx", "close_k200", "close_inv")
        if all(c in pos for c in need):
            for r in it:
                d = _to_date(r[pos["날짜"]])
                if d is None:
                    continue
                days.closes[d] = {"idx": _num(r[pos["close_idx"]]), "k": _num(r[pos["close_k200"]]),
                                  "inv": _num(r[pos["close_inv"]])}
                if "prev_close_idx" in pos:
                    pi = _num(r[pos["prev_close_idx"]])
                    if pi:
                        days.prev_idx[d] = pi
                if "open_k200" in pos and "open_inv" in pos:                       # (v45) 공식 시가
                    ok, oi = _num(r[pos["open_k200"]]), _num(r[pos["open_inv"]])
                    if ok and oi:
                        days.opens[d] = {"k": ok, "inv": oi}
        elif progress:
            progress("일별종가 시트에 close_idx/close_k200/close_inv 열이 없어 구 기준으로 계산")
    wb.close()
    return days


def _file_key(path):
    """파일이 바뀌었는지 판단하는 키: 크기 + 앞/뒤 64KB의 crc (복사본이어도 같은 키)"""
    import zlib
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(65536)
        f.seek(max(0, size - 65536))
        tail = f.read(65536)
    return "%d_%08x_%08x" % (size, zlib.crc32(head), zlib.crc32(tail))


def load_cached(path, cache_dir=None, progress=None):
    """첫 로딩 후 JSON 캐시를 만들어 두 번째부터 빠르게 읽는다."""
    key = _file_key(path)
    cache_dir = cache_dir or os.path.dirname(os.path.abspath(path))
    cpath = os.path.join(cache_dir, "bt_cache.json")
    try:
        with open(cpath, "r", encoding="utf-8") as f:
            c = json.load(f)
        if c.get("key") == key and c.get("ver") == 4:
            if progress:
                progress("캐시에서 읽음")
            days = Raw({d: [tuple(r) for r in rows] for d, rows in c["days"].items()})
            days.closes = c.get("closes", {})
            days.opens = c.get("opens", {})
            days.prev_idx = c.get("prev_idx", {})
            return days
    except Exception:
        pass
    days = load_excel(path, progress)
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=cache_dir, prefix="bt_cache.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"key": key, "ver": 4, "days": days, "closes": days.closes, "opens": days.opens,
                       "prev_idx": days.prev_idx}, f)
        os.replace(tmp, cpath)
    except Exception:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return days


# ------------------------------------------------------------------ 매일 갱신 점검 (값·규칙은 바꾸지 않고 알리기만 한다)

def _hm(sec):
    return "%02d:%02d" % (sec // 3600, sec % 3600 // 60)


def check_data(days_raw):
    """[(날짜, 종류, 설명)]. 종류: 누락 / 늦은시작 / 잠정"""
    out = []
    ds = sorted(days_raw)
    closes = getattr(days_raw, "closes", {})
    prev_idx = getattr(days_raw, "prev_idx", {})
    first_close = min(closes) if closes else None
    for i, d in enumerate(ds):
        if i:
            a, b = (closes.get(ds[i - 1]) or {}).get("idx"), prev_idx.get(d)
            if a and b and abs(a - b) > 0.005:
                out.append((d, "누락", "전일종가 %.2f ≠ %s 종가 %.2f, 사이 거래일 누락 의심" % (b, ds[i - 1][5:], a)))
        ts = [r[0] for r in days_raw[d] if r[4] is not None and r[0] >= 9 * 3600]
        if not ts:
            continue
        if min(ts) > 9 * 3600 + 5 * 60 and d not in OPEN_SHIFT_DAYS:
            out.append((d, "늦은시작", "%s부터 수집. 평가 시각이 밀려 값이 달라짐" % _hm(min(ts))))
        if max(ts) < 15 * 3600 + 30 * 60:
            out.append((d, "잠정", "%s에서 끊김" % _hm(max(ts))))
        if first_close and d >= first_close:
            c = closes.get(d) or {}
            if not all(c.get(k) for k in ("idx", "k", "inv")):
                out.append((d, "잠정", "일별종가 행 없음(격자 값 사용)"))
    return out


def _day_fp(days_raw, d):
    import zlib
    rows = sorted(days_raw[d], key=lambda r: r[0])
    text = repr((rows, getattr(days_raw, "closes", {}).get(d), getattr(days_raw, "opens", {}).get(d)))
    return zlib.crc32(text.encode("utf-8"))


def track_history(days_raw, cache_dir):
    """직전 자료와 비교해, 이미 있던 날짜 중 바뀌었거나 사라진 날을 돌려준다(새 날짜 추가는 정상).
    결과는 자료가 다시 바뀔 때까지 유지된다."""
    path = os.path.join(cache_dir, "bt_history.json")
    fp = {d: _day_fp(days_raw, d) for d in days_raw}
    try:
        with open(path, "r", encoding="utf-8") as f:
            old = json.load(f)
    except Exception:
        old = {}
    ofp = old.get("fp") or {}
    if ofp == fp:
        return [tuple(x) for x in old.get("report", [])]
    out = [(d, "과거변경", "직전 실행 때와 자료가 다름(잠정→확정 포함)") for d in sorted(ofp) if d in fp and fp[d] != ofp[d]]
    out += [(d, "삭제", "직전 자료에 있던 날짜가 없음") for d in sorted(ofp) if d not in fp]
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"fp": fp, "report": out}, f)
    except Exception:
        pass
    return out


def warning_lines(warnings, limit=6):
    w = sorted(warnings, key=lambda x: x[0], reverse=True)
    lines = ["※ %s [%s] %s" % (d[5:], k, m) for d, k, m in w[:limit]]
    if len(w) > limit:
        lines.append("※ 외 %d건" % (len(w) - limit))
    return lines


def peek_dates(path):
    """계산 전에 마지막 자료일을 보이기 위해, 가장 최근 월 시트의 날짜만 읽는다."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for name in sorted((n for n in wb.sheetnames if MONTH_SHEET.match(n.strip())), reverse=True):
            ws = wb[name]
            header = next(ws.iter_rows(max_row=1, values_only=True), ())
            if "날짜" not in header:
                continue
            col = header.index("날짜") + 1
            out = {_to_date(r[0]) for r in ws.iter_rows(min_row=2, min_col=col, max_col=col, values_only=True) if r}
            out.discard(None)
            if out:
                return sorted(out)
        return []
    finally:
        wb.close()


def missing_weekdays(last_date, today):
    """마지막 자료일 다음 날부터 어제까지의 평일(알려진 휴장일 제외)."""
    from datetime import date, timedelta
    d = date(*map(int, last_date.split("-"))) + timedelta(days=1)
    out = []
    while d < today:
        if d.weekday() < 5 and d.isoformat() not in HOLIDAYS:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ 전처리

def _sign(x):
    return 1 if x > 0 else (-1 if x < 0 else 0)


def build_day(date, rows):
    """전략15 프롬프트 1장 전처리. 실패(행 수 300 미만 등)하면 None."""
    halts = halt_spans(sorted(rows, key=lambda r: r[0]))    # (v47) 원본 표본 기준
    rows = [r for r in rows if r[4] is not None]            # 지수 결측 제거
    rows.sort(key=lambda r: r[0])                            # 정렬(안정)
    ded, last_s = [], None
    for r in rows:                                           # 중복 시각 제거
        if r[0] != last_s:
            ded.append(r)
            last_s = r[0]
    rows = ded
    if len(rows) < 300:
        return None

    # 1분 리샘플(last, 열별 마지막 유효값) 후 forward-fill, 09:00~15:30
    bins = {}
    for r in rows:
        m = r[0] // 60
        if m < 540 or m > 930:
            continue
        b = bins.setdefault(m, [None] * 6)
        for j in range(6):
            if r[1 + j] is not None:
                b[j] = r[1 + j]
    if not bins:
        return None
    m0 = min(bins)
    n = 930 - m0 + 1
    cols = [[None] * n for _ in range(6)]
    cur = [None] * 6
    for i in range(n):
        b = bins.get(m0 + i)
        for j in range(6):
            if b is not None and b[j] is not None:
                cur[j] = b[j]
            cols[j][i] = cur[j]
    pr, fo, og, idx, k_raw, inv_raw = cols
    # 수급 선두 결측은 0 (누적 순매수는 09:00에 0에서 시작)
    for arr in (pr, fo, og):
        for i in range(n):
            if arr[i] is None:
                arr[i] = 0.0
            else:
                break
    # ETF: B용은 ffill 후 bfill
    def bf(a):
        a = list(a)
        first = next((v for v in a if v is not None), None)
        return [first if v is None else v for v in a]
    return {
        "date": date, "m0": m0, "n": n,
        "p": pr, "f": fo, "o": og, "idx": idx,
        "k_raw": k_raw, "inv_raw": inv_raw,
        "k": bf(k_raw), "inv": bf(inv_raw),
        "_cache": None, "halts": halts,
    }


def build_all(days_raw, skipped=None):
    out = []
    ds = sorted(days_raw)
    closes = getattr(days_raw, "closes", {}) if OFFICIAL_CLOSE else {}
    opens = getattr(days_raw, "opens", {}) if OFFICIAL_CLOSE else {}
    for i, d in enumerate(ds):
        day = build_day(d, days_raw[d])
        last = max((r[0] for r in days_raw[d] if r[4] is not None), default=0)
        why = "행 부족" if day is None else None
        if day is not None and last < MIN_END:
            why = "%02d:%02d까지" % (last // 3600, last % 3600 // 60)
        if why:
            if skipped is not None:
                skipped.append((d, why))
            continue
        # D 매도가 = 바로 다음 날짜(제외일 포함)의 시가
        no = opens.get(ds[i + 1]) if i + 1 < len(ds) else None                         # (v45) 공식 시가 우선, 없으면 첫 유효 행
        if no and no.get("k") and no.get("inv"):
            day["next_open"] = (no["k"], no["inv"])
        else:
            day["next_open"] = _open_px(days_raw[ds[i + 1]]) if i + 1 < len(ds) else None
        day["raw"] = days_raw[d]                                  # (v44) pce: 원본 표본
        c = closes.get(d) or {}
        day["off_idx"], day["k_close"], day["inv_close"] = c.get("idx"), c.get("k"), c.get("inv")   # (v45) 공식 종가
        if d in SHIFT_NO_CLOSE:                                   # (v45) 개장 순연일: ETF 종가는 격자 값(자료가 공식 종가 1시간 전에 끝남). (v46) 지수 종가도 격자 값
            day["k_close"] = day["inv_close"] = day["off_idx"] = None      # (v46) 지수 종가도 격자 값(§00 v45, §6-34 (2)); 시가만 공식 값
        out.append(day)
    for day in out:
        day["close"] = day["off_idx"] if day.get("off_idx") else day["idx"][-1]
        i, prev = ds.index(day["date"]), None
        if i:       # 바로 전 날짜(제외일 포함)의 종가
            p = ds[i - 1]
            prev = (None if p in SHIFT_NO_CLOSE else (closes.get(p) or {}).get("idx")) or next(
                (r[4] for r in sorted(days_raw[p], key=lambda r: r[0], reverse=True) if r[4]), None)
        day["prev_close"] = prev or day["idx"][0]
        day["chg"] = day["close"] / day["prev_close"] - 1
        day["up"] = day["chg"] > 0
        lo = min(day["idx"])
        day["rebound"] = day["close"] / lo - 1          # 지수 반등율: 장중 저점 대비 종가
    return out


# ------------------------------------------------------------------ B 하위 전략

SUBS = {
    "3'": dict(pool="pfo", sig="level", minhold=90, limit=None),
    "7":  dict(pool="Pfo", sig="delta", minhold=90, limit=None),
    "8":  dict(pool="P",   sig="delta", minhold=60, limit=200),
    "14": dict(pool="FO",  sig="flowpx", minhold=30, limit=None),
}


def _prep(day):
    c = day["_cache"]
    if c is not None:
        return c
    n, idx = day["n"], day["idx"]
    C = {
        "p": day["p"], "f": day["f"], "o": day["o"],
        "P": [-v for v in day["p"]],                     # 개인반대
        "FO": [a + b for a, b in zip(day["f"], day["o"])],
    }
    cs = {}
    for g in ("p", "f", "o", "P"):
        cg = C[g]
        cs1, cs0, a1, a0 = [], [], 0.0, 0.0
        for t in range(n):
            fd = 0.0 if t == 0 else cg[t] - cg[t - 1]
            a1 += fd / idx[t]
            a0 += fd
            cs1.append(a1)
            cs0.append(a0)
        cs[g] = (cs1, cs0)
    day["_cache"] = (C, cs)
    return day["_cache"]


def sim_sub(day, name, fee=FEE, chase=False, first_eval=30, interval=30, last_eval=360, delay=0, max_entries=None):
    """하위 전략 1개의 하루 시뮬레이션. 반환: (수익률 합, [(상품 L/I, 진입t, 청산t, 수익률)])"""
    if name == "A1":        # A1 단독과 같은 계산(sim_A). 진입·청산 분은 쓰는 곳이 없어 None
        sp = []
        v, _n, tr = sim_A(day, spans=sp, interval=30, kpct=1.0, filt=False, fee=fee, cap_won=1.0, delay=delay, max_entries=max_entries, chase=chase)
        return v, [(side, a, b, ret) for (side, ret), (_s, a, b) in zip(tr, sp)]
    sp = SUBS[name]
    C, cs = _prep(day)
    n, idx = day["n"], day["idx"]
    L = n - 1
    kp, ip = day["k"], day["inv"]
    pool = {"pfo": ("p", "f", "o"), "Pfo": ("P", "f", "o")}.get(sp["pool"])
    limit = sp["limit"]
    minhold = sp["minhold"]

    realized = 0.0
    pos = 0
    ent_t = ent_px = 0
    scan = 0
    stopped = False
    trades = []

    def price(side, t, grid=False):
        # (v45) 격자 마지막 분 = 공식 종가(없거나 마지막 분 진입분이면 격자 값). 손실한도 판정과 청산 모두 이 값을 쓴다.
        if t == L and not grid and not (pos != 0 and ent_t >= L):
            oc = day.get("k_close") if side > 0 else day.get("inv_close")
            if oc:
                return oc
        return kp[t] if side > 0 else ip[t]

    def fill(side, t, grid=False):
        return price(side, min(_fill_min(day, t) + delay, L), grid)

    def close(t, p, auction=False):
        nonlocal realized, pos
        r = p / ent_px - 1 - (fee if auction and not CLOSE_SLIP else cost(p, fee))
        realized += r
        trades.append(("L" if pos > 0 else "I", ent_t, t, r - cost(ent_px, fee)))   # 거래 손익: 진입·청산 비용 모두 반영
        pos = 0

    def run_scan(upto):
        """진입 다음 분부터 upto까지 손실한도 감시"""
        nonlocal scan, stopped
        if limit is None or pos == 0:
            return
        thr = -limit / 1e4
        for m in range(max(scan, ent_t + 1), upto + 1):
            if _in_halt(day, m):              # (v47) 정지 중에는 주문 불가
                continue
            p = price(pos, m)
            if realized + (p / ent_px - 1) <= thr:
                close(m, fill(pos, m))
                stopped = True
                return
        scan = upto + 1

    last = min(last_eval, L - 1)        # (v44) 개정24r1: 평가는 마지막 분 인덱스 미만에서만
    t = first_eval
    while t <= last:
        run_scan(t)
        # 신호
        if sp["sig"] == "level" or sp["sig"] == "delta":
            if sp["pool"] == "P":
                tg = _sign(C["P"][t] - C["P"][max(0, t - 30)])
            else:
                best, bv = None, None
                for g in pool:
                    v = idx[t] * cs[g][0][t] - cs[g][1][t]
                    if bv is None or v > bv:
                        best, bv = g, v
                tg = _sign(C[best][t]) if sp["sig"] == "level" else _sign(C[best][t] - C[best][max(0, t - 30)])
        else:  # flowpx (전략14)
            sf = _sign(C["FO"][t] - C["FO"][max(0, t - 60)])
            sx = _sign(idx[t] - idx[max(0, t - 60)])
            tg = sf if (sf == sx and sf != 0) else 0
        if chase and tg == 1 and pos != 1 and idx[t] / idx[0] - 1 >= 0.01:
            tg = 0
        if not stopped and tg != pos and (pos == 0 or t - ent_t >= minhold):
            if pos != 0:
                close(t, fill(pos, t))
            if tg != 0 and not flow_same(day, t):
                pos, ent_t, ent_px = tg, t, fill(tg, t, True)
                realized -= cost(ent_px, fee)
                scan = t + delay + 1
        t += interval
    run_scan(L)
    if pos != 0:
        close(L, price(pos, L), True)        # (v45) 종가 청산 = 공식 종가(마지막 분 진입분은 같은 분 가격 유지, price 가 처리)
    if max_entries and len(trades) > max_entries:     # 실매매 하루 매수 제한: 초과 진입은 체결하지 않은 것으로
        trades = trades[:max_entries]
        realized = sum(t[3] for t in trades)
    return realized, trades


def sim_B(day, fee=FEE, chase=False, sleeve=B_SLEEVE, delay=0, max_entries=None):
    """B(조합4개) 하루: 원 손익과 거래 목록(원 단위)"""
    total, tr = 0.0, []
    for name in b_legs().values():
        r, trades = sim_sub(day, name, fee, chase, delay=delay, max_entries=max_entries)
        total += r
        for (side, ti, to, ret) in trades:
            tr.append((side, ti, to, ret * sleeve))
    return total * sleeve, tr


# ------------------------------------------------------------------ A2

def sim_A(day, t0_min=570, interval=3, kpct=0.2, filt=True, fee=FEE, cap_won=CAPITAL, delay=0, max_entries=None, chase=False, spans=None):
    """A 모멘텀 전환. t0_min = 시계 분(09:30 = 570). 반환 (원 손익, 거래수, 거래 목록)"""
    n = day["n"]
    k, inv, idx = day["k_raw"], day["inv_raw"], day["idx"]
    c0 = max(0, t0_min - day["m0"])
    if c0 >= n - 1:
        return 0.0, 0, []
    base = k[c0]
    if base is None:                       # 11-19처럼 기준가가 비면 그날 거래 없음
        return 0.0, 0, []
    cap, pos, ent_px, seg_start = 1.0, 0, 0.0, 1.0
    ntr, trades = 0, []
    sig = 0             # 신호 방향(추격금지로 못 산 경우에도 유지, 봇과 같음)

    def px(side, t):
        return k[t] if side > 0 else inv[t]

    end = n - 1 if A_LAST_CLOCK is None else min(n - 1, A_LAST_CLOCK + 1 - day["m0"])
    for t in range(c0, end, interval):
        if k[t] is None or inv[t] is None:
            continue
        mom = (k[t] / base - 1) * 100
        if mom < 0:
            tg = -1
        elif mom >= kpct:
            tg = 1
        else:
            tg = sig
        if filt and tg == 1 and idx[t] < day["prev_close"]:
            tg = -1
        sig = tg
        if chase and tg == 1 and pos != 1 and idx[t] / idx[0] - 1 >= 0.01:
            tg = 0
        if tg != pos:
            f = min(_fill_min(day, t) + delay, n - 1)
            if k[f] is None or inv[f] is None:
                f = t
            if pos != 0:
                cap *= px(pos, f) / ent_px * (1 - cost(px(pos, f), fee))
                trades.append(("L" if pos > 0 else "I", cap - seg_start))
                pos = 0
                if spans is not None:
                    spans[-1][2] = t
            if tg != 0 and not flow_same(day, t):
                if spans is not None:
                    spans.append(["L" if tg > 0 else "I", t, n - 1])
                seg_start = cap
                cap *= (1 - cost(px(tg, f), fee))
                pos, ent_px = tg, px(tg, f)
                ntr += 1
    if pos != 0:
        t = n - 1
        p = px(pos, t)
        oc = day.get("k_close") if pos > 0 else day.get("inv_close")
        if oc:                               # (v45) 종가 청산 = 공식 종가
            p = oc
        if p is not None:
            cap *= p / ent_px * (1 - (cost(p, fee) if CLOSE_SLIP else fee))
            trades.append(("L" if pos > 0 else "I", cap - seg_start))
    if max_entries and len(trades) > max_entries:     # 실매매 하루 매수 제한
        trades = trades[:max_entries]
        cap, ntr = 1.0 + sum(v for _, v in trades), max_entries
    return (cap - 1) * cap_won, ntr, [(s, v * cap_won) for s, v in trades]


FILTER_FLOW_SAME = True      # 필터1: 최근 30분 개인 수급과 지수가 같은 방향이면 신규 진입 건너뜀
FILTER_CONS_IDX = True       # 필터2: 3개 이상 합의가 새로 생길 때 최근 30분 지수가 반대면 진입 금지
FILTER_CH = False            # 채널 방향 (아래 셋은 실매매 봇 재현에 적용, 기본 OFF)
FILTER_DIR = False           # 방향 일치
FILTER_VOTE = False          # 다수결 65%
FILTER_BB = False            # 볼린저 방향 (20봉 2σ 돌파 반대 방향 신규 진입 금지)
FILTER_WIN = 30              # 분


def flow_same(day, t):
    b = max(0, t - FILTER_WIN)
    return FILTER_FLOW_SAME and (day["p"][t] - day["p"][b]) * (day["idx"][t] - day["idx"][b]) > 0


def idx_against(day, t, sign):
    return FILTER_CONS_IDX and (day["idx"][t] - day["idx"][max(0, t - FILTER_WIN)]) * sign < 0


AGREE_OK = ("B", "B-1", "B-2", "B-3", "B-4", "A1", "A2", "2")     # 장중 거래 시각이 있는 전략


def agree_target(signs):
    """signs = 구성별 방향(+1/-1/0). 반환 = 방향 x 투입 비중.
    모두 같은 방향 100% · 1개만 무신호이고 2개 이상 같은 방향 1/3 · 그 외(반대 방향 포함) 매매 안 함"""
    live = [x for x in signs if x]
    if len(set(live)) != 1:
        return 0.0
    if len(live) == len(signs):
        return float(live[0])
    return live[0] / 3 if len(live) == len(signs) - 1 and len(live) >= 2 else 0.0


def sim_agree(day, members, fee=FEE, delay=0, max_entries=None):
    """합의 비중대로 보유. members = 전략별 [(L/I, 진입t, 청산t, 비중)].
    반환 [(L/I, 진입t, 청산t, 투자금 대비 수익률)]. 비중 증액은 추가 매수(매수 횟수에 포함), 감액은 일부 매도."""
    last = day["n"] - 1
    out, lots, held, buys = [], [], None, 0      # lots = [진입t, 매수가, 비중]
    formed, vetoed = 0, False

    def price(side, t):
        return day["k" if side == "L" else "inv"][t]

    def sell(t, p, cost_rate, size):
        while lots and size > 1e-9:              # 나중에 산 것부터
            t_in, buy, w = lots[-1]
            q = min(w, size)
            out.append((held, t_in, t, (p / buy - 1 - cost_rate - cost(buy, fee)) * q))
            size -= q
            if w - q > 1e-9:
                lots[-1][2] = w - q
            else:
                lots.pop()

    for t in sorted({x for tr in members for _s, a, b, _w in tr for x in (a, b) if x < last}):
        signs = []
        for tr in members:
            net = sum(w if s == "L" else -w for s, a, b, w in tr if a <= t < b)
            signs.append((net > 1e-9) - (net < -1e-9))
        target = agree_target(signs)
        if len(members) >= 3:
            sign = (target > 0) - (target < 0)
            if sign != formed:                   # 합의가 새로 생긴 시점에만 판정
                formed, vetoed = sign, bool(sign) and idx_against(day, t, sign)
            if vetoed:
                target = 0.0
        side = "L" if target > 0 else "I" if target < 0 else None
        have = sum(x[2] for x in lots)
        want = abs(target)
        if side == (held if lots else None) and abs(want - have) < 1e-9:
            continue
        f = min(_fill_min(day, t) + delay, last)
        if lots and (side != held or want < have):
            p = price(held, f)
            sell(t, p, cost(p, fee), have if side != held else have - want)
        have = sum(x[2] for x in lots)
        if side and want - have > 1e-9 and (not max_entries or buys < max_entries) and not (not lots and flow_same(day, t)):
            held = side
            lots.append([t, price(side, f), want - have])
            buys += 1
    if lots:
        p = day.get("k_close" if held == "L" else "inv_close") or price(held, last)
        sell(last, p, cost(p, fee) if CLOSE_SLIP else fee, sum(x[2] for x in lots))
    return out


# ------------------------------------------------------------------ D (종가 매수 -> 익일 시가 매도)

def _median(v):
    s = sorted(v)
    m = len(s)
    return s[m // 2] if m % 2 else (s[m // 2 - 1] + s[m // 2]) / 2


D_BY_BUY = True          # D 계열 손익을 적는 날짜: True = 매수일, False = 매도일(종전)


D_BOTH_ONLY = True       # D(외기.30분/종가): 두 신호가 모두 있고 방향이 같을 때만 매수. False = 종전


def sim_D(days, fee=FEE, conflict_skip=False, single_w=0.5, only=None, chase=False, both_only=False, chase_rules=None):
    """D = (D-외기 + D-30분) / 2. 반환: {날짜: 손익}, 거래목록[(날짜(D_BY_BUY 에 따라 매수일/매도일), 규칙, 상품, 원손익(0.5배 반영))]
    conflict_skip=True (D2): 규칙1(외기)과 규칙2(30분)가 모두 신호인데 방향이 다르면 그날 매수 금지.
    single_w: 한 규칙만 신호인 날의 비중 (0.5 = D와 동일, 1.0 = 1배). 두 규칙이 같은 방향이면 항상 0.5씩."""
    def at(day, clock_min):
        t = clock_min - day["m0"]
        return t if 0 <= t < day["n"] else None

    sig = []
    for day in days:
        t20, t14, t1450 = at(day, 920), at(day, 860), at(day, 890)   # 15:20, 14:20, 14:50
        if None in (t20, t14, t1450):
            sig.append(None)
            continue
        s1 = (day["f"][t20] + day["o"][t20]) - (day["f"][t14] + day["o"][t14])
        s2 = day["idx"][t20] / day["idx"][t1450] - 1
        sig.append((s1, s2))

    pnl = {d["date"]: 0.0 for d in days}
    trades = []
    hist1, hist2 = [], []
    for i, day in enumerate(days):
        s = sig[i]
        if s is not None and (D_BY_BUY or i + 1 < len(days)):
            t20 = 920 - day["m0"]
            book = day["date"] if D_BY_BUY else days[i + 1]["date"]
            cands = []                                       # (규칙번호, 방향)
            for ridx, (val, hist) in enumerate(((s[0], hist1), (s[1], hist2))):
                if len(hist) >= 5 and abs(val) >= _median([abs(x) for x in hist]) and val != 0:
                    cands.append((ridx, _sign(val) if ridx == 0 else -_sign(val)))
            if conflict_skip and len(cands) == 2 and cands[0][1] != cands[1][1]:
                cands = []                                   # 두 규칙 방향 불일치 -> 매수 금지
            if both_only and (len(cands) != 2 or cands[0][1] != cands[1][1]):
                cands = []                                   # 두 신호가 같은 방향이 아니면 매수 안 함
            if only is not None:                             # 규칙1(0)/규칙2(1) 단독, 1.0배
                cands = [c for c in cands if c[0] == only]
            rules = chase_rules if chase_rules is not None else ((0, 1) if chase else ())      # 추격금지를 적용할 규칙
            if rules and day["idx"][t20] / day["idx"][0] - 1 >= 0.01:      # 추격금지: KODEX200 신규매수만 뺀다
                cands = [c for c in cands if not (c[1] == 1 and c[0] in rules)]
            if flow_same(day, t20):
                cands = []
            for ridx, side in cands:
                buy = (day.get("k_close") if side > 0 else day.get("inv_close")) or \
                      (day["k_raw"][-1] if side > 0 else day["inv_raw"][-1])     # (v45) 매수가 = 공식 종가, 없으면 15:30 행
                sell = None
                if day["next_open"] is not None:
                    sell = day["next_open"][0 if side > 0 else 1]
                if buy and sell:
                    ret = sell / buy - 1 - cost(buy, fee) - cost(sell, fee)
                    w_ = 1.0 if only is not None else (single_w if len(cands) == 1 else 0.5)
                    won = ret * CAPITAL * w_             # 규칙당 건당 100만원, D 합성은 규칙마다 0.5배(단독 신호는 single_w)
                    pnl[book] += won
                    trades.append((book, "외기" if ridx == 0 else "30분", "L" if side > 0 else "I", won))
        if s is not None:
            hist1.append(abs(s[0]))
            hist2.append(abs(s[1]))
    return pnl, trades


# ------------------------------------------------------------------ 통계


# ------------------------------------------------------------------ pce (v38 후보: 개인 수급 반대 3창 다수결, §2-2)

PCE_W = (30, 45, 60)                       # 관찰창(분)
PCE_FIRST = 9 * 3600 + 50 * 60             # 평가 시작 09:50
PCE_LAST = 15 * 3600 + 19 * 60             # 평가 끝 15:19
PCE_LAST_EXEC = PCE_LAST + 59              # 이 시각을 넘는 표본에는 체결하지 않음
PCE_SHIFT = {d: 3600 for d in OPEN_SHIFT_DAYS}   # 개장 순연일: 신호 평가 시작만 민다(위험관리 범위는 안 민다)
PCE_QTY = 3                                # KODEX200 3주
PCE_ADV = {"K": 1.2, "I": 0.5}             # 불리 호가 수 (KODEX200 1.2, 인버스 0.5)
PCE_GAP = 120                              # 지수 표본 공백 한계(초)
PCE_MINHOLD = 20 * 60                      # 신호 소멸 청산의 최소 보유


def _tick_unit(px):
    return 1 if px < 2000 else 5


def sim_pce(rows, date, fee=FEE, k_close=None, inv_close=None):
    """pce 하루. 반환 (원 손익(3주 기준), [(L/I, 건당 원 손익)], 환산 기준가).
    100만원 환산 = 원 손익 / (기준가 x 3) x 1,000,000, 기준가 = 10:00 이후 첫 유효 KODEX200 가격."""
    from bisect import bisect_right
    rows = sorted(rows, key=lambda r: r[0])
    T0 = 9 * 3600
    t_open = T0 + 60                                   # 판단·체결은 09:01:00 이후 표본
    shift = PCE_SHIFT.get(date, 0)

    pt, pv, xt = [], [], []                            # 개인 누적 순매수 / 지수 표본 시각 (09:00 이후, 원본 그대로)
    for r in rows:
        if r[0] < T0:
            continue
        if r[1] is not None:
            pt.append(r[0])
            pv.append(r[1])
        if r[4] is not None and r[4] > 0:
            xt.append(r[0])
    if not pt:
        return 0.0, [], None
    gaps = [(a, b) for a, b in zip(xt, xt[1:]) if b - a > PCE_GAP]

    # ETF 유효 가격(양수만): 09:01 이후
    pr = {"K": ([], []), "I": ([], [])}
    for r in rows:
        if r[0] < t_open:
            continue
        for key, j in (("K", 5), ("I", 6)):
            if r[j] is not None and r[j] > 0:
                pr[key][0].append(r[0])
                pr[key][1].append(r[j])
    if not pr["K"][0] or not pr["I"][0]:
        return 0.0, [], None
    base = next((v for t, v in zip(*pr["K"]) if t >= 10 * 3600), pr["K"][1][0])

    # 동결 구간: 지수와 ETF 가격이 직전 표본과 같은 표본이 5개 이상 연속 -> [첫 동일 표본, 값이 바뀐 첫 표본)
    frozen = []
    prev, run_start, run_n = None, None, 0
    for r in rows:
        if r[0] < t_open or r[4] is None or r[5] is None or r[6] is None:
            continue
        cur = (r[4], r[5], r[6])
        if prev is not None and cur == prev:
            if run_n == 0:
                run_start = r[0]
            run_n += 1
        else:
            if run_n >= 5:
                frozen.append((run_start, min(r[0], PCE_LAST + 30)))
            run_n = 0
        prev = cur
    if run_n >= 5:
        frozen.append((run_start, PCE_LAST + 30))

    def is_frozen(t):
        return any(a <= t < b for a, b in frozen)

    def pgrid(t):                                      # 1분 격자: 정각 이하 마지막 표본 (앞쪽이 비면 첫 표본)
        return pv[max(bisect_right(pt, t) - 1, 0)]

    wdir = {w: 0 for w in PCE_W}

    def signal(sl):
        """3창 방향을 갱신하고 최종 방향(-1/0/+1). 셋 다 보류면 None(신호 갱신 안 함)"""
        m = (sl // 60) * 60
        held = 0
        for w in PCE_W:
            lb = sl - w * 60
            if any(b <= sl and b >= lb for a, b in gaps):      # 최근 W분 안에 끝난 지수 공백 -> 이 창 유지
                held += 1
                continue
            dp = pgrid(m) - pgrid(m - w * 60)
            if dp > 0:
                wdir[w] = -1                                   # 개인 순매수 증가 -> 인버스
            elif dp < 0:
                wdir[w] = 1                                    # 감소 -> KODEX200
        if held == len(PCE_W):
            return None
        sm = sum(wdir.values())
        return (sm > 0) - (sm < 0)

    def last_px(key, t):                                       # t 이하 마지막 유효 가격
        j = bisect_right(pr[key][0], t) - 1
        return pr[key][1][j] if j >= 0 else None

    def next_sample(key, t):                                   # (t+3초) 다음 유효 표본
        j = bisect_right(pr[key][0], t + 3)
        if j >= len(pr[key][0]) or pr[key][0][j] > PCE_LAST_EXEC:
            return None
        return pr[key][0][j], pr[key][1][j]

    def sell_px(key, px):
        return px - PCE_ADV[key] * _tick_unit(px)

    def buy_px(key, px):
        return px + PCE_ADV[key] * _tick_unit(px)

    st = {"d": 0, "key": None, "q": 0, "cost": 0.0, "ts": None}
    realized = 0.0
    trades = []
    k0950 = last_px("K", PCE_FIRST) or pr["K"][1][0]
    limit = -(PCE_QTY * k0950 * 0.015)

    def do_close(t):
        nonlocal realized
        ns = next_sample(st["key"], t)
        if ns is None:
            return None
        px = sell_px(st["key"], ns[1])
        pnl = st["q"] * px * (1 - fee) - st["cost"]
        realized += pnl
        trades.append(("L" if st["d"] > 0 else "I", pnl))
        st.update(d=0, key=None, q=0, cost=0.0, ts=None)
        return pnl

    def do_open(d, t):
        nonlocal realized
        key = "K" if d > 0 else "I"
        ns = next_sample(key, t)
        if ns is None:
            return False
        if FILTER_FLOW_SAME:
            def change(col):
                seen = [(r[0], r[col]) for r in rows if r[0] <= t and r[col] is not None]
                if not seen:
                    return 0.0
                old = [v for s_, v in seen if s_ <= t - FILTER_WIN * 60]
                return seen[-1][1] - (old[-1] if old else seen[0][1])
            if change(1) * change(4) > 0:
                return False
        px = buy_px(key, ns[1])
        if key == "K":
            q = PCE_QTY
        else:
            kpx = last_px("K", ns[0]) or k0950
            q = max(1, int(PCE_QTY * kpx / px + 0.5))
        st.update(d=d, key=key, q=q, cost=q * px * (1 + fee), ts=ns[0])
        return True

    slots = set(range(PCE_FIRST + shift, PCE_LAST + 1, 600))
    minutes = set(range(PCE_FIRST, PCE_LAST + 1, 60))
    done = False
    for t in sorted(slots | minutes):
        if done:
            break
        if is_frozen(t):
            continue
        if t in minutes and st["d"] != 0:                      # 위험관리: 일 손실 한도
            px = last_px(st["key"], t + 3)
            if px is not None:
                unreal = st["q"] * sell_px(st["key"], px) * (1 - fee) - st["cost"]
                if realized + unreal <= limit:
                    do_close(t)
                    done = True
                    continue
        if t in slots:
            tgt = signal(t)
            if tgt is None or tgt == st["d"]:
                continue
            if tgt == 0:                                       # 신호 소멸 청산: 최소 보유 20분
                if st["ts"] is not None and t - st["ts"] < PCE_MINHOLD:
                    continue
                pnl = do_close(t)
                if pnl is not None and pnl < 0:
                    done = True                                # 연속 손실 1회: 당일 종료
            elif st["d"] == 0:
                do_open(tgt, t)
            else:                                              # 반대 전환
                pnl = do_close(t)
                if pnl is None:
                    continue
                if pnl < 0:
                    done = True
                    continue
                do_open(tgt, t)
    if st["d"] != 0:                                           # 잔여 포지션: 공식 종가(없으면 마지막 표본, 불리 체결 없음)
        px = (k_close if st["key"] == "K" else inv_close) or pr[st["key"]][1][-1]
        pnl = st["q"] * px * (1 - fee) - st["cost"]
        realized += pnl
        trades.append(("L" if st["d"] > 0 else "I", pnl))
    return realized, trades, base


def mdd(series):
    peak = cum = 0.0
    worst = 0.0
    for v in series:
        cum += v
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


def summarize(vals, ntrades=None):
    tot = sum(vals)
    return {
        "total": tot, "ret": tot / CAPITAL * 100, "mdd": mdd(vals),
        "worst": min(vals) if vals else 0, "best": max(vals) if vals else 0,
        "win": 100.0 * sum(1 for v in vals if v > 0) / len(vals) if vals else 0,
        "trades": ntrades,
    }


def split_stats(dates, vals, ups):
    """상승/하락, 전반/중반/후반(거래일 3등분), 6칸"""
    g = {k: [] for k in SPLIT_KEYS}
    n = len(vals)
    for p, part in enumerate(PARTS):
        for i in range(n * p // 3, n * (p + 1) // 3):
            ud = "상승" if ups[i] else "하락"
            for k in (ud, part, part + "·" + ud):
                g[k].append(vals[i])
    out = {}
    for k, a in g.items():
        out[k] = {"sum": sum(a), "days": len(a), "avg": sum(a) / len(a) if a else 0,
                  "win": 100.0 * sum(1 for x in a if x > 0) / len(a) if a else 0}
    out["동시만족"] = all(out[k]["sum"] > 0 for k in CELL_KEYS)
    return out


# ------------------------------------------------------------------ 실행

# ------------------------------------------------------------------ 최적 구성 자동 탐색
AUTO_MODES = ("수익극대화", "손실최소화", "균등")
AUTO_POOL = [s_ for s_ in ("B", "B-1", "B-2", "B-3", "1", "2", "1+2", "A1", "A2", "D", "D2", "D2x1", "규칙1", "규칙2")]      # pce 는 기준값 불일치로 제외
_B_FAM = {"B", "1", "2", "1+2"}                       # 서로 B의 변형 -> 함께 넣지 않음
_B_SUB = {"B-1", "B-2", "B-3", "B-4"}                 # B의 구성 요소 -> B 계열과 함께 넣지 않음
_D_FAM = {"D", "D2", "D2x1", "규칙1", "규칙2"}         # 같은 종가->시가 규칙 계열


def _conflict(a, b):
    """겹치는 전략(같은 신호의 변형)은 함께 넣지 않는다. 과최적화와 중복 투자를 줄이기 위함."""
    if B4_A1:           # A1 = B-4
        a, b = ("B-4" if x == "A1" else x for x in (a, b))
        if a == b:
            return True
    if (a in _B_FAM and b in _B_FAM) or (a in _D_FAM and b in _D_FAM):
        return True
    return (a in _B_FAM and b in _B_SUB) or (b in _B_FAM and a in _B_SUB)


def _mix_metrics(vals, cells):
    cs = [sum(vals[i] for i in c) for c in cells if c]
    return {"total": sum(vals), "mdd": mdd(vals), "worst": min(vals) if vals else 0.0,
            "cells": cs, "gate": bool(cs) and all(x > 0 for x in cs)}


def _mix_key(mode, m):
    """클수록 좋은 순위 키.
    수익극대화: 총손익 최대(동률이면 MDD 작은 쪽)
    손실최소화: (총손익>0 인 것 우선) MDD 가장 작은 것, 다음 최악일, 다음 총손익
    균등      : 상승·하락 x 전반·중반·후반 6칸이 모두 플러스인 것만 우선, 그 안에서 총손익/|MDD| 최대.
               하나도 없으면 가장 약한 칸이 가장 큰 것(약한 칸 보강)"""
    if mode == "수익극대화":
        return (m["total"], m["mdd"])
    if mode == "손실최소화":
        return (m["total"] > 0, m["mdd"], m["worst"], m["total"])
    if m["gate"]:
        return (1, m["total"] / max(abs(m["mdd"]), 1.0))
    return (0, min(m["cells"]) if m["cells"] else 0.0)


def _cells_for(dates, ups, ix):
    """ix 구간을 3등분 x 상승/하락 = 최대 6칸 (빈 칸 제외)."""
    n, out = len(ix), []
    for p in range(3):
        part = ix[n * p // 3:n * (p + 1) // 3]
        for u in (True, False):
            c = [i for i in part if bool(ups[i]) == u]
            if c:
                out.append(c)
    return out


def _search(series, dates, ups, pool, mode, ix, dedup, max_k, top):
    import heapq
    cells = _cells_for(dates, ups, ix)
    n = len(ix)
    base = {p: [series[p][i] for i in ix] for p in pool}
    cells_loc = []
    pos = {i: j for j, i in enumerate(ix)}
    for c in cells:
        cells_loc.append([pos[i] for i in c])
    heap, count, seq = [], [0], [0]

    def rec(start, chosen, acc):
        for j in range(start, len(pool)):
            p = pool[j]
            if dedup and any(_conflict(p, q) for q in chosen):
                continue
            new = [a + b for a, b in zip(acc, base[p])] if acc else list(base[p])
            ch = chosen + [p]
            k = len(ch)
            vals = [x / k for x in new]
            m = _mix_metrics(vals, cells_loc)
            count[0] += 1
            seq[0] += 1
            item = (_mix_key(mode, m), -len(ch), -seq[0], ch, m)
            if len(heap) < top:
                heapq.heappush(heap, item)
            elif item[:3] > heap[0][:3]:
                heapq.heapreplace(heap, item)
            if k < max_k:
                rec(j + 1, ch, new)

    rec(0, [], None)
    out = sorted(heap, key=lambda t: t[:3], reverse=True)
    return [{"names": t[3], **t[4]} for t in out], count[0]


def find_mix(series, dates, ups, pool, mode, dedup=True, max_k=6, top=5):
    """후보 전략(pool)의 부분집합 중 mode 기준 최적 구성을 찾는다. 구성은 균등 평균(100만원 기준 일손익).
    series: {전략: 일손익 리스트(100만원 기준)}. 반환: {"mode","pool","top"[],"combos","oos"}
    oos: 앞 2/3(전반·중반)만으로 같은 기준 최적을 찾아 뒤 1/3(후반)에서 확인한 결과(과최적화 점검). 어느 쪽이 5일 미만이면 None."""
    if mode not in AUTO_MODES:
        raise ValueError("모드는 %s 중 하나" % "/".join(AUTO_MODES))
    pool = [p for p in pool if p in series]
    N = len(dates)
    ix_all = list(range(N))
    top_all, combos = _search(series, dates, ups, pool, mode, ix_all, dedup, max_k, top)
    oos = None
    tr, te = ix_all[:N * 2 // 3], ix_all[N * 2 // 3:]
    if len(tr) >= 5 and len(te) >= 5:
        best_tr, _c = _search(series, dates, ups, pool, mode, tr, dedup, max_k, 1)
        nm = best_tr[0]["names"]
        v_te = [sum(series[p][i] for p in nm) / len(nm) for i in te]
        v_tr = [sum(series[p][i] for p in nm) / len(nm) for i in tr]
        oos = {"names": nm, "train_total": sum(v_tr), "train_mdd": mdd(v_tr),
               "test_total": sum(v_te), "test_mdd": mdd(v_te), "test_worst": min(v_te),
               "train_days": len(tr), "test_days": len(te)}
    return {"mode": mode, "pool": pool, "top": top_all, "combos": combos, "oos": oos, "dedup": dedup}


BSUB = {"B-1": "3'", "B-2": "7", "B-3": "8", "B-4": "14"}      # (v46) B 분해: B-n = 하위 전략 1개를 100만원 전액으로 운용(B = 4개 평균)


def b_legs():
    """B-n -> 하위 전략 이름(B4_A1 반영)."""
    return dict(BSUB, **{"B-4": "A1" if B4_A1 else "14"})


STRATS = ["B", "B-1", "B-2", "B-3", "B-4", "1", "2", "1+2", "A1", "A2", "D", "D2", "D2x1", "규칙1", "규칙2", "pce", "B+1+2+D2", "최적", "최적1", "최적2"]
SLOTS = ("최적1", "최적2")          # 직접 고른 전략의 균등 평균 2벌

# 화면 표시 이름(내부 키는 그대로). B-4 = A1 모멘텀이라 화면에서는 A1 하나만 고른다.
LABELS = {"B": "조합4개", "B-1": "1.개외기/수급", "B-2": "2.개반외기/수급", "B-3": "3.개반/수급", "B-4": "4.지수/1.0%", "A1": "4.지수/1.0%", "A2": "지수/0.2%",
          "1": "전일손실/50%", "2": "추격금지", "1+2": "금지+지수/0.2%", "D": "외기.30분/종가", "D2": "종가D2", "D2x1": "D2전액",
          "규칙1": "외기/종가", "규칙2": "30분/종가", "pce": "개반/3구간", "B+1+2+D2": "금지지수/0.2%+D2"}
EXTRA_NAMES = {}        # 랭킹에서 추가한 전략 {키: 표시 이름}


def label(key):
    return EXTRA_NAMES.get(key) or LABELS.get(key, key)


def key_of(name):
    """표시 이름 -> 내부 키."""
    return "A1" if name in ("A1", "4.지수/1.0%") else next((k for k, v in LABELS.items() if v == name), name)


# 거래 1건이 쓰는 금액 / 투자금. B 계열은 25만원씩 4분할, D 는 규칙당 0.5배
TURN_W = {"B": 0.25, "2": 0.25, "D": 0.5, "D2": 0.5}      # 거래 1건의 비중(없으면 1배)


_RUN_LOCK = threading.Lock()     # SLIP_TICKS 가 전역이라 계산은 한 번에 하나만


def run_backtest(*args, **kwargs):
    """_run_backtest 를 잠금 안에서 실행한다(인자·반환값은 _run_backtest 와 같음)."""
    with _RUN_LOCK:
        return _run_backtest(*args, **kwargs)


def _run_backtest(days_raw, options=("2",), fee=FEE, end_date=None, progress=None, capital=None, delay=1, slip=1, best=None, start_date=None, auto=None, auto_pool=None, auto_main=None, max_entries=None, slots=None, extra=None, chase=False, agree=False, override=None, chase_off=()):
    """options: 'B','1','2','A1','A2','D','규칙1','규칙2','pce','최적'(+'1+2','D2') 중 선택. 선택한 것만 결과에 표시.
    best: '최적'을 이루는 전략 목록(균등 평균). 예: ['2','A1']
    auto: '수익극대화'|'손실최소화'|'균등'|'전체'(세 기준 모두 계산, 최적 곡선=auto_main 기준 1위, 기본 균등) 이면 auto_pool(후보 전략) 중 최적 구성을 자동으로 찾아 '최적'으로 표시(best는 무시).
    (이전 설명) '1','2','1+2','A2','D','D2' 중 선택 (D2 = D에서 외기·30분 방향 불일치 시 매수금지).
    'D2x1'을 함께 주면 D2에서 한 규칙만 신호인 날을 1배로 진입(기본 0.5배). B는 항상 실행.
    반환: result dict (아래 report()/UI가 사용)"""
    t_start = time.time()
    global SLIP_TICKS
    SLIP_TICKS = max(0, slip)
    delay = min(20, max(0, int(delay)))
    skipped = []
    days = build_all(days_raw, skipped)
    # (v46) 분석 구간 수동 설정: start_date ~ end_date (YYYY-MM-DD, 양끝 포함, 비우면 전체).
    # 전일 종가·D 매도가 등은 전체 자료로 먼저 만든 뒤 자르므로 구간 첫날 값도 구간 밖 자료를 그대로 쓴다.
    if end_date:
        days = [d for d in days if d["date"] <= end_date]
    all_days = days                        # (12-22) 시작일 앞의 이력(D 중앙값, ① 전일 손익)용
    if start_date:
        days = [d for d in days if d["date"] >= start_date]
    if not days:
        raise ValueError("선택한 구간(%s ~ %s)에 계산할 수 있는 날이 없습니다. 제외: %s" % (start_date or "처음", end_date or "끝", skipped[:5]))
    dates = [d["date"] for d in days]
    ups = [d["up"] for d in days]
    N = len(days)

    series, trades_by, ntr = {}, {}, {}

    # B
    need_B = True
    B, Bt = [], []
    timed = {k: [] for k in BSUB}              # 합의매매용 시각 포함 거래
    parts = {k: ([], []) for k in BSUB}          # (v46) B-1~B-4 일손익(수익률 합 x 100만원)과 거래
    for i, d in enumerate(days):
        v, tr, tot = None, [], 0.0
        for k, nm in b_legs().items():
            r, trades = sim_sub(d, nm, fee, chase, delay=delay, max_entries=max_entries)
            tot += r
            for (side, ti, to, ret) in trades:
                tr.append((side, ti, to, ret * B_SLEEVE))
            parts[k][0].append(r * CAPITAL)
            timed[k].append([(side, a, b, 1.0) for side, a, b, _r in trades])
            parts[k][1].append([(side, ret * CAPITAL) for (side, _a, _b, ret) in trades])
        v = tot * B_SLEEVE
        B.append(v)
        Bt.append(tr)
        if progress and i % 6 == 0:
            progress("B 전략 계산 %d/%d" % (i + 1, N))
    series["B"] = B
    trades_by["B"] = [[(s, v) for (s, _a, _b, v) in tr] for tr in Bt]
    ntr["B"] = sum(len(t) for t in Bt)

    for k in BSUB:
        series[k] = parts[k][0]
        trades_by[k] = parts[k][1]
        ntr[k] = sum(len(t) for t in parts[k][1])
    extra = extra or {}
    known = STRATS + list(extra)
    slots = {s: [x for x in (slots or {}).get(s, []) if x in known and x not in SLOTS + ("최적", "B+1+2+D2")] for s in SLOTS}
    want = set(options)
    shown = set(options) & set(known)
    if not shown:
        shown = {"B"}
    best = [b for b in (best or []) if b in known and b not in SLOTS + ("최적", "B+1+2+D2")]
    auto_mode = auto if (auto in AUTO_MODES or auto == "전체") else None
    pool = []
    if auto_mode:
        pool = [p for p in (auto_pool or AUTO_POOL) if p in AUTO_POOL]
        if len(pool) < 2:
            raise ValueError("자동 탐색은 후보 전략을 2개 이상 고르세요")
        want |= set(pool) | {"최적"}
        shown |= {"최적"}
    if "최적" in want and not auto_mode:
        if not best:
            raise ValueError("최적 구성 전략을 하나 이상 고르세요")
        want |= set(best)
    for s in SLOTS:
        if s in want:
            if not slots[s]:
                raise ValueError("%s 구성 전략을 하나 이상 고르세요" % s)
            want |= set(slots[s])
    if "B+1+2+D2" in want:
        want |= {"1+2", "D2"}            # 합산에 필요한 구성 전략
    need_A2 = bool(want & {"1", "1+2", "A2"})
    if "A1" in want:
        timed["A1"] = []
        A1, A1t = [], []
        for d in days:
            v, k, tr = sim_A(d, t0_min=570, interval=30, kpct=1.0, filt=False, fee=fee, delay=delay, max_entries=max_entries, chase=chase, spans=(sp := []))
            timed["A1"].append([(side, a, b, 1.0) for side, a, b in sp[:len(tr)]])
            A1.append(v)
            A1t.append(tr)
        series["A1"] = A1
        trades_by["A1"] = A1t
        ntr["A1"] = sum(len(t) for t in A1t)
    A2, A2t = [], []
    timed["A2"] = []
    if need_A2:
        for d in days:
            v, k, tr = sim_A(d, fee=fee, delay=delay, max_entries=max_entries, chase=chase, spans=(sp := []))
            timed["A2"].append([(side, a, b, 1.0) for side, a, b in sp[:len(tr)]])
            A2.append(v)
            A2t.append(tr)
    if "A2" in want:
        series["A2"] = A2
        trades_by["A2"] = A2t
        ntr["A2"] = sum(len(t) for t in A2t)

    Bc = None
    if want & {"2", "1+2"}:
        Bc, Bct = [], []
        for d in days:
            v, tr = sim_B(d, fee, chase=True, delay=delay, max_entries=max_entries)
            Bc.append(v)
            Bct.append(tr)
        if "2" in want:
            series["2"] = Bc
            trades_by["2"] = [[(s, v) for (s, _a, _b, v) in tr] for tr in Bct]
            ntr["2"] = sum(len(t) for t in Bct)

    k0 = len(all_days) - N
    before = all_days[k0 - 1] if k0 > 0 else None

    def overlay(base, chase):
        out, mixed = [], []
        first_prev = sim_B(before, fee, chase=chase, delay=delay, max_entries=max_entries)[0] if before else 0.0
        for i in range(N):
            if (base[i - 1] if i else first_prev) < 0:
                out.append(0.5 * A2[i] + 0.5 * base[i])
                mixed.append(True)
            else:
                out.append(base[i])
                mixed.append(False)
        return out, mixed

    mixed = {}                                     # 1·1+2 의 A2 혼합일
    if "1" in want:
        series["1"], mixed["1"] = overlay(B, chase)
    if "1+2" in want:
        series["1+2"], mixed["1+2"] = overlay(Bc, True)

    for dname, skip, only, sw in (("D", False, None, 0.5), ("D2", True, None, 0.5), ("D2x1", True, None, 1.0),
                                  ("규칙1", False, 0, 0.5), ("규칙2", False, 1, 0.5)):
        if dname in want:
            dp, dtr = sim_D(all_days, fee, conflict_skip=skip, single_w=sw, only=only,
                            chase_rules=tuple(i for i, r in enumerate(("규칙1", "규칙2")) if chase and r not in chase_off),
                            both_only=D_BOTH_ONLY and dname == "D")
            series[dname] = [dp[d] for d in dates]
            in_range = set(dates)
            dtr = [x for x in dtr if x[0] in in_range]
            ntr[dname] = len(dtr)
            per_day = {}
            for (dd, rule, side, won) in dtr:
                per_day.setdefault(dd, []).append((side, won))
            trades_by[dname] = [per_day.get(d, []) for d in dates]

    if "pce" in want:                      # pce: 원본 표본으로 하루씩 계산, 100만원 환산(§2-2). 지연·슬리피지 옵션과 무관(자체 불리 체결)
        pce_v, pce_t = [], []
        for i, d in enumerate(days):
            won, tr, pbase = sim_pce(d["raw"], d["date"], fee, d.get("k_close"), d.get("inv_close"))
            k = CAPITAL / (pbase * PCE_QTY) if pbase else 0.0
            if max_entries and len(tr) > max_entries:
                tr = tr[:max_entries]
                won = sum(w for _, w in tr)
            pce_v.append(won * k)
            pce_t.append([(sd, w * k) for sd, w in tr])
            if progress and i % 6 == 0:
                progress("pce 계산 %d/%d" % (i + 1, N))
        series["pce"] = pce_v
        trades_by["pce"] = pce_t
        ntr["pce"] = sum(len(t) for t in pce_t)

    for key, x in extra.items():          # 랭킹에서 추가한 전략(100만원 기준 일손익)
        series[key] = [x["pnl"].get(d, 0.0) for d in dates]
        trades_by[key] = [[tuple(t) for t in x.get("tr", {}).get(d, [])] for d in dates]
        ntr[key] = sum(len(t) for t in trades_by[key])

    # override: 실매매(봇) 재현값으로 교체 (unified.py). 날짜가 없으면 0원 처리하고 아래에서 알린다.
    swapped = {k: x for k, x in (override or {}).items() if k in series}
    for key, x in swapped.items():
        series[key] = [x["pnl"].get(d, 0.0) for d in dates]
        trades_by[key] = [[(t[0], t[3]) for t in x["tr"].get(d, [])] for d in dates]
        ntr[key] = sum(map(len, trades_by[key]))

    auto_res, auto_all = None, None
    if auto_mode:                          # 후보 전략의 100만원 기준 일손익으로 최적 구성 탐색
        if progress:
            progress("최적 구성 탐색 중...")
        ser_pool = {p: series[p] for p in pool}
        if auto_mode == "전체":            # 세 기준 모두 계산. '최적' 곡선은 균등 1위 구성
            auto_all = {m: find_mix(ser_pool, dates, ups, pool, m) for m in AUTO_MODES}
            auto_res = auto_all[auto_main if auto_main in AUTO_MODES else "균등"]
        else:
            auto_res = find_mix(ser_pool, dates, ups, pool, auto_mode)
        best = auto_res["top"][0]["names"]
    mixes = {n: slots[n] for n in SLOTS if n in want}
    if "최적" in want:
        mixes["최적"] = best
    timed["B"] = [[(sd, a, b, B_SLEEVE) for sd, a, b, _r in tr] for tr in Bt]
    if Bc is not None:
        timed["2"] = [[(sd, a, b, B_SLEEVE) for sd, a, b, _r in tr] for tr in Bct]
    for key, x in swapped.items():          # 합의매매용 거래 시각도 봇 것으로
        rows = []
        for d in days:
            at = lambda s: min(max(int(s[:2]) * 60 + int(s[3:5]) - d["m0"], 0), d["n"] - 1)
            rows.append([(t[0], at(t[1]), at(t[2]), t[4]) for t in x["tr"].get(d["date"], [])])
        timed[key] = rows
    agreed, agree_skip = [], []
    for n, mem in mixes.items():            # 100만원 기준 (투자금 적용 전)
        if agree and len(mem) > 1 and all(m in AGREE_OK and m in timed for m in mem):
            got = [sim_agree(d, [timed[m][i] for m in mem], fee, delay, max_entries) for i, d in enumerate(days)]
            series[n] = [sum(t[3] for t in tr) * CAPITAL for tr in got]
            trades_by[n] = [[(t[0], t[3] * CAPITAL) for t in tr] for tr in got]
            ntr[n] = sum(map(len, got))
            agreed.append(n)
        else:                               # 균등 평균
            series[n] = [sum(series[b][i] for b in mem) / len(mem) for i in range(N)]
            if agree and len(mem) > 1:
                agree_skip.append(n)

    # 전략별 투자금(원): 손익은 투자금에 비례. 신호·손절 판정은 비율 기준이라 그대로
    caps = {s: float((capital or {}).get(s) or CAPITAL) for s in STRATS + list(extra)}
    for s in list(series):
        k = caps[s] / CAPITAL
        series[s] = [v * k for v in series[s]]
        if s in trades_by:
            trades_by[s] = [[(side, v * k) for side, v in trs] for trs in trades_by[s]]
    caps["B+1+2+D2"] = max(caps["1+2"], caps["D2"])      # 장중·밤사이라 자금 재사용

    if "B+1+2+D2" in want:
        series["B+1+2+D2"] = [a + b for a, b in zip(series["1+2"], series["D2"])]

    order = [s for s in STRATS + list(extra) if s in series and s in shown]

    # 날짜별 거래금액 / 투자금 (비용 여유 계산용, 실제 비중)
    turnover = {}
    for s in order:
        if s in mixed:                             # 혼합일 = 바탕 전략 절반 + A2 절반
            base, w = (Bt, TURN_W["B"]) if s == "1" else (Bct, TURN_W["2"])
            turnover[s] = [0.5 * w * len(base[i]) + 0.5 * len(A2t[i]) if mixed[s][i] else w * len(base[i])
                           for i in range(N)]
        elif s == "D2x1":                          # 거래하는 날의 비중 합은 항상 1배
            turnover[s] = [1.0 if t else 0.0 for t in trades_by[s]]
        elif s in extra and extra[s].get("turn"):
            turnover[s] = [extra[s]["turn"].get(d, 0.0) for d in dates]
        elif s in trades_by:
            turnover[s] = [len(t) * TURN_W.get(s, 1.0) for t in trades_by[s]]

    for s in order:
        if s in swapped:
            turnover[s] = [swapped[s]["turn"].get(d, 0.0) for d in dates]

    # --- 요약 / 분해
    summary = {s: summarize(series[s], ntr.get(s)) for s in order}
    for s in order:
        summary[s]["ret"] = summary[s]["total"] / caps[s] * 100
    splits = {s: split_stats(dates, series[s], ups) for s in order}

    # 상품별 (KODEX200 / 인버스)
    prod = {}
    for s in order:
        if s not in trades_by:
            continue
        agg = {"L": [0.0, 0.0, 0.0, 0, 0], "I": [0.0, 0.0, 0.0, 0, 0]}   # 전체, 상승, 하락, 거래수, 승
        for i, trs in enumerate(trades_by[s]):
            for (side, v) in trs:
                a = agg[side]
                a[0] += v
                a[1 if ups[i] else 2] += v
                a[3] += 1
                if v > 0:
                    a[4] += 1
        prod[s] = agg

    # 월별
    months = []
    mkeys = sorted(set(d[:7] for d in dates))
    prev_close = days[0]["prev_close"] if days else None
    for mk in mkeys:
        ix = [i for i, d in enumerate(dates) if d.startswith(mk)]
        close = days[ix[-1]]["close"]
        row = {
            "month": mk, "days": len(ix), "close": close,
            "chg": (close / prev_close - 1) * 100,
            "rebound": sum(days[i]["rebound"] for i in ix) / len(ix) * 100,
            "kodex_chg": None, "vals": {},
        }
        for s in order:
            row["vals"][s] = sum(series[s][i] for i in ix)
        months.append(row)
        prev_close = close

    # 일별
    daily = []
    cum = {s: 0.0 for s in order}
    for i, d in enumerate(days):
        row = {"date": d["date"], "chg": d["chg"] * 100, "rebound": d["rebound"] * 100,
               "up": d["up"], "close": d["close"], "vals": {}, "cum": {}}
        for s in order:
            row["vals"][s] = series[s][i]
            cum[s] += series[s][i]
            row["cum"][s] = cum[s]
        daily.append(row)

    # 지수 반등율 구간 (장중 저점 대비 종가)
    buckets = [("0.5% 미만", -9, 0.005), ("0.5~1.5%", 0.005, 0.015), ("1.5% 이상", 0.015, 9)]
    reb = []
    for name, lo, hi in buckets:
        ix = [i for i, d in enumerate(days) if lo <= d["rebound"] < hi]
        reb.append({"name": name, "days": len(ix),
                    "avg": {s: (sum(series[s][i] for i in ix) / len(ix) if ix else 0.0) for s in order}})

    warnings = check_data(days_raw)
    for s, x in swapped.items():
        miss = [d for d in dates if d not in x["pnl"]]
        if miss:
            warnings.append((miss[-1], "봇재현", "%s %d일 값 없음(0원 처리)" % (label(s), len(miss))))
    if end_date:
        later = sorted(x for x in days_raw if x > end_date)
        if later:
            warnings.append((later[-1], "구간", "종료일 %s 지정 → 이후 %d일 제외" % (end_date[5:], len(later))))

    return {"trades": {s: trades_by[s] for s in order if s in trades_by},   # 날짜별 [(상품, 손익)] - 엑셀 저장용
            
        "turnover": turnover,
        "max_entries": max_entries,
        "warnings": warnings, "provisional": sorted({d for d, k, _m in warnings if k == "잠정"}), "last_date": max(days_raw),
        "slots": {s: slots[s] for s in SLOTS if s in shown}, "chase": bool(chase), "agreed": agreed, "agree_skip": agree_skip, "best": best if "최적" in shown else [], "auto": auto_res, "auto_all": auto_all, "delay": delay, "slip": SLIP_TICKS, "skipped": skipped, "capital": {s: caps[s] for s in order}, "order": order, "dates": dates, "n": N, "summary": summary, "splits": splits,
        "product": prod, "months": months, "daily": daily, "rebound_buckets": reb,
        "elapsed": time.time() - t_start,
        # (v46) 공식 종가·시가가 실제로 쓰인 일수(0이면 구 기준으로 계산된 것)
        "n_close": sum(1 for d in days if d.get("k_close") or d.get("off_idx")),
        "n_open": sum(1 for d in dates if OFFICIAL_CLOSE and d in getattr(days_raw, "opens", {})),
        "official": bool(OFFICIAL_CLOSE),
        "period": (dates[0], dates[-1]) if dates else (None, None),
        "up_days": sum(1 for u in ups if u), "down_days": sum(1 for u in ups if not u),
    }


# ------------------------------------------------------------------ 텍스트 보고서 (Pydroid3 단독 검증용)

def _w(v):
    return "{:+,.0f}".format(v)


def report_auto(a):
    L = ["[최적 구성 자동 탐색] 기준: %s · 후보 %s · 검토 %d개 구성%s" % (
        a["mode"], ",".join(map(label, a["pool"])), a["combos"], " · 겹치는 전략 동시 제외" if a.get("dedup") else "")]
    L.append("순위 | 구성 | 총손익 | MDD | 최악일 | 6칸(전반·중반·후반 x 상승/하락) | 동시만족")
    for r, t in enumerate(a["top"], 1):
        L.append("%d. %s | %s | %s | %s | %s | %s" % (
            r, " & ".join(map(label, t["names"])), _w(t["total"]), _w(t["mdd"]), _w(t["worst"]),
            "/".join(_w(x) for x in t["cells"]), "O" if t["gate"] else "X"))
    o = a.get("oos")
    if o:
        L.append("검증: 전·중반(%d일)만으로 찾은 구성 %s → 선정 %s(MDD %s) / 후반 %d일 %s(MDD %s, 최악일 %s)" % (
            o["train_days"], " & ".join(map(label, o["names"])), _w(o["train_total"]), _w(o["train_mdd"]),
            o["test_days"], _w(o["test_total"]), _w(o["test_mdd"]), _w(o["test_worst"])))
        L.append("※ 후반이 마이너스거나 선정 구간보다 크게 나쁘면 그 구성은 과최적화 의심. 100만원 기준 균등 평균 값.")
    else:
        L.append("검증: 선정·확인 구간이 각각 5일 이상이 아니어서 생략")
    return L


def report(res):
    L = []
    o = res["order"]
    if not res.get("n_close"):
        L.append("※ 공식 종가(일별종가 시트)가 없어 구 기준(격자 값만, v44)으로 계산했습니다. 공식 종가 0일.")
    else:
        L.append("공식 종가 %d일 · 공식 시가 %d일 적용" % (res["n_close"], res.get("n_open", 0)))
    L.append("자료 마지막 날짜 %s" % res["last_date"])
    L.append("체결 규칙: 정지 중 주문 %s · 마감 청산 슬리피지 %s · A 평가 %s" % (
        "재개 시각 체결" if HALT_FILL else "미반영", "적용" if CLOSE_SLIP else "0(종가 단일가)",
        "~%02d:%02d" % divmod(A_LAST_CLOCK, 60) if A_LAST_CLOCK is not None else "마감까지"))
    L.extend(warning_lines(res.get("warnings", []), 20))
    L.append("기간 %s ~ %s (%d거래일, 상승 %d / 하락 %d), 수수료 0.0037%%" % (
        res["period"][0], res["period"][1], res["n"], res["up_days"], res["down_days"]))
    L.append("투자금: " + ", ".join("%s %s만원" % (label(s), format(int(res["capital"][s] // 10000), ",")) for s in o))
    L.append("체결: 지연 %d분, 슬리피지 %d틱 / 제외일: %s" % (res["delay"], res["slip"], ", ".join("%s(%s)" % x for x in res["skipped"]) or "없음"))
    L.append("")
    a = res.get("auto")
    if res.get("auto_all"):
        for m in AUTO_MODES:
            L.extend(report_auto(res["auto_all"][m]))
            L.append("")
    elif a:
        L.extend(report_auto(a))
        L.append("")
    L.append("[요약]  전략 | 총손익 | 수익률 | MDD | 최악일 | 최고일 | 승일% | 거래수")
    for s in o:
        m = res["summary"][s]
        L.append("%-5s %10s %7.1f%% %9s %9s %9s %5.0f%% %s" % (
            label(s), _w(m["total"]), m["ret"], _w(m["mdd"]), _w(m["worst"]), _w(m["best"]), m["win"], m["trades"] or "-"))
    L.append("")
    L.append("[상승일/하락일/전반/중반/후반]  합계")
    keys = SPLIT_KEYS
    L.append("      " + " ".join("%12s" % k for k in keys) + "  동시")
    for s in o:
        sp = res["splits"][s]
        L.append("%-5s " % label(s) + " ".join("%12s" % _w(sp[k]["sum"]) for k in keys) + "  " + ("O" if sp["동시만족"] else "X"))
    L.append("")
    L.append("[KODEX200 / 인버스]  손익(상승일/하락일) 거래수 승률")
    for s in o:
        if s not in res["product"]:
            continue
        pr = res["product"][s]
        for side, nm in (("L", "KODEX200"), ("I", "인버스")):
            a = pr[side]
            wr = 100.0 * a[4] / a[3] if a[3] else 0
            L.append("%-5s %-8s %10s (%s / %s) %4d건 %3.0f%%" % (label(s), nm, _w(a[0]), _w(a[1]), _w(a[2]), a[3], wr))
    L.append("")
    L.append("[월별]  월 일수 코스피종가 월등락% 평균반등% | " + " ".join("%9s" % label(s) for s in o))
    for m in res["months"]:
        L.append("%s %3d %9.2f %+6.2f%% %5.2f%% | " % (m["month"], m["days"], m["close"], m["chg"], m["rebound"]) +
                 " ".join("%9s" % _w(m["vals"][s]) for s in o))
    L.append("")
    L.append("[지수 반등율(장중 저점 대비 종가) 구간별 일평균]")
    for b in res["rebound_buckets"]:
        L.append("%-10s %3d일 | " % (b["name"], b["days"]) + " ".join("%s %s" % (label(s), _w(b["avg"][s])) for s in o))
    return "\n".join(L)


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "통합_일별자료.xlsx"
    opts = sys.argv[2].split(",") if len(sys.argv) > 2 else ["B", "1", "2", "A1", "A2", "D", "규칙1", "규칙2"]
    t = time.time()
    raw = load_cached(path, progress=print)
    print("로딩 %.1fs" % (time.time() - t))
    best = sys.argv[3].split(",") if len(sys.argv) > 3 else None     # 예: 2,A1 -> 최적 추가
    if best:
        opts = opts + ["최적"]
    mode = sys.argv[4] if len(sys.argv) > 4 else None                 # 예: 수익극대화 (3번째 인자 = 후보 전략)
    if mode:
        opts = [o for o in opts if o != "최적"] + ["최적"]
    changes = track_history(raw, os.path.dirname(os.path.abspath(path)))
    res = run_backtest(raw, opts, progress=None, best=best, auto=mode, auto_pool=best)
    res["warnings"] = changes + res["warnings"]
    print(report(res))
    print("계산 %.1fs" % res["elapsed"])
