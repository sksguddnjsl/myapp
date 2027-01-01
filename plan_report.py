# -*- coding: utf-8 -*-
"""전략 상세분석 리포트(docx). 금액 단위 만원(1회 100만원)."""
import datetime
import itertools
import random

import ranking as strategy_score
from reports import Doc, boot_sum, pct

# 실매매 봇(main_trading.py)에 있는 진입 필터만 켠다. 순서는 analysis.FILTER_NAMES
BOT_FILTERS = (True, True, False, False, False, False)
LEGS = ("s15a", "s15b", "s15c", "s15d")


def replay(gate, res, folder, chase, flags=BOT_FILTERS):
    """flags 필터만 쓰고 전략별 필터·수동 설정 없이 재현한다. 화면 설정은 되돌린다."""
    tb = gate.trading_bridge
    with gate.LOCK:
        keep, load = gate.common_filters(), tb.load_spec

        def no_spec(_folder):
            tb.SPEC.clear()
            return tb.SPEC
        try:
            gate._set_filters(flags)
            tb.load_spec = no_spec
            return tb.run_all(res["path"], delay=res["delay"], slip=res["slip"], cache_dir=folder, chase=chase)
        finally:
            tb.load_spec = load
            load(folder)
            gate._set_filters(keep)


def _excluded(gate, folder, names):
    """화면에는 있지만 봇에 없어 리포트에서 뺀 설정."""
    def diff(flags):
        return ", ".join("%s %s" % (t, "적용" if now else "해제")
                         for t, now, bot in zip(gate.FILTER_LABELS, flags, BOT_FILTERS) if now != bot)
    out = ["전체 공통: " + diff(gate.common_filters())] if diff(gate.common_filters()) else []
    out += ["%s: %s" % (names.get(k, k), diff(v)) for k, v in sorted(gate.BY_KEY.items()) if diff(v)]
    out += ["%s: 수동 설정 %s" % (names.get(k, k), v) for k, v in sorted(gate.trading_bridge.load_spec(folder).items()) if v]
    return out


def _current(gate, runs, chase, off):
    """전략마다 화면의 추격금지 설정대로 ON/OFF 재현 중 하나를 고른 결과."""
    if not chase:
        return runs[False]
    on, free = runs[True], runs[False]
    off = off | {k for r in free["recs"].values() for k in r if "_" in k and k.split("_")[0] in off}
    recs = {d: dict(r) for d, r in on["recs"].items()}
    for d, r in recs.items():
        r.update({k: v for k, v in free["recs"].get(d, {}).items() if k in off})
    new = {r["key"]: r for r in free["rows"] if r["key"] in off}
    mix = dict(on, recs=recs, rows=[dict(new.get(r["key"], r)) for r in on["rows"]])
    if off & set(LEGS):
        gate._remix_legs(mix)           # 조합4개는 하위 4개의 설정을 따른다
    return mix


def prepare(gate, res, data, folder, chase_off=(), saved=None, frozen=None, keep=None):
    """리포트 입력을 만든다. res = 화면 결과, data = res["all"]. 매매옵션은 화면 결과에 적용했을 때만 적용.
    runs = 봇 조건의 추격금지 {True, False} 재현, view = data 의 봇 전략을 지금 추격금지 설정 값으로 바꾼 것."""
    runs = {c: replay(gate, res, folder, c) for c in (True, False)}
    off = {k for k in chase_off if not k.startswith("M:")}
    chase = bool(res.get("chase"))
    raw = _current(gate, runs, chase, off)
    if "base" in res:                   # 화면 결과에 매매옵션이 적용돼 있다
        opts = gate.opts_for(raw, saved, frozen)
        runs = {c: gate.apply_opts(r, opts) for c, r in runs.items()}
    now = _current(gate, runs, chase, off)
    rows = data["rows"] + data.get("night_rows", []) + data.get("hidden_rows", [])
    names = {r["key"]: r.get("name") or r["key"] for r in rows + now["rows"]}
    excluded = _excluded(gate, folder, names)
    # M:1 은 화면 설정의 조합4개 로 만든 값이라, 봇에 없는 설정이 있으면 뺀다
    main = [r for r in rows if r["key"].startswith("M:") and not (excluded and r["key"] == "M:1" != keep)]
    recs = {}
    for d in data["market"]:
        got = {k: v for k, v in data["recs"].get(d["date"], {}).items() if k.startswith("M:")}
        got.update(now["recs"].get(d["date"], {}))
        recs[d["date"]] = got
    view = dict(data, recs=recs, rows=now["rows"] + main, night_rows=[], hidden_rows=[], chase=chase)
    keys = {k for r in now["recs"].values() for k in r}
    state = {k: "ON" if chase and k not in off else "OFF" for k in keys}
    legs = {state[k] for k in LEGS if k in state}
    if "s15" in state and legs:
        state["s15"] = legs.pop() if len(legs) == 1 else "하위 혼합"
    return {"view": view, "runs": runs, "raw": raw, "state": state, "excluded": excluded, "options": "base" in res}


def series(src, key, dates, k):
    return [(src["recs"].get(d, {}).get(key) or {}).get("pnl", 0.0) * k for d in dates]


def same(a, b):
    return all(abs(x - y) < 1e-6 for x, y in zip(a, b))


def _mdd(v):
    total = peak = low = 0.0
    for x in v:
        total += x
        peak = max(peak, total)
        low = min(low, total - peak)
    return low


def _mix(a, b):
    return [(x + y) / 2 for x, y in zip(a, b)]


def make(path, info, cond):
    data, runs = info["view"], info["runs"]
    dates = [d["date"] for d in data["market"]]
    n = len(dates)
    if n < 9:
        raise ValueError("거래일이 9일 이상 필요합니다")
    k = 100.0 / data["capital"]             # 원 -> 1회 100만원당 만원
    # 계열 = (전략, 추격금지). 표기는 실제 계산 조건이고 * 는 지금 화면 설정
    S, meta, both, seen = {}, {}, [], set()
    skip = strategy_score.duplicates([r["key"] for r in data["rows"]])
    for r in data["rows"]:
        key, name = r["key"], r.get("name") or r["key"]
        if key in skip or key == "s15m" or "최적" in name:
            continue
        cur = series(data, key, dates, k)
        if key.startswith("M:"):
            variants = [(cur, None)]
        else:
            on, off = series(runs[True], key, dates, k), series(runs[False], key, dates, k)
            if same(on, off):
                variants = [(on, "ON=OFF")]
            else:
                variants = [(on, "ON"), (off, "OFF")]
                if not (same(cur, on) or same(cur, off)):
                    variants.append((cur, "하위 설정"))
            if any(on) or any(off):
                both.append((name, on, off, info["state"].get(key, "-")))
        for v, tag in variants:
            sig = tuple(round(x, 4) for x in v)
            if not any(v) or sig in seen:
                continue
            seen.add(sig)
            label = name if tag is None else "%s(%s)%s" % (name, tag, " *" if same(v, cur) else "")
            if label in S:
                label += " " + key
            S[label], meta[label] = v, (key, tag)
    if len(S) < 2:
        raise ValueError("비교할 전략이 2개 이상 필요합니다")
    clash = lambda x, y: strategy_score.conflict(meta[x][0], meta[y][0])    # 같은 전략·구성 요소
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
        """손익 상위 60개 계열의 2전략 조합 중, 최고 조합 손익의 80% 이상에서 손익/MDD 최대."""
        sub = lambda v: [v[i] for i in idx]
        top = sorted(S, key=lambda m: -sum(sub(S[m])))[:60]
        pairs = [(p, sub(_mix(S[p[0]], S[p[1]]))) for p in itertools.combinations(top, 2) if not clash(*p)]
        if not pairs:
            raise ValueError("함께 운용할 수 있는 전략 조합이 없습니다")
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
    doc.text("A안 구성: %s, %s. %s" % (a, b, cond))
    doc.li("", "이름 뒤 ON/OFF 는 추격금지이며 * 는 지금 화면 설정과 같은 계열입니다. 표시가 없으면 메인·종가 전략이고 화면 설정 값입니다.")
    doc.li("", "진입 필터는 실매매 봇에 있는 2개(개인·지수 동행, 합의 시 지수 역행)만 적용했습니다.")
    doc.li("", "매매옵션은 %s." % ("화면과 같이 적용했습니다. 실제 봇의 채택 옵션 파일과 같은지 확인하십시오" if info["options"] else "적용하지 않았습니다"))
    if info["excluded"]:
        doc.li("", "봇에 없어 제외한 화면 설정: %s. 그래서 화면 손익과 다를 수 있습니다." % " / ".join(info["excluded"]))
    doc.h("2.1 A안에 필요한 추격금지 설정", 2)
    rows = []
    for m in (a, b):
        key, tag = meta[m]
        now = info["state"].get(key, "화면 설정")
        need = "화면 설정" if tag is None else "상관없음" if tag == "ON=OFF" else tag
        rows.append([m, need, now, "변경" if need in ("ON", "OFF") and need != now else "그대로"])
    table(["전략", "필요한 설정", "지금 설정", "할 일"], rows, [46, 18, 18, 18])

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
                                           for c, m in zip("BCD", [m for m in rank if m not in (a, b) and not clash(a, m)])]
    table(head, [row(*c) for c in cands + [("E. %s 단독" % a, S[a]), ("F. %s 단독" % b, S[b])]], width)

    doc.h("5.2 추격금지 ON/OFF 비교 (전략별)", 2)
    table(["전략", "ON 손익", "ON MDD", "OFF 손익", "OFF MDD", "지금 설정"],
          [[name, f(sum(on)), f(_mdd(on)), f(sum(off)), f(_mdd(off)), now]
           for name, on, off, now in sorted(both, key=lambda x: -max(sum(x[1]), sum(x[2])))], [34, 13, 13, 13, 13, 14])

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
