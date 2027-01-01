# -*- coding: utf-8 -*-
"""전략 상세분석 리포트(docx). 금액 단위 만원(1회 100만원)."""
import datetime
import itertools
import random

from reports import Doc, load_series, boot_sum, pct


def _mdd(v):
    total = peak = low = 0.0
    for x in v:
        total += x
        peak = max(peak, total)
        low = min(low, total - peak)
    return low


def _mix(a, b):
    return [(x + y) / 2 for x, y in zip(a, b)]


def make(path, data, other, cond):
    dates = [d["date"] for d in data["market"]]
    n = len(dates)
    if n < 9:
        raise ValueError("거래일이 9일 이상 필요합니다")
    k = 100.0 / data["capital"]             # 원 -> 1회 100만원당 만원
    sets = [(data, "ON" if data.get("chase") else "OFF")]
    if other:
        sets.append((other, "OFF" if data.get("chase") else "ON"))
    S, seen = {}, set()
    for src, tag in sets:
        got, names, _ = load_series(src, k)
        index = {d["date"]: i for i, d in enumerate(src["market"])}
        for key, v in got.items():
            v = [v[index[d]] if d in index else 0.0 for d in dates]
            sig = tuple(round(x, 4) for x in v)
            if sig not in seen:
                seen.add(sig)
                S["%s(%s)" % (names[key], tag)] = v
    if len(S) < 2:
        raise ValueError("비교할 전략이 2개 이상 필요합니다")
    month = dates[-1][:7]
    last = [i for i, d in enumerate(dates) if d.startswith(month)]
    label = "%d월" % int(month[5:7])
    thirds = (range(n // 3), range(n // 3, 2 * n // 3), range(2 * n // 3, n))
    f = lambda x: "%.1f" % x
    row = lambda name, v: [name, f(sum(v)), f(_mdd(v)), f(sum(v[i] for i in last))] + [f(sum(v[i] for i in t)) for t in thirds]
    head = ["구성", "손익", "MDD", label, "전반", "중반", "후반"]
    width = [34, 11, 11, 11, 11, 11, 11]
    rank = sorted(S, key=lambda m: -sum(S[m]))

    def choose(idx):
        """손익 상위 30개의 2전략 조합 중, 최고 조합 손익의 80% 이상에서 손익/MDD 최대."""
        sub = lambda v: [v[i] for i in idx]
        top = sorted(S, key=lambda m: -sum(sub(S[m])))[:30]
        pairs = [(p, sub(_mix(S[p[0]], S[p[1]]))) for p in itertools.combinations(top, 2)]
        floor = max(sum(v) for _, v in pairs)
        floor -= abs(floor) * .2
        return max((x for x in pairs if sum(x[1]) >= floor), key=lambda x: sum(x[1]) / max(-_mdd(x[1]), .5))[0]

    a, b = choose(range(n))
    A = _mix(S[a], S[b])
    one = rank[0]
    ci = boot_sum(A, 2000)

    doc = Doc()
    table = lambda h, r, w: doc.table(h, r, w)
    doc.text("전략 상세분석 리포트", 32, None, 80, True)
    doc.note("작성 %s · %s · 단위 만원(1회 100만원)" % (datetime.date.today(), cond))

    doc.h("1. 결론")
    doc.text("권장 후보는 A안입니다. %s 50만원과 %s 50만원을 함께 운용합니다. 판단 단계는 가상·소액 검증이며 증액은 보류합니다." % (a, b))
    table(head, [row("A안", A), row(a + " 단독", S[a]), row(b + " 단독", S[b])], width)
    doc.li("", "A안 손익 %s만, MDD %s만입니다. 손익 1위 %s은(는) %s만 / %s만입니다." % (f(sum(A)), f(_mdd(A)), one, f(sum(S[one])), f(_mdd(S[one]))))
    doc.li("", "A안 손익의 95%% 구간(5일 블록)은 %s ~ %s만입니다." % (f(pct(ci, .025)), f(pct(ci, .975))))

    doc.h("2. 전략과 조건")
    doc.text("A안 구성: %s, %s. 이름 뒤 ON/OFF 는 추격금지입니다. %s" % (a, b, cond))

    doc.h("3. 시장 환경")
    rows = []
    for m in sorted({d[:7] for d in dates}):
        idx = [i for i, d in enumerate(dates) if d.startswith(m)]
        up = sum(data["market"][i]["chg"] > 0 for i in idx)
        rows.append([m, len(idx), "%d / %d" % (up, len(idx) - up)] + [f(sum(v[i] for i in idx)) for v in (A, S[a], S[b])])
    table(["월", "일수", "상승/하락일", "A안", a, b], rows, [12, 8, 14, 10, 20, 20])

    doc.h("4. 단일 전략 성과")
    table(head, [row(m, S[m]) for m in rank[:12]], width)

    doc.h("5. 권장매매 분석")
    doc.h("5.1 후보 구성", 2)
    cands = [("A. " + a + " + " + b, A)] + [("%s. %s + %s" % (c, a, m), _mix(S[a], S[m]))
                                           for c, m in zip("BCD", [m for m in rank if m not in (a, b)])]
    table(head, [row(*c) for c in cands + [("E. %s 단독" % a, S[a]), ("F. %s 단독" % b, S[b])]], width)

    doc.h("7. 강건성 점검")
    doc.h("7.1 신뢰구간 (5일 블록 부트스트랩)", 2)
    rows = []
    for name, v in [("A안", A), (a, S[a]), (b, S[b])]:
        s = boot_sum(v, 2000)
        rows.append([name, f(sum(v)), f(pct(s, .025)), f(pct(s, .975))])
    table(["구성", "손익", "하위 2.5%", "상위 97.5%"], rows, [40, 20, 20, 20])
    cut = 2 * n // 3
    p, q = choose(range(cut))
    later = _mix(S[p], S[q])[cut:]
    doc.h("7.2 표본 밖 확인 (앞 %d일 선택 → 뒤 %d일)" % (cut, n - cut), 2)
    doc.text("앞 구간에서 고른 구성은 %s + %s 이며, 뒤 구간 손익 %s만 / MDD %s만입니다." % (p, q, f(sum(later)), f(_mdd(later))))

    doc.h("9. 손실 관리")
    doc.h("9.2 앞으로 60일 모의 (A안)", 2)
    rnd, rows, mean = random.Random(1), [], sum(A) / n
    for name, keep in (("과거 유지", 1.0), ("절반", .5), ("1/4", .25), ("없음", 0.0)):
        pool = [x - mean * (1 - keep) for x in A]
        runs = [[rnd.choice(pool) for _ in range(60)] for _ in range(5000)]
        ends = sorted(map(sum, runs))
        lows = [_mdd(r) for r in runs]
        rows.append([name, "%.0f%%" % (sum(e > 0 for e in ends) / 50), f(pct(ends, .5)), f(pct(ends, .05)),
                     "%.0f%%" % (sum(x <= -3 for x in lows) / 50), "%.0f%%" % (sum(x <= -4 for x in lows) / 50)])
    table(["우위 가정", "흑자 확률", "손익 중앙값", "하위 5%", "-3만 도달", "-4만 도달"], rows, [20, 16, 16, 16, 16, 16])

    doc.h("11. 한계")
    doc.li("", "%d거래일 자료이며, A안은 같은 자료를 보고 고른 사후 값입니다." % n)
    doc.li("", "세금, 호가 잔량, 주문 실패, 장중 낙폭은 반영하지 않았습니다.")
    doc.li("", "과거 자료 분석이며 투자 자문이 아닙니다.")

    doc.h("부록. 전체 %d개 계열" % len(S))
    table(head, [row("%d. %s" % (i + 1, m), S[m]) for i, m in enumerate(rank)], width)
    doc.save(path)
