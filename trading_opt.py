# -*- coding: utf-8 -*-
"""매매전략 상세분석 보조: 설명·설정현황·매매옵션 자동최적화·거래현황. 저장된 거래 기록만 써서 다시 계산하지 않는다."""
import itertools
import trading_bridge as tb
import live_rules
from engine import mdd

MDD_RATIO = 1.0          # 최적화 옵션의 선정 구간 MDD 상한 = 기본 옵션 MDD x 이 값

# 매매옵션 후보(각 항목의 첫 값 = 기본, 제한 없음)
GRID = (("상품", ("양방향", "KODEX200만", "인버스만")),
        ("신규진입 시작", (None,)),          # 저장된 거래만으로는 지연 진입 가격을 알 수 없어 최적화에서 제외
        ("신규진입 마감", (None, "13:00", "14:00", "14:30")),
        ("하루 최대 거래", (None, 1)),
        ("일 손실 시 중단", (None, 0.5, 1.0)),          # 기준 금액 대비 %
        ("연속 손실 종료(회)", (None, 2)),
        ("손실 후 재진입금지(분)", (None, 30)))
DEFAULT = tuple(v[0] for _, v in GRID)
CHOICES = (GRID[0][1],                                  # 화면에서 누를 때마다 차례로 바뀌는 값(수동 설정)
           (None, "10:00", "10:30", "11:00"),            # 시작: 그 전에 진입한 거래를 뺀다(지연 진입은 계산하지 않음)
           (None, "11:00", "13:00", "14:00", "14:30"),
           (None, 1),
           (None, 0.5, 1.0, 2.0),
           (None, 2, 3),
           (None, 30, 60))

def _filter(trades, opt, base):
    """하루 거래 [상품, 진입, 청산, 수량, 손익] 중 옵션을 지키는 것만."""
    side, start, end, most, stop, streak, wait = opt
    mins = lambda s: int(s[:2]) * 60 + int(s[3:5])
    out = []
    for t in sorted(trades, key=lambda t: t[1]):
        if side != "양방향" and t[0] != ("L" if side == "KODEX200만" else "I"):
            continue
        if (start and t[1] < start) or (end and t[1] >= end):
            continue
        if most and len(out) >= most:
            break
        if stop and sum(x[4] for x in out if x[2] <= t[1]) <= -base * stop / 100:
            continue
        past = sorted((x for x in out if x[2] <= t[1]), key=lambda x: x[2])
        if streak and any(all(x[4] < 0 for x in past[i:i + streak]) for i in range(len(past) - streak + 1)):
            continue
        if wait and any(x[4] < 0 and x[0] == t[0] and mins(t[1]) - mins(x[2]) < wait for x in past):
            continue
        out.append(t)
    return out

def optimize(result, key, mdd_ratio=MDD_RATIO):
    """앞 2/3 기간에서 MDD 가 상한(기본 MDD x mdd_ratio) 이내인 옵션 중 총손익 최대. 뒤 1/3 은 확인용으로만 쓴다."""
    days = [result["recs"].get(d["date"], {}).get(key, {}).get("tr", []) for d in result["market"]]
    cut = len(days) * 2 // 3
    base = result["capital"]

    def score(opt, part):
        kept = [_filter(day, opt, base) for day in part]
        daily = [sum(t[4] for t in day) for day in kept]
        return sum(daily), sum(map(len, kept)), mdd(daily)

    best = DEFAULT
    top, _, base_mdd = score(DEFAULT, days[:cut])
    for opt in itertools.product(*(v for _, v in GRID)):
        pnl, n, dd = score(opt, days[:cut])
        if pnl > top and n >= 10 and dd >= base_mdd * mdd_ratio:     # 거래 10건 미만 조합은 제외
            best, top = opt, pnl
    a, b = score(DEFAULT, days[:cut]), score(best, days[:cut])
    c, d = score(DEFAULT, days[cut:]), score(best, days[cut:])
    return {"use": best != DEFAULT and d[0] > c[0], "opt": best, "cut": cut, "n": len(days), "train": (a[0], b[0]), "check": (c[0], d[0]),
            "train_mdd": (a[2], b[2]), "check_mdd": (c[2], d[2])}


def option_text(opt):
    return "\n".join("%s: %s" % (name, "실매매 기본" if v is None else ("%.1f%%" % v if name == "일 손실 시 중단" else v))
                     for (name, _), v in zip(GRID, opt))

def view(result, key, name, amount, opt):
    """(engine 형식 결과, 날짜별 거래) - 옵션 적용 후 매매금액(amount 원)으로 환산."""
    base, k = result["capital"], amount / result["capital"]
    recs, trades = {}, []
    for d in result["market"]:
        r = result["recs"].get(d["date"], {}).get(key) or {}
        tr = r.get("tr", [])
        if opt == DEFAULT:
            pnl = r.get("pnl", 0.0)
        else:
            tr = _filter(tr, opt, base)
            pnl = sum(t[4] for t in tr)
        tr = [[t[0], t[1], t[2], t[3], t[4] * k] for t in sorted(tr, key=lambda t: t[1])]
        recs[d["date"]] = {key: {"pnl": pnl * k, "trades": len(tr), "tr": tr}}
        trades.append(tr)
    res = tb.detail_res({"market": result["market"], "capital": amount, "recs": recs}, key, name)
    return res, trades

def month_rows(res, trades, name):
    out = []
    for month in sorted({d[:7] for d in res["dates"]}):
        ts = [t for d, day in zip(res["dates"], trades) if d.startswith(month) for t in day]
        pnl = sum(d["vals"][name] for d in res["daily"] if d["date"].startswith(month))
        out.append((month[2:], len(ts), sum(t[0] == "L" for t in ts), sum(t[0] == "I" for t in ts),
                    "%.0f%%" % (100.0 * sum(t[4] > 0 for t in ts) / len(ts)) if ts else "-", pnl))
    return out

BASIC_DESC = {
    "personal": "개인 순매수 증감 방향을 따라 매매(증가→KODEX200, 감소→인버스).",
    "personal_rev": "개인 순매수 증감의 반대 방향으로 매매.",
    "foreign": "외국인 순매수 증감 방향을 따라 매매.",
    "institution": "기관 순매수 증감 방향을 따라 매매.",
    "consensus": "투표 주체 중 2곳 이상이 같은 방향이면 그 방향으로 매매.",
    "pair": "지정된 두 주체의 방향이 같을 때 매매.",
    "similarity": "지수와 유사도가 가장 높은 주체의 방향을 따라 매매.",
    "idx_momentum": "지수가 장중 저점에서 일정 비율 오르면 인버스 진입, 이후 고점에서 일정 비율 내리면 청산.",
    "s5u": "봇의 S5U 지수 신호에 따라 진입·청산.",
    "s15": "1.개외기/수급·2.개반외기/수급·3.개반/수급·4.지수/1.0% 을 25%씩 합산.",
    "s15a": "당일 가상 수익이 가장 큰 주체(개인·외국인·기관)의 누적 순매수 방향을 따름.",
    "s15b": "개인반대·외국인·기관 중 수익 최고 주체의 30분 증감 방향을 따름.",
    "s15c": "개인 30분 증감의 반대 방향. 손절 있음.",
    "s15d": "09:30 KODEX200 대비 하락하면 인버스, 1.0% 이상 오르면 KODEX200 (30분 간격, 그 사이는 유지).",
    "s15m": "전일 조합4개 가 손실인 날에만 지수/0.2%을 50% 비중으로 매매(가정).",
    "amom_a1": "A2 와 같은 규칙을 30분 간격·상승 1.0%·지수 필터 없이 적용.",
    "amom": "첫 확인 시각 KODEX200 대비 하락하면 인버스, 기준 이상 오르면 KODEX200.",
}

def describe(key):
    m = tb._load()
    return BASIC_DESC.get(key) or m.V_MODE_DESC.get(key) or getattr(m, "STRATEGY_NAME", {}).get(key) or "코드에 설명이 없는 전략입니다."

ITEMS = ("첫 평가", "마지막 평가", "평가 간격(분)", "관찰 창(분)", "확인(분)", "임계값", "하위 전략", "필요 표 수",
         "기준 상승률", "지수 필터", "최소 보유(분)", "손절(bp)", "하루 매수", "당일 손실한도", "청산필터", "비중")
_ALIAS = {"시작": "첫 평가", "간격(분)": "평가 간격(분)", "손실한도": "당일 손실한도"}
_LEG = {"M:B-1": "s15a", "M:B-2": "s15b", "M:B-3": "s15c", "M:B": "s15"}
_OFF = ("없음", "끔", "0")

def settings(key):
    k = _LEG.get(key, key)
    if k.startswith("M:"):
        return live_rules.text(key)
    return _code(k) + "\n" + live_rules.text(k)

def setting_items(key):
    """(모든 설정항목 [(이름, 적용값 또는 None)], 항목이 아닌 안내 줄)"""
    found, notes = {}, []
    for line in settings(key).replace(" · 비중 ", "\n비중: ").split("\n"):
        name, sep, value = line.partition(": ")
        name = _ALIAS.get(name, name)
        if sep and name in ITEMS:
            if value not in _OFF:
                found[name] = value
        elif "별도 설정값" not in line:
            notes.append(line)
    return [(n, found.get(n)) for n in ITEMS], notes

def option_items(opt):
    return [(name, None if v is None or v == "양방향" else ("%.1f%%" % v if name == "일 손실 시 중단" else str(v)))
            for (name, _), v in zip(GRID, opt)]

def _code(key):
    """코드 기본값(대시보드 설정은 읽지 않는다)."""
    m = tb._load()
    if key in getattr(m, "V_VARIANTS", {}):
        v = m.V_VARIANTS[key]
        names = (("interval", "평가 간격(분)"), ("first_eval", "첫 평가"), ("last_eval", "마지막 평가"), ("window", "관찰 창(분)"),
                 ("threshold", "임계값"), ("subs", "하위 전략"), ("min_agree", "필요 표 수"), ("confirm", "확인(분)"))
        rows = []
        for k, label in names:
            if k in v:
                x = v[k]
                if k == "subs":
                    x = ", ".join(s if isinstance(s, str) else str(s[0]) for s in x)
                rows.append("%s: %s" % (label, x))
        hold = v.get("min_hold_min", v.get("hold_min"))
        if hold is not None:
            rows.append("최소 보유(분): %s" % hold)
        if v.get("loss_on") and v.get("loss_limit_pct"):
            rows.append("당일 손실한도: %s%%" % v["loss_limit_pct"])
        if v.get("ramp_on"):
            rows.append("비중: " + " → ".join("%s %.0f%%" % (t[:5], w * 100) for t, w in v["ramp"]))
        return "\n".join(rows)
    if key in ("s15", "s15a", "s15b", "s15c", "s15d"):
        hm = lambda t: "%02d:%02d" % divmod(540 + t, 60)
        rows = ["첫 평가: " + hm(m.S15.EVAL_FIRST), "마지막 평가: " + hm(m.S15.EVAL_LAST), "평가 간격(분): %d" % m.S15.EVAL_STEP]
        if key == "s15":
            return "\n".join(rows + ["하위 전략: 1.개외기/수급, 2.개반외기/수급, 3.개반/수급, 4.지수/1.0%", "비중: 레그당 1/4"])
        spec = m.S15.LEG_SPECS[key]
        if key in ("s15b", "s15c"):
            rows.append("관찰 창(분): 30")
        if key == "s15d":
            rows += ["기준 상승률: %s%%" % m.AM.A1_PARAMS["k"], "지수 필터: %s" % ("켬" if m.AM.A1_PARAMS["idx_filter"] else "끔")]
        return "\n".join(rows + ["최소 보유(분): %s" % spec["min_hold"], "손절(bp): %s" % (spec["loss_bp"] or "없음")])
    if key in ("amom", "amom_a1"):
        p = m.AMOM_PARAMS_DEFAULT if key == "amom" else m.AM.A1_PARAMS
        return "시작: %s\n간격(분): %s\n기준 상승률: %s%%\n지수 필터: %s" % (p["t0"], p["interval"], p["k"], "켬" if p["idx_filter"] else "끔")
    return "별도 설정값 표시 없음(코드 기본 규칙)"
