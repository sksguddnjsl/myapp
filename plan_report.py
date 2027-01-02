# -*- coding: utf-8 -*-
"""전략 상세분석 리포트(docx). 금액 단위 만원(1회 100만원)."""
import bisect
import datetime
import itertools
import random
import traceback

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
            start, end = res.get("range") or (None, None)
            run = tb.run_all(res["path"], delay=res["delay"], slip=res["slip"], cache_dir=folder, chase=chase,
                             start=start, end=end)
            shown = res.get("all", res).get("market")
            if shown:                        # 화면에서 잘라 본 날짜만 남긴다
                dates = {d["date"] for d in shown}
                run = dict(run, market=[d for d in run["market"] if d["date"] in dates],
                           recs={d: r for d, r in run["recs"].items() if d in dates})
            return run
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
        raw = gate.with_hold(raw)       # 리포트의 옵션 판정도 적용값과 같은 기록으로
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
    return {"view": view, "runs": runs, "raw": raw, "state": state, "excluded": excluded, "options": "base" in res,
            "ctx": (gate, res, folder)}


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


def inverse_hold(info, dates):
    """인버스 매일 09:30 매수 -> 마감. 전략과 같은 지연·슬리피지·수수료(마감가는 불리 체결 없음). 만원/100만원."""
    gate, res, _ = info["ctx"]
    m = gate.trading_bridge._load()
    px, out = info["runs"][True]["px"], []
    for d in dates:
        tss, _k, inv, _i, close = px[d]
        j = bisect.bisect_right(tss, 34200 + m._open_shift_sec(d) + res["delay"] * 60) - 1
        buy, sell = inv[j] if j >= 0 else None, close.get("I") or inv[-1]
        if not buy or not sell:
            out.append(0.0)
            continue
        cost = (buy + res["slip"] * m._xf_etf_tick(buy)) * (1 + m.TRADE_FEE_RATE)
        out.append((sell * (1 - m.TRADE_FEE_RATE) / cost - 1) * 100)
    return out


def hit_rates(info, dates):
    """개인 30분 증감의 반대 신호(09:30~14:30)의 60분 뒤 지수 적중 -> 날짜별 [bool]."""
    gate, res, folder = info["ctx"]
    tb = gate.trading_bridge
    m, data, px, out = tb._load(), tb.load_data(res["path"], None, folder), info["runs"][True]["px"], []
    for d in dates:
        pts = [p for p in data.get(d, []) if p.get("prsn") is not None]
        t1 = [m._secs(p["t"]) for p in pts]
        tss, idx = px[d][0], px[d][3]

        def last(ts, vals, sec):
            j = bisect.bisect_right(ts, sec) - 1
            return vals[j] if j >= 0 else None
        prsn, hits, shift = [p["prsn"] for p in pts], [], m._open_shift_sec(d)
        for s in range(34200 + shift, 52200 + shift + 1, 1800):
            a, b = last(t1, prsn, s - 1800), last(t1, prsn, s)
            at = s + res["delay"] * 60
            x, y = last(tss, idx, at), last(tss, idx, min(at + 3600, 55800))
            if a is None or b is None or a == b or not x or not y or x == y:
                continue
            hits.append((b < a) == (y > x))
        out.append(hits)
    return out


def _guard(v):
    """장 마감에 가상 낙폭을 보고 다음 날 적용: -3만 절반, -4만 중단."""
    out, total, peak, w = [], 0.0, 0.0, 1.0
    for x in v:
        out.append(x * w)
        total += x
        peak = max(peak, total)
        w = 0.0 if w == 0 or total - peak <= -4 else 0.5 if total - peak <= -3 else 1.0
    return out


def _drop_best(v, count=2):
    """수익이 가장 큰 날 count 개를 뺀 일손익(0 처리)과 뺀 날 위치."""
    top = [i for i in sorted(range(len(v)), key=lambda i: -v[i])[:count] if v[i] > 0]
    return [0.0 if i in top else x for i, x in enumerate(v)], sorted(top)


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
    row = lambda name, v: [name, f(sum(v)), f(_mdd(v)), f(sum(v[i] for i in last))] + [f(sum(v[i] for i in t)) for t in thirds] + [f(sum(_drop_best(v)[0]))]
    head = ["구성", "손익", "MDD", label, "전반", "중반", "후반", "2일제외"]
    width = [30, 10, 10, 10, 10, 10, 10, 10]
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

    gate, res, folder = info["ctx"]

    def trades(m):                      # 계열의 날짜별 [(방향, 손익 원)]
        key, tag = meta[m]
        src = data if tag in (None, "하위 설정") else runs[tag != "OFF"]
        c = 1e6 / data["capital"]
        return [[(t[0], t[4] * c) for t in (src["recs"].get(d, {}).get(key) or {}).get("tr", [])] for d in dates]
    T = {m: trades(m) for m in (a, b)}
    inv_share = {}
    for m, days_ in T.items():
        got = [t for day in days_ for t in day]
        inv_share[m] = "%.0f%%" % (100.0 * sum(t[0] == "I" for t in got) / len(got)) if got else "-"
    try:
        inv = inverse_hold(info, dates)
    except Exception:
        traceback.print_exc()
        inv = None
    try:
        hits = hit_rates(info, dates)
    except Exception:
        traceback.print_exc()
        hits = None
    rate = lambda xs: "%.1f%%" % (100.0 * sum(xs) / len(xs)) if xs else "-"

    doc = Doc()
    table = lambda h, r, w: doc.table(h, r, w)
    doc.text("전략 상세분석 리포트", 32, None, 80, True)
    doc.note("작성 %s · %s · 단위 만원(1회 100만원)" % (datetime.date.today(), cond))

    doc.h("1. 결론")
    doc.text("권장 후보는 A안입니다. %s 50만원과 %s 50만원을 함께 운용합니다. 판단 단계는 가상·소액 검증이며 증액은 보류합니다." % (a, b))
    table(head, [row("A안", A), row(a + " 단독", S[a]), row(b + " 단독", S[b])]
          + ([row("인버스 매일 09:30→마감", inv)] if inv else []), width)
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

    doc.h("2.2 A안 선정 기준과 방향 쏠림", 2)
    doc.text("손익 상위 60개 계열의 2전략 조합(같은 구성 요소 제외) 중, 최고 조합 손익의 80% 이상에서 손익÷MDD(MDD 하한 0.5만)가 가장 큰 조합입니다.")
    table(["전략", "인버스 진입 비중", "손익", "MDD"], [[m, inv_share[m], f(sum(S[m])), f(_mdd(S[m]))] for m in (a, b)], [46, 22, 16, 16])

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
    table(head + ["손익÷MDD"], [row(*c) + [f(sum(c[1]) / max(-_mdd(c[1]), .5))]
                               for c in cands + [("E. %s 단독" % a, S[a]), ("F. %s 단독" % b, S[b])]], width + [11])

    doc.h("5.2 추격금지 ON/OFF 비교 (전략별)", 2)
    table(["전략", "ON 손익", "ON MDD", "OFF 손익", "OFF MDD", "지금 설정"],
          [[name, f(sum(on)), f(_mdd(on)), f(sum(off)), f(_mdd(off)), now]
           for name, on, off, now in sorted(both, key=lambda x: -max(sum(x[1]), sum(x[2])))], [34, 13, 13, 13, 13, 14])

    old = [i for i in range(n) if i not in last]
    doc.h("6. %s 성과 원인 분석" % label)
    doc.h("6.1 A안 거래 지표", 2)
    rows = []
    for m in (a, b):
        for name, idx in (("이전", old), (label, last)):
            got = [t[1] for i in idx for t in T[m][i]]
            won_, lost = [x for x in got if x > 0], [x for x in got if x <= 0]
            avg = lambda xs: format(int(round(sum(xs) / len(xs))), ",") if xs else "-"
            rows.append([m, name, len(got), rate([x > 0 for x in got]), avg(won_), avg(lost), avg(got)])
    table(["전략", "구간", "거래", "승률", "이익 평균(원)", "손실 평균(원)", "거래당(원)"], rows, [30, 10, 8, 11, 14, 14, 13])
    doc.h("6.2 개인 반대 신호의 60분 적중률", 2)
    if hits:
        table(["구간", "신호 수", "적중률"], [[name, sum(len(hits[i]) for i in idx), rate([h for i in idx for h in hits[i]])]
                                      for name, idx in (("이전", old), (label, last))], [40, 30, 30])
        doc.note("거래와 무관하게 09:30~14:30의 30분 간격 신호를 지연을 반영해 검사했습니다.")
    else:
        doc.text("적중률 계산에 필요한 자료가 없습니다.")

    doc.h("7. 강건성 점검")
    doc.h("7.1 신뢰구간 (5일 블록 부트스트랩)", 2)
    rows = []
    for name, v in [("A안", A), (a, S[a]), (b, S[b])] + ([("인버스 매일 보유", inv), ("A안 − 인버스 보유", [x - y for x, y in zip(A, inv)])] if inv else []):
        s = boot_sum(v, 2000)
        rows.append([name, f(sum(v)), f(pct(s, .025)), f(pct(s, .975))])
    table(["구성", "손익", "하위 2.5%", "상위 97.5%"], rows, [40, 20, 20, 20])
    cut = 2 * n // 3
    p, q = choose(range(cut))
    later = _mix(S[p], S[q])[cut:]
    doc.h("7.2 표본 밖 확인 (앞 %d일 선택 → 뒤 %d일)" % (cut, n - cut), 2)
    doc.text("앞 구간에서 고른 구성은 %s + %s 이며, 뒤 구간 손익 %s만 / MDD %s만입니다." % (p, q, f(sum(later)), f(_mdd(later))))

    doc.h("7.3 최고수익일 2일 제외", 2)
    rows = []
    for name, v in [("A안", A), (a, S[a]), (b, S[b])] + ([("인버스 매일 보유", inv)] if inv else []):
        rest, top = _drop_best(v)
        cut_ = sum(v) - sum(rest)
        rows.append([name, f(sum(v)), f(sum(rest)), "%.0f%%" % (100 * cut_ / sum(v)) if sum(v) > 0 else "-",
                     f(_mdd(rest)), ", ".join("%s (%s)" % (dates[i][5:], f(v[i])) for i in top) or "-"])
    table(["구성", "전체 손익", "2일 제외", "2일 비중", "제외 후 MDD", "제외한 날(손익)"], rows, [28, 11, 11, 10, 12, 28])
    doc.note("구성마다 자기 손익이 가장 큰 2일을 0으로 두고 계산했습니다. 표의 '2일제외' 열도 같은 기준입니다.")

    doc.h("8. 매매옵션과 진입필터")
    import solo_report                  # solo_report 가 이 모듈을 불러오므로 여기서 불러온다
    for m in (a, b):
        key, tag = meta[m]
        doc.h("8.%d %s" % (1 if m == a else 2, m), 2)
        judged = filters = None
        # 옵션·필터 비교는 A안에 쓴 추격금지 설정 기준
        use = tag if tag in ("ON", "OFF") else info["state"].get(key)
        if not key.startswith("M:"):
            try:
                src = replay(gate, res, folder, use == "ON") if use in ("ON", "OFF") else info["raw"]
                judged = gate.judge(gate.with_hold(src) if info["options"] else src, key)
            except Exception:
                traceback.print_exc()
            try:
                filters = solo_report.filter_rows(gate, res, dict(info, state=dict(info["state"], **{key: use})), key, dates, folder)
            except Exception:
                traceback.print_exc()
        if judged and judged["rows"]:
            table(["옵션 하나씩", "전반 차이", "중반 차이", "후반 차이", "판정"], [
                ["%s=%s" % (r["name"], r["value"])] + [f((x - y) * k) for x, y in zip(r["on"], r["off"])]
                + ["채택" if r.get("used") else "통과" if r["ok"] else "제외"] for r in judged["rows"]], [40, 15, 15, 15, 15])
        else:
            doc.text("옵션 판정 자료가 없습니다.")
        if filters:
            table(["필터 하나씩 전환", "손익", "MDD", "거래", "승률"], [
                [t, f(sum(x) / 1e4), f(_mdd(x) / 1e4), len(ts), rate([z[2] > 0 for z in ts])] for t, x, ts in filters], [40, 15, 15, 15, 15])
            doc.note("추격금지 %s 기준이며 매매옵션 적용 전 값입니다." % use)
        else:
            doc.text("필터 비교 자료가 없습니다.")

    doc.h("9. 손실 관리")
    doc.h("9.1 운용기준 과거자료 백테스트", 2)
    table(head, [row(name, v) for name, v in (("A안, 규칙 없음", A), ("A안, -3만 절반/-4만 중단", _guard(A)),
                                             (a + " 단독", S[a]), (a + " 단독, 낙폭 기준", _guard(S[a])))], width)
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

    doc.h("10. 실행 계획")
    total = peak = 0.0
    for x in A:
        total += x
        peak = max(peak, total)
    rows = [["고점 대비 낙폭(A안)", f(total - peak), "-3만 절반, -4만 중단"]]
    if hits:
        rows.append(["60분 적중률(최근 20일)", rate([h for day in hits[-20:] for h in day]), "55% 미만 증액 보류, 50% 미만 가상 운용"])
    rows += [["%s 20일 손익" % m, f(sum(S[m][-20:])), "0 이하면 비중 축소 검토"] for m in (a, b)]
    table(["점검 항목", "현재", "조치 기준"], rows, [40, 18, 42])
    doc.li("", "시작 전에 추격금지, 진입 필터, 실시간 투자자 수급의 시각·값이 백테스트와 같은지 확인합니다.")
    doc.li("", "20거래일 가상·소액 검증 동안 설정을 바꾸지 않고 신호 일치, 체결 지연, 슬리피지를 기록합니다.")

    doc.h("11. 한계")
    try:
        move = data["market"][-1]["close"] / data["market"][0]["prev_close"] - 1
        doc.li("", "기간 중 지수는 %+.1f%% 움직였습니다. 다른 장세의 성과는 알 수 없습니다." % (move * 100))
    except (KeyError, ZeroDivisionError):
        pass
    doc.li("", "%d거래일 자료이며, A안은 같은 자료를 보고 고른 사후 값입니다." % n)
    doc.li("", "세금, 호가 잔량, 주문 실패, 장중 낙폭은 반영하지 않았습니다.")
    doc.li("", "과거 자료 분석이며 투자 자문이 아닙니다.")

    doc.h("부록. 전체 %d개 계열" % len(S))
    table(head, [row("%d. %s" % (i + 1, m), S[m]) for i, m in enumerate(rank)], width)
    doc.save(path)
