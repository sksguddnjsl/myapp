# -*- coding: utf-8 -*-
"""랭킹 유지 점검: 5일·10일 구간마다 여섯 기준으로 단독 전략 순위를 다시 매기고 유지율을 비교한다."""
import re, traceback
from itertools import combinations
import keep_awake
import strategy_score

MODES = ("수익극대화", "손실최소화", "균등", "상승일", "하락일", "양방향")
SIZES = (5, 10)
TOP = 5
TOPS = (5, 10)
FLOOR = [1.0]          # 균등 기준의 MDD 하한(원) = 기준 금액의 0.5%
UPS = []               # 날짜별 상승일 여부(series_of 가 채운다). 구간은 [a:b] 로 같이 자른다

won = lambda x: format(round(x), ",")
base_name = lambda n: re.sub(r"( 외\d+)+$", "", n)       # 합쳐진 이름의 '외N' 제거

def series_of(data, k=1.0):
    """전체전략 결과 -> (날짜, {이름: 일손익}). k = 투자금/기준금액. 손익이 완전히 같은 전략은 하나로 합친다."""
    dates = [d["date"] for d in data["market"]]
    same = {}
    FLOOR[0] = max(data.get("capital", 0) * k * 0.005, 1.0)
    UPS[:] = [bool(d["up"]) for d in data["market"]]
    rows = data["rows"] + data.get("hidden_rows", [])
    skip = strategy_score.duplicates([r["key"] for r in rows])      # 같은 전략은 하나만 순위에
    for r in rows:
        v = tuple((data["recs"].get(d, {}).get(r["key"]) or {}).get("pnl", 0.0) * k for d in dates)
        if r["key"] != "s15m" and r["key"] not in skip and sum(1 for x in v if x) >= max(len(dates) // 3, 1):     # 거래일 1/3 미만 제외
            same.setdefault(v, []).append(r["name"])
    return dates, {n[0] + (" 외%d" % (len(n) - 1) if len(n) > 1 else ""): v for v, n in same.items()}

def _stat(v):
    cum = peak = mdd = 0.0
    for x in v:
        cum += x
        peak = max(peak, cum)
        mdd = min(mdd, cum - peak)
    return cum, mdd

def _sides(v, ups):
    return [x for x, u in zip(v, ups) if u], [x for x, u in zip(v, ups) if not u]

def _valid(mode, ups):
    """구간에 그 기준을 잴 날이 있는지."""
    if mode == MODES[3]:
        return any(ups)
    if mode == MODES[4]:
        return not all(ups)
    if mode == MODES[5]:
        return any(ups) and not all(ups)
    return True

def _good(mode, v, ups):
    """순위에 들 수 있는 흑자인지. 상승일/하락일은 그 날들의 합, 양방향은 둘 다 흑자."""
    if mode not in MODES[3:]:
        return sum(v) > 0
    if not _valid(mode, ups):
        return False
    up, down = _sides(v, ups)
    if mode == MODES[3]:
        return sum(up) > 0
    if mode == MODES[4]:
        return sum(down) > 0
    return sum(up) > 0 and sum(down) > 0

def _score(mode, v, ups):
    total, mdd = _stat(v)
    if mode == MODES[0]:
        return (total,)
    if mode == MODES[1]:
        return (mdd, total)
    if mode == MODES[2]:
        return (total / max(-mdd, FLOOR[0]), total)
    up, down = _sides(v, ups)
    if mode == MODES[3]:
        return (sum(up), total)
    if mode == MODES[4]:
        return (sum(down), total)
    return (min(sum(up) / max(len(up), 1), sum(down) / max(len(down), 1)), total)     # 양방향 = 약한 쪽 일평균

def analyze(dates, series, size, mode, top=TOP):
    """구간은 최신일 기준으로 끊고 남는 앞 날짜는 뺀다. 이익이 난 전략만 순위에 든다."""
    spans = [(i, i + size) for i in range(len(dates) % size, len(dates), size)]
    picks = []
    for a, b in spans:
        ok = [n for n, v in series.items() if _good(mode, v[a:b], UPS[a:b])]
        picks.append(sorted(ok, key=lambda n: _score(mode, series[n][a:b], UPS[a:b]), reverse=True)[:top])
    keep, nxt, base = [], [], []
    for i in range(len(spans) - 1):
        a, b = spans[i + 1]
        if not picks[i] or not _valid(mode, UPS[a:b]):
            continue
        keep.append(len(set(picks[i]) & set(picks[i + 1])) / len(picks[i]))
        nxt.append(sum(_good(mode, series[n][a:b], UPS[a:b]) for n in picks[i]) / len(picks[i]))
        base.append(sum(_good(mode, v[a:b], UPS[a:b]) for v in series.values()) / len(series))
    rows = []
    for n in series:
        hit = [n in p for p in picks]
        if not any(hit):
            continue
        best = run = 0
        for h in hit:
            run = run + 1 if h else 0
            best = max(best, run)
        rows.append((n, sum(hit), sum(hit) / len(hit), best, run))
    rows.sort(key=lambda r: (-r[1], -r[3], -r[4]))
    avg = lambda x: sum(x) / len(x) if x else 0.0
    return {"spans": [(dates[a], dates[b - 1]) for a, b in spans], "picks": picks, "rows": rows,
            "keep": avg(keep), "random": min(1.0, top / max(len(series), 1)), "next": avg(nxt), "base": avg(base)}

def steady(dates, series, size, mode, top=TOP, best=None, holdout=True):
    """꾸준히 상위인 전략(2회 이상 선정) 2~4개 균등 조합.
    holdout: 앞 2/3 구간으로만 후보를 고르고 정렬하고, 남은 구간에서 유지율(rate)을 잰다. 구간이 3개 미만이면 나누지 않는다(oos=False).
    유지율 = 조합 점수가 단독 전략 TOP N 안에 드는 구간 비율. sel_rate = 선정 구간의 유지율."""
    pool, best = (8 if top <= 5 else 10), best or top
    spans = [(i, i + size) for i in range(len(dates) % size, len(dates), size)]
    if not spans:
        return []
    nsel = len(spans) * 2 // 3 if holdout and len(spans) >= 3 else len(spans)
    end = spans[nsel - 1][1]
    sel = {m: v[:end] for m, v in series.items()}
    cand = [r[0] for r in analyze(dates[:end], sel, size, mode, top)["rows"] if r[1] >= 2][:pool]
    thr = []
    for a, b in spans:
        sc = sorted((_score(mode, v[a:b], UPS[a:b]) for v in series.values() if _good(mode, v[a:b], UPS[a:b])), reverse=True)
        thr.append(sc[:top][-1] if sc else None)
    near = {frozenset(p) for p in combinations(cand, 2)
            if sum(x == y for x, y in zip(sel[p[0]], sel[p[1]])) >= 0.8 * end}       # 거의 같은 전략끼리는 묶지 않는다
    shape = {m: tuple(round(x / (max(map(abs, sel[m])) or 1), 3) for x in sel[m]) for m in cand}
    near |= {frozenset(p) for p in combinations(cand, 2) if shape[p[0]] == shape[p[1]]}      # 배수 신호
    near |= {frozenset(p) for p in combinations(cand, 2)
             if strategy_score.conflict(*map(strategy_score.name_key, p))}      # 같은 전략·B 변형·D 계열

    def streak(hit):
        now = 0
        for h in hit:
            now = now + 1 if h else 0
        return now

    out = []
    for n in (2, 3, 4):
        for c in combinations(cand, n):
            if any(frozenset(p) in near for p in combinations(c, 2)):
                continue
            v = [sum(x) / n for x in zip(*(series[m] for m in c))]
            hit = [t is not None and _good(mode, v[a:b], UPS[a:b]) and _score(mode, v[a:b], UPS[a:b]) >= t for (a, b), t in zip(spans, thr)]
            if _stat(v[:end])[0] <= 0 or not _good(mode, v[:end], UPS[:end]):
                continue
            total, mdd = _stat(v)
            later = hit[nsel:] or hit
            out.append({"names": c, "rate": sum(later) / len(later), "sel_rate": sum(hit[:nsel]) / nsel,
                        "oos": nsel < len(spans), "now": streak(hit), "total": total, "mdd": mdd, "hit": hit, "v": v,
                        "key": (sum(hit[:nsel]) / nsel, streak(hit[:nsel]), _score(mode, v[:end], UPS[:end]))})
    out.sort(key=lambda x: x["key"], reverse=True)          # 확인 구간 성적은 정렬에 쓰지 않는다
    return out[:best]

def check(dates, series, size, mode, top=TOP):
    """워크포워드: 뒤 1/3 구간마다 그 앞 자료만으로 1위 조합을 다시 골라 유지 여부를 본다."""
    later = max(1, len(dates) // size // 3)
    hit = done = 0
    for a in range(len(dates) - later * size, len(dates), size):
        if a <= 0:
            continue
        first = steady(dates[:a], {n: v[:a] for n, v in series.items()}, size, mode, top, best=1, holdout=False)
        if not first:
            continue
        v = [sum(x) / len(first[0]["names"]) for x in zip(*(series[m] for m in first[0]["names"]))]
        w = UPS[a:a + size]
        if not _valid(mode, w):
            continue
        sc = sorted((_score(mode, s[a:a + size], w) for s in series.values() if _good(mode, s[a:a + size], w)), reverse=True)
        hit += bool(sc) and _good(mode, v[a:a + size], w) and _score(mode, v[a:a + size], w) >= sc[:top][-1]
        done += 1
    if not done:
        return "검증 불가"
    return "워크포워드 %d구간 중 유지 %d회 (단독 전략 무작위 기대 %.0f%%)" % (done, hit, 100.0 * min(1.0, top / max(len(series), 1)))

def summary(dates, series, top=TOP):
    out = []
    for size in SIZES:
        for mode in MODES:
            r = analyze(dates, series, size, mode, top)
            out.append(("%d일" % size, mode, "%.0f%%" % (r["keep"] * 100), "%.0f%%" % (r["random"] * 100),
                        "%.0f%%" % (r["next"] * 100), "%.0f%%" % (r["base"] * 100)))
    return out

HEAD = ("간격", "기준", "유지율", "무작위", "다음흑자", "전체평균")

SIDES = ("상승일", "하락일", "양방향")

def side_head(side):
    """정렬 기준 열에 ▼. 양방향은 정렬값(약한 쪽 일평균)을 앞에 보여 준다."""
    if side == SIDES[0]:
        return ("순위", "전략", "상승일▼", "하락일", "총손익", "MDD", "구간")
    if side == SIDES[1]:
        return ("순위", "전략", "상승일", "하락일▼", "총손익", "MDD", "구간")
    return ("순위", "전략", "약한쪽▼", "상승평균", "하락평균", "총손익", "구간")

def _thirds(v, ups, side):
    """참고 표시(정렬에는 쓰지 않음): 전/중/후반 중 해당 방향 흑자 구간 수. 양방향은 둘 다 흑자여야 함. ★ = 세 구간 모두."""
    n, good, seen = len(v), 0, 0
    for a, b in strategy_score.third_bounds(n):
        up, down = _sides(v[a:b], ups[a:b])
        need = [up] if side == SIDES[0] else [down] if side == SIDES[1] else [up, down]
        if all(need):
            seen += 1
            good += all(sum(x) > 0 for x in need)
    return "%d/%d%s" % (good, seen, "★" if good == 3 else "")

def _merge_twins(series):
    """일손익 차이가 1% 이내인 전략(수급4개 A1 / A1 모멘텀 등)은 순위에 한 번만 올린다."""
    kept = []          # [대표 이름, 일손익, 합친 수]
    for n, v in series.items():
        for g in kept:
            if sum(abs(x - y) for x, y in zip(v, g[1])) <= 0.01 * sum(map(abs, g[1])):
                g[2] += 1
                break
        else:
            kept.append([n, v, 0])
    return {n + (" 외%d" % c if c else ""): v for n, v, c in kept}

def side_rank(data, series, side):
    """상승일·하락일 = 해당 날짜 손익 합 순. 양방향 = 둘 다 흑자인 전략을 약한 쪽 일평균 순."""
    ups = [d["up"] for d in data["market"]]
    n_up = sum(map(bool, ups))
    n_down = len(ups) - n_up
    rows = []
    for n, v in _merge_twins(series).items():
        up = sum(x for x, u in zip(v, ups) if u)
        down = sum(x for x, u in zip(v, ups) if not u)
        total, mdd = _stat(v)
        if side == SIDES[0]:
            key, ok, cols = up, up > 0, (up, down, total, mdd)
        elif side == SIDES[1]:
            key, ok, cols = down, down > 0, (up, down, total, mdd)
        else:
            key, ok = strategy_score.weak_side(v, ups), up > 0 and down > 0
            cols = (key, up / max(n_up, 1), down / max(n_down, 1), total)
        if ok:
            rows.append((key, total, n, cols, _thirds(v, ups, side)))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [(str(i), r[2]) + tuple(format(round(x), ",") for x in r[3]) + (r[4],) for i, r in enumerate(rows, 1)]

def side_report(data, series, top=max(TOPS)):
    out = []
    for side in SIDES:
        out += ["=== %s 순위 (TOP %d) ===" % (side, top), "\t".join(side_head(side))]
        out += ["\t".join(r) for r in side_rank(data, series, side)[:top]] + [""]
    return "\n".join(out)

def report(dates, series):
    return "\n\n".join(_report(dates, series, t) for t in TOPS)

def _report(dates, series, top):
    out = ["=== 랭킹 유지 점검 (TOP %d, 전략 %d개) ===" % (top, len(series)), "\t".join(HEAD)]
    out += ["\t".join(x) for x in summary(dates, series, top)]
    for size in SIZES:
        for mode in MODES:
            r = analyze(dates, series, size, mode, top)
            out += ["", "[%d일 · %s] 지속 구성 랭킹 (확인유지율 / 선정유지율 / 현재연속 / 총손익 / MDD)" % (size, mode)]
            out += ["%d위 %s\t%s\t%.0f%%\t%d\t%d\t%d" % (i, " & ".join(x["names"]), "%.0f%%" % (x["rate"] * 100) if x["oos"] else "-",
                                                         x["sel_rate"] * 100, x["now"], x["total"], x["mdd"])
                    for i, x in enumerate(steady(dates, series, size, mode, top), 1)]
            out.append(check(dates, series, size, mode, top))
            out += ["", "[%d일 · %s] 전략\t선정횟수/%d\t선정률\t최장연속\t현재연속" % (size, mode, len(r["spans"]))]
            out += ["%s\t%d\t%.0f%%\t%d\t%d" % (n, c, p * 100, m, now) for n, c, p, m, now in r["rows"][:top]]
            out += ["%s~%s: %s" % (a[5:], b[5:], ", ".join(p) or "흑자 전략 없음") for (a, b), p in zip(r["spans"], r["picks"])]
    return "\n".join(out)

def review(data, hidden=(), amount=None):
    """복사용 검토 자료: 중복(일손익이 완전히 같음)·거래 없음·숨김 전략 + 랭킹 점검(TOP 5·TOP 10)."""
    dates = [d["date"] for d in data["market"]]
    k = amount / data["capital"] if amount else 1.0
    same, idle = {}, []
    for r in data["rows"]:
        v = tuple((data["recs"].get(d, {}).get(r["key"]) or {}).get("pnl", 0.0) for d in dates)
        if any(v):
            same.setdefault(v, []).append(r["name"])
        else:
            idle.append(r["name"])
    out = ["=== 전략 정리 (%d일 · 금액 기준 %s원) ===" % (len(dates), format(round(data["capital"] * k), ",")), "[손익이 완전히 같은 전략]"]
    out += [" = ".join(n) for n in same.values() if len(n) > 1] or ["없음"]
    out += ["[손익이 전혀 없는 전략] " + (", ".join(idle) or "없음"),
            "[목록에서 숨긴 전략] " + (", ".join(sorted(set(hidden) | strategy_score.duplicates([r["key"] for r in data["rows"]]))) or "없음")]
    dates, series = series_of(data, k)
    return "\n\n".join(["\n".join(out), strategy_score.report(data, k), side_report(data, series), report(dates, series)])

# ---------------------------------------------------------------- 화면 공통 (ui = main.py 의 globals())
def page(ui, name):
    """(Screen, 내용을 쌓을 세로 상자)"""
    scr = ui["Screen"](name=name)
    scroll = ui["ScrollView"](do_scroll_x=False, bar_width=0)
    root = ui["_column"](padding=[ui["dp"](16)] * 4, spacing=10)
    scroll.add_widget(root)
    scr.add_widget(scroll)
    return scr, root

def chips(ui, root, state, key, values, label, draw):
    """state[key] 를 고르는 버튼 한 줄."""
    box = ui["BoxLayout"](size_hint_y=None, height=ui["dp"](40), spacing=ui["dp"](6))
    for v in values:
        on = state[key] == v
        b = ui["_btn"](label % v, ui["C_BLUE"] if on else ui["C_BTN"], radius=10, font_size=ui["sp"](13))
        b.color = ui["C_ON"] if on else ui["C_TEXT"]
        b.bind(on_release=lambda w, v=v: (state.update({key: v}), draw()))
        box.add_widget(b)
    root.add_widget(box)

def other_chase(app, res):
    """추격금지를 반대로 한 재현 결과. 실패하면 None."""
    try:
        import trading_bridge
        return trading_bridge.run_all(res["path"], delay=res["delay"], slip=res["slip"],
                                      cache_dir=app.user_data_dir, chase=not res.get("chase"))
    except Exception:
        traceback.print_exc()
        return None

def export_job(app, ui, title, message, temp, name, make, fail="저장 실패"):
    """별도 스레드에서 make() 로 temp 파일을 만들고, 화면 스레드에서 저장한다."""
    from kivy.clock import Clock
    from kivy.uix.popup import Popup
    popup = Popup(title=title, content=ui["_wrap"](message, 13, (1, 1, 1, 1)), size_hint=(0.9, 0.3), auto_dismiss=False)
    popup.open()

    def finish(err):
        popup.dismiss()
        try:
            if err:
                raise RuntimeError(err)
            app._export = (temp, name, "")
            app._save_to_folder()
        except Exception as e:
            traceback.print_exc()
            app._notice("%s: %s" % (fail, e))

    def work():
        err = None
        try:
            make()
        except BaseException as e:
            traceback.print_exc()
            err = "%s: %s" % (type(e).__name__, e)
        Clock.schedule_once(lambda dt: finish(err))

    keep_awake.Thread(target=work, daemon=True).start()

# ---------------------------------------------------------------- 랭킹 화면
def build(app, ui):
    scr, root = page(ui, "rank")
    state = {"size": SIZES[0], "mode": MODES[0], "top": TOPS[0], "side": SIDES[0]}
    dp, sp, text, wrap, btn = (ui[k] for k in ("dp", "sp", "_text", "_wrap", "_btn"))

    def table(head, rows, widths):
        from kivy.core.window import Window      # 첫 진입 때는 root.width 가 아직 정해지지 않아 화면 폭을 쓴다
        root.add_widget(ui["make_table"](list(head), [list(r) for r in rows], widths, fit=Window.width - dp(32)))

    def save():
        """지금 고른 TOP·기준·간격의 점수, 상승·하락 순위, 지속 구성을 엑셀로 저장."""
        try:
            if not app.trade_res:
                app._notice("저장할 결과가 없습니다. 먼저 실행해 주세요.")
                return
            import os
            from datetime import datetime
            import openpyxl
            data = app.trade_res.get("all", app.trade_res)
            k = app.trade_amount / data["capital"]
            dates, series = series_of(data, k)
            top, side, size, mode = (state[x] for x in ("top", "side", "size", "mode"))
            wb = openpyxl.Workbook()
            wb.remove(wb.active)

            def sheet(title, head, rows):
                ws = wb.create_sheet(title)
                ws.append(list(head))
                for r in rows:
                    ws.append(list(r))
                ws.column_dimensions["B"].width = 40

            sheet("전략점수", strategy_score.HEAD, strategy_score.table(data, k)[:top * 4])
            sheet("상승하락순위", side_head(side), side_rank(data, series, side)[:top])
            sheet("지속구성", ("순위", "구성", "총손익", "MDD", "%d일 간격" % size, mode),
                  [(i, " & ".join(x["names"]), round(x["total"]), round(x["mdd"]))
                   for i, x in enumerate(steady(dates, series, size, mode, top), 1)])
            temp = os.path.join(app.user_data_dir, "rank_tab.xlsx")
            name = "랭킹점검_TOP%d_%s.xlsx" % (top, datetime.now().strftime("%Y%m%d_%H%M"))
            res, amount = app.trade_res, app.trade_amount

            def make():
                import detail_export
                detail_export.add_sheets(wb, data, res, other_chase(app, res), amount, k)
                wb.save(temp)

            export_job(app, ui, "엑셀 저장 중", "전 전략 상세분석(옵션 ON/OFF) 계산 중입니다. 몇 분 걸릴 수 있습니다.", temp, name, make)
        except Exception as e:
            traceback.print_exc()
            app._notice("저장 실패: %s: %s" % (type(e).__name__, e))

    def draw():
        root.clear_widgets()
        root.add_widget(text("랭킹 유지 점검", 20, ui["C_TEAL"], bold=True, h=32))
        chips(ui, root, state, "top", TOPS, "TOP %d", draw)
        b = btn("엑셀 저장", ui["C_BTN"], radius=10, font_size=sp(13))
        b.bind(on_release=lambda *_: save())
        root.children[0].add_widget(b)          # TOP 5 · TOP 10 옆
        if not app.trade_res:
            root.add_widget(wrap("전체전략 화면에서 먼저 실행해 주세요.", 13, ui["C_MUTED"]))
            return
        data = app.trade_res.get("all", app.trade_res)
        k = app.trade_amount / data["capital"]
        dates, series = series_of(data, k)
        root.add_widget(text("전략 점수 (100점)", 14, ui["C_GOLD"], bold=True, h=24))
        scores = strategy_score.table(data, k)
        if scores:
            root.add_widget(wrap("수익25 · 위험25 · 상승·하락 중 약한 쪽15 · 전중후반 중 약한 구간20 · 비용15. A 75+ · B 65+ · C 50+. "
                                 "과거 성적표이며 몇 점 차이는 의미가 없습니다.", 11, ui["C_MUTED"]))
            table(("순위", "전략", "점수", "등급", "수익", "위험", "균형", "안정", "비용"),
                  [r[:9] for r in scores[:state["top"] * 4]], [32, 100, 36, 32, 32, 32, 32, 32, 32])
        else:
            root.add_widget(wrap("거래일이 9일 미만이라 채점하지 않습니다.", 11, ui["C_MUTED"]))
        root.add_widget(text("상승일 · 하락일 · 양방향 순위", 14, ui["C_GOLD"], bold=True, h=24))
        chips(ui, root, state, "side", SIDES, "%s", draw)
        root.add_widget(wrap("구간(참고) = 전·중·후반 중 흑자 수, ★ 전부. 상승일·하락일은 장 마감 뒤에야 알 수 있습니다.", 11, ui["C_MUTED"]))
        table(side_head(state["side"]), side_rank(data, series, state["side"])[:state["top"]], [32, 100, 52, 52, 52, 52, 40])
        root.add_widget(text("유지율 비교", 14, ui["C_GOLD"], bold=True, h=24))
        table(HEAD, summary(dates, series, state["top"]), [40, 70, 50, 50, 60, 60])
        chips(ui, root, state, "size", SIZES, "%d일 간격", draw)
        chips(ui, root, state, "mode", MODES[:3], "%s", draw)
        chips(ui, root, state, "mode", MODES[3:], "%s", draw)
        r = analyze(dates, series, state["size"], state["mode"], state["top"])
        root.add_widget(text("지속 구성 랭킹 TOP %d" % state["top"], 14, ui["C_GOLD"], bold=True, h=24))
        for i, x in enumerate(steady(dates, series, state["size"], state["mode"], state["top"]), 1):
            root.add_widget(wrap("%d위  %s\n확인 %s · 선정 %.0f%% · 연속 %d · 총손익 %s · MDD %s" % (
                i, " & ".join(x["names"]), "%.0f%%" % (x["rate"] * 100) if x["oos"] else "-", x["sel_rate"] * 100,
                x["now"], format(round(x["total"]), ","),
                format(round(x["mdd"]), ",")), 13, ui["C_TEXT"]))
        root.add_widget(wrap(check(dates, series, state["size"], state["mode"], state["top"]), 11, ui["C_MUTED"]))
        root.add_widget(text("지속 전략 (구간 %d개)" % len(r["spans"]), 14, ui["C_GOLD"], bold=True, h=24))
        table(("전략", "선정", "선정률", "최장", "현재"),
              [(n, str(c), "%.0f%%" % (p * 100), str(m), str(now)) for n, c, p, m, now in r["rows"][:state["top"]]],
              [120, 40, 52, 40, 40])
        for (a, b), p in reversed(list(zip(r["spans"], r["picks"]))):
            root.add_widget(wrap("%s~%s\n%s" % (a[5:], b[5:], " · ".join(p) or "흑자 전략 없음"), 12, ui["C_TEXT"]))
    scr.bind(on_pre_enter=lambda *_: draw())
    return scr
