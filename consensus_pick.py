# -*- coding: utf-8 -*-
"""합의매매 비교 화면: 랭킹(5일·10일 × 6기준)별로 고른 전략에 합의 옵션 ON/OFF 결과를 비교한다.
ON  : 모두 같은 방향 = 100% / 50% 초과 = 1/3 / 50% 이하 = 보유 금지
OFF : 같은 전략들의 균등분할 손익
직전 구간 랭킹으로 고른 전략을 다음 구간에 적용한다(사후 선택 없음)."""
import threading, traceback
import keep_awake
from bisect import bisect_right
import strategy_score
import trading_rank as tr
import rank_pick as rp

PARTIAL = 1.0 / 3.0
FEE = 0.000037       # 편도 0.0037% (engine.py 와 같음)
CHASE = 0.01         # 추격금지: 당일 첫 지수 대비 +1%
MAX_BUYS = 2         # 하루 신규 진입 한도 (live_rules.MAX_ENTRIES 와 같음)


def _sec(t):
    """'HH:MM' 또는 'HH:MM:SS' -> 0시 기준 초."""
    p = [int(x) for x in str(t).split(":")]
    return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0)



def weight_of(dirs):
    """구성 전략 방향(+1/-1/0) -> (상품, 투자 비중). 무포지션 전략도 분모에 넣는다."""
    n = len(dirs)
    for d, side in ((1, "L"), (-1, "I")):
        c = dirs.count(d)
        if c == n:
            return side, 1.0
        if 2 * c > n:
            return side, PARTIAL
    return None, 0.0


def sim_day(day_px, members, delay, slip, chase):
    """하루 손익(투자금 대비 비율), 신규 진입 수. members = 전략별 거래 [상품, 진입, 청산, 수량, 손익]."""
    tss, k, inv, idx, close = day_px
    if not tss or len(members) < 2:
        return 0.0, 0
    series = {"L": k, "I": inv}

    def px(side, sec):
        i = bisect_right(tss, sec)
        return series[side][i - 1] if i else None

    tick = lambda p: 1 if p < 2000 else 5
    final = int(tss[-1]) // 60 * 60
    trades = [[(s, _sec(i), _sec(o), q * (px(s, _sec(i) + 59) or 0)) for s, i, o, q, _ in day] for day in members]
    events = sorted({t for day in trades for _s, i, o, _w in day for t in (i, o) if t < final})
    first = next((x for x in idx if x), None)
    side, held, units, cost, ret, buys = None, 0.0, 0.0, 0.0, 0.0, 0

    def sell(part, price):
        nonlocal units, cost, ret
        ret += units * part * price * (1 - FEE) - cost * part
        units *= 1 - part
        cost *= 1 - part

    for t in events:
        dirs = []
        for day in trades:
            net = sum(w if s == "L" else -w for s, i, o, w in day if i <= t < o)
            dirs.append((net > 1e-9) - (net < -1e-9))
        new, w = weight_of(dirs)
        if new == "L" and chase and first and (side != "L" or w > held):     # 추격금지: 매수·증액만 막는다
            i = bisect_right(tss, t)
            if i and idx[i - 1] and idx[i - 1] / first - 1 >= CHASE - 1e-12:
                new, w = ("L", held) if side == "L" else (None, 0.0)
        if new == side and abs(w - held) < 1e-9:
            continue
        if side and (new != side or w < held):
            price = px(side, t + delay * 60)
            if not price:
                continue
            sell(1.0 if new != side else 1 - w / held, price - slip * tick(price))
            if new != side:
                side, held = None, 0.0
            else:
                held = w
        if new and (new != side or w > held):
            price = px(new, t + delay * 60)
            if not price or (new != side and buys >= MAX_BUYS):
                continue
            buys += new != side
            add = w - held
            buy = price + slip * tick(price)
            units += add / (buy * (1 + FEE))
            cost += add
            side, held = new, w
    if side:
        sell(1.0, close.get(side) or px(side, tss[-1]))
    return ret, buys


def universe(data, series):
    """장중 거래 시각이 있는 전략만(메인 전략은 거래 내역이 없어 제외). {이름: 키}"""
    keys = {r["name"]: r["key"] for r in data["rows"] + data.get("hidden_rows", [])}
    out = {}
    for name in series:
        key = keys.get(rp.base(name), "")
        if key and not key.startswith("M:") and any((r.get(key) or {}).get("tr") for r in data["recs"].values()):
            out[name] = key
    return out


def choose(order, keys, top):
    """순위 순으로 겹치지 않는 전략 top 개."""
    group = []
    for name in order:
        if not any(strategy_score.conflict(keys[name], keys[g]) for g in group):
            group.append(name)
        if len(group) >= top:
            break
    return group


def compare(data, res, amount, top):
    """[dict(size, mode, on, off, on_mdd, off_mdd, count, blocks, next)] (손익 단위 원)"""
    dates, series = tr.series_of(data, amount / data["capital"])
    series = tr._merge_twins(series)
    keys = universe(data, series)
    series = {n: series[n] for n in keys}
    px, cache, out = res.get("px") or {}, {}, []
    for size in tr.SIZES:
        for mode in tr.MODES:
            r = tr.analyze(dates, series, size, mode, max(len(series), 1))
            start = len(dates) % size
            on, off, blocks, count = [], [], [], 0
            for b in range(1, len(r["spans"])):
                group = choose(r["picks"][b - 1], keys, top)
                lo = start + b * size
                x, y = [], []
                for i in range(lo, lo + size):
                    d = dates[i]
                    if d not in px or len(group) < 2:
                        x.append(0.0)
                        y.append(0.0)
                        continue
                    tag = (d, tuple(keys[n] for n in group))
                    if tag not in cache:
                        members = [(data["recs"].get(d, {}).get(k) or {}).get("tr", []) for k in tag[1]]
                        cache[tag] = sim_day(px[d], members, res["delay"], res["slip"], res.get("chase"))
                    x.append(cache[tag][0] * amount)
                    count += cache[tag][1]
                    y.append(sum(series[n][i] for n in group) / len(group))
                on += x
                off += y
                blocks.append((dates[lo], dates[lo + size - 1], sum(x), sum(y), len(group)))
            (a, am), (c, cm) = tr._stat(on), tr._stat(off)
            out.append(dict(size=size, mode=mode, on=a, on_mdd=am, off=c, off_mdd=cm, count=count, blocks=blocks,
                            next=choose(r["picks"][-1], keys, top) if r["picks"] else []))
    return out


def build(app, ui):
    scr = ui["Screen"](name="consensus")
    scroll = ui["ScrollView"](do_scroll_x=False, bar_width=0)
    root = ui["_column"](padding=[ui["dp"](16)] * 4, spacing=10)
    scroll.add_widget(root)
    scr.add_widget(scroll)
    state = {"top": tr.TOPS[0], "size": tr.SIZES[0], "mode": tr.MODES[0], "key": None, "rows": None, "busy": False, "err": ""}
    dp, sp, text, wrap, btn = (ui[x] for x in ("dp", "sp", "_text", "_wrap", "_btn"))
    won = rp.won

    def chips(key, values, label):
        box = ui["BoxLayout"](size_hint_y=None, height=dp(40), spacing=dp(6))
        for v in values:
            on = state[key] == v
            b = btn(label % v, ui["C_BLUE"] if on else ui["C_BTN"], radius=10, font_size=sp(13))
            b.color = ui["C_ON"] if on else ui["C_TEXT"]
            b.bind(on_release=lambda w, v=v: (state.update({key: v}), draw()))
            box.add_widget(b)
        root.add_widget(box)

    def table(head, rows, widths, bold=()):
        from kivy.core.window import Window
        root.add_widget(ui["make_table"](head, rows, widths, bold_rows=bold, fit=Window.width - dp(32)))

    def start(key, res, data, amount, top):
        from kivy.clock import Clock
        state.update(busy=True, err="")

        def work():
            rows, err = None, ""
            try:
                rows = compare(data, res, amount, top)
            except Exception as e:
                traceback.print_exc()
                err = "%s: %s" % (type(e).__name__, e)

            def done(dt):
                state.update(busy=False, rows=rows, err=err, key=key)
                draw()
            Clock.schedule_once(done)

        keep_awake.Thread(target=work, daemon=True).start()

    def draw():
        root.clear_widgets()
        root.add_widget(text("합의매매 비교", 20, ui["C_TEAL"], bold=True, h=32))
        root.add_widget(wrap("ON: 모두 같은 방향 100% · 50%% 초과 1/3 · 50%% 이하 매매 금지\nOFF: 같은 전략 균등분할\n"
                             "직전 5일·10일 랭킹으로 고른 전략을 다음 구간에 적용. 거래 내역이 없는 메인 전략은 제외." .replace("%%", "%"), 12, ui["C_MUTED"]))
        chips("top", tr.TOPS, "TOP %d")
        res = app.trade_res
        if not res:
            root.add_widget(wrap("전체전략 화면에서 먼저 실행해 주세요.", 13, ui["C_MUTED"]))
            return
        key = (id(res), app.trade_amount, state["top"])
        if state["key"] != key:
            if not state["busy"]:
                start(key, res, res.get("all", res), app.trade_amount, state["top"])
            root.add_widget(wrap("계산 중…", 13, ui["C_GOLD"]))
            return
        if state["err"]:
            root.add_widget(wrap("계산 실패: %s" % state["err"], 13, ui["C_TEXT"]))
            return
        rows = state["rows"]
        root.add_widget(text("옵션 ON / OFF (굵은 행 = ON 손익이 큼)", 14, ui["C_GOLD"], bold=True, h=24))
        table(["간격", "기준", "ON손익", "ON MDD", "OFF손익", "OFF MDD", "차이", "진입"],
              [["%d일" % r["size"], r["mode"], won(r["on"]), won(r["on_mdd"]), won(r["off"]), won(r["off_mdd"]),
                won(r["on"] - r["off"]), str(r["count"])] for r in rows],
              [30, 62, 56, 52, 56, 52, 54, 32], [i for i, r in enumerate(rows) if r["on"] > r["off"]])
        chips("size", tr.SIZES, "%d일 간격")
        chips("mode", tr.MODES[:3], "%s")
        chips("mode", tr.MODES[3:], "%s")
        r = next(r for r in rows if r["size"] == state["size"] and r["mode"] == state["mode"])
        root.add_widget(text("다음 구간 구성 (%d개)" % len(r["next"]), 14, ui["C_GOLD"], bold=True, h=24))
        root.add_widget(wrap("\n".join("%d. %s" % (i, n) for i, n in enumerate(r["next"], 1)) if len(r["next"]) >= 2
                             else "2개 미만 · 매매 없음", 13, ui["C_TEXT"]))
        root.add_widget(text("구간별 손익", 14, ui["C_GOLD"], bold=True, h=24))
        table(["구간", "전략", "ON", "OFF"], [["%s~%s" % (a[5:], b[5:]), str(n), won(x), won(y)]
                                          for a, b, x, y, n in reversed(r["blocks"])], [110, 40, 70, 70])

    scr.bind(on_pre_enter=lambda *_: draw())
    return scr
