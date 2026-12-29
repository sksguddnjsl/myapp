# -*- coding: utf-8 -*-
"""전략 랭킹 점검 레포트(Word). '전략_랭킹_점검_레포트_2026-12-28_개정2' 양식. 숫자·판정은 저장 시점 자료로 계산한다.
표준 라이브러리 + report_docx(문서·차트 도구)만 사용. 금액 단위 만원."""
from bisect import bisect_right
from itertools import combinations
from statistics import median

import report_docx as R
import strategy_score
import engine

mean, mdd, corr = R.mean, R.mdd, R.corr
u = lambda x: "%.1f" % (x / 1e4)                       # 원 -> 만원
pc = lambda x: "%.0f%%" % (100 * x)
rat = lambda v: sum(v) / -mdd(v) if mdd(v) else 0.0
COLORS = ("1F4E79", "C55A11", "2E8B57", "7030A0", "C00000", "BF9000", "00B0F0", "7F7F7F", "FF66CC")
COMBINED = ("s15", "M:B", "M:1", "M:2", "M:1+2")
PROXY = {"M:B": "s15", "M:2": "s15", "M:A1": "amom_a1", "M:A2": "amom", "M:B-1": "s15a", "M:B-2": "s15b", "M:B-3": "s15c"}
NAMES3 = ("수익형", "균형형", "방어형")


# ------------------------------------------------------------------ 차트
def line_chart(cats, series, ytitle, marks=False, hilo=False):
    """series = [(이름, 값, 색)]. marks=True 면 선 없이 점만(신뢰구간)."""
    body = R._line([(i, (n, v, c, 15875, False)) for i, (n, v, c) in enumerate(series)], cats, (1, 2))
    if marks:
        for _n, _v, c in series:
            body = body.replace('<a:ln w="15875">%s</a:ln></c:spPr><c:marker><c:symbol val="none"/></c:marker>' % R._fill(c),
                                '<a:ln w="15875"><a:noFill/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="6"/><c:spPr>%s</c:spPr></c:marker>' % R._fill(c), 1)
    if hilo:
        body = body.replace('<c:marker val="1"/>', '<c:hiLowLines/><c:marker val="1"/>')
    step = max(1, len(cats) // 8)
    skip = '<c:tickLblSkip val="%d"/><c:tickMarkSkip val="%d"/>' % (step, step)
    return R._space(body + R._axis("catAx", 1, 2, "b", extra=skip) + R._axis("valAx", 2, 1, "l", ytitle, True), True)


def column_chart(cats, series, ytitle):
    body = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr><c:invertIfNegative val="0"/>%s%s</c:ser>' % (
        i, i, R._name(n), R._fill(c), R._cat(cats), R._val(v)) for i, (n, v, c) in enumerate(series))
    plot = '<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>%s<c:axId val="1"/><c:axId val="2"/></c:barChart>' % body
    return R._space(plot + R._axis("catAx", 1, 2, "b") + R._axis("valAx", 2, 1, "l", ytitle, True), True)


def scatter_chart(series, xtitle, ytitle):
    """series = [(이름, [(x, y)], 색, 점 크기)]."""
    def ref(tag, v):
        return '<c:%s><c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="%d"/>%s</c:numLit></c:%s>' % (
            tag, len(v), "".join('<c:pt idx="%d"><c:v>%.3f</c:v></c:pt>' % p for p in enumerate(v)), tag)
    body = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr><a:ln><a:noFill/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="%d"/>'
                   '<c:spPr>%s</c:spPr></c:marker>%s%s<c:smooth val="0"/></c:ser>' % (i, i, R._name(n), s, R._fill(c), ref("xVal", [p[0] for p in pts]), ref("yVal", [p[1] for p in pts]))
                   for i, (n, pts, c, s) in enumerate(series))
    plot = '<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>%s<c:axId val="1"/><c:axId val="2"/></c:scatterChart>' % body
    return R._space(plot + R._axis("valAx", 1, 2, "b", xtitle) + R._axis("valAx", 2, 1, "l", ytitle, True), True).replace('val="nextTo"', 'val="low"')


# ------------------------------------------------------------------ 개인반대 필터
def filter_study(days):
    """직전 W분 개인 순매수 감소->KODEX200, 증가->인버스. 72개 설정 x 필터 4종 x 3회 확인 여부."""
    n = len(days)
    pre = []
    for d in days:
        base = d["m0"]
        at = [min(d["n"] - 1, max(0, 540 + t - base)) for t in range(392)]      # t = 09:00 기준 분
        p, x, k, v = ([d[c][i] for i in at] for c in ("p", "idx", "k", "inv"))
        up, cr = [0] * 392, [False] * 392
        for t in range(30, 361):
            up[t] = (x[t] > x[t - 30]) - (x[t] < x[t - 30])
            cr[t] = corr(p[t - 30:t + 1], x[t - 30:t + 1]) > 0
        pre.append((p, k, v, up, cr))

    def sim(i, j, W, step, stop, fi, fc, confirm, slip=1):
        p, k, v, _u, _c = pre[i]
        up, cr = pre[j][3], pre[j][4]                        # j != i 면 다른 날의 필터
        pos, ent, got, num, last, run, plus = 0, 0.0, 0.0, 0, 0, 0, [[], []]

        def px(side, t, sell):
            y = (k if side > 0 else v)[t]
            if not y:
                return 0.0
            tick = slip * (1 if y < 2000 else 5)
            return y - tick if sell else y + tick

        def close(t):
            nonlocal pos, got, num
            q = px(pos, t, True)
            if ent and q:
                r = q / ent - 1
                got += r
                plus[pos < 0].append(r)
                num += 1
            pos = 0

        for t in range(30, 361, step):
            if pos and stop and ent:
                if any(px(pos, s, True) / ent - 1 <= -stop for s in range(t - step + 1, t + 1)):
                    close(t)
            d = p[t] - p[max(0, t - W)]
            tg = -1 if d > 0 else 1 if d < 0 else 0
            run, last = (run + 1 if tg == last else 1), tg
            if not tg or tg == pos or (confirm and run < 3):
                continue
            if fi and up[t] != tg:
                continue
            if pos:
                close(t + 1)
            if fc and cr[t]:
                continue
            pos, ent = tg, px(tg, t + 1, False)
        if pos:
            close(389)
        return got * 100.0, num, plus                        # 만원(설정당 100만원)

    grid = [(W, s, st) for W in (10, 20, 30, 40, 50, 60) for s in (5, 10, 15, 30) for st in (0, .005, .01)]
    kinds = (("필터 없음", False, False), ("지수 30분", True, False), ("상관 30분", False, True), ("둘 다", True, True))
    out = {}
    for confirm in (False, True):
        for name, fi, fc in kinds:
            daily, num, cfg, sides = [0.0] * n, 0, [], [[], []]
            for g in grid:
                tot = 0.0
                for i in range(n):
                    r, c, plus = sim(i, i, *g, fi, fc, confirm)
                    daily[i] += r / len(grid)
                    tot += r
                    num += c
                    sides[0] += plus[0]
                    sides[1] += plus[1]
                cfg.append(tot)
            free = sum(sim(i, i, *g, fi, fc, confirm, 0)[0] for g in grid for i in range(n)) / len(grid) if not confirm else None
            p = None
            if (fi or fc) and n > 2:
                shifts = range(1, n, max(1, n // 20))
                hit = sum(sum(sim(i, (i + s) % n, *g, fi, fc, confirm)[0] for g in grid[::4] for i in range(n)) / len(grid[::4])
                          >= mean(cfg[::4]) for s in shifts)
                p = hit / float(len(shifts))
            out[name, confirm] = dict(daily=daily, num=num / len(grid), cfg=cfg, free=free, p=p, sides=[mean(x) * 1e4 for x in sides])
    return out


# ------------------------------------------------------------------ 본문
def make(path, data, other, px, amount, cond, src_path=None, cache_dir=None, progress=None):
    say = progress or (lambda s: None)
    say("레포트 계산 중")
    market = data["market"]
    dates = [d["date"] for d in market]
    n = len(dates)
    if n < 24:
        raise ValueError("거래일이 24일 이상 필요합니다")
    ups = [bool(d["up"]) for d in market]
    now = "ON" if data.get("chase") else "OFF"
    states = {now: data}
    if other:
        states["OFF" if now == "ON" else "ON"] = dict(data, recs={d: other["recs"].get(d, {}) for d in dates}, capital=other["capital"])

    # 계열 = (전략, 추격금지). 손익이 같으면 하나
    S, info, seen = {}, {}, set()
    loaded = {f: R.load_series(d, amount / d["capital"]) for f, d in sorted(states.items(), reverse=True)}
    for flag, (series, names, _same) in loaded.items():
        for key, v in series.items():
            sig = tuple(round(x) for x in v)
            if sig in seen:
                continue
            seen.add(sig)
            twin = [s[key] for f, (s, _n, _m) in loaded.items() if f != flag and key in s]
            name = names[key] + ("(%s)" % flag if twin and any(abs(a - b) > .5 for a, b in zip(v, twin[0])) else "")
            S[name], info[name] = v, (key, flag)
    if not S:
        raise ValueError("계산할 전략이 없습니다")
    total = {m: sum(v) for m, v in S.items()}
    order = sorted(S, key=total.get, reverse=True)
    win = [m for m in order if total[m] > 0]
    if len(win) < 4:
        raise ValueError("흑자 전략이 4개 이상 필요합니다")

    cache = {}

    def trades(m):
        """날짜별 [(상품, 진입, 청산, 수량, 손익, 매수금액)]. 금액은 원."""
        if m not in cache:
            key, flag = info[m]
            d, k = states[flag], amount / states[flag]["capital"]
            src = key if any(((d["recs"].get(x, {}).get(key) or {}).get("tr")) for x in dates) else PROXY.get(key, key)
            out = []
            for day in dates:
                got = []
                for t in R.day_trades(d, px, src, day, amount, k):
                    p, price = px.get(day), 0
                    if p:
                        h = t[1].split(":")
                        i = max(bisect_right(p[0], int(h[0]) * 3600 + int(h[1]) * 60 + 59) - 1, 0)
                        price = (p[1] if t[0] == "L" else p[2])[i] or 0
                    got.append(t + (t[3] * price,))
                out.append(got)
            cache[m] = out
        return cache[m]

    has = lambda m: any(trades(m))
    night = lambda m: R.is_night(info[m][0])
    live = lambda m: "미지원" if night(m) else "합산형" if info[m][0] in COMBINED or "최적" in m else "가능"
    single = [m for m in win if live(m) == "가능" and not info[m][0].startswith("M:") and has(m)]
    if len(single) < 3:
        single = [m for m in win if not night(m)][:8]
    clash = lambda m, g: any(strategy_score.conflict(info[m][0], info[x][0]) for x in g)
    mix = lambda g: [mean(x) for x in zip(*(S[m] for m in g))]

    # 조합: 수익 상위 2 -> 손익/MDD 가 가장 좋아지는 전략을 하나씩 추가
    core = []
    for m in single:
        if len(core) < 2 and not clash(m, core):
            core.append(m)
    groups = [list(core)]
    for _ in range(2):
        g = groups[-1]
        cand = [m for m in single[:40] if not clash(m, g)]
        if not cand:
            break
        groups.append(g + [max(cand, key=lambda m: rat(mix(g + [m])))])
    bal = groups[min(1, len(groups) - 1)]
    balv = mix(bal)

    def extra(m, bp_k, bp_i):
        """추가 왕복 비용을 뺀 일손익. 거래내역 없으면 None."""
        if not has(m):
            return None
        return [s - sum(t[5] * (bp_k if t[0] == "L" else bp_i) / 1e4 for t in day) for s, day in zip(S[m], trades(m))]

    def scen(g, bp_k, bp_i):
        vs = [extra(m, bp_k, bp_i) for m in g]
        return None if any(v is None for v in vs) else sum(sum(v) for v in vs) / len(vs)

    opt = lambda x: "-" if x is None else u(x)
    up_sum = lambda v: sum(x for x, q in zip(v, ups) if q)
    dn_sum = lambda v: sum(x for x, q in zip(v, ups) if not q)
    third = lambda v: [sum(v[n * p // 3:n * (p + 1) // 3]) for p in range(3)]
    month = dates[-1][:7]
    last_ix = [i for i, d in enumerate(dates) if d.startswith(month)]
    last_of = lambda v: sum(v[i] for i in last_ix)
    mlabel = "%d월" % int(month[5:])
    labels = [d[5:] for d in dates]
    lab = ["%s: %s" % (NAMES3[i], " + ".join(g)) for i, g in enumerate(groups)]

    say("통계 검정")
    white = R.statistics_tests(S, list(S), order[0])["white"]
    cost_all = {m: extra(m, 4, 11) or S[m] for m in S}
    white_c = R.statistics_tests(cost_all, list(S), order[0])["white"]

    say("조합 검증")
    cut = n * 2 // 3
    pool, got_keys = [], set()
    for m in single:
        if info[m][0] not in got_keys:
            got_keys.add(info[m][0])
            pool.append(m)
    found = []
    for a, b, c in combinations(pool, 3):
        v = [(x + y + z) / 3 for x, y, z in zip(S[a], S[b], S[c])]
        found.append((rat(v[:cut]), mean(v[:cut]), mean(v[cut:]), sum(v[cut:])))
    best50 = sorted(found, reverse=True)[:50]

    walk = []
    for look in (10, 20):
        for top in (1, 3, 5):
            for hold in (1, 5, 10):
                for f in (sum, rat):
                    got = []
                    for s in range(20, n, hold):
                        ms = sorted(win, key=lambda m: -f(S[m][s - look:s]))[:top]
                        got += mix(ms)[s:s + hold]
                    walk.append(sum(got))

    doc = R.Doc()
    fig = [0]

    def chart(xml, caption, h=2900000):
        fig[0] += 1
        doc.para(doc.drawing(xml, 6000000, h), ppr='<w:keepNext/>')
        doc.note("그림 %d. %s" % (fig[0], caption))

    T = lambda head, rows, widths, fills=None: doc.table(head, rows, widths, fills)
    combo_head = ["조합 (동일 비중)", "손익", "MDD", "상승일", "하락일", "보수 / 극단"]

    def combo_row(label, g):
        v = mix(g)
        return [label, u(sum(v)), u(mdd(v)), u(up_sum(v)), u(dn_sum(v)), "%s / %s" % (opt(scen(g, 4, 11)), opt(scen(g, 10, 20)))]

    W = [3600, 900, 900, 900, 900, 1800]
    doc.para(R.run("전략 랭킹 점검 레포트"), "Title")
    doc.note("%s · %s · 단위: 만원 (전략당 %d만원)" % (dates[-1], cond, amount // 10000))

    # ---------------- 결론
    doc.h("결론")
    top1 = order[0]
    doc.li("권장 조합은 %s" % NAMES3[min(1, len(groups) - 1)], "%s, 동일 비중. 손익 %s만, MDD %s만." % (" + ".join(bal), u(sum(balv)), u(mdd(balv))))
    doc.li("1위 %s" % top1, "%d개 계열 중 최고를 고른 효과를 감안한 p=%.3f입니다. 적자 전략이 빠진 만큼 낙관적인 값입니다." % (len(S), white))
    if best50:
        a0, a1 = mean([x[1] for x in best50]), mean([x[2] for x in best50])
        doc.li("미래 수익은 낮아질 수 있음", "앞 %d일로 고른 상위 조합의 일평균 손익은 뒤 %d일에 %s만에서 %s만으로 %s." % (
            cut, n - cut, "%.2f" % (a0 / 1e4), "%.2f" % (a1 / 1e4), "%.0f%% 줄었습니다" % (100 * (1 - a1 / a0)) if 0 < a1 < a0 or a1 <= 0 < a0 else "줄지 않았습니다"))
    doc.li("전략 교체", "교체 규칙 %d개의 뒤 %d일 중앙값은 %s만, 같은 기간 %s 고정은 %s만(사후 선택)입니다." % (
        len(walk), n - 20, u(median(walk)), NAMES3[min(1, len(groups) - 1)], u(sum(balv[20:]))))
    doc.li("증액", "60거래일 검증 뒤에 판단하십시오. 20거래일은 체결 점검용입니다.")
    T(combo_head, [combo_row(l, g) for l, g in zip(lab, groups)], W, {1: R.YELLOW} if len(groups) > 1 else None)
    cum = [(NAMES3[i], [sum(mix(g)[:j + 1]) / 1e4 for j in range(n)], COLORS[i]) for i, g in enumerate(groups)]
    chart(line_chart(labels, cum, "누적손익 (만원)"), "누적손익")
    down = [(nm, [x - max(0.0, max(v[:j + 1])) for j, x in enumerate(v)], c) for nm, v, c in cum]
    chart(line_chart(labels, down, "낙폭 (만원)"), "낙폭", 1700000)

    # ---------------- 전제
    doc.h("분석 전제와 검증")
    bad = sum(1 for m in win if has(m) and info[m][0] not in PROXY and abs(sum(t[4] for day in trades(m) for t in day) - total[m]) > 100)
    doc.li("자료 정합성", "흑자 %d개 전략의 일별 손익 합과 거래내역 합을 대조했습니다. 100원 넘는 차이 %d건." % (len(win), bad))
    doc.li("조건", "%s. 거래내역이 없는 전략의 비용·거래 항목은 '-'입니다." % cond)
    doc.li("상승일·하락일", "장 마감 후에만 알 수 있는 구분입니다(상승 %d, 하락 %d)." % (sum(ups), n - sum(ups)))
    count = lambda kk, ki: sum(1 for m in win if (scen([m], kk, ki) or 0) > 0)
    T(["시나리오", "원자료에 더한 왕복 비용", "흑자 전략 수 (%d개 중)" % len(win)],
      [["기준", "없음", len(win)], ["보수", "KODEX200 4bp · 인버스 11bp", count(4, 11)], ["극단", "KODEX200 10bp · 인버스 20bp", count(10, 20)]], [2000, 4600, 2600])

    # ---------------- 1
    doc.h("1. 실제 수익을 가장 많이 만드는 전략")
    top9 = order[:9]
    T(["전략", "기준", "보수", "극단", "MDD", "상위5일 제외", "실매매"],
      [[m, u(total[m]), opt(scen([m], 4, 11)), opt(scen([m], 10, 20)), u(mdd(S[m])), u(sum(sorted(S[m])[:-5])), live(m)] for m in top9],
      [2500, 900, 900, 900, 900, 1300, 1000])
    dots = [("흑자 전략", [(mdd(S[m]) / 1e4, total[m] / 1e4) for m in win[9:]] or [(0, 0)], "BFBFBF", 4)]
    dots += [(m, [(mdd(S[m]) / 1e4, total[m] / 1e4)], COLORS[i], 8) for i, m in enumerate(top9) if total[m] > 0]
    chart(scatter_chart(dots, "MDD (만원)", "총손익 (만원)"), "전략별 손익과 MDD. 오른쪽 위일수록 우수", 3600000)
    nights = [m for m in top9 if night(m)]
    if nights:
        doc.li("종가 매수", "%s: 실매매가 지원되지 않습니다." % ", ".join(nights))
    rows = []
    for m in groups[-1]:
        ts = [t for day in trades(m) for t in day]
        g = [t[4] for t in ts if t[4] > 0]
        l = [t[4] for t in ts if t[4] < 0]
        amt = sum(t[5] for t in ts)
        rows.append([m, len(ts), pc(len(g) / max(len(ts), 1)), "%.2f" % (sum(g) / -sum(l)) if l else "-",
                     "%.2f / %.2f" % (mean(g) / 1e4, mean(l) / 1e4), "%.0fbp" % (sum(t[4] for t in ts) / amt * 1e4) if amt else "-"])
    T(["전략", "거래", "승률", "손익비(PF)", "평균이익 / 손실", "거래당"], rows, [2800, 900, 900, 1200, 1900, 1000])

    # ---------------- 2
    doc.h("2. 손실과 MDD를 가장 적게 만드는 조합")
    safe = [(NAMES3[i], g) for i, g in reversed(list(enumerate(groups)))]
    trios = sorted((list(g) for g in combinations(win[:14], 3) if not any(clash(g[i], g[:i]) for i in (1, 2))), key=lambda g: -rat(mix(g)))[:3]
    T(combo_head, [combo_row("%s" % nm, g) for nm, g in safe] + [combo_row(" + ".join(g) + " ²", g) for g in trios], W)
    doc.note("² 상위 14개 전략의 3전략 조합을 사후에 탐색한 값이라 과최적화 위험이 큽니다.")

    # ---------------- 3
    doc.h("3. 상승일과 하락일에서 모두 작동하는가")
    items = [(m, S[m]) for m in order[:8]] + [(NAMES3[min(1, len(groups) - 1)], balv)]

    def side_verdict(v):
        a, b = up_sum(v), dn_sum(v)
        if a < 0 or b < 0:
            return "둘 다 손실" if a < 0 and b < 0 else "상승일 손실" if a < 0 else "하락일 손실"
        return "양방향" if min(a, b) >= .4 * max(a, b) else "%s 편중" % ("상승일" if a > b else "하락일")
    T(["전략 / 조합", "상승일", "하락일", "판정"], [[m, u(up_sum(v)), u(dn_sum(v)), side_verdict(v)] for m, v in items], [3800, 1600, 1600, 2200])
    months = sorted({d[:7] for d in dates})
    mcat = ["%d월" % int(x[5:]) for x in months] + ["상승일", "하락일"]
    chart(column_chart(mcat, [(NAMES3[i], [sum(x for x, d in zip(mix(g), dates) if d[:7] == mo) / 1e4 for mo in months] +
                                [up_sum(mix(g)) / 1e4, dn_sum(mix(g)) / 1e4], COLORS[i]) for i, g in enumerate(groups)], "만원"), "월별 손익과 장 방향별 손익")
    doc.text("상승·하락은 장이 끝나야 알 수 있으므로 전략을 켜고 끄는 기준으로 쓸 수 없고, 분산 용도로만 해석해야 합니다.")

    # ---------------- 4
    doc.h("4. 기간 안정성과 과최적화")
    T(["전략", "전반", "중반", "후반", mlabel], [[m] + [u(x) for x in third(v)] + [u(last_of(v))] for m, v in items], [3600, 1400, 1400, 1400, 1400])
    b1, b2 = n // 3, 2 * n // 3
    doc.note("구간: 전반 %s~%s, 중반 %s~%s, 후반 %s~%s" % (labels[0], labels[b1 - 1], labels[b1], labels[b2 - 1], labels[b2], labels[-1]))
    th = [third(S[m]) for m in win]
    doc.li("흑자 전략 %d개의 손익 중앙값" % len(win), "전반 %s만, 중반 %s만, 후반 %s만. 후반 적자 %d개, 세 구간 모두 흑자 %d개." % (
        u(median(x[0] for x in th)), u(median(x[1] for x in th)), u(median(x[2] for x in th)), sum(x[2] < 0 for x in th), sum(min(x) > 0 for x in th)))
    for m in groups[-1]:
        paths = R.boot_paths(S[m], 1000)
        low = sum(sum(p[:len(last_ix)]) <= last_of(S[m]) for p in paths) / 1000.0
        if low < .1:
            doc.li("%s %s 둔화" % (m, mlabel), "%d일 %s만. 전체 기간에서 재추출해 이만큼 낮을 확률은 %.1f%%입니다. 사후에 지목한 값이므로 경고 신호로만 보십시오." % (len(last_ix), u(last_of(S[m])), low * 100))
    if best50:
        doc.li("앞 %d일 → 뒤 %d일" % (cut, n - cut), "실매매 가능 단일 전략 %d개의 3전략 조합 %s개 중 손익/MDD 상위 %d개는 뒤 구간 흑자 비율 %s, 전체 조합 중앙값은 %s만입니다." % (
            len(pool), format(len(found), ","), len(best50), pc(mean([x[3] > 0 for x in best50])), u(median(x[3] for x in found))))
    doc.li("시장 국면", "후반은 상승일 %d일, 하락일 %d일, 그 앞은 %d / %d일입니다." % (sum(ups[b2:]), n - b2 - sum(ups[b2:]), sum(ups[:b2]), b2 - sum(ups[:b2])))
    doc.h("전략을 교체하며 매매하면 (전진분석)", 2)
    doc.text("직전 10·20일 성과로 상위 1·3·5개를 골라 1·5·10일 운용하는 규칙 %d개(선정 기준: 손익 또는 손익/MDD)를 뒤 %d거래일에 적용했습니다." % (len(walk), n - 20))
    lo, hi = min(walk), max(walk)
    step = (hi - lo) / 8 or 1.0
    hist = [0] * 8
    for x in walk:
        hist[min(7, int((x - lo) / step))] += 1
    chart(column_chart([u(lo + step * (i + .5)) for i in range(8)], [("규칙 수", hist, COLORS[0])], "개"), "교체 규칙의 뒤 %d일 손익 분포(만원)" % (n - 20), 2400000)
    doc.text("결과는 %s만~%s만, 중앙값 %s만입니다. 대상이 전체 기간 흑자 전략으로 제한되어 실제보다 좋게 나온 값입니다." % (u(lo), u(hi), u(median(walk))))

    # ---------------- 5
    doc.h("5. 통계 검정")
    ci_items = items
    ci = {m: R.boot_sum(v) for m, v in ci_items}
    chart(line_chart([m for m, _v in ci_items], [("하한 2.5%", [R.pct(ci[m], .025) / 1e4 for m, _ in ci_items], "A6A6A6"),
                     ("실제", [sum(v) / 1e4 for _m, v in ci_items], COLORS[0]), ("상한 97.5%", [R.pct(ci[m], .975) / 1e4 for m, _ in ci_items], "A6A6A6")],
                     "만원", True, True), "%d일 총손익의 95%% 신뢰구간 (5일 블록 부트스트랩)" % n, 3200000)
    verdict = lambda p: "우연일 가능성 낮음" if p < .05 else "우연과 구분되지 않음"
    rows = [["다중검정(Reality Check), 기준", "p=%.3f" % white, "%d개 중 최고(%s): %s" % (len(S), top1, verdict(white))],
            ["같은 검정, 보수 비용", "p=%.3f" % white_c, "비용을 더하면 %s" % verdict(white_c)]]
    if len(groups) > 1:
        diff = [a - b for a, b in zip(mix(groups[0]), balv)]
        b = R.boot_sum(diff)
        a_, b_ = R.pct(b, .025), R.pct(b, .975)
        rows.append(["수익형 − 균형형 손익 차 %s만" % u(sum(diff)), "95%%: %s~%s" % (u(a_), u(b_)), "구분 안 됨" if a_ <= 0 <= b_ else "차이 있음"])
    T(["검정", "결과", "해석"], rows, [3200, 2000, 4000])
    doc.text("신뢰구간과 p값은 앞으로도 이 %d일과 같은 분포라는 가정 위의 값입니다." % n)

    # ---------------- 6
    doc.h("6. 거래비용·체결·옵션 민감도")
    cost_items = [(NAMES3[i], g) for i, g in enumerate(groups)] + [(m, [m]) for m in groups[-1]]
    cost_items = [(nm, g) for nm, g in cost_items if scen(g, 0, 0) is not None]
    bps = list(range(0, 61, 10))
    if cost_items:
        chart(line_chart(["%dbp" % b for b in bps], [(nm, [scen(g, b, b) / 1e4 for b in bps], COLORS[i]) for i, (nm, g) in enumerate(cost_items)], "총손익 (만원)"),
              "추가 비용에 따른 총손익 (모든 상품에 같은 왕복 비용)", 3100000)
        even = []
        for nm, g in cost_items:
            lost = scen(g, 0, 0) - scen(g, 1, 1)
            if lost > 0:
                even.append("%s %.0fbp" % (nm, sum(total[m] for m in g) / len(g) / lost))
        doc.li("손익분기 추가 비용", ", ".join(even))
    from trading_opt import _filter, DEFAULT
    opts = (("모든 옵션 ON", ("양방향", "10:00", "14:30", 1, 1.0, 2, 30)), ("10:00 이후 진입", ("양방향", "10:00") + DEFAULT[2:]),
            ("진입 마감 13:00", ("양방향", None, "13:00") + DEFAULT[3:]), ("진입 마감 11:00", ("양방향", None, "11:00") + DEFAULT[3:]))
    rows = []
    for m in groups[-1]:
        rows.append([m, u(total[m])] + [u(sum(t[4] for day in trades(m) for t in _filter([x[:5] for x in day], o, amount))) if has(m) else "-" for _n, o in opts])
    T(["전략", "현재"] + [x[0] for x in opts], rows, [2600, 900, 1400, 1400, 1400, 1400])
    doc.li("남은 체결 위험", "지연·슬리피지 설정이 실제보다 작으면 성과가 낮아집니다. 첫 진입 체결가를 우선 측정하십시오.")

    # ---------------- 7
    doc.h("7. 진입 시각과 상품")
    hours = list(range(9, 16))
    chart(column_chart(["%d시" % h for h in hours], [(m, [sum(t[4] for day in trades(m) for t in day if int(t[1][:2]) == h) / 1e4 for h in hours], COLORS[i])
                                                   for i, m in enumerate(groups[-1])], "만원"), "진입 시각별 손익", 2800000)
    rows = []
    for m in groups[-1]:
        row = [m]
        for side in "LI":
            x = [t[4] for day in trades(m) for t in day if t[0] == side]
            row.append("%s (%d건)" % (u(sum(x)), len(x)))
        am = [t[4] for day in trades(m) for t in day if t[1] < "12:00"]
        pm = [t[4] for day in trades(m) for t in day if t[1] >= "12:00"]
        rows.append(row + ["%s (%d건)" % (u(sum(am)), len(am)), "%s (%d건)" % (u(sum(pm)), len(pm))])
    T(["전략", "KODEX200 손익", "인버스 손익", "12시 전 진입", "12시 이후"], rows, [2800, 1600, 1600, 1600, 1600])

    # ---------------- 8
    doc.h("8. 분산 효과")
    mem = list(dict.fromkeys(groups[-1] + order[:8]))[:9]
    fills, rows = {}, []
    for i, a in enumerate(mem):
        row = [a]
        for j, b in enumerate(mem):
            r = corr(S[a], S[b])
            row.append("%.2f" % r)
            fills[i, j + 1] = R.SIG if r < .3 else R.YELLOW if r < .7 else R.NEG
        rows.append(row)
    T(["전략"] + [str(i + 1) for i in range(len(mem))], rows, [2400] + [750] * len(mem), fills)
    doc.note("일별 손익 상관계수. 열 번호는 행 순서입니다.")
    mins = lambda s: int(s[:2]) * 60 + int(s[3:5])
    opp = []
    for a, b in combinations(groups[-1], 2):
        both = diff = 0
        for x, y in zip(trades(a), trades(b)):
            for t in x:
                for s in y:
                    over = min(mins(t[2]), mins(s[2])) - max(mins(t[1]), mins(s[1]))
                    if over > 0:
                        both += over
                        diff += over if t[0] != s[0] else 0
        if both:
            opp.append("%s–%s %s" % (a, b, pc(diff / both)))
    if opp:
        doc.li("반대 포지션", "동시 보유 시간 중 방향이 반대인 비율: %s. 주문을 상계하면 비용과 자금을 아낄 수 있습니다." % ", ".join(opp))

    # ---------------- 9
    doc.h("9. 유지·개선·제외")
    rows, used = [["유지", m, "손익 %s만, 상관·손익/MDD 기준 선정" % u(total[m])] for m in groups[-1]], set(groups[-1])

    def put(kind, ms, why):
        ms = [m for m in ms if m not in used][:6]
        if ms:
            used.update(ms)
            rows.append([kind, ", ".join(ms), why])
    top20 = win[:20]
    put("가상 검증", [m for m in top20 if night(m)], "실매매 미지원")
    put("정리", [m for i, m in enumerate(top20) if any(corr(S[m], S[x]) > .98 for x in top20[:i])], "상위 전략과 거의 같은 손익")
    put("제외", [m for m in top20 if third(S[m])[2] <= 0], "후반 둔화(후반 적자)")
    put("개선", [m for m in top20 if min(up_sum(S[m]), dn_sum(S[m])) < 0], "한쪽 장에서 손실. 필터 검증")
    put("개선", [m for m in top20 if live(m) == "합산형"], "합산형이라 신호 중복. 상계 필요")
    T(["구분", "전략", "이유와 조치"], rows, [1500, 4200, 3500])
    doc.text("세금은 반영하지 않았습니다.")

    # ---------------- 10
    doc.h("10. 개인반대 필터 직접 검증")
    days = []
    if src_path:
        say("개인반대 필터 검증 (시간이 걸립니다)")
        days = [d for d in engine.build_all(engine.load_cached(src_path, cache_dir=cache_dir)) if d["date"] in set(dates)]
    if len(days) < 5:
        doc.text("분봉 원자료가 없어 계산하지 않았습니다.")
    else:
        st = filter_study(days)
        m_ = len(days)
        back = m_ - m_ * 2 // 3
        dmonth = [i for i, d in enumerate(days) if d["date"].startswith(month)]
        doc.text("통합 일별자료(%d일, 1분 자료)로 검증했습니다. 3.개반/수급 규칙 자체가 아닌 대용 모형입니다." % m_)
        doc.li("대용 모형", "직전 W분 개인 순매수가 감소하면 KODEX200, 증가하면 인버스. W 10~60분, 평가 5~30분, 손절 없음·0.5%·1%의 72개 설정 평균(설정당 100만원). 진입 09:30~15:00, 당일 청산, 1분 지연·편도 1틱.")
        doc.li("지수 필터", "직전 30분 지수 방향이 진입 방향과 같을 때만 진입·전환하고, 다르면 기존 포지션을 유지합니다.")
        doc.li("상관 필터", "직전 30분 개인 누적순매수와 지수 상관이 0보다 크면 신규 진입을 막고, 반대 신호는 청산만 합니다.")
        kinds = ("필터 없음", "지수 30분", "상관 30분", "둘 다")
        ptxt = lambda p: "-" if p is None else "%.2f" % p
        for confirm, title in ((False, "구분(72개 평균)"), (True, "저빈도(3회 연속 확인)")):
            rows = []
            for k_ in kinds:
                x = st[k_, confirm]
                v = x["daily"]
                row = [k_, "%.1f" % sum(v), "%.1f" % mdd(v), "%.1f" % sum(v[-back:]), "%.1f" % sum(v[i] for i in dmonth), "%.0f" % x["num"]]
                rows.append(row + ["-" if x["free"] is None else "%.1f" % x["free"], ptxt(x["p"])])
            T([title, "손익", "MDD", "뒤 %d일" % back, mlabel, "거래", "무비용", "시점 p"], rows, [2200, 1000, 1000, 1000, 1000, 900, 1000, 900])
        doc.note("시점 p: 다른 날짜의 필터를 대신 씌웠을 때 실제 이상의 손익이 나온 비율(일부 설정·날짜 이동 표본으로 추정).")
        dl = [d["date"][5:] for d in days]
        chart(line_chart(dl, [(k_, [sum(st[k_, False]["daily"][:j + 1]) for j in range(m_)], COLORS[i]) for i, k_ in enumerate(kinds)], "누적손익 (만원)"), "필터별 누적손익")
        base, filt = st["필터 없음", False], st["지수 30분", False]
        lim = (min(base["cfg"] + filt["cfg"]) / m_, max(base["cfg"] + filt["cfg"]) / m_)
        pts = [(a / m_, b / m_) for a, b in zip(base["cfg"], filt["cfg"])]
        chart(scatter_chart([("설정", pts, COLORS[0], 5), ("동일선", [(lim[0], lim[0]), (lim[1], lim[1])], "7F7F7F", 4)],
                            "필터 없음 (일평균, 만원)", "지수 30분 필터"), "설정별 손익 비교 (동일선 위: 필터가 개선)", 3200000)
        better = mean([b > a for a, b in zip(base["cfg"], filt["cfg"])])
        doc.li("지수 필터", "72개 설정의 %s에서 손익이 개선됐습니다. 평균 손익 %.1f만 → %.1f만. 건당 손익은 롱 %.1f→%.1fbp, 인버스 %.1f→%.1fbp." % (
            pc(better), sum(base["daily"]), sum(filt["daily"]), base["sides"][0], filt["sides"][0], base["sides"][1], filt["sides"][1]))
        ok = sum(filt["daily"]) > sum(base["daily"]) and filt["p"] is not None and filt["p"] < .05
        doc.li("판정", "지수 30분 필터는 %s 새 거래일 20일 이상에서 순손익·MDD가 기준 이상이고 롱·인버스 건당 손익이 모두 플러스일 때 다시 판단합니다." % (
            "우연 대비 우위가 있으나 가상 검증을 먼저 합니다." if ok else "우연과 구분되지 않아 가상 검증 후보로만 두고 규칙은 바꾸지 않습니다."))

    # ---------------- 운용안
    doc.h("운용안과 판정 기준")
    edge = mean(balv)
    cases = (("과거 성과 유지", balv), ("우위 1/4로 축소", [x - .75 * edge for x in balv]), ("우위 없음", [x - edge for x in balv]))
    paths = {nm: R.boot_paths((v * (60 // n + 1)), 2000) for nm, v in cases}
    lim = {d: R.pct(sorted(-mdd(p[:d]) for p in paths["과거 성과 유지"]), .98 if d == 20 else .99) for d in (20, 60)}
    stop = lim[60]
    for head, t in (("구성", "%d만원을 %d전략에 동일 비중으로 배분하고 반대 방향 주문은 상계합니다. 검증 중에는 설정을 바꾸지 않습니다." % (amount // 10000, len(bal))),
                    ("1단계 (20거래일, 가상·소액)", "신호 일치, 체결 지연 1분 이내, 미끄러짐 편도 평균 1틱 이내, 실제 수수료율을 확인합니다."),
                    ("2단계 (누적 60거래일)", "실비용 후 흑자이고 MDD %s만 이내이면 통과입니다." % u(stop)),
                    ("중단", "고점 대비 %s만 손실이면 전체를 멈추고 재점검합니다." % u(stop)),
                    ("감시", "%s의 최근 20일 합계가 0 이하이면 비중 축소를 검토합니다(표본 내 20일 최저 %s만)." % (
                        groups[0][0], u(min(sum(S[groups[0][0]][i:i + 20]) for i in range(n - 19))))),
                    ("재평가", "월 1회만 합니다.")):
        doc.li(head, t)
    rate = lambda nm, f: pc(mean([f(p) for p in paths[nm]]))
    T(["균형형, 부트스트랩 모의"] + [c[0] for c in cases],
      [["20일: 흑자 & MDD %s만 이내" % u(lim[20])] + [rate(c[0], lambda p: sum(p[:20]) > 0 and -mdd(p[:20]) <= lim[20]) for c in cases],
       ["60일: 흑자 & MDD %s만 이내" % u(stop)] + [rate(c[0], lambda p: sum(p[:60]) > 0 and -mdd(p[:60]) <= stop) for c in cases],
       ["60일 내 중단선 발동"] + [rate(c[0], lambda p: -mdd(p[:60]) >= stop) for c in cases]], [3600, 1900, 1900, 1800])

    # ---------------- 한계
    doc.h("한계")
    doc.li("표본이 짧습니다", "%d거래일이며 한 시기의 장세만 담고 있습니다." % n)
    doc.li("선택 편향", "%d개 계열 중 흑자 %d개를 중심으로 비교했고 조합은 사후 선택입니다." % (len(S), len(win)))
    doc.li("체결 가정", "지연·슬리피지·수수료는 백테스트 설정값입니다.")
    doc.li("추가로 필요한 자료", "실제 체결 기록, 이 기간 밖의 데이터.")
    doc.text("이 레포트는 과거 데이터 분석이며 투자 자문이 아닙니다. 앞으로의 수익을 보장하지 않습니다.")
    doc.save(path)
