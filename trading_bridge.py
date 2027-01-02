# -*- coding: utf-8 -*-
"""실매매 전략의 주문 없는 재현. 통합: live_rules.py + trading_bridge.py"""
import bisect
import datetime
import functools
import hashlib
import json
import logging
import os
import pickle
import sys
import types
import core
import strategies


# ======================================================================
# 원본: live_rules.py
# 실매매 기본 규칙을 재현 기록에 적용한다(봇 main_trading.py 의 기본값).
# ======================================================================
MAX_ENTRIES = 2
B8B_LOSS_KRW = 15000
_F = ("m5", "m7", "m11")

SPEC_FILE, SPEC = "spec_by_key.json", {}     # 전략별 수동 설정 {키: {항목: 값}}
LEG_ITEMS = ("min_hold", "loss_bp")

def load_spec(folder):
    SPEC.clear()
    try:
        with open(os.path.join(folder, SPEC_FILE), encoding="utf-8") as f:
            SPEC.update(json.load(f))
    except (OSError, TypeError, ValueError):
        pass
    return SPEC

def _limit(key, tr):
    limit = SPEC.get(key, {}).get("max_entries", MAX_ENTRIES)
    out, entries = [], set()
    for t in sorted(tr, key=lambda t: t[1]):
        if t[1] not in entries and len(entries) >= limit:
            continue
        if key == "b8b" and sum(x[4] for x in out if x[2] <= t[1]) <= -B8B_LOSS_KRW:
            continue          # 신규 진입만 막는다
        entries.add(t[1])
        out.append(t)
    return out

def _rec(tr, old):
    p = [t[4] for t in tr]
    return dict(old, tr=tr, pnl=sum(p), trades=len(tr), wins=sum(x > 0 for x in p), losses=sum(x < 0 for x in p),
                wq=sum(t[3] for t in tr if t[4] > 0), tq=sum(t[3] for t in tr),
                long=sum(t[4] for t in tr if t[0] == "L"), inv=sum(t[4] for t in tr if t[0] == "I"))

def apply(days):
    """SW 계열은 여러 레그를 합친 기록이라 건드리지 않는다."""
    for recs in days.values():
        for key in list(recs):
            if not key.startswith("sw") and key != "s15":
                raw = recs[key]["tr"]
                recs[key] = _rec(_limit(key, raw), recs[key])
                if len(recs[key]["tr"]) != len(raw):
                    recs[key]["raw"] = raw      # 옵션은 제한 전 거래에 먼저 적용(봇과 같은 순서)
        legs = [recs[k] for k in ("s15a", "s15b", "s15c", "s15d") if k in recs]
        if "s15" in recs and len(legs) == 4:
            recs["s15"] = _rec([[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for r in legs for t in r["tr"]], recs["s15"])

def split(m, key, points, tss, halts, hist, spec, ref_n):
    """분산 전략: 청산필터, 청산 후 대기, 당일 손실 -2% 중지, 1/3 비중."""
    want, i, pos, ent, cool, out = 0, 0, 0, 0, 0, []
    for sec in range(m._secs("09:50:00"), m._secs("15:19:00") + 1, 60):
        while i < len(hist) and hist[i][0] <= sec:
            want, i = hist[i][1], i + 1
        new = want
        if pos and want == pos and m._cx_exit_reason(points, sec, pos, ent, spec):
            new, cool = 0, sec + spec["cooldown_min"] * 60
        if new and new != pos and sec < cool:
            new = 0
        if new != pos:
            out.append((sec, new, 1.0))
            pos, ent = new, sec
    kept = []
    for t in sorted(m._rb_run_changes(points, tss, halts, out), key=lambda t: t["t_in"]):
        done = sum(x["pnl"] for x in kept if x["t_out"] <= t["t_in"])
        if not ref_n or done > -ref_n * spec["loss_limit_pct"] / 100:
            kept.append(t)
    w = spec["qty_mult"]
    return m._rb_rec([dict(t, qty=t["qty"] * w, pnl=t["pnl"] * w) for t in kept])

def text(key):
    if key.startswith("M:"):
        name = key[2:]
        if name.startswith(("D", "규칙")):
            return "종가 매수 전략: 하루 매수 제한의 영향 없음(실매매 미지원)"
        if name.startswith("최적"):
            return "구성 전략별 매수 제한을 적용한 손익의 평균"
        return "하루 매수: %d회 (4분할 레그·지수/0.2%% 혼합분 각각)" % MAX_ENTRIES
    if key.startswith("sw"):
        return "SW 계열: 매수 횟수 제한 미적용(합산 기록)"
    s = "하루 매수: %d회" % MAX_ENTRIES + (" (4분할 레그별)" if key == "s15" else "")
    if key == "b8b":
        s += "\n당일 손실한도: %s원(신규 진입 중지)" % format(B8B_LOSS_KRW, ",")
    if key in _F:
        s += "\n청산필터: 이격 1.5% · 20분 역방향 1.25% · 대기 10분\n손실한도: 2% · 비중 1/3"
    return s


# ======================================================================
# 원본: trading_bridge.py
# main_trading.py 의 전략을 주문 없이 과거 표본으로 재현한다(네트워크·증권사 모듈 차단).
# ======================================================================
def _blocked(*a, **k):
    raise RuntimeError("백테스트에서는 주문·통신 차단")

class _Stub(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return type(n, (Exception,), {}) if n.endswith("Error") else _blocked

_mt = None
def _load():
    global _mt
    if _mt is None:
        names = ("kis_client_v2", "requests")
        old = {n: sys.modules.get(n) for n in names}
        sys.modules.update({n: _Stub(n) for n in names})
        root = logging.getLogger()
        handlers = list(root.handlers)
        try:
            import main_trading
        finally:
            # 봇이 붙인 로그 출력은 앱에서 끈다(Kivy 의 stderr 가로채기와 맞물려 느려지거나 반복될 수 있음)
            for h in [h for h in root.handlers if h not in handlers]:
                root.removeHandler(h)
            logging.getLogger("main").disabled = True
            for n, v in old.items():
                if v is None: sys.modules.pop(n, None)
                else: sys.modules[n] = v
        main_trading.DRY_RUN = True
        _speed_up(main_trading)
        _mt = main_trading
    return _mt

_memo, _say = {}, [None, "", 0]      # 하루치 계산 재사용 / [진행 함수, 날짜 표시, 하위 전략 수]
# 아래 두 저장분은 계산 결과를 바꾸지 않는다. 같은 입력으로 되풀이하던 계산만 건너뛴다.
_sig, _sig_day = {}, [None]          # 하위 전략 신호 이력 / 지금 계산 중인 날의 지문(코드 + 그날까지의 자료)
SIG_MAX = 60000                      # 이 개수를 넘으면 비우고 다시 쌓는다(메모리 상한)
_prep = {}                           # run_all 한 번 동안: 지난 날짜의 전처리 결과(이상 지수 표시, 1분 격자)

def _speed_up(m):
    """계산 결과는 같고, 같은 입력으로 되풀이하던 계산만 재사용한다."""
    secs = functools.lru_cache(maxsize=4096)(m._secs)
    grid, gap, sub, mark = m._a8_grid, m._g_gap_and_grid, m._rb_sub_hist, m._rb_mark_ratio_stale
    key_t = lambda p: secs(p["t"])

    # 신호 계산에서 닿는 이름을 모은다. 봇 코드가 바뀌어 신호가 체결 설정을 읽게 되면 설정마다 따로 계산한다(공유 끔).
    names, todo = set(), [sub.__code__]
    while todo:
        code = todo.pop()
        todo += [c for c in code.co_consts if isinstance(c, types.CodeType)]
        for n in code.co_names:
            f = sub.__globals__.get(n)
            if n not in names and isinstance(f, types.FunctionType) and f.__globals__ is sub.__globals__:
                todo.append(f.__code__)
            names.add(n)
    per_setting = bool(names & {"FILTER_FLOW_SAME", "_flow_same", "_rb_open", "_rb_close", "_rb_run_changes",
                                "RB_DELAY_SEC", "RB_ADVERSE_TICKS"})

    def key(points, t):
        # 표본은 시각순이고 t 이하만 쓰이므로, 그 구간의 처음·끝 표본이 같으면 결과가 같다
        n = bisect.bisect_right(points, t, key=key_t)
        return (t, n, id(points[0]), id(points[n - 1]), m.A8_GRID_SKIP_STALE) if n else None

    def whole_day(points):
        """하루 전체 표본이면 표본 객체들로 만든 키. 장중 평가용으로 잘라낸 표본(15:19 이하)은 None."""
        try:
            return tuple(map(id, points)) if points and secs(points[-1]["t"]) > 15 * 3600 + 19 * 60 else None
        except Exception:
            return None

    def fast_mark(points):
        k = whole_day(points)
        if k is None:
            return mark(points)
        hit = _prep.get(("mark", k))
        if hit is None:
            out = mark(points)
            hit = _prep["mark", k] = (list(points), None if out is points else out)   # 앞 값은 id 재사용 방지용
        return points if hit[1] is None else list(hit[1])

    def fast_grid(points, upto_sec=None):
        if upto_sec is None:                               # 지난 날짜의 β 추정용 격자
            k = whole_day(points)
            if k is None:
                return grid(points)
            k = ("grid", m.A8_GRID_SKIP_STALE, k)
            hit = _prep.get(k)
            if hit is None:
                hit = _prep[k] = (list(points), grid(points))
            return hit[1]
        k = key(points, upto_sec) if points else None
        if k is None:
            return grid(points, upto_sec)
        hit = _memo.get(k)
        if hit is None:
            hit = _memo[k] = (grid(points, upto_sec), points[0], points[k[1] - 1])
        return hit[0]

    def fast_gap(points, t_sec, look_min, gap_hold_sec, res):
        k = key(points, t_sec) if points else None
        if k is None:
            return gap(points, t_sec, look_min, gap_hold_sec, res)
        k2 = k + (look_min, gap_hold_sec)
        hit = _memo.get(k2)
        if hit is None:
            note = {}
            hit = _memo[k2] = (gap(points, t_sec, look_min, gap_hold_sec, note), note, points[0], points[k[1] - 1])
        res.update(hit[1])
        return hit[0]

    def shown_sub(name, points, tss, *rest, **kw):
        _say[2] += 1
        if _say[0]:
            _say[0]("%s · 신호 %d" % (_say[1], _say[2]))
        if _sig_day[0] is None:
            return sub(name, points, tss, *rest, **kw)
        # 신호는 그날까지의 표본(_sig_day)과 아래 호출 조건·설정으로만 정해진다. 화면 필터·추격금지 같은 체결 설정은
        # 신호에 쓰이지 않으므로, 추격금지 ON/OFF 와 필터 비교 6종이 한 번 계산한 신호를 같이 쓴다.
        k = (_sig_day[0], name, len(points), repr((rest, kw)), m.FILTER_CONS_IDX, m.A8_GRID_SKIP_STALE,
             tuple(getattr(m, n) for n in getattr(m, "RB_GAP_HOLD_NAMES", ())),
             getattr(m._load_similarity_history, "__qualname__", ""), datetime.date.today(),
             (m.FILTER_FLOW_SAME, m.RB_DELAY_SEC, repr(m.RB_ADVERSE_TICKS), _chase[0], _flt[0]) if per_setting else ())
        hit = _sig.get(k)
        if hit is not None:
            return pickle.loads(hit)
        hist = sub(name, points, tss, *rest, **kw)
        if len(_sig) >= SIG_MAX:
            _sig.clear()
        _sig[k] = pickle.dumps(hist, -1)
        return hist

    v_slots, lost = m._v_slots, m._cn_lost_today

    def day_slots(vid, interval_min=None, first_eval=None):
        # 재현 중에는 개장 순연을 '오늘'이 아니라 재현하는 날짜로 정한다(1/4에 계산해도 과거 날짜는 09:50 시작).
        if _day[0] is None:
            return v_slots(vid, interval_min, first_eval)
        sp = m.V_VARIANTS[vid]
        step = max(int(sp["interval"] if interval_min is None else interval_min), 1) * 60
        first = secs(first_eval or sp["first_eval"]) + m._open_shift_sec(_day[0])
        return list(range(first, secs(sp["last_eval"]) + 1, step))

    def day_lost(vid):                   # 재현은 실매매 원장의 당일 손실을 보지 않는다
        return False if _day[0] is not None else lost(vid)

    m._v_slots, m._cn_lost_today = day_slots, day_lost
    m._secs, m._a8_grid, m._g_gap_and_grid, m._rb_sub_hist = secs, fast_grid, fast_gap, shown_sub
    m._rb_mark_ratio_stale = fast_mark

_closes = {}
_etf_close = {}          # (v47) {날짜: {"k200", "inv"}} 15:30 단일가 = 15:25 전량청산 체결가

def _read_points(path):
    """표본 파일 하나 -> (표본, 건너뛴 줄 수). 같은 시각은 마지막 것만(봇의 저널 읽기와 같음). 파일이 깨졌으면 예외."""
    rows, skipped = [], 0
    with open(path, encoding="utf-8") as f:
        if path.endswith(".json"):
            rows = json.load(f).get("points") or []
        else:
            for line in f:
                if not line.strip():
                    continue
                try:
                    p = json.loads(line)
                except ValueError:
                    skipped += 1
                    continue
                if not isinstance(p, dict) or "t" in p:      # "t" 없는 줄은 _meta 등 정보 줄
                    rows.append(p)
    pts = {}
    for p in rows:
        try:
            _h, _m, _s = map(int, p["t"].split(":"))
        except (KeyError, TypeError, ValueError, AttributeError):
            skipped += 1
            continue
        pts[p["t"]] = p
    return list(pts.values()), skipped

def load_data(path, progress=None, cache_dir=None, bad=None):
    """엑셀(통합_일별자료) 또는 봇의 day 폴더 -> {날짜: [표본]}. bad 목록에는 깨진 파일·줄 안내를 담는다."""
    days = {}
    if os.path.isdir(path):
        pre, broken = "intraday_similarity_history_", []
        for name in sorted(os.listdir(path)):          # .json 다음 .jsonl(저널)이 덮어씀
            if not (name.startswith(pre) and name.endswith((".json", ".jsonl"))):
                continue
            ds = name[len(pre):].split(".")[0]
            try:
                pts, skipped = _read_points(os.path.join(path, name))
            except (OSError, ValueError, TypeError, AttributeError):
                broken.append((ds, name))
                continue
            if skipped and bad is not None:
                bad.append("%s: %d줄 건너뜀" % (name, skipped))
            if pts:
                days[ds] = pts
        if bad is not None:
            bad.extend("%s: 읽기 실패(%s)" % (name, "같은 날짜의 다른 파일 사용" if ds in days else "그 날짜 제외")
                       for ds, name in broken)
    else:
        raw = core.load_cached(path, cache_dir=cache_dir or os.path.dirname(os.path.abspath(path)), progress=progress)
        keys = ("prsn", "frgn", "orgn", "idx", "k200", "inv")
        for ds, c in getattr(raw, "closes", {}).items():      # 상세분석의 지수 종가(engine 과 같은 규칙)
            if c.get("idx") and ds not in core.SHIFT_NO_CLOSE:
                _closes[ds] = c["idx"]
            if core.OFFICIAL_CLOSE and c.get("k") and c.get("inv") and ds not in core.SHIFT_NO_CLOSE:
                _etf_close[ds] = {"k200": c["k"], "inv": c["inv"]}
        for ds, rows in raw.items():
            days[ds] = [dict(zip(keys, r[1:]), t="%02d:%02d:%02d" % (r[0] // 3600, r[0] // 60 % 60, r[0] % 60))
                        for r in sorted(rows, key=lambda r: r[0])]
    return days

_day = [None]            # 지금 재현 중인 날짜
_chase = [False]         # 추격금지: 지수가 당일 첫 값 +1% 이상이면 KODEX200 신규매수 안 함
CHASE_BP = 100.0

_flt = [()]              # 화면에서 켠 필터 ("ch", "dir", "vote", "bb")
_own = [False]           # 조합4개 레그는 _s15_hist 안에서 직접 적용(공통 적용 건너뜀)
_states = {}

def _screen_filters():
    return tuple(n for n, on in (("ch", core.FILTER_CH), ("dir", core.FILTER_DIR), ("vote", core.FILTER_VOTE),
                                ("bb", core.FILTER_BB)) if on)

def _channel_at(m, points, sec):
    """sec 까지 마감된 3분봉의 (채널 방향, 볼린저 방향)."""
    hit = _states.get(id(points))
    if hit is None or hit[0] is not points or hit[1] != len(points):
        hit = _states[id(points)] = (points, len(points), strategies.channel_states(
            [m._secs(p["t"]) for p in points], [p.get("k200") for p in points]))
    ends, ch, bb = hit[2]
    j = bisect.bisect_right(ends, sec) - 1
    return (ch[j], bb[j]) if j >= 0 else (0, 0)

def _live_fills(m):
    """(v47) 재현 체결을 실매매에 맞춘다. 반환: 원래 함수로 되돌리는 함수.
    - 정지 중 평가를 버리지 않고, 주문은 재개 시각에 체결(main_trading _halt_late_sec 규칙)
    - 마감 청산 = 15:25 시장가 -> 15:30 종가 단일가 = 공식 종가"""
    keep = m._rb_in_halt, m._rb_open, m._rb_close
    keep_run, keep_flow = m._rb_run_changes, m._flow_same
    sized = [False, 0, None]    # 분할 비중 전략 실행 중인지, 마지막으로 사려는 방향, 표본 시각

    def chasing(points, tss, at):
        first = next((p["idx"] for p in points if p.get("idx")), None)
        now = m._rb_px_at(points, tss, at, "idx")
        return bool(first and now) and (now / first - 1) * 10000 >= CHASE_BP - 1e-9

    def run_(points, tss, halts, hist, spec=None):
        before = sized[0]
        sized[0], sized[2] = (spec or {}).get("kind") in ("pce", "ramp"), tss
        try:
            return keep_run(points, tss, halts, hist, spec)
        finally:
            sized[0] = before

    def flow_(points, t):       # 분할 비중 전략은 신규 진입 때만 판정(비중 줄이기는 막지 않음)
        if sized[0] and not _own[0]:
            at = resume(points, t)
            if _flt[0] and not strategies.filtered_target(sized[1], 0, *_channel_at(m, points, at), _flt[0]):
                return True
            if _chase[0] and sized[1] > 0 and chasing(points, sized[2], at):
                return True
        return keep_flow(points, t)
    spans = {}
    halt_spans = m._rb_halt_spans

    def resume(points, sec):
        hit = spans.get(id(points))
        if hit is None or hit[0] is not points or hit[1] != len(points):
            hit = spans[id(points)] = (points, len(points), m._rb_halt_spans(points))
        return next((b for a, b in hit[2] if b is not None and a <= sec < b), sec)

    def open_(points, tss, slot, d, mult):
        at = resume(points, slot)
        sized[1] = d
        if _flt[0] and not sized[0] and not _own[0] and not strategies.filtered_target(d, 0, *_channel_at(m, points, at), _flt[0]):
            return None
        # 분할 비중 전략은 여기서 막으면 비중 줄이기까지 취소되므로 신규 진입(flow_)에서만 판정
        if _chase[0] and d > 0 and not sized[0] and chasing(points, tss, at):
            return None
        return keep[1](points, tss, at, d, mult)

    def close_(points, tss, pos, slot, final=False):
        if "dir" in _flt[0] and not _own[0]:
            until = m._secs(m.RB_FINAL_CLOSE) if final else slot
            cut = next((t for t in range(9 * 3600 + 1800, min(until, 15 * 3600 + 1), 1800)
                        if t >= pos["t"] + 3600 and _channel_at(m, points, t)[0] != pos["dir"]
                        and not any(a <= t < (b or 10 ** 9) for a, b in halt_spans(points))), None)
            if cut is not None:
                return keep[2](points, tss, pos, cut)
        if not final:
            return keep[2](points, tss, pos, resume(points, slot))
        tr = keep[2](points, tss, pos, slot, final=True)
        px = _etf_close.get(_day[0], {}).get("k200" if pos["dir"] > 0 else "inv")
        if tr and px:
            tr["pnl"] = pos["qty"] * px * (1 - m.TRADE_FEE_RATE) - pos["cost"]
        return tr

    m._rb_in_halt, m._rb_open, m._rb_close = (lambda s, sec: False), open_, close_
    m._rb_run_changes, m._flow_same = run_, flow_

    def restore():
        m._rb_in_halt, m._rb_open, m._rb_close = keep
        m._rb_run_changes, m._flow_same = keep_run, keep_flow
    return restore

def _turnover(m, points, tss, tr, n):
    """하루 거래금액 / 기준 금액(n). 비중이 작은 거래는 그만큼만 센다(점수의 비용 여유용)."""
    if not n:
        return float(len(tr))
    total = 0.0
    for side, t_in, _out, qty, _pnl in tr:
        px = m._rb_px_at(points, tss, m._secs(t_in + ":00"), "k200" if side == "L" else "inv")
        total += qty * (px or 0.0) / n
    return total

def _trade_costs(m, points, tss, trades, k):
    """{"상품|진입|청산": 진입 원가(손익과 같은 환산)}. 당일 손실 중지의 기준 금액."""
    out = {}
    for s, i, o, q, _v in trades:
        px = m._rb_px_at(points, tss, m._secs(i + ":59"), "k200" if s == "L" else "inv")
        if px:
            out["%s|%s|%s" % (s, i, o)] = q * px * k
    return out

def _per_day_basis(m, data, days, cap):
    """(v47) 날짜별 3주 금액이 다르므로, 매일 같은 금액(cap)을 넣은 손익으로 환산한다."""
    out = {}
    for ds, recs in days.items():
        points, tss = m._rb_prep(data[ds])
        n = m._rb_ref_notional(points, tss, m._open_shift_sec(ds))
        k = cap / n if n else 1.0
        out[ds] = {key: dict(r, pnl=r["pnl"] * k, long=r.get("long", 0) * k, inv=r.get("inv", 0) * k,
                             cost=_trade_costs(m, points, tss, r.get("raw") or r.get("tr", []), k),
                             turn=_turnover(m, points, tss, r.get("tr", []), n),
                             tr=[[s, i, o, q, v * k] for s, i, o, q, v in r.get("tr", [])],
                             **({"raw": [[s, i, o, q, v * k] for s, i, o, q, v in r["raw"]]} if "raw" in r else {}))
                   for key, r in recs.items()}
    return out

def _basic(m, key, points, tss, shift):
    """재현 함수에 없는 장중 전략: 개인/외국인/기관/반전/다수결/조합/유사도/지수모멘텀/S5U"""
    step = 60 if key in ("idx_momentum", "s5u") else m.INTRADAY_CHECK_INTERVAL_SEC
    t, last, cur, prev, hist, seen = m._secs("09:30:00") + shift, m._secs("15:19:00"), 0, None, [], 0
    low, high, state = None, None, {}
    prev_major, vetoed = 0, False
    fields = {"personal": ("prsn", 1), "personal_rev": ("prsn", -1), "foreign": ("frgn", 1), "institution": ("orgn", 1)}
    while t <= last:
        while seen < len(tss) and tss[seen] <= t:
            seen += 1
        if not seen:
            t += step; continue
        p, new = points[seen - 1], cur
        if key == "idx_momentum":
            x = p.get("idx")
            if x:
                low = x if low is None else min(low, x)
                if not cur:
                    if x >= low * (1 + m.IDX_MOMENTUM_ENTRY_PCT_DEFAULT / 100): new, high = -1, x
                else:
                    high = max(high, x)
                    if x <= high * (1 - m.IDX_MOMENTUM_EXIT_PCT_DEFAULT / 100): new = 0
        elif key == "s5u":
            x = p.get("idx")
            if x:
                out = m._s5u_eval(x, {}, state, cur, t)
                state = out
                if out["act"] == "enter": new = out["d"]
                elif out["act"] == "exit": new = 0
        else:
            if prev is not None:
                sg = {}
                for k, (f, s) in fields.items():
                    if p.get(f) is not None and prev.get(f) is not None:
                        v = (p[f] - prev[f]) * s
                        sg[k] = (v > 0) - (v < 0)
                d = 0
                if key in fields:
                    d = sg.get(key, 0)
                elif key == "consensus":
                    tot = [sg.get(k, 0) for k in m.VOTER_KEYS]
                    d = 1 if tot.count(1) >= 2 else -1 if tot.count(-1) >= 2 else 0
                    if d != prev_major:                      # 합의가 새로 생긴 시점에 필터2 판정
                        prev_major, vetoed = d, m.FILTER_CONS_IDX and m._idx_against(points, t, d)
                    if d and vetoed:                         # 진입 금지: 반대 보유분만 정리
                        if cur == -d:
                            hist.append((t, 0, 1.0))
                            cur = 0
                        d = 0
                elif key == "pair":
                    a, b = (sg.get(k, 0) for k in m.PAIR_KEYS_DEFAULT)
                    d = a if a == b else 0
                elif key == "similarity":
                    top = m._select_similarity_top_key(m._compute_investor_similarity(points[:seen]))
                    d = sg.get(top, 0)
                new = d or cur
            prev = p
        if new != cur:
            hist.append((t, new, 1.0)); cur = new
        t += step
    return hist

BASIC = {"personal": "개인", "personal_rev": "개인반전", "foreign": "외국인", "institution": "기관",
         "consensus": "다수결", "pair": "2개 조합", "similarity": "유사도 최고", "idx_momentum": "지수 모멘텀", "s5u": "S5U"}

def _flow_forced(m, points, sec):
    """화면 설정과 무관하게 개인·지수 동행 필터를 판정."""
    keep, m.FILTER_FLOW_SAME = m.FILTER_FLOW_SAME, True
    try:
        return m._flow_same(points, sec)
    finally:
        m.FILTER_FLOW_SAME = keep

def _s15_hist(m, leg, bd, halts, points, tss, flt=None, hold=None):
    """조합4개 레그 1개의 하루 방향 변경 목록(strategy15.py 규칙, 최소보유·손절 포함)."""
    S, spec = m.S15, m.S15.LEG_SPECS[leg]
    pos, entry_t, entry_px, realized, hist = 0, None, None, 0.0, []
    fill_sec = 0
    slots = {(x - 9 * 3600) // 60 - bd["t0"] for x in m._s15_slots(bd["t0"])}
    spans = m._rb_halt_spans(points)
    if flt is None:                                            # 원본 레그 = 화면에서 켠 필터
        flt, flow_on = _flt[0], m.FILTER_FLOW_SAME
    else:                                                      # 비교 버전 = 화면 설정과 무관
        flow_on = "flow" in flt
    for t in range(bd["n"]):
        sec = 9 * 3600 + (bd["t0"] + t) * 60
        if sec > m.S15_LAST_EVAL_SEC:
            break
        if m._rb_in_halt(halts, sec):
            continue
        halted = any(a <= sec < (b if b is not None else 10 ** 9) for a, b in spans)
        # (v47) 손절 판정은 체결 뒤, 정지 구간 밖에서만
        if pos and spec["loss_bp"] and sec > fill_sec and not halted:
            px = m._s15_px(bd, pos, t)
            if S.loss_hit(entry_px, px, realized, spec["loss_bp"]):
                hist.append((sec, 0, 1.0))             # 손절 -> 당일 중단
                break
        if t not in slots:
            continue
        tgt = S.leg_signal(leg, bd["g"], t)["tgt"]
        if _chase[0]:
            tgt = m._s15_chase_adjust(tgt, pos, bd["g"]["x"], t, CHASE_BP)
        tgt = strategies.filtered_target(tgt, pos, *_channel_at(m, points, sec), flt)
        blocked = flow_on and tgt and tgt != pos and _flow_forced(m, points, sec)
        if blocked:
            tgt = 0
        if tgt is None or not S.allowed_change(pos, tgt, t, entry_t, spec["min_hold"] if hold is None else hold):
            continue
        new_px = m._s15_px(bd, tgt, t) if tgt else None
        if tgt and not new_px:
            continue
        if pos:
            old = m._s15_px(bd, pos, t)
            if old:
                realized += old / entry_px - 1 - m.S15_COST_FRAC
        if tgt:                                         # (v47) 실매매처럼 손절 기준가 = 체결가
            fill = m._rb_open(points, tss, sec, tgt, 1.0)
            if fill:
                new_px = fill["px"]
            fill_sec = max([sec + m.RB_DELAY_SEC] + [b for a, b in spans if b is not None and a <= sec < b])
        pos, entry_t, entry_px = tgt, t, new_px
        if tgt:
            realized -= m.S15_COST_FRAC
        hist.append((sec, tgt, 1.0))
    return hist

def _amom_hist(m, bd, halts, prev_idx, params=None):
    """A 모멘텀 전환(strategy_amom.py, params 없으면 봇 기본값 A2)."""
    p, cur, base, hist, held = params or m.AMOM_PARAMS_DEFAULT, 0, None, [], 0
    pc = prev_idx or bd["g"]["x"][0]
    for mm in m.AM.check_minutes(bd["t0"], p["t0"], p["interval"]):
        sec, i = 9 * 3600 + mm * 60, mm - bd["t0"]
        if sec > m.AMOM_LAST_EVAL_SEC or i >= bd["n"]:
            break
        if base is None:
            base = bd["k"][i]
            if not base:
                break
        if m._rb_in_halt(halts, sec):
            continue
        tgt = m.AM.target_at(bd["k"][i], base, bd["g"]["x"][i], pc, cur, p["k"], p["idx_filter"])
        if tgt is None:
            continue
        cur = tgt                                   # 신호 방향(못 산 경우에도 유지)
        act = m._s15_chase_adjust(tgt, held, bd["g"]["x"], i, CHASE_BP) if _chase[0] else tgt
        if act and act != held and m._flow_same(bd["points"], sec):
            act = 0
        if act != held:
            hist.append((sec, act, 1.0))
            held = act
    return hist

def _file_strategies(m, raw_points, points, tss, halts, prev_idx, prev_s15):
    """strategy15.py·strategy_amom.py 전략의 하루 기록."""
    out = {}
    bd = m._s15_build(raw_points, 15 * 3600 + 30 * 60) if m.S15_AVAILABLE else None
    if bd:
        bd = dict(bd, points=points)
    trades = lambda h: m._rb_run_changes(points, tss, halts, h)
    if bd:
        _own[0] = True
        try:
            legs = {k: trades(_s15_hist(m, k, bd, halts, points, tss)) for k in m.S15.LEG_KEYS}
            for k, tr in legs.items():
                out[k] = m._rb_rec(tr)
            out["s15"] = m._rb_rec([t for tr in legs.values() for t in m._rb_scale(tr, m.S15_LEG_WEIGHT)])
            for leg in m.S15.LEG_KEYS:                                      # 레그별 필터 비교
                for v, (_name, flt) in strategies.FILTER_VARIANTS.items():
                    out[leg + "_" + v] = m._rb_rec(trades(_s15_hist(m, leg, bd, halts, points, tss, flt)))
                for h in strategies.HOLD_CHOICES:                           # 최소보유 후보(화면 필터 그대로)
                    if "%s_h%d" % (leg, h) in strategies.HOLD_KEYS:      # 비교 후보는 코드 기본값 기준
                        out["%s_h%d" % (leg, h)] = m._rb_rec(trades(_s15_hist(m, leg, bd, halts, points, tss, hold=h)))
        finally:                    # 오류가 나도 다른 전략의 필터가 꺼진 채 남지 않게
            _own[0] = False
        if m.AM_AVAILABLE:
            am = trades(_amom_hist(m, bd, halts, prev_idx))
            out["amom"] = m._rb_rec(am)
            out["amom_a1"] = m._rb_rec(trades(_amom_hist(m, bd, halts, prev_idx, m.AM.A1_PARAMS)))
            on = prev_s15 is not None and prev_s15 < 0       # 전일 조합4개 손실일에만 A2 혼합
            out["s15m"] = m._rb_rec(m._rb_scale(am, m.S15_OPTS_DEFAULT["a_blend_w"]) if on else [])
    return out

FILE_NAMES = {"pcf": "개인지수", "s15": "조합4개", "s15a": "1.개외기/수급", "s15b": "2.개반외기/수급", "s15c": "3.개반/수급", "s15d": "조합4개 4.지수/1.0%",
              "s15m": "s15m(혼합 가정)", "amom": "지수/0.2%", "amom_a1": "4.지수/1.0%", "pce": "개반/3구간"}

# 날짜별 저장분: (키, 하루 결과) 를 뒤에 이어 붙인다. 하루마다 전체를 다시 쓰지 않으므로 날짜가 늘어도 저장 시간이 일정하다.
def _read_store(path):
    """반환 (저장분, 파일의 기록 수). 저장 중에 앱이 꺼져 끝이 깨졌으면 그 부분만 잘라낸다."""
    store, records = {}, 0
    try:
        with open(path, "r+b") as f:
            while True:
                pos = f.tell()
                try:
                    key, value = pickle.load(f)
                except Exception:                # 파일 끝 또는 깨진 꼬리
                    f.truncate(pos)
                    break
                store.pop(key, None)             # 같은 날을 다시 계산했으면 뒤의 값
                store[key] = value
                records += 1
    except OSError:
        pass
    return store, records

def _append_store(path, key, value):
    try:
        with open(path, "ab") as f:
            f.write(pickle.dumps((key, value), -1))
    except OSError:
        pass

STARTS_MAX, FULL_MAX = 3, 3000       # 구간 계산 저장분은 최근 시작일 3개만, 전체 구간은 3000일(약 12년)까지

def _trim_store(path, code, store, records, used):
    """예전 코드 기록·중복·오래된 구간 계산분이 쌓였을 때만 파일을 새로 쓴다.
    전체 구간 저장분은 구간 계산(「후반」 등)이 아무리 쌓여도 지우지 않는다."""
    keep = [k for k in store if k[0] == code]
    start = lambda k: k[1].partition("start:")[2]
    full = [k for k in keep if not start(k)]
    starts = list(dict.fromkeys(start(k) for k in keep if start(k)))     # 저장된 순서
    now = {start(k) for k in used if start(k)}
    recent = now | set([x for x in starts if x not in now][::-1][:max(0, STARTS_MAX - len(now))])
    kept = set(full[-FULL_MAX:]) | {k for k in keep if start(k) in recent} | used
    keep = [k for k in keep if k in kept]
    if len(keep) == len(store) and records <= len(store) + 100:
        return
    try:
        with open(path + ".tmp", "wb") as f:
            for k in keep:
                f.write(pickle.dumps((k, store[k]), -1))
        os.replace(path + ".tmp", path)
    except OSError:
        pass

def run_all(path, progress=None, delay=1, slip=1, cache_dir=None, chase=False, start=None, end=None):
    """delay=신호 후 체결까지 분, slip=진입·청산 1회당 불리한 호가 수(봇의 3초·1.2/0.5틱 대신).
    반환 {"days", "rows": [dict], "skipped": [전략], "errors": {전략: 사유}}"""
    say = progress or (lambda s: None)
    _closes.clear()
    _etf_close.clear()
    bad_files = []
    m, data = _load(), load_data(path, progress, cache_dir, bad_files)
    m.FILTER_FLOW_SAME, m.FILTER_CONS_IDX = core.FILTER_FLOW_SAME, core.FILTER_CONS_IDX      # 화면 설정
    dates = sorted(d for d in data if d >= m.RB_DATA_START)
    if not dates:
        raise ValueError("재현할 날짜가 없습니다: %s%s" % (path, "".join("\n" + x for x in bad_files[:5])))
    # 분석 구간: 재현은 구간 안의 날짜만 돈다. 전일 이력(_a8_prior_days)은 전체 날짜(dates)를 쓴다.
    replay = [d for d in dates if (not start or d >= start) and (not end or d <= end)]
    if not replay:
        raise ValueError("선택한 구간에 거래일이 없습니다: %s ~ %s" % (start or "처음", end or "끝"))
    docs = lambda d: {"date": d, "points": list(data.get(d, []))}
    days, mkt, sel, errors, used = {}, {}, {}, {}, 0
    prev_s15, order = None, sorted(data)
    extra = [k for k in m.V_VARIANTS if not k.startswith("sw") and k != "cb3"]
    # 날짜별 결과 저장: 중간에 끊겨도 이어서, 다음 실행은 새 날짜만 계산(코드나 앞 날짜가 바뀌면 다시 계산).
    # 파일 이름이 아니라 (코드 지문, 그날까지의 자료 지문)으로 찾으므로 자료 파일 이름이 바뀌어도 다시 계산하지 않는다.
    here = os.path.dirname(os.path.abspath(__file__))
    # pickle 은 읽을 때 코드를 실행할 수 있어 자료 폴더(공용)가 아닌 앱 전용 폴더에만 둔다
    store_dir = cache_dir or here
    cache_path = os.path.join(store_dir, "replay.d%ds%d%s%s.trading_cache.pkl" % (delay, slip, "c" if chase else "",
                              "f%d%d" % (core.FILTER_FLOW_SAME, core.FILTER_CONS_IDX) + "".join(_screen_filters())))
    load_spec(cache_dir or here)
    manual = {k: {n: v[n] for n in LEG_ITEMS if n in v} for k, v in SPEC.items() if k in m.S15.LEG_SPECS}
    manual = {k: v for k, v in manual.items() if v}
    if manual:                   # 수동 설정은 저장분 파일을 따로 쓴다(기본값 결과와 섞이지 않게)
        tag = hashlib.md5(json.dumps(manual, sort_keys=True).encode()).hexdigest()[:6]
        cache_path = cache_path.replace(".trading_cache.pkl", "-%s.trading_cache.pkl" % tag)
    original = {k: dict(m.S15.LEG_SPECS[k]) for k in manual}
    try:
        if not any(n.endswith(".trading_cache.pkl") for n in os.listdir(store_dir)):
            _sig.clear()                     # 저장분을 지웠으면(초기화) 메모리의 신호도 버리고 처음부터
    except OSError:
        pass
    cache, records = _read_store(cache_path)
    chain, keys = hashlib.md5(), set()
    for n in ("trading_bridge.py", "main_trading.py", "strategies.py"):
        for fn in (n, n + "c"):              # APK 에는 .py 대신 .pyc 만 들어간다
            try:
                with open(os.path.join(here, fn), "rb") as f:
                    body = f.read()
                # .pyc 머리의 빌드 시각은 빼야, 코드가 그대로인 앱 재설치 때 전체를 다시 계산하지 않는다
                chain.update(body[:4] + body[16:] if fn.endswith(".pyc") else body)
                break
            except OSError:
                pass
    code = chain.hexdigest()
    for d in order:
        if d < m.RB_DATA_START:
            chain.update(repr(data[d]).encode())
    for d in dates:                  # 구간 앞 날짜도 신호(β·전일 지수)에 쓰이므로 자료 지문에 넣는다
        if d < replay[0]:
            chain.update((d + repr(data[d]) + repr(_etf_close.get(d))).encode())
    # 중간부터 시작하면 앞날 상태(CB3 선정·전일 손실)가 달라지므로 하루 결과는 전체 계산의 저장분과 섞지 않는다
    part = "" if replay[0] == dates[0] else "start:" + replay[0]
    keep = m._load_similarity_history, m._a8_prior_days, m.RB_DELAY_SEC, m.RB_ADVERSE_TICKS
    m.RB_DELAY_SEC, m.RB_ADVERSE_TICKS = delay * 60, {"kospi200": slip, "inverse": slip}
    m._load_similarity_history = docs
    m._a8_prior_days = lambda today: [d for d in dates if d < today]
    restore = _live_fills(m)
    _chase[0] = bool(chase)
    _flt[0], _own[0] = _screen_filters(), False
    _states.clear()
    _prep.clear()
    try:
        for k, v in manual.items():
            m.S15.LEG_SPECS[k].update(v)
        for i, ds in enumerate(replay):
            say("매매전략 재현 %d/%d (%s)" % (i + 1, len(replay), ds))
            chain.update((ds + repr(data[ds]) + repr(_etf_close.get(ds))).encode())
            _day[0] = ds
            seen = chain.hexdigest()             # 그날까지의 자료 지문
            stamp = (code, seen + part)
            keys.add(stamp)
            hit = cache.get(stamp)
            if hit and not hit[4]:                                       # 오류난 날은 다시 계산
                days[ds], mkt[ds], cb, prev_s15, err = hit
                if cb: sel[ds] = cb
                errors.update(err); used += 1
                continue
            day_err = {}
            _sig_day[0] = (code, seen)           # 신호는 시작일과 무관 -> 전체 계산과 구간 계산이 같이 쓴다
            _memo.clear()
            _say[:] = [say, "매매전략 재현 %d/%d (%s)" % (i + 1, len(replay), ds), 0]
            out = m._rb_replay_day(ds, (days, mkt, sel))
            if not out:
                continue
            used += 1
            recs = out["recs"]
            points, tss = m._rb_prep(data[ds])
            shift, halts = m._open_shift_sec(ds), m._rb_halt_spans(points)
            for key in extra + list(BASIC):
                if key in recs:
                    continue
                try:
                    hist = (_basic(m, key, points, tss, shift) if key in BASIC
                            else m._rb_sub_hist(key, points, tss, shift, ds, halts))
                    recs[key] = m._rb_rec(m._rb_run_changes(points, tss, halts, hist, m.V_VARIANTS.get(key)))
                except Exception as e:
                    day_err[key] = str(e)
            for key in ("m5", "m7", "m11"):
                try:
                    h = m._rb_sub_hist(key, points, tss, shift, ds, halts)
                    recs[key] = split(m, key, points, tss, halts, h, m.V_VARIANTS[key],
                                                 m._rb_ref_notional(points, tss, shift))
                except Exception as e:
                    day_err[key] = str(e)
            try:
                j = order.index(ds)
                prev_idx = next((p["idx"] for p in reversed(data[order[j - 1]]) if p.get("idx")), None) if j else None
                recs.update(_file_strategies(m, data[ds], points, tss, halts, prev_idx, prev_s15))
                if "s15a" in recs:
                    prev_s15 = sum(recs[k]["pnl"] for k in m.S15.LEG_KEYS)
            except Exception as e:
                day_err["s15/amom"] = str(e)
            days[ds], mkt[ds] = recs, out["mkt"]
            if out.get("cb3sel"):
                sel[ds] = out["cb3sel"]
            errors.update(day_err)
            value = (recs, out["mkt"], out.get("cb3sel"), prev_s15, day_err)
            if cache.get(stamp) != value:
                cache.pop(stamp, None)
                cache[stamp] = value
                records += 1
                _append_store(cache_path, stamp, value)
        _trim_store(cache_path, code, cache, records, keys)      # 아래 후처리가 값을 바꾸기 전에 정리한다
    finally:
        m._load_similarity_history, m._a8_prior_days, m.RB_DELAY_SEC, m.RB_ADVERSE_TICKS = keep
        _memo.clear()
        _prep.clear()
        _sig_day[0] = None
        _say[0] = None
        _day[0] = None
        _chase[0] = False
        _flt[0], _own[0] = (), False
        _states.clear()
        restore()
        for k, v in original.items():
            m.S15.LEG_SPECS[k].update(v)
    for k in _no_x_data(m, data):          # X 자료가 없는 전략은 중립 처리된 값이라 순위에서 뺀다
        for r in days.values():
            r.pop(k, None)
    bad = set(errors)               # 일부 날짜라도 오류가 난 전략은 그날 0원이 되므로 순위에서 뺀다
    if "s15/amom" in bad:
        bad |= set(m.S15.LEG_KEYS) | {"s15", "s15m", "amom", "amom_a1"} | set(strategies.SIDE_KEYS)
    bad |= {k for k in strategies.SIDE_KEYS if k.split("_")[0] in bad}
    if bad & set(m.S15.LEG_KEYS):
        bad.add("s15")
    for r in days.values():
        for k in bad:
            r.pop(k, None)
    apply(days)          # 저장분(cache)에는 적용 전 값을 둔다
    cap = _capital(m, data, days)
    days = _per_day_basis(m, data, days, cap)
    rb = {"days": days, "mkt": mkt}
    market = _market(data, days)
    ups = {d["date"]: d["up"] for d in market}       # 상승·하락일 = 지수 종가 vs 전일 종가(상세분석과 같은 기준)
    rows = []
    for key in sorted({k for r in days.values() for k in r} - set(strategies.SIDE_KEYS)):
        st = m._rb_period_stats(rb, key)
        a = st["all"]
        rows.append({"key": key, "name": FILE_NAMES.get(key) or BASIC.get(key) or m.SWV_LABELS.get(key) or key, "pnl": a["pnl"],
                     "trades": a["trades"], "win": a["win_rate"],
                     "up": sum(r[key]["pnl"] for d, r in days.items() if key in r and ups.get(d)),
                     "down": sum(r[key]["pnl"] for d, r in days.items() if key in r and ups.get(d) is False)})
    rows.sort(key=lambda r: -r["pnl"])
    want = set(m.ALL_LEDGER_KEYS) | set(m.V_VARIANTS)
    have = {r["key"] for r in rows} | {"similarity_top", "xadd", "swpre"}
    have |= {"similarity"} if "similarity" in have else set()
    result = {"delay": delay, "slip": slip, "days": used, "rows": rows, "skipped": sorted(want - have), "errors": errors,
              "recs": days, "market": market, "capital": cap, "chase": bool(chase), "px": _minute_px(m, data, days),
              "bad_files": bad_files}
    _prep.clear()                    # 읽은 표본을 붙잡고 있지 않게 비운다
    return result

def _minute_px(m, data, days):
    """합의매매 계산용 {날짜: (초, KODEX200, 인버스, 지수, 공식종가)}. 빈 값은 직전 값."""
    out = {}
    for ds in days:
        points, tss = m._rb_prep(data[ds])
        cols = []
        for f in ("k200", "inv", "idx"):
            col, last = [], None
            for p in points:
                last = p.get(f) or last
                col.append(last)
            cols.append(col)
        c = _etf_close.get(ds, {})
        out[ds] = (tss, cols[0], cols[1], cols[2], {"L": c.get("k200"), "I": c.get("inv")})
    return out

def _no_x_data(m, data):
    have = {f for pts in data.values() for p in pts for f, v in p.items() if v is not None}
    need = lambda k: "k200_a1" if k == "spread" else k
    out = [k for k, v in m.V_VARIANTS.items()
           if any(i != "rngpos" and need(i) not in have for i, _ in (v.get("xf") or {}).get("items", ()))]
    return out + (["xfpa"] if m.RB_XF_PA["col"] not in have else [])

def _market(data, days):
    """날짜별 지수 종가·등락·반등율(engine 과 같은 식)."""
    out, prev = [], None
    for ds in sorted(data):
        idx = [p["idx"] for p in data[ds] if p.get("idx")]
        if not idx:
            continue
        close = _closes.get(ds) or idx[-1]
        base = prev or idx[0]
        prev = close
        if ds in days:
            out.append({"date": ds, "close": close, "prev_close": base, "chg": close / base - 1,
                        "up": close > base, "rebound": close / min(idx) - 1})
    return out

def _capital(m, data, days):
    """수익률의 기준 금액: KODEX200 3주(당일 09:50 가격)의 평균."""
    a = []
    for ds in days:
        points, tss = m._rb_prep(data[ds])
        v = m._rb_ref_notional(points, tss, m._open_shift_sec(ds))
        if v:
            a.append(v)
    return sum(a) / len(a) if a else float(core.CAPITAL)

def detail_res(result, key, name):
    """선택한 전략 하나를 상세분석 화면이 읽는 engine 결과 형식으로 만든다."""
    mk, cap = result["market"], result["capital"]
    dates = [d["date"] for d in mk]
    recs = [result["recs"].get(d, {}).get(key) or {} for d in dates]
    vals = [r.get("pnl", 0.0) for r in recs]
    ups = [d["up"] for d in mk]
    summary = core.summarize(vals, sum(r.get("trades", 0) for r in recs))
    summary["ret"] = summary["total"] / cap * 100
    agg = {"L": [0.0, 0.0, 0.0, 0, 0], "I": [0.0, 0.0, 0.0, 0, 0]}      # 전체, 상승, 하락, 거래수, 승
    for up, r in zip(ups, recs):
        for side, _in, _out, _qty, pnl in r.get("tr", []):
            a = agg[side]
            a[0] += pnl
            a[1 if up else 2] += pnl
            a[3] += 1
            a[4] += pnl > 0
    months, prev = [], mk[0]["prev_close"] if mk else None
    for month in sorted({d[:7] for d in dates}):
        ix = [i for i, d in enumerate(dates) if d.startswith(month)]
        close = mk[ix[-1]]["close"]
        months.append({"month": month, "days": len(ix), "chg": (close / prev - 1) * 100,
                       "vals": {name: sum(vals[i] for i in ix)}})
        prev = close
    daily, cum = [], 0.0
    for d, v in zip(mk, vals):
        cum += v
        daily.append({"date": d["date"], "chg": d["chg"] * 100, "rebound": d["rebound"] * 100,
                      "up": d["up"], "close": d["close"], "vals": {name: v}, "cum": {name: cum}})
    reb = []
    for label, lo, hi in (("0.5% 미만", -9, 0.005), ("0.5~1.5%", 0.005, 0.015), ("1.5% 이상", 0.015, 9)):
        ix = [i for i, d in enumerate(mk) if lo <= d["rebound"] < hi]
        reb.append({"name": label, "days": len(ix),
                    "avg": {name: sum(vals[i] for i in ix) / len(ix) if ix else 0.0}})
    return {"dates": dates, "daily": daily, "summary": {name: summary}, "capital": {name: cap},
            "splits": {name: core.split_stats(dates, vals, ups)}, "product": {name: agg},
            "months": months, "rebound_buckets": reb}
