# -*- coding: utf-8 -*-
"""랭킹 진입 전략 모음 화면 + 최고 전략 선정 레포트(HTML) 저장. v1 (2026-12-26)"""
import os, re, threading, traceback
import keep_awake
from datetime import datetime
from html import escape
import strategy_score
import trading_rank as tr

SHORT = ("수익", "방어", "균등", "상승", "하락", "양방")
ALL = tr.MODES[5]
base = lambda n: re.sub(r"( 외\d+)+$", "", n)
won = lambda x: format(round(x), ",")


def stat(v, ups):
    total, mdd = tr._stat(v)
    up, dn = tr._sides(v, ups)
    return total, mdd, sum(up) / max(len(up), 1), sum(dn) / max(len(dn), 1)


def passed(v, ups):
    return sum(v) > 0 and tr._good(ALL, v, ups)


def analyze(data, k, top):
    dates, series = tr.series_of(data, k)
    series, ups = tr._merge_twins(series), list(tr.UPS)
    keys = {r["name"]: r["key"] for r in data["rows"] + data.get("hidden_rows", [])}
    ranks, leaders = {}, {}
    for label, mode in zip(SHORT, tr.MODES):
        order = sorted((n for n, v in series.items() if tr._good(mode, v, ups)),
                       key=lambda n: tr._score(mode, series[n], ups), reverse=True)
        leaders[mode] = order[0] if order else None
        for i, n in enumerate(order[:top], 1):
            ranks.setdefault(n, {})[label] = i
    names = {base(n): n for n in series}
    scored = [s for s in strategy_score.score_all(data) if s["grade"] != "제외"]
    for i, s in enumerate(scored[:top], 1):
        if base(s["name"]) in names:
            ranks.setdefault(names[base(s["name"])], {})["점수"] = i
    n = len(dates)
    cut = n * 2 // 3 if n >= 9 else n
    cand = [m for m, v in series.items() if not base(m).startswith("최적") and passed(v[:cut], ups[:cut])]
    met = {m: stat(series[m][:cut], ups[:cut]) for m in cand}
    pts = {m: sum(25.0 * sum(met[o][i] < met[m][i] for o in cand) / max(len(cand) - 1, 1) for i in range(4)) for m in cand}
    final = sorted(cand, key=lambda m: (pts[m], met[m][0]), reverse=True)
    members = sorted(ranks, key=lambda m: (-len(ranks[m]), min(ranks[m].values()), -sum(series[m])))
    return dict(dates=dates, ups=ups, series=series, ranks=ranks, leaders=leaders, members=members,
                final=final, pts=pts, cut=cut, keys=keys, scored=scored)


def verdict(a, m):
    v, u = a["series"][m][a["cut"]:], a["ups"][a["cut"]:]
    if not v or all(u) or not any(u):
        return "판정 불가"
    return "통과" if passed(v, u) else "실패"


def note(a, m):
    key = a["keys"].get(base(m), "")
    return "실매매 미지원(종가 매수)" if key.startswith(("M:D", "M:규칙")) else ""


def conclusion(a):
    if not a["final"]:
        return "선정 구간에서 총손익·상승일·하락일이 모두 흑자인 전략이 없습니다. 선정 보류."
    m = a["final"][0]
    tail = {"통과": "확인 구간 통과", "실패": "확인 구간 실패: 실매매 근거 부족",
            "판정 불가": "확인 구간 판정 불가: 검증되지 않음"}[verdict(a, m)]
    return "%s · %s%s" % (m, tail, " · " + note(a, m) if note(a, m) else "")


def table(head, rows):
    cell = lambda tag, r: "<tr>%s</tr>" % "".join("<%s>%s</%s>" % (tag, escape(str(x)), tag) for x in r)
    return "<div class=w><table>%s%s</table></div>" % (cell("th", head), "".join(cell("td", r) for r in rows))


def make_html(a, data, k, top, cond):
    s, ups, d, cut = a["series"], a["ups"], a["dates"], a["cut"]
    row = lambda v, u: [won(x) for x in stat(v, u)]
    cols = ["총손익", "MDD", "상승일평균", "하락일평균"]
    out = ["<h1>전략 선정 레포트</h1><p>%s</p>" % escape(cond),
           "<h2>1. 결론</h2><p><b>%s</b></p>" % escape(conclusion(a)),
           "<h2>2. 선정 규칙</h2><ul><li>선정 구간: 앞 %d일. 확인 구간: 뒤 %d일(순위에 사용 안 함).</li>" % (cut, len(d) - cut),
           "<li>필수 조건: 선정 구간의 총손익·상승일 합·하락일 합 모두 흑자.</li>",
           "<li>점수: 총손익·MDD·상승일평균·하락일평균의 후보 내 상대순위, 각 25점.</li>",
           "<li>'메인 최적'은 사후 구성 가능성이 있어 최종 후보에서 제외.</li></ul>",
           "<h2>3. 기준별 1위 (전체 %d일)</h2>" % len(d),
           table(["기준", "전략"] + cols, [[mode, m] + row(s[m], ups) if m else [mode, "해당 없음", "", "", "", ""]
                                          for mode, m in a["leaders"].items()]),
           "<h2>4. 최종 후보 TOP 5</h2>",
           table(["순위", "전략", "점수", "구간"] + cols + ["판정"],
                 [[i, m, "%.0f" % a["pts"][m], label] + (row(s[m][lo:hi], ups[lo:hi]) if d[lo:hi] else ["-"] * 4) + [mark]
                  for i, m in enumerate(a["final"][:5], 1)
                  for label, lo, hi, mark in (("선정", 0, cut, ""), ("확인", cut, len(d), verdict(a, m)))])]
    if a["final"]:
        m = a["final"][0]
        v, key = s[m], a["keys"].get(base(m), "")
        try:
            import trading_opt
            desc = "메인화면(engine.py) 전략" if key.startswith("M:") else trading_opt.describe(key)
            setting = trading_opt.settings(key)
        except Exception as e:
            traceback.print_exc()
            desc, setting = "설명 조회 실패", str(e)
        trades = [t for day in d for t in (data["recs"].get(day, {}).get(key) or {}).get("tr", [])]
        run = worst = 0
        for x in v:
            run = run + 1 if x < 0 else 0
            worst = max(worst, run)
        total, mdd = tr._stat(v)
        active = [x for x in v if x]
        out += ["<h2>5. 1위 상세: %s</h2><p>%s</p><pre>%s</pre>" % (escape(m), escape(desc), escape(setting)),
                table(["총손익", "MDD", "손익/MDD", "일 승률", "최장 연속손실일", "거래 수"],
                      [[won(total), won(mdd), "%.2f" % (total / -mdd) if mdd else "-",
                        "%.0f%%" % (100 * sum(x > 0 for x in active) / max(len(active), 1)), worst, len(trades) or "-"]])]
        sides = list(zip(("상승일", "하락일"), tr._sides(v, ups)))
        out += ["<h3>상승일·하락일</h3>", table(["구분", "일수", "합계", "평균", "승률"],
                [[n, len(x), won(sum(x)), won(sum(x) / max(len(x), 1)), "%.0f%%" % (100 * sum(y > 0 for y in x) / max(len(x), 1))] for n, x in sides])]
        n = len(v)
        out += ["<h3>전·중·후반</h3>", table(["구간", "총손익", "MDD", "상승일평균", "하락일평균"],
                [[name] + row(v[n * p // 3:n * (p + 1) // 3], ups[n * p // 3:n * (p + 1) // 3]) for p, name in enumerate(("전반", "중반", "후반"))])]
        months = sorted({x[:7] for x in d})
        out += ["<h3>월별</h3>", table(["월", "손익", "거래일"], [[mo, won(sum(x for x, day in zip(v, d) if day[:7] == mo)), sum(day[:7] == mo for day in d)] for mo in months])]
        if trades:
            out += ["<h3>상품별</h3>", table(["상품", "거래", "손익"], [[name, sum(t[0] == c for t in trades), won(sum(t[4] for t in trades if t[0] == c) * k)] for c, name in (("L", "KODEX200"), ("I", "인버스"))])]
        out += ["<h3>손실 큰 날 5</h3>", table(["날짜", "방향", "손익"], [[day, "상승" if u else "하락", won(x)] for x, day, u in sorted(zip(v, d, ups))[:5] if x < 0])]
        hold = []
        for size in tr.SIZES:
            for mode in (tr.MODES[0], tr.MODES[1], ALL):
                r = tr.analyze(d, s, size, mode, top)
                hit = next((x for x in r["rows"] if x[0] == m), None)
                hold.append([size, mode, "%d/%d" % (hit[1] if hit else 0, len(r["spans"])), hit[3] if hit else 0, hit[4] if hit else 0])
        out += ["<h3>구간별 TOP %d 유지</h3>" % top, table(["간격(일)", "기준", "선정", "최장연속", "현재연속"], hold)]
    out += ["<h2>6. 랭킹 진입 전략 (TOP %d)</h2>" % top,
            table(["전략", "점수"] + list(SHORT) + cols, [[m] + [a["ranks"][m].get(c, "-") for c in ("점수",) + SHORT] + row(s[m], ups) for m in a["members"]]),
            "<h2>7. 한계</h2><ul><li>%d거래일 표본이며, 전략 %d개 중 1위라 성과가 부풀려졌을 수 있음.</li>" % (len(d), len(s)),
            "<li>상승일·하락일은 장 마감 후에만 알 수 있음. 모든 방향의 미래 수익은 보장되지 않음.</li>",
            "<li>지연·슬리피지를 늘린 시험(stress.py)은 이 레포트에 포함되지 않음.</li></ul>"]
    css = "body{font-family:sans-serif;margin:14px}.w{overflow-x:auto}table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #bbb;padding:4px 7px;white-space:nowrap;text-align:right}th{background:#eef}pre{white-space:pre-wrap}"
    return "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><style>%s</style>%s" % (css, "".join(out))


def build(app, ui):
    scr = ui["Screen"](name="rankpick")
    scroll = ui["ScrollView"](do_scroll_x=False, bar_width=0)
    root = ui["_column"](padding=[ui["dp"](16)] * 4, spacing=10)
    scroll.add_widget(root)
    scr.add_widget(scroll)
    state = {"top": tr.TOPS[0]}
    dp, sp, text, wrap, btn = (ui[x] for x in ("dp", "sp", "_text", "_wrap", "_btn"))

    def button(row, label, color, fn, **kw):
        b = btn(label, color, font_size=sp(13), **kw)
        b.bind(on_release=lambda *_: fn())
        row.add_widget(b)

    def grid(head, rows, widths, on_row=None, picked=()):
        from kivy.core.window import Window
        root.add_widget(ui["make_table"](head, rows, widths, red_rows=picked, bold_rows=picked,
                                          fit=Window.width - dp(32), on_row=on_row))

    def save(a, data, k):
        """분석·전수탐색이 오래 걸려 별도 스레드에서 만들고, 저장은 화면 스레드에서 한다."""
        from kivy.clock import Clock
        from kivy.uix.popup import Popup
        res, amount = app.trade_res, app.trade_amount
        popup = Popup(title="레포트 작성 중", content=wrap("조합 전수탐색까지 계산합니다. 몇 분 걸릴 수 있습니다.", 13, (1, 1, 1, 1)),
                      size_hint=(0.9, 0.3), auto_dismiss=False)
        popup.open()
        name = "KOSPI200_구성전략_분석보고서_%s.docx" % datetime.now().strftime("%Y%m%d_%H%M")
        temp = os.path.join(app.user_data_dir, "report.docx")

        def finish(err):
            popup.dismiss()
            try:
                if err:
                    raise RuntimeError(err)
                app._export = (temp, name, "")
                app._save_to_folder()
            except Exception as e:
                traceback.print_exc()
                app._notice("레포트 저장 실패: %s" % e)

        def work():
            err = None
            try:
                import report_docx, detail_export, unified
                other = None
                try:
                    other = unified.run_all(res["path"], delay=res["delay"], slip=res["slip"],
                                            cache_dir=app.user_data_dir, chase=not res.get("chase"))
                except Exception:
                    traceback.print_exc()
                dates = [d["date"] for d in data["market"]]
                cond = ("%s ~ %s (%d거래일) · 구성당 원금 %d만원(명목) · 지연 %s분 · 슬리피지 %s틱 · 수수료 %s · 추격금지 %s · 손익: %s · 상승·하락 구분: 시가 대비 종가" % (
                    dates[0], dates[-1][5:], len(dates), amount // 10000, res.get("delay", "-"), res.get("slip", "-"),
                    report_docx.FEE_TEXT, "적용" if res.get("chase") else "미적용", res.get("source", "-")))
                report_docx.make(temp, a, dict(data, rows=data["rows"] + data.get("night_rows", [])), res.get("px") or {}, amount, cond, k,
                                 extra=lambda doc: detail_export.append(doc, data, res, other, amount, k))
            except BaseException as e:
                traceback.print_exc()
                err = "%s: %s" % (type(e).__name__, e)
            Clock.schedule_once(lambda dt: finish(err))

        keep_awake.Thread(target=work, daemon=True).start()

    def draw():
        root.clear_widgets()
        root.add_widget(text("랭킹 전략 모음", 20, ui["C_TEAL"], bold=True, h=32))
        bar = ui["BoxLayout"](size_hint_y=None, height=dp(44), spacing=dp(6))
        root.add_widget(bar)
        for t in tr.TOPS:
            button(bar, "TOP %d" % t, ui["C_BLUE"] if t == state["top"] else ui["C_BTN"],
                   lambda t=t: (state.update(top=t), draw()))
        if not app.trade_res:
            root.add_widget(wrap("전체전략 화면에서 먼저 실행해 주세요.", 13, ui["C_MUTED"]))
            return
        data = app.trade_res.get("all", app.trade_res)
        k = app.trade_amount / data["capital"]
        a = analyze(data, k, state["top"])
        button(bar, "선정 레포트 저장", ui["C_BLUE"], lambda: save(a, data, k), size_hint_x=2)
        root.add_widget(text("최고 전략", 14, ui["C_GOLD"], bold=True, h=24))
        root.add_widget(wrap(conclusion(a), 14, ui["C_TEXT"]))
        keys = [a["keys"].get(base(m), "") for m in a["members"]]
        inside = [app.in_main(key) for key in keys]
        mark = list(a["members"])

        def done(msg):
            state["note"] = msg
            draw()

        pick = lambda i: done(app.toggle_main(keys[i], base(a["members"][i])))
        root.add_widget(wrap("전략을 누르면 메인화면에 추가(붉은 글자), 다시 누르면 뺍니다.", 11, ui["C_MUTED"]))
        if state.get("note"):
            root.add_widget(wrap(state.pop("note"), 12, ui["C_GOLD"]))
        root.add_widget(text("랭킹 순위 (%d개)" % len(a["members"]), 14, ui["C_GOLD"], bold=True, h=24))
        bold = [i for i, on in enumerate(inside) if on]
        grid(["전략", "점수"] + list(SHORT), [[n] + [str(a["ranks"][m].get(c, "-")) for c in ("점수",) + SHORT] for n, m in zip(mark, a["members"])], [100] + [30] * 7, pick, bold)

        root.add_widget(text("성과", 14, ui["C_GOLD"], bold=True, h=24))
        grid(["전략", "총손익", "MDD", "상승일", "하락일"],
             [[n] + [won(x) for x in tr._stat(a["series"][m]) + tuple(sum(y) for y in tr._sides(a["series"][m], a["ups"]))] for n, m in zip(mark, a["members"])],
             [110, 58, 58, 58, 58], pick, bold)

    scr.bind(on_pre_enter=lambda *_: draw())
    return scr
