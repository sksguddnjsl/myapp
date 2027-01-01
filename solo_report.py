# -*- coding: utf-8 -*-
"""전략 1개의 종합레포트(docx). 금액 원, 1회 100만원."""
import datetime
import random

from reports import Doc, load_series, pct, line_chart, column_chart
from plan_report import _mdd, _mix


def make(path, data, other, cond, key, judged=None, filters=None, doc=None):
    dates = [d["date"] for d in data["market"]]
    n = len(dates)
    if n < 9:
        raise ValueError("거래일이 9일 이상 필요합니다")
    k = 1e6 / data["capital"]
    S, names, _ = load_series(data, k)
    name = next((r.get("name") or key for r in data["rows"] if r["key"] == key), key)
    recs = [data["recs"].get(d, {}).get(key) or {} for d in dates]
    v = [r.get("pnl", 0.0) * k for r in recs]
    if not any(v):
        raise ValueError("%s: 손익 기록이 없습니다" % name)
    trades = [[(t[0], t[1], t[4] * k) for t in r.get("tr", [])] for r in recs]
    month = dates[-1][:7]
    now = [i for i, d in enumerate(dates) if d.startswith(month)]
    old = [i for i in range(n) if i not in now]
    label = "%d월" % int(month[5:7])
    won = lambda x: format(int(round(x)), ",")
    avg = lambda idx: sum(v[i] for i in idx) / len(idx) if idx else 0.0
    tr = lambda idx: [t for i in idx for t in trades[i]]
    rate = lambda ts: "%.0f%%" % (100.0 * sum(t[2] > 0 for t in ts) / len(ts)) if ts else "-"
    mean = lambda xs: won(sum(xs) / len(xs)) if xs else "-"
    chg = "성과" if not old or avg(now) >= avg(old) else "부진"

    # 함께 운용할 전략: 50:50 손익/MDD 최대
    score = lambda x: sum(x) / max(-_mdd(x), 5000.0)
    others = [m for m in S if m != key and sum(S[m]) > 0]
    best = lambda idx: max(others, key=lambda m: score([(v[i] + S[m][i]) / 2 for i in idx]), default=None)
    mate = best(range(n))
    recent = tr(range(max(0, n - 20), n))
    win20 = 100.0 * sum(t[2] > 0 for t in recent) / len(recent) if recent else None
    verdict = ("거래 없음: 판단 보류" if win20 is None else "증액 검토 가능" if win20 >= 55 else
               "현재 금액 유지, 증액 보류" if win20 >= 50 else "가상 운용으로 전환 검토")

    doc = doc or Doc()
    table = lambda h, r: doc.table(h, r, [30] + [70.0 / (len(h) - 1)] * (len(h) - 1))
    def graph(xml, caption):
        doc.para(doc.drawing(xml, 5900000, 2500000))
        doc.note("그림. " + caption)

    doc.text("%s 종합레포트" % name, 32, None, 80, True)
    doc.note("%s · %s · 1회 100만원" % (datetime.date.today(), cond))

    doc.h("1. 요약")
    doc.text("전체 손익 %s원, MDD %s원입니다. %s 하루 평균은 %s원, 이전 기간은 %s원입니다." % (
        won(sum(v)), won(_mdd(v)), label, won(avg(now)), won(avg(old))), bold=True)
    table(["권장", "내용"], [["함께 운용", "%s 50만원 + %s 50만원" % (name, mate) if mate else "해당 없음"],
                           ["현재 판정", "최근 20일 거래 승률 %s: %s" % ("-" if win20 is None else "%.1f%%" % win20, verdict)]])

    doc.h("2. 전략과 조건")
    try:
        import analysis
        rows = [[a, b] for a, b in analysis.setting_items(key)[0] if b is not None]
        doc.text(analysis.describe(key))
    except Exception:
        rows = []
    table(["항목", "내용"], rows + [["백테스트 조건", cond]])

    doc.h("3. 성과 개요")
    rows = []
    for m in sorted({d[:7] for d in dates}) + [None]:
        idx = [i for i, d in enumerate(dates) if m is None or d.startswith(m)]
        ts = tr(idx)
        rows.append([m or "합계", len(idx), won(sum(v[i] for i in idx)), won(avg(idx)), len(ts), rate(ts),
                     "%d / %d" % (sum(v[i] > 0 for i in idx), sum(v[i] < 0 for i in idx))])
    table(["월", "일수", "손익", "하루 평균", "거래", "승률", "흑자/적자일"], rows)

    total = lambda x: [round(sum(x[:i + 1]) / 1e4, 2) for i in range(len(x))]
    days = [d[5:] for d in dates]
    lines = [(name, total(v), "1F4E79")]
    if mate:
        lines.append(("50:50", total(_mix(v, S[mate])), "C00000"))
    graph(line_chart(days, lines, "만원"), "누적손익")
    months = sorted({d[:7] for d in dates})
    graph(column_chart(months, [("하루 평균", [round(avg([i for i, d in enumerate(dates) if d.startswith(m)]) / 1e4, 3)
                                          for m in months], "1F4E79")], "만원"), "월별 하루 평균 손익")

    doc.h("4. %s %s 원인 분석" % (label, chg))
    doc.h("4.1 어디서 달라졌나", 2)
    rows = []
    for title, fn in (("하루 거래 수", lambda i: "%.2f" % (len(tr(i)) / len(i)) if i else "-"),
                      ("승률", lambda i: rate(tr(i))),
                      ("이긴 거래 평균", lambda i: mean([t[2] for t in tr(i) if t[2] > 0])),
                      ("진 거래 평균", lambda i: mean([t[2] for t in tr(i) if t[2] <= 0])),
                      ("KODEX200 거래당", lambda i: mean([t[2] for t in tr(i) if t[0] == "L"])),
                      ("인버스 거래당", lambda i: mean([t[2] for t in tr(i) if t[0] == "I"]))):
        rows.append([title, fn(old), fn(now)])
    table(["거래 지표", "이전", label], rows)
    doc.h("4.4 장세", 2)
    up = lambda i: data["market"][i]["chg"] > 0
    table(["하루 평균 손익", "이전", label], [[t, mean([v[i] for i in old if up(i) is f]), mean([v[i] for i in now if up(i) is f])]
                                       for t, f in (("지수 상승일", True), ("지수 하락일", False))])
    doc.h("4.6 %s 손실 상위일" % label, 2)
    table(["날짜", "손익", "지수 등락", "거래"], [[dates[i], won(v[i]), "%+.2f%%" % data["market"][i]["chg"], len(trades[i])]
                                          for i in sorted(now, key=lambda i: v[i])[:5] if v[i] < 0])

    doc.h("5. 권장 매매 분석")
    doc.h("5.1 추격금지 비교", 2)
    rows = []
    for src in (data, other):
        if src:
            index = {d["date"] for d in src["market"]}
            x = [(src["recs"].get(d, {}).get(key) or {}).get("pnl", 0.0) * k for d in dates if d in index]
            rows.append(["ON" if src.get("chase") else "OFF", won(sum(x)), won(_mdd(x))])
    table(["추격금지", "손익", "MDD"], rows)
    doc.h("5.2 옵션 하나씩", 2)
    if judged and judged["rows"]:
        table(["옵션", "전반 차이", "중반 차이", "후반 차이", "판정"], [
            ["%s=%s" % (r["name"], r["value"])] + [won((a - b) * k) for a, b in zip(r["on"], r["off"])] +
            ["채택" if r.get("used") else "통과" if r["ok"] else "제외"] for r in judged["rows"]])
    else:
        doc.text("옵션 판정 자료가 없습니다.")
    doc.h("5.3 진입 필터", 2)
    if filters:
        table(["필터 (하나씩 전환)", "손익", "MDD", "거래", "승률"], [
            [t, won(sum(x)), won(_mdd(x)), len(ts), rate(ts)] for t, x, ts in filters])
        doc.note("첫 줄이 현재 설정이고, 나머지는 해당 필터 하나만 바꾼 결과입니다. 옵션 적용 전 값입니다.")
    else:
        doc.text("이 전략은 필터 비교 자료가 없습니다.")
    if mate:
        pair = _mix(v, S[mate])
        doc.h("5.4 포트폴리오", 2)
        table(["구성", "손익", "MDD"], [[t, won(sum(x)), won(_mdd(x))] for t, x in
                                      ((name + " 단독", v), (mate + " 단독", S[mate]), ("50:50", pair))])
        cut = 2 * n // 3
        p = best(range(cut))
        later = _mix(v[cut:], S[p][cut:])
        doc.h("5.5 표본 밖 확인", 2)
        doc.text("앞 %d일에서 고른 상대는 %s 입니다. 뒤 %d일 50:50 손익 %s원, MDD %s원이며 단독은 %s원입니다." % (
            cut, p, n - cut, won(sum(later)), won(_mdd(later)), won(sum(v[cut:]))))
    doc.h("5.7 최종 권장", 2)
    doc.text("%s. 설정 변경은 가상 운용으로 먼저 확인하십시오." % verdict)

    doc.h("6. 운용과 리스크")
    doc.h("6.1 적중률 판정", 2)
    table(["최근 20일 거래 승률", "조치"], [["55% 이상", "증액 검토"], ["50~55%", "유지, 증액 보류"], ["50% 미만", "가상 운용"]])
    wins = []
    for i in range(min(19, n - 1), n):
        ts = tr(range(max(0, i - 19), i + 1))
        wins.append((dates[i][5:], round(100.0 * sum(t[2] > 0 for t in ts) / len(ts), 1) if ts else 0))
    graph(line_chart([d for d, _ in wins], [("20일 승률", [w for _, w in wins], "1F4E79"),
                                           ("50% 기준", [50] * len(wins), "C00000")], "%"), "최근 20일 거래 승률")
    doc.h("6.2 손실 한도 (60거래일 모의)", 2)
    rnd = random.Random(1)
    runs = [[rnd.choice(v) for _ in range(60)] for _ in range(5000)]
    ends, lows = sorted(map(sum, runs)), sorted(map(_mdd, runs))
    table(["항목", "값"], [["흑자 확률", "%.0f%%" % (sum(e > 0 for e in ends) / 50)], ["손익 중앙값", won(pct(ends, .5))],
                         ["손익 하위 5%", won(pct(ends, .05))], ["낙폭 중앙값", won(pct(lows, .5))], ["낙폭 하위 5%", won(pct(lows, .05))]])
    doc.h("6.3 실행 점검", 2)
    doc.li("", "실매매의 추격금지, 진입 필터, 최소 보유·손절이 백테스트 조건과 같은지 확인하십시오.")

    doc.h("7. 방법과 한계")
    doc.li("", "%d거래일 자료입니다. 함께 운용할 전략은 같은 자료로 고른 사후 값입니다." % n)
    doc.li("", "세금, 호가 잔량, 주문 실패는 반영하지 않았습니다. 투자 자문이 아닙니다.")
    doc.save(path)


def filter_rows(gate, res, key, dates, folder):
    """진입 필터를 하나씩 바꿔 다시 재현 -> [(이름, 일손익, 거래)]. 필터 설정은 되돌린다."""
    labels = ("현재 설정", "개인·지수 동행", "합의 시 지수 역행", "채널 방향", "방향 일치", "다수결 65%", "볼린저 방향")
    out = []
    with gate.LOCK:
        keep, base = gate.common_filters(), gate.filters_of(key)
        try:
            for i, label in enumerate(labels):
                flags = list(base)
                if i:
                    flags[i - 1] = not flags[i - 1]
                    label += " 적용" if flags[i - 1] else " 해제"
                gate._set_filters(flags)
                run = gate.trading_bridge.run_all(res["path"], delay=res["delay"], slip=res["slip"],
                                                  cache_dir=folder, chase=bool(res.get("chase")))
                got = [run["recs"].get(d, {}).get(key) for d in dates]
                if not any(got):
                    return None
                c = 1e6 / run["capital"]
                out.append((label, [(r or {}).get("pnl", 0.0) * c for r in got],
                            [(t[0], t[1], t[4] * c) for r in got if r for t in r.get("tr", [])]))
        finally:
            gate._set_filters(keep)
    return out
