# -*- coding: utf-8 -*-
"""전략 1개의 종합레포트(docx). 금액 원, 1회 100만원."""
import bisect
import datetime
import random

import core
import ranking as strategy_score
from reports import Doc, load_series, pct, line_chart, column_chart
from plan_report import BOT_FILTERS, _drop_best, _mdd, _mix, replay, same, series


def _now_dd(v):
    """현재 낙폭(누적 고점 대비, 0 이하)."""
    total = peak = 0.0
    for x in v:
        total += x
        peak = max(peak, total)
    return total - peak


def _ex2(x):
    """그 구간에서 수익이 가장 큰 2일을 뺀 합계."""
    return sum(_drop_best(x)[0])


def _official_opens(path):
    """'일별종가' 시트의 공식 지수 시가 {날짜: 값}. 읽을 수 없으면(폴더 자료 등) {}."""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            it = wb[core.CLOSE_SHEET].iter_rows(values_only=True)
            pos = {h: i for i, h in enumerate(next(it)) if h}
            got = ((core._to_date(r[pos["날짜"]]), core._num(r[pos["open_idx"]])) for r in it)
            return {d: x for d, x in got if d and x}
        finally:
            wb.close()
    except Exception:
        return {}


def _open_close(info, market):
    """-> (날짜별 지수 시가→마감 등락, 기준 이름). 공식 시가가 없는 날이 있으면 첫 표본을 쓰고 이름에 밝힌다."""
    px = info["runs"][True].get("px") or {}
    opens = _official_opens(info["ctx"][1].get("path"))
    out, sample = [], 0
    for d in market:
        start = opens.get(d["date"])
        if not start:
            start = next((x for x in (px.get(d["date"]) or (0, 0, 0, []))[3] if x), None)
            sample += 1
        out.append(d["close"] / start - 1 if start else None)
    return out, "시가→마감" if not sample else "첫 표본 포함→마감"


def _ref_amounts(info, dates):
    """날짜별 1회 투입 기준액(원) = KODEX200 3주, 09:50 가격. 자료가 없으면 None."""
    m = info["ctx"][0].trading_bridge._load()
    px = info["runs"][True].get("px") or {}
    out = []
    for d in dates:
        got = px.get(d)
        price = None
        if got:
            j = bisect.bisect_right(got[0], 35400 + m._open_shift_sec(d)) - 1
            price = got[1][max(j, 0)]
        out.append(3.0 * price if price else None)
    return out


def _small(diff, base):
    """하루 평균 변화가 500원 또는 이전 값의 10% 안쪽이면 차이가 거의 없는 것으로 본다."""
    return abs(diff) < max(500.0, 0.1 * abs(base))


def _factors(old_ts, new_ts, old_days, new_days):
    """하루 평균 손익 변화를 거래 수·승률·이긴 크기·진 크기 기여로 나눈다(합 = 거래 손익의 변화)."""
    def stat(ts, days):
        win = [t[2] for t in ts if t[2] > 0]
        loss = [t[2] for t in ts if t[2] <= 0]
        return (len(ts) / days, len(win) / len(ts) if ts else 0.0,
                sum(win) / len(win) if win else 0.0, sum(loss) / len(loss) if loss else 0.0)
    f0, w0, g0, l0 = stat(old_ts, old_days)
    f1, w1, g1, l1 = stat(new_ts, new_days)
    return [("거래 수", (f1 - f0) * (w0 * g0 + (1 - w0) * l0)), ("승률", f1 * (w1 - w0) * (g0 - l0)),
            ("이긴 거래 크기", f1 * w1 * (g1 - g0)), ("진 거래 크기", f1 * (1 - w1) * (l1 - l0))]


def _perm_p(v, idx, count=5000):
    """idx 날의 평균과 나머지 평균의 차이가 날짜를 섞어도 나올 비율(양쪽)."""
    m, n, total = len(idx), len(v), sum(v)
    gap = lambda s: abs(s / m - (total - s) / (n - m))
    seen = gap(sum(v[i] for i in idx))
    rnd = random.Random(2)
    return sum(gap(sum(rnd.sample(v, m))) >= seen - 1e-9 for _ in range(count)) / count


def make(path, info, cond, key, judged=None, filters=None, doc=None, errors=None):
    data, runs = info["view"], info["runs"]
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
    label = "%d월" % int(month[5:7])
    period_note = None
    if len(now) < 10 and len(now) < n:          # 월초: 며칠만으로 원인을 따지지 않는다
        period_note = "%s 자료가 %d일뿐이라 최근 %d거래일을 분석 구간으로 씁니다." % (label, len(now), min(20, n))
        now = list(range(max(0, n - 20), n))
        label = "최근 %d일" % len(now)
    old = [i for i in range(n) if i not in now]
    won = lambda x: format(int(round(x)), ",")
    avg = lambda idx: sum(v[i] for i in idx) / len(idx) if idx else 0.0
    tr = lambda idx: [t for i in idx for t in trades[i]]
    rate = lambda ts: "%.0f%%" % (100.0 * sum(t[2] > 0 for t in ts) / len(ts)) if ts else "-"
    mean = lambda xs: won(sum(xs) / len(xs)) if xs else "-"
    flat_change = bool(old) and _small(avg(now) - avg(old), avg(old))
    chg = "현황" if not old or flat_change else "성과" if avg(now) >= avg(old) else "부진"
    before = "이전 기간 자료는 없습니다" if not old else "이전 기간은 %s원입니다" % won(avg(old))

    # 함께 운용할 전략: 50:50 손익/MDD 최대
    score = lambda x: sum(x) / max(-_mdd(x), 5000.0)
    def best(idx):          # 후보 선별·점수 모두 idx 구간 값만 쓴다(뒤 구간을 미리 보지 않게)
        others = [m for m in S if m != key and sum(S[m][i] for i in idx) > 0 and not strategy_score.conflict(key, m)]
        return max(others, key=lambda m: score([(v[i] + S[m][i]) / 2 for i in idx]), default=None)
    def label_of(m):        # 계열 키 -> 이름(지금 추격금지 설정)
        return names.get(m, m) + ("(추격금지 %s)" % info["state"][m] if m in info["state"] else "")
    mate = best(range(n))
    recent = tr(range(max(0, n - 20), n))
    win20 = 100.0 * sum(t[2] > 0 for t in recent) / len(recent) if recent else None
    verdict = ("거래 없음: 판단 보류" if win20 is None else "증액 검토 가능" if win20 >= 55 else
               "현재 금액 유지, 증액 보류" if win20 >= 50 else "가상 운용으로 전환 검토")
    holds = []                  # 승률이 좋아도 증액을 막는 조건
    if _mdd(v) and _now_dd(v) / _mdd(v) >= 0.5:
        holds.append("현재 낙폭이 과거 최대의 %.0f%%" % (100.0 * _now_dd(v) / _mdd(v)))
    if _ex2(v[-20:]) <= 0:
        holds.append("최근 20일 2일 제외 손익 %s원" % won(_ex2(v[-20:])))
    if verdict == "증액 검토 가능" and holds:
        verdict = "현재 금액 유지, 증액 보류(%s)" % ", ".join(holds)

    on, off = series(runs[True], key, dates, k), series(runs[False], key, dates, k)
    pairs = [("ON=OFF", on)] if same(on, off) else [("ON", on), ("OFF", off)]
    pairs = [(t, x) for t, x in pairs if any(x)]
    chase_rows = [[t + (" *" if same(x, v) else ""), won(sum(x)), won(_mdd(x)), won(sum(x[i] for i in now)),
                   won(_ex2(x)), won(_ex2([x[i] for i in now]))]
                  for t, x in pairs]
    chase_head = ["추격금지", "손익", "MDD", label, "2일 제외", label + " 2일 제외"]
    warn = None             # 지금 설정보다 손익·MDD 가 모두 나은 쪽이 있으면 알린다
    for t, x in pairs:
        if not same(x, v) and sum(x) > sum(v) and _mdd(x) >= _mdd(v):
            warn = ("주의: 추격금지 %s 설정이 지금 설정보다 손익(%s원 > %s원)과 MDD(%s원 / %s원)가 모두 낫습니다. "
                    "실매매 설정을 확인하십시오(사후 비교 값)." % (t, won(sum(x)), won(sum(v)), won(_mdd(x)), won(_mdd(v))))
    cut = 2 * n // 3
    early = best(range(cut))

    doc = doc or Doc()
    def table(h, r):
        first = 30 if len(h) <= 5 else 16
        doc.table(h, r, [first] + [(100.0 - first) / (len(h) - 1)] * (len(h) - 1))
    def graph(xml, caption):
        doc.para(doc.drawing(xml, 5900000, 2500000))
        doc.note("그림. " + caption)

    doc.text("%s 종합레포트" % name, 32, None, 80, True)
    refs = _ref_amounts(info, dates)
    flat = v                                            # 손익은 이미 날마다 100만원 정액 기준
    real = [v[i] * (r or 0) / 1e6 for i, r in enumerate(refs)]      # 실제 3주를 샀다면
    sizes = [r for r in refs if r]
    doc.note("%s · %s · 1회 평균 100만원%s" % (datetime.date.today(), cond,
             "(실제 3주 %s~%s원)" % (won(min(sizes)), won(max(sizes))) if sizes else ""))

    doc.h("1. 요약")
    if period_note:
        doc.note(period_note)
    doc.text("전체 손익 %s원, MDD %s원입니다. %s 하루 평균은 %s원, %s." % (
        won(sum(v)), won(_mdd(v)), label, won(avg(now)), before), bold=True)
    rest, top = _drop_best(v)
    rows = []
    for title, idx in (("전체", range(n)),) + ((("이전 기간", old),) if old else ()) + ((label, now),):
        part = [v[i] for i in idx]
        left, cut_days = _drop_best(part)
        total = sum(part)
        rows.append([title, won(total), won(sum(left)),
                     "%.0f%%" % (100.0 * (total - sum(left)) / total) if total > 0 else "-",
                     won(_mdd(part)), won(_mdd(left)),
                     ", ".join("%s(%s)" % (dates[idx[j]][5:], won(part[j])) for j in cut_days) or "-"])
    doc.text("최고수익일 2일을 제외한 손익은 %s원입니다." % won(sum(rest)), bold=True)
    table(["구간", "손익", "2일 제외", "2일 비중", "MDD", "2일 제외 MDD", "제외한 날(손익)"], rows)
    doc.note("구간마다 그 구간의 수익 상위 2일을 0원으로 바꾼 값입니다.")
    dd = _now_dd(v)
    doc.text("현재 낙폭은 %s원입니다(과거 MDD 의 %.0f%%)." % (won(dd), 100.0 * dd / _mdd(v) if _mdd(v) else 0))
    table(["권장", "내용"], [["함께 운용", "%s 50만원 + %s 50만원" % (label_of(key), label_of(mate)) if mate else "해당 없음"],
                           ["현재 판정", "최근 20일 거래 승률 %s: %s" % ("-" if win20 is None else "%.1f%%" % win20, verdict)],
                           ["조합 확인", "표본 밖 선택과 일치" if mate and early == mate else
                            "표본 밖 선택과 다름: 참고용" if mate and early else "표본 밖 확인 불가"]])
    if len(chase_rows) > 1:
        table(chase_head, chase_rows)
        doc.note("* 지금 화면 설정")
    if warn:
        doc.text(warn, bold=True)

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
        rows.append([m or "합계", len(idx), won(sum(v[i] for i in idx)), won(_ex2([v[i] for i in idx])), won(avg(idx)), len(ts), rate(ts),
                     "%d / %d" % (sum(v[i] > 0 for i in idx), sum(v[i] < 0 for i in idx))])
    table(["월", "일수", "손익", "2일 제외", "하루 평균", "거래", "승률", "흑자/적자일"], rows)

    doc.h("3.1 정액 100만원과 실제 3주 비교", 2)
    rows = []
    for m in sorted({d[:7] for d in dates}) + [None]:
        idx = [i for i, d in enumerate(dates) if m is None or d.startswith(m)]
        amounts = [refs[i] for i in idx if refs[i]]
        rows.append([m or "합계", won(sum(amounts) / len(amounts)) if amounts else "-", won(sum(v[i] for i in idx)),
                     won(sum(real[i] for i in idx)), won(sum(v[i] for i in idx) / len(idx))])
    table(["월", "평균 3주 금액", "정액 손익", "실제 3주 손익", "정액 하루 평균"], rows)
    doc.note("정액 손익은 화면과 같은 기준입니다. 실제 3주 손익은 지수가 높던 때의 비중이 큽니다.")

    total = lambda x: [round(sum(x[:i + 1]) / 1e4, 2) for i in range(len(x))]
    days = [d[5:] for d in dates]
    lines = [(name, total(v), "1F4E79"), ("2일 제외", total(rest), "808080")]
    if mate:
        lines.append(("50:50", total(_mix(v, S[mate])), "C00000"))
    graph(line_chart(days, lines, "만원"), "누적손익")
    months = sorted({d[:7] for d in dates})
    graph(column_chart(months, [("하루 평균", [round(avg([i for i, d in enumerate(dates) if d.startswith(m)]) / 1e4, 3)
                                          for m in months], "1F4E79")], "만원"), "월별 하루 평균 손익")

    doc.h("4. %s %s 원인 분석" % (label, chg))
    if old and now:
        diff = avg(now) - avg(old)
        parts = _factors(tr(old), tr(now), len(old), len(now))
        rest = diff - sum(x for _, x in parts)
        if abs(rest) >= 50:
            parts.append(("거래 기록 외", rest))
        main = (max if diff >= 0 else min)(parts, key=lambda p: p[1])
        prob = _perm_p(v, now)
        if flat_change:
            doc.text("결론: 하루 평균 %s원 → %s원(%s원)으로 차이가 거의 없습니다. 아래 요인은 서로 상쇄된 값입니다." % (
                won(avg(old)), won(avg(now)), won(diff)), bold=True)
        else:
            doc.text("결론: 하루 평균 %s원 → %s원(%s원). 가장 큰 요인은 %s(%s원)입니다. %s(p=%.2f, 날짜 %d일)." % (
                won(avg(old)), won(avg(now)), won(diff), main[0], won(main[1]),
                "우연으로도 생길 수 있는 차이입니다" if prob >= 0.1 else "우연만으로 보기 어려운 차이입니다", prob, len(now)), bold=True)
        table(["요인", "하루 평균 변화 기여"], [[t, won(x)] for t, x in parts])
        doc.note("손익 변화가 생긴 자리를 나눈 값입니다. 장세·신호 등 이유를 증명하지는 않습니다.")
    doc.h("4.1 어디서 달라졌나", 2)
    rows = []
    flat_avg = lambda i: won(sum(flat[j] for j in i) / len(i)) if i else "-"
    for title, fn in (("하루 평균(정액 환산)", flat_avg),
                      ("하루 거래 수", lambda i: "%.2f" % (len(tr(i)) / len(i)) if i else "-"),
                      ("승률", lambda i: rate(tr(i))),
                      ("이긴 거래 평균", lambda i: mean([t[2] for t in tr(i) if t[2] > 0])),
                      ("진 거래 평균", lambda i: mean([t[2] for t in tr(i) if t[2] <= 0])),
                      ("KODEX200 거래당", lambda i: mean([t[2] for t in tr(i) if t[0] == "L"])),
                      ("인버스 거래당", lambda i: mean([t[2] for t in tr(i) if t[0] == "I"]))):
        rows.append([title, fn(old), fn(now)])
    table(["거래 지표", "이전", label], rows)
    doc.h("4.2 장세", 2)
    day = [d["chg"] for d in data["market"]]
    intra, intra_name = _open_close(info, data["market"])
    rows = []
    for base, chgs in (("전일 대비", day), (intra_name, intra)):
        for t, f in (("상승일", True), ("하락일", False)):
            pick = lambda idx: [i for i in idx if chgs[i] is not None and (chgs[i] > 0) is f]
            rows.append(["%s %s (일수 %d/%d)" % (base, t, len(pick(old)), len(pick(now))),
                         mean([v[i] for i in pick(old)]), mean([v[i] for i in pick(now)])])
    table(["하루 평균 손익", "이전", label], rows)
    doc.h("4.3 %s 손실 상위일" % label, 2)
    move = lambda x: "-" if x is None else "%+.2f%%" % (x * 100)
    table(["날짜", "손익", "전일 대비", intra_name, "거래"], [
        [dates[i], won(v[i]), move(day[i]), move(intra[i]), len(trades[i])]
        for i in sorted(now, key=lambda i: v[i])[:5] if v[i] < 0])
    shifted = [d[5:] for d in dates if d in core.SHIFT_NO_CLOSE]
    if shifted:
        doc.note("개장 순연일(%s)과 다음 거래일의 전일 대비는 자료의 마지막 값 기준이라 공식값과 다를 수 있습니다." % ", ".join(shifted))

    doc.h("5. 권장 매매 분석")
    doc.h("5.1 추격금지 비교", 2)
    if chase_rows:
        table(chase_head, chase_rows)
        doc.note("* 지금 화면 설정. 실매매 봇에 있는 진입 필터만 적용한 값입니다.")
        if warn:
            doc.text(warn)
    else:
        doc.text("이 전략은 추격금지 ON/OFF 비교 자료가 없습니다.")
    if info["excluded"]:
        doc.text("봇에 없어 제외한 화면 설정: %s" % " / ".join(info["excluded"]))
    doc.h("5.2 옵션 하나씩", 2)
    errors = errors or {}
    if judged and judged["rows"]:
        moved = [r for r in judged["rows"] if any(abs(a - b) * k >= 0.5 for a, b in zip(r["on"], r["off"]))]
        idle = ["%s=%s" % (r["name"], r["value"]) for r in judged["rows"] if r not in moved]
        if moved:
            table(["옵션", "전반 차이", "중반 차이", "후반 차이", "판정"], [
                ["%s=%s" % (r["name"], r["value"])] + [won((a - b) * k) for a, b in zip(r["on"], r["off"])] +
                ["채택" if r.get("used") else "통과" if r["ok"] else "제외"] for r in moved])
        if idle:
            doc.note("손익이 달라지지 않아 생략: " + ", ".join(idle))
    else:
        doc.text("옵션 판정 계산에 실패했습니다: %s" % errors["judged"] if errors.get("judged") else "옵션 판정 자료가 없습니다.")
    doc.h("5.3 진입 필터", 2)
    if filters:
        table(["필터 (하나씩 전환)", "손익", "2일 제외", "MDD", "거래", "승률"], [
            [t, won(sum(x)), won(_ex2(x)), won(_mdd(x)), len(ts), rate(ts)] for t, x, ts in filters])
        doc.note("첫 줄은 봇 필터와 지금 추격금지 설정이고, 나머지는 필터 하나만 바꾼 결과입니다. 옵션 적용 전 값입니다.")
    else:
        doc.text("필터 비교 계산에 실패했습니다: %s" % errors["filters"] if errors.get("filters")
                 else "이 전략은 필터 비교 자료가 없습니다.")
    if mate:
        pair = _mix(v, S[mate])
        doc.h("5.4 포트폴리오", 2)
        table(["구성", "손익", "2일 제외", "MDD"], [[t, won(sum(x)), won(_ex2(x)), won(_mdd(x))] for t, x in
                                      ((name + " 단독", v), (label_of(mate) + " 단독", S[mate]), ("50:50", pair))])
        p = early
        doc.h("5.5 표본 밖 확인", 2)
        if p is None:
            doc.text("앞 %d일에서 손익이 플러스인 상대가 없어 확인하지 않았습니다." % cut)
        else:
            later = _mix(v[cut:], S[p][cut:])
            doc.text("앞 %d일에서 고른 상대는 %s 입니다. 뒤 %d일 50:50 손익 %s원(2일 제외 %s원), MDD %s원이며 "
                     "단독은 %s원(2일 제외 %s원)입니다." % (cut, label_of(p), n - cut, won(sum(later)), won(_ex2(later)),
                                                     won(_mdd(later)), won(sum(v[cut:])), won(_ex2(v[cut:]))))
            doc.text("위 권장 상대와 같습니다." if p == mate else
                     "위 권장 상대(%s)와 다릅니다. 조합 선택이 기간에 따라 바뀌므로 확정값으로 보지 마십시오." % label_of(mate))
    doc.h("5.6 최종 권장", 2)
    doc.text("%s. 설정 변경은 가상 운용으로 먼저 확인하십시오." % verdict)

    doc.h("6. 운용과 리스크")
    doc.h("6.1 적중률 판정", 2)
    table(["최근 20일 거래 승률", "조치"], [["55% 이상", "증액 검토"], ["50~55%", "유지, 증액 보류"], ["50% 미만", "가상 운용"],
                                     ["낙폭이 과거 최대의 50% 이상", "증액 보류"], ["최근 20일 2일 제외 손익 0 이하", "증액 보류"]])
    doc.note("낙폭·2일 제외 조건은 운영 기준이며 백테스트한 규칙이 아닙니다.")
    wins = []
    for i in range(min(19, n - 1), n):
        ts = tr(range(max(0, i - 19), i + 1))
        if ts:                  # 거래가 없는 구간은 승률 0% 가 아니라 빼고 그린다
            wins.append((dates[i][5:], round(100.0 * sum(t[2] > 0 for t in ts) / len(ts), 1)))
    if wins:
        step = max(1, len(wins) // 8)
        graph(line_chart([d if i % step == 0 else " " for i, (d, _) in enumerate(wins)], [("20일 승률", [w for _, w in wins], "1F4E79"),
                                               ("50% 기준", [50] * len(wins), "C00000")], "%"), "최근 20일 거래 승률")
    doc.h("6.2 손실 한도 (%d거래일 모의)" % n, 2)
    mu, mdd = sum(v) / n, _mdd(v)
    rows = []
    for title, keep in (("과거 유지", 1.0), ("우위 절반", 0.5), ("우위 없음", 0.0)):
        if keep < 1 and mu <= 0:
            continue
        pool = [x - (1 - keep) * mu for x in v]
        rnd = random.Random(1)
        sims = [[rnd.choice(pool) for _ in range(n)] for _ in range(5000)]     # 과거 MDD 와 같은 길이
        ends, lows = sorted(map(sum, sims)), sorted(map(_mdd, sims))
        up_rate = sum(e > 0 for e in ends) / 50
        rows.append([title, "99.9% 이상" if up_rate > 99.9 else "%.1f%%" % up_rate, won(pct(ends, .5)),
                     won(pct(ends, .05)), won(pct(lows, .05)), "%.0f%%" % (sum(x < mdd for x in lows) / 50)])
    table(["우위 가정", "흑자 확률", "손익 중앙값", "손익 하위 5%", "낙폭 하위 5%", "과거 MDD 초과"], rows)
    doc.note("우위 절반·없음은 일손익 평균만 낮춘 가정입니다. 연속 손실의 상관은 반영하지 않았습니다.")
    doc.h("6.3 실행 점검", 2)
    doc.li("", "실매매의 추격금지, 진입 필터, 최소 보유·손절이 백테스트 조건과 같은지 확인하십시오.")

    doc.h("7. 방법과 한계")
    doc.li("", "%d거래일 자료입니다. 함께 운용할 전략은 같은 자료로 고른 사후 값입니다." % n)
    doc.li("", "세금, 호가 잔량, 주문 실패는 반영하지 않았습니다. 투자 자문이 아닙니다.")
    doc.save(path)


def filter_rows(gate, res, info, key, dates, folder):
    """봇 조건에서 진입 필터를 하나씩 바꿔 다시 재현 -> [(이름, 일손익, 거래)]. 옵션 적용 전 값."""
    state = info["state"].get(key)
    if state not in ("ON", "OFF"):          # 메인 전략, 하위 설정이 섞인 조합4개
        return None
    labels = ("봇 조건",) + tuple(gate.FILTER_LABELS)
    out = []
    for i, label in enumerate(labels):
        flags = list(BOT_FILTERS)
        if i:
            flags[i - 1] = not flags[i - 1]
            label += " 적용" if flags[i - 1] else " 해제"
            if i > 2:
                label += " (봇에 없음)"
        run = replay(gate, res, folder, state == "ON", tuple(flags))
        got = [run["recs"].get(d, {}).get(key) for d in dates]
        if not any(got):
            return None
        c = 1e6 / run["capital"]
        out.append((label, [(r or {}).get("pnl", 0.0) * c for r in got],
                    [(t[0], t[1], t[4] * c) for r in got if r for t in r.get("tr", [])]))
    return out
