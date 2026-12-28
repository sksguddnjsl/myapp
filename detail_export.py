# -*- coding: utf-8 -*-
"""레포트 부록: 모든 전략 · 모든 랭킹 그룹의 상세분석 (옵션 ON/OFF)."""
import traceback
import trading_opt as op
import trading_rank as tr
import consensus_pick as cp

TRADES = True      # False 면 거래 내역 생략(문서가 크게 줄어듦)
ALL_ON = ("양방향", "10:00", "14:30", 1, 1.0, 2, 30)     # '모든 옵션 ON' 에 쓰는 값
won = lambda x: format(round(x), ",")


def variants():
    yield "모든 옵션 OFF", op.DEFAULT
    for i, (name, _) in enumerate(op.GRID):
        for v in op.CHOICES[i]:
            if v != op.DEFAULT[i]:
                yield "%s=%s만 ON" % (name, v), op.DEFAULT[:i] + (v,) + op.DEFAULT[i + 1:]
    yield "모든 옵션 ON", ALL_ON


def daily(data, key, opt, k):
    """날짜별 (손익, 거래). 그 전략 기록이 하나도 없으면 None."""
    recs = [data["recs"].get(d["date"], {}).get(key) for d in data["market"]]
    if not any(recs):
        return None
    out = []
    for r in (x or {} for x in recs):
        t = r.get("tr", [])
        if opt != op.DEFAULT:
            t = op._filter(t, opt, data["capital"])
        pnl = r.get("pnl", 0.0) if opt == op.DEFAULT else sum(x[4] for x in t)
        out.append((pnl * k, t))
    return out


def stats(days, ups):
    if days is None:
        return ["-"] * 6
    v = [p for p, _ in days]
    total, mdd = tr._stat(v)
    up, dn = tr._sides(v, ups)
    act = [x for x in v if x]
    return [won(total), won(mdd), won(sum(up)), won(sum(dn)),
            "%.0f%%" % (100 * sum(x > 0 for x in act) / max(len(act), 1)), sum(len(t) for _, t in days)]


HEAD = ["총손익", "MDD", "상승일", "하락일", "일승률", "거래"]


def strategies(doc, data, states, k, trades=True):
    dates = [d["date"] for d in data["market"]]
    ups = [bool(d["up"]) for d in data["market"]]
    months = sorted({d[:7] for d in dates})
    rows = {}
    for r in data["rows"] + data.get("night_rows", []):
        rows.setdefault(r["key"], r["name"])
    total = {key: sum(p for p, _ in daily(data, key, op.DEFAULT, k) or []) for key in rows}
    count = len(rows)
    rows = {key: rows[key] for key in sorted(rows, key=lambda x: -total[x]) if total[key] > 0}
    doc.h("부록 B. 흑자 전략 상세분석 (%d개 / 전체 %d개)" % (len(rows), count))
    doc.note("금액 단위 원. 모든 옵션 ON = %s. '-' 는 해당 재현 기록이 없음." %
             ", ".join("%s %s" % (n, v) for (n, _), v in zip(op.GRID, ALL_ON) if v != "양방향"))
    for key, name in rows.items():
        doc.h(name, 2)
        try:
            desc = "메인화면 전략" if key.startswith("M:") else op.describe(key)
            doc.text(desc)
            items, notes = op.setting_items(key)
            doc.table(["설정 항목", "적용값"], [[n, v or "없음"] for n, v in items], [3000, 6000])
            for line in notes:
                doc.note(line)
        except Exception as e:
            traceback.print_exc()
            doc.note("설명·설정 조회 실패: %s" % e)
        has_trades = any((data["recs"].get(d, {}).get(key) or {}).get("tr") for d in dates)
        opts = list(variants()) if has_trades else [("모든 옵션 OFF", op.DEFAULT)]
        if not has_trades:
            doc.note("거래 내역이 없어 매매옵션 ON 은 계산할 수 없습니다.")
        else:
            try:
                best = op.optimize(data, key)["opt"]
                opts.append(("최적화 옵션 ON: " + op.option_text(best).replace("\n", ", "), best))
            except Exception:
                traceback.print_exc()
        doc.table(["매매옵션", "OFF", "ON"],
                  [[n, "제한 없음", "제한 없음" if v == "양방향" else str(v)] for (n, _), v in zip(op.GRID, ALL_ON)],
                  [3000, 3000, 3000])
        monthly = []
        for chase, src in states:
            doc.text("추격금지 " + chase, bold=True, after=40)
            doc.table(["옵션"] + HEAD, [[label] + stats(daily(src, key, o, k), ups) for label, o in opts],
                      [3600, 1100, 1000, 1000, 1000, 700, 600])
            for label, o in (("OFF", op.DEFAULT), ("ON", ALL_ON)):
                if o == op.DEFAULT or has_trades:
                    monthly.append(("추격 %s·옵션 %s" % (chase, label), daily(src, key, o, k)))
        monthly = [(n, d) for n, d in monthly if d]
        if monthly:
            doc.text("월별 손익", bold=True, after=40)
            doc.table(["월"] + [n for n, _ in monthly],
                      [[m] + [won(sum(p for (p, _), d in zip(x, dates) if d.startswith(m))) for _, x in monthly] for m in months],
                      [1200] + [2000] * len(monthly))
        if monthly:
            doc.text("일별 손익", bold=True, after=40)
            doc.table(["날짜"] + [n for n, _ in monthly],
                      [[d] + [won(x[i][0]) for _, x in monthly] for i, d in enumerate(dates)],
                      [1200] + [2000] * len(monthly))
        if TRADES and has_trades:
            # 옵션 OFF 거래는 trades=False(기존 '거래내역' 시트가 있는 저장)면 뺀다.
            pairs = [(c, src, lb, o) for c, src in states for lb, o in (("OFF", op.DEFAULT), ("ON", ALL_ON))
                     if trades or o != op.DEFAULT]
            for chase, src, label, o in pairs:
                days = daily(src, key, o, k)
                items = [[d, "KODEX200" if t[0] == "L" else "인버스", t[1], t[2], won(t[4] * k)]
                         for d, (_, ts) in zip(dates, days or []) for t in ts]
                if items:
                    doc.text("거래 내역 (추격금지 %s, 옵션 %s)" % (chase, label), bold=True, after=40)
                    doc.table(["날짜", "상품", "진입", "청산", "손익"], items, [2000, 1600, 1500, 1500, 1500])


def groups(doc, res, states, amount):
    doc.h("부록 C. 랭킹 종류별 순위그룹 상세분석")
    doc.note("합의 ON = 같은 방향 전원 100%, 과반 1/3, 그 외 보유 금지. OFF = 균등분할. 구간 구성은 직전 구간 랭킹 기준.")
    for chase, src in states:
        dates, series = tr.series_of(src, amount / src["capital"])
        series, ups = tr._merge_twins(series), list(tr.UPS)
        doc.h("추격금지 %s · 전체 기간 순위" % chase, 2)
        for top in tr.TOPS:
            for mode in tr.MODES:
                order = sorted((n for n, v in series.items() if tr._good(mode, v, ups)),
                               key=lambda n: tr._score(mode, series[n], ups), reverse=True)[:top]
                doc.text("%s TOP %d" % (mode, top), bold=True, after=40)
                if not order:
                    doc.note("해당 전략 없음")
                    continue
                doc.table(["순위", "전략", "총손익", "MDD", "상승일", "하락일"],
                          [[i, n] + [won(x) for x in tr._stat(series[n]) + tuple(map(sum, tr._sides(series[n], ups)))]
                           for i, n in enumerate(order, 1)], [600, 3600, 1300, 1300, 1300, 1300])
        for top in tr.TOPS:
            result = cp.compare(src, dict(res, chase=chase == "ON"), amount, top)
            names = cp.universe(src, series)
            doc.h("추격금지 %s · 구간 순위그룹 TOP %d (합의 ON/OFF)" % (chase, top), 2)
            doc.table(["간격", "기준", "ON손익", "ON MDD", "OFF손익", "OFF MDD", "진입"],
                      [["%d일" % r["size"], r["mode"], won(r["on"]), won(r["on_mdd"]), won(r["off"]), won(r["off_mdd"]), r["count"]]
                       for r in result], [700, 1500, 1500, 1300, 1500, 1300, 700])
            for r in result:
                ranked = tr.analyze(dates, {n: series[n] for n in names}, r["size"], r["mode"], max(len(names), 1))
                picks = [cp.choose(p, names, top) for p in ranked["picks"]]
                doc.text("%d일 · %s" % (r["size"], r["mode"]), bold=True, after=40)
                if r["blocks"]:
                    doc.table(["구간", "구성 전략", "합의 ON", "합의 OFF"],
                              [["%s~%s" % (a[5:], b[5:]), ", ".join(picks[i]), won(x), won(y)]
                               for i, (a, b, x, y, _n) in enumerate(r["blocks"])], [1500, 5200, 1500, 1500], left=(1,))
                doc.note("다음 구간 구성: " + (", ".join(r["next"]) or "없음"))


def append(doc, data, res, other, amount, k, trades=True, bot_only=True):
    """data = 현재 결과, other = 추격금지를 반대로 재현한 결과(실패하면 None)."""
    now = "ON" if res.get("chase") else "OFF"
    states = [(now, data)]
    if other:
        # 반대 재현에 없는 전략(메인 전략)은 현재 기록을 빼서 '-' 로 표시한다.
        alt = dict(data, recs={d["date"]: other["recs"].get(d["date"], {}) for d in data["market"]},
                   capital=other["capital"])
        states.append(("OFF" if now == "ON" else "ON", alt))
    else:
        doc.note("추격금지 반대 조건 재현에 실패해 %s 조건만 저장합니다." % now)
    states.sort(key=lambda s: s[0])
    strategies(doc, data, states, k, trades)
    if other and bot_only:      # 반대 조건에는 봇 재현 전략만 있다
        bot = lambda rs: [r for r in rs if not r["key"].startswith("M:")]
        states = [(c, s if s is data else dict(s, rows=bot(data["rows"]), hidden_rows=bot(data.get("hidden_rows", []))))
                  for c, s in states]
    groups(doc, res, states, amount)


class TextDoc:
    """append() 의 결과를 엑셀 저장용 (제목, 탭 구분 글) 로 모은다."""
    def __init__(self):
        self.sheets = {}
        self.lines = self.sheets.setdefault("전략옵션", [])

    def h(self, t, level=1):
        if level == 1:
            self.lines = self.sheets.setdefault("랭킹그룹" if "랭킹" in t else "전략옵션", [])
        self.lines += ["", "=== %s ===" % t]

    def text(self, t, *a, **k):
        self.lines.append(str(t).replace("\t", " "))

    note = text

    def table(self, head, rows, *a, **k):
        self.lines += ["\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in r) for r in [head] + list(rows)]
        self.lines.append("")


def excel_parts(results, amount):
    """results = {"ON": 전체전략 결과, "OFF": ...} (한쪽만 있어도 됨). 거래 내역은 기존 '거래내역' 시트에 있어 뺀다."""
    res = results.get("ON") or results["OFF"]
    data = res.get("all", res)
    other = results["OFF"].get("all", results["OFF"]) if len(results) == 2 else None
    doc = TextDoc()
    append(doc, data, res, other, amount, amount / data["capital"], trades=False, bot_only=False)
    return [(name, "\n".join(lines)) for name, lines in doc.sheets.items()]


def add_sheets(wb, data, res, other, amount, k):
    """openpyxl 통합문서에 상세분석 시트를 덧붙인다(거래 내역 포함). 숫자 글은 숫자 칸으로."""
    doc = TextDoc()
    append(doc, data, res, other, amount, k)
    for name, lines in doc.sheets.items():
        ws = wb.create_sheet("상세_" + name)
        ws.column_dimensions["A"].width = 24
        ws.column_dimensions["B"].width = 40
        for line in lines:
            row = []
            for x in line.split("\t"):
                try:
                    row.append(int(x.replace(",", "")))
                except ValueError:
                    row.append(x)
            ws.append(row)
            for c in ws[ws.max_row]:
                if isinstance(c.value, str):
                    c.data_type = "s"          # '=' 로 시작하는 제목이 수식이 되지 않게
                elif isinstance(c.value, int):
                    c.number_format = "#,##0"
