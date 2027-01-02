# -*- coding: utf-8 -*-
"""상세분석·옵션 판정·장중 전략 통합. 통합: trading_opt.py + option_gate.py + unified.py"""
import itertools
import json
import os
import trading_bridge as tb
import trading_bridge as live_rules
from core import mdd
import threading
import traceback
import core
import ranking as strategy_score
import trading_bridge


# ======================================================================
# 원본: trading_opt.py
# 매매전략 상세분석 보조: 설명·설정현황·매매옵션 자동최적화·거래현황. 저장된 거래 기록만 써서 다시 계산하지 않는다.
# ======================================================================
MDD_RATIO = 1.0          # 최적화 옵션의 선정 구간 MDD 상한 = 기본 옵션 MDD x 이 값

# 매매옵션 후보(각 항목의 첫 값 = 기본, 제한 없음)
GRID = (("상품", ("양방향", "KODEX200만", "인버스만")),
        ("신규진입 시작", (None,)),          # 저장된 거래만으로는 지연 진입 가격을 알 수 없어 최적화에서 제외
        ("신규진입 마감", (None, "13:00", "14:00", "14:30")),
        ("하루 최대 거래", (None, 1)),
        ("일 손실 시 중단", (None, 0.5, 1.0)),          # 기준 금액 대비 %
        ("연속 손실 종료(회)", (None, 2)),
        ("손실 후 재진입금지(분)", (None,)))     # 봇은 대기 뒤 늦게 진입하는데 재현은 거래를 버려 검증 불가
DEFAULT = tuple(v[0] for _, v in GRID)
CHOICES = (GRID[0][1],                                  # 화면에서 누를 때마다 차례로 바뀌는 값(수동 설정)
           (None, "10:00", "10:30", "11:00"),            # 시작: 그 전에 진입한 거래를 뺀다(지연 진입은 계산하지 않음)
           (None, "11:00", "13:00", "14:00", "14:30"),
           (None, 1),
           (None, 0.5, 1.0, 2.0),
           (None, 2, 3),
           (None, 30, 60))

def _filter(trades, opt, base, cost=None):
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
        past = sorted((x for x in out if x[2] <= t[1]), key=lambda x: x[2])
        if stop and past:      # 봇과 같이: 청산 끝난 거래 원가의 최댓값 기준(원가 기록이 없으면 전체 금액)
            trips = {}
            for x in past:
                trips[x[0], x[1]] = trips.get((x[0], x[1]), 0.0) + (cost or {}).get("%s|%s|%s" % tuple(x[:3]), base)
            if sum(x[4] for x in past) <= -max(trips.values()) * stop / 100:
                continue
        if streak and any(all(x[4] < 0 for x in past[i:i + streak]) for i in range(len(past) - streak + 1)):
            continue
        if wait and any(x[4] < 0 and x[0] == t[0] and mins(t[1]) - mins(x[2]) < wait for x in past):
            continue
        out.append(t)
    return out

LEGS = ("s15a", "s15b", "s15c", "s15d")

def countable(recs, key):
    """거래 횟수·손익 누적에 따르는 옵션(최대 거래, 손실 중단, 연속 손실, 재진입금지)을 계산할 수 있는지.
    SW 계열은 여러 레그를 합친 기록뿐이라 불가, 조합4개는 하위 4개 기록이 있을 때만 가능."""
    if key.startswith("sw"):
        return False
    return key != "s15" or all(k in r for r in recs.values() if key in r for k in LEGS)

def filter_day(day, key, opt, base):
    """하루치 기록 {전략키: 기록}에서 옵션을 적용한 거래. 조합4개는 레그별로 적용한 뒤 1/4 씩 합친다."""
    if opt == DEFAULT:
        return day.get(key, {}).get("tr", [])
    if "raw" in day.get(key, {}):                # 옵션으로 막힌 신호는 매수 횟수에 넣지 않는다
        return tb._limit(key, _filter(day[key]["raw"], opt, base, day[key].get("cost")))
    if key == "s15" and all(k in day for k in LEGS):
        return [[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for k in LEGS for t in _filter(day[k]["tr"], opt, base, day[k].get("cost"))]
    if key == "s15" or key.startswith("sw"):          # 합친 기록: 거래 하나씩 판단하는 옵션(상품·시간)만
        opt = opt[:3] + DEFAULT[3:]
    return _filter(day.get(key, {}).get("tr", []), opt, base, day.get(key, {}).get("cost"))

def optimize(result, key, mdd_ratio=MDD_RATIO):
    """앞 2/3 기간에서 MDD 가 상한(기본 MDD x mdd_ratio) 이내인 옵션 중 총손익 최대. 뒤 1/3 은 확인용으로만 쓴다."""
    days = [result["recs"].get(d["date"], {}) for d in result["market"]]
    cut = len(days) * 2 // 3
    base = result["capital"]

    def score(opt, part):
        kept = [filter_day(day, key, opt, base) for day in part]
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
    """(core 형식 결과, 날짜별 거래) - 옵션 적용 후 매매금액(amount 원)으로 환산."""
    base, k = result["capital"], amount / result["capital"]
    recs, trades = {}, []
    for d in result["market"]:
        r = result["recs"].get(d["date"], {}).get(key) or {}
        tr = r.get("tr", [])
        if opt == DEFAULT:
            pnl = r.get("pnl", 0.0)
        else:
            tr = filter_day(result["recs"].get(d["date"], {}), key, opt, base)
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


# ======================================================================
# 원본: option_gate.py
# 전략별 옵션 판정: 전반·중반(앞 2/3)으로 고르고 후반(뒤 1/3)으로 한 번 확인한다. 세 구간 모두 적용이 흑자이고 미적용보다 커야 채택.
# ======================================================================
PERIODS = ("전반", "중반", "후반")
MIN_DAYS = 9          # 구간당 최소 3일
MIN_TRADES = 5        # 옵션 적용 후 구간마다 남아야 하는 거래 수(거래를 없애 이기는 것 방지)
MIN_GAIN = 0.001      # 구간마다 필요한 개선폭(투자금 대비)
MIN_NEW = 10          # 고정한 채택값을 다시 확인하는 데 필요한 새 거래일
EPS = 0.5             # 원
START = 1             # '신규진입 시작'은 늦게 들어갔을 때의 가격 기록이 없어 판정 제외
GATE_CHASE = "추격금지"
NO_EFFECT = "영향 없음"
WAIT = 6               # '재진입금지'는 봇과 같게 재현되지 않아 판정 제외
PER_TRADE = 3         # GRID 의 앞 3개(상품·시작·마감)는 거래 하나씩 판단한다


def thirds(values):
    n = len(values)
    return [sum(values[n * i // 3:n * (i + 1) // 3]) for i in range(3)]


def improves(on, off):
    """세 구간 모두 적용이 나은지. on/off = 같은 날짜 순서의 일손익. 추격금지(손실 방지 장치)는 이 조건만 본다."""
    return len(on) >= MIN_DAYS and all(a - b > EPS for a, b in zip(thirds(on), thirds(off)))


def enough(counts, parts=3):
    return min(thirds(counts)[:parts]) >= MIN_TRADES


def passes(on, off, gap=EPS):
    """매매옵션 채택: 세 구간 모두 개선되고 적용 손익도 흑자."""
    return (improves(on, off) and all(a > EPS for a in thirds(on))
            and all(a - b >= gap for a, b in zip(thirds(on), thirds(off))))


def selects(on, off, gap=EPS):
    """후보 선정: 앞 2/3(전반·중반)만 본다."""
    return len(on) >= MIN_DAYS and all(a - b >= gap and a > EPS for a, b in zip(thirds(on)[:2], thirds(off)[:2]))


def same(on, off):
    """모든 날의 손익이 같다 = 옵션이 아무 영향도 없었다."""
    return all(abs(a - b) <= EPS for a, b in zip(on, off))


def _trades(data, key):
    return [(data["recs"].get(d["date"], {}).get(key) or {}).get("tr", []) for d in data["market"]]


def _base(data, key):
    return [(data["recs"].get(d["date"], {}).get(key) or {}).get("pnl", 0.0) for d in data["market"]]


def _run(data, key, opt):
    """(일손익, 날짜별 거래 수). 미적용(DEFAULT)은 기록된 손익 그대로."""
    if opt == DEFAULT:
        return _base(data, key), list(map(len, _trades(data, key)))
    kept = [filter_day(data["recs"].get(d["date"], {}), key, opt, data["capital"]) for d in data["market"]]
    return [sum(x[4] for x in t) for t in kept], list(map(len, kept))


def _row(name, value, on, off, ok, note=""):
    return {"name": name, "value": value, "on": thirds(on), "off": thirds(off), "ok": ok, "note": note}


def judge(data, key):
    """한 전략의 옵션을 하나씩 판정하고, 통과한 것만 겹쳐서 채택 조합을 만든다."""
    off, _ = _run(data, key, DEFAULT)
    rows, passed = [], []
    can_count = countable(data["recs"], key)
    gap = data["capital"] * MIN_GAIN
    for i, (name, _) in enumerate(GRID):
        if i in (START, WAIT):
            continue
        for v in CHOICES[i]:
            if v == DEFAULT[i]:
                continue
            if i >= PER_TRADE and not can_count:
                rows.append(_row(name, v, off, off, False, "합산 기록이라 판정 불가"))
                continue
            on, n = _run(data, key, DEFAULT[:i] + (v,) + DEFAULT[i + 1:])
            ok = enough(n) and passes(on, off, gap)
            note = ("구간 거래 %d건 미만" % MIN_TRADES if not enough(n) else NO_EFFECT if same(on, off)
                    else "적용해도 적자 구간 있음" if min(thirds(on)) <= EPS
                    else "" if ok else "개선폭 부족")
            rows.append(_row(name, v, on, off, ok, note))
            if enough(n, 2) and selects(on, off, gap):
                passed.append((sum(thirds(on)[:2]) - sum(thirds(off)[:2]), i, v))
    opt, now = DEFAULT, off
    for _, i, v in sorted(passed, key=lambda x: -x[0]):
        if opt[i] != DEFAULT[i]:
            continue
        cand = opt[:i] + (v,) + opt[i + 1:]
        on, n = _run(data, key, cand)
        if enough(n, 2) and selects(on, off, gap) and sum(thirds(on)[:2]) > sum(thirds(now)[:2]):
            opt, now = cand, on
    if opt != DEFAULT and not (enough(_run(data, key, opt)[1]) and passes(now, off, gap)):      # 후반 확인 실패: 다른 후보로 다시 고르지 않는다
        opt, now = DEFAULT, off
    for r in rows:          # used = 채택 조합에 실제로 들어간 항목
        r["used"] = any(r["name"] == n and r["value"] == opt[i] for i, (n, _) in enumerate(GRID))
    return {"opt": opt, "rows": rows, "on": thirds(now), "off": thirds(off)}


def resolve(data, key, saved=None, frozen=None):
    """(옵션, 출처). 저장값도 기준을 통과해야 적용.
    frozen = {키: [옵션, 채택 때 마지막 날짜]}. 한 번 채택하면 다시 고르지 않고, 이후 새 날짜로만 확인한다."""
    if key in data.get("hold", {}):      # 최소보유를 바꾼 기록에는 고정값을 쓰지도 남기지도 않는다
        frozen = None
    pre = ""
    if saved is not None:
        saved = tuple(saved)
    if saved is not None and (saved[START] is not None or saved[WAIT] is not None):     # 봇과 같게 검증 불가
        saved, pre = None, "저장값 제외(진입 시작·재진입금지는 검증 불가)·"
    if saved is not None:
        if saved == DEFAULT:
            return saved, "저장"
        on, n = _run(data, key, saved)
        if enough(n) and passes(on, _run(data, key, DEFAULT)[0], data["capital"] * MIN_GAIN):
            return saved, "저장"
        pre = "저장값 탈락·"
    if frozen is not None and key in frozen and frozen[key][0][WAIT] is not None:
        del frozen[key]          # 종전에 고정한 재진입금지 채택은 버리고 다시 판정
    if frozen is not None and key in frozen:
        opt, since = tuple(frozen[key][0]), frozen[key][1]
        on, n = _run(data, key, opt)          # 고정값도 지금 자료에서 기준을 통과해야 적용
        if opt != DEFAULT and not (enough(n) and passes(on, _run(data, key, DEFAULT)[0], data["capital"] * MIN_GAIN)):
            return DEFAULT, pre + "고정값 기준 미달(%s 채택)" % since
        new = [d for d in data["market"] if d["date"] > since]
        if len(new) >= MIN_NEW:
            part = dict(data, market=new)
            if sum(_run(part, key, opt)[0]) < sum(_run(part, key, DEFAULT)[0]):
                return DEFAULT, pre + "고정값 새 기간 탈락(%s 채택)" % since
        return opt, pre + "고정 %s" % since
    opt = judge(data, key)["opt"]
    if frozen is not None and opt != DEFAULT:
        frozen[key] = [list(opt), data["market"][-1]["date"]]
    return opt, pre + "채택"


def chase(on_data, off_data, key):
    """추격금지 적용/미적용 판정. 한쪽 재현 기록이 없으면 None."""
    for d in (on_data, off_data):
        if d is None or not any((d["recs"].get(x["date"], {}).get(key)) for x in d["market"]):
            return None
    k = on_data["capital"] / off_data["capital"]
    on, off = _base(on_data, key), [v * k for v in _base(dict(off_data, market=on_data["market"]), key)]
    n = list(map(len, _trades(on_data, key)))
    ok = enough(n) and passes(on, off, on_data["capital"] * MIN_GAIN)
    note = NO_EFFECT if same(on, off) else "" if enough(n) else "구간 거래 %d건 미만" % MIN_TRADES
    return _row(GATE_CHASE, "적용", on, off, ok, note)


# ---- 최소보유 최적화 (조합4개의 4개 전략) ----
def hold_judge(data, leg):
    """전반·중반으로 후보를 고르고 후반까지 통과해야 채택(매매옵션과 같은 기준).
    반환 (채택 분 또는 None=기본, [(분, 구간 손익, 판정)])."""
    from strategies import HOLD_CHOICES, LEG_SPECS
    off, gap = _base(data, leg), data["capital"] * MIN_GAIN
    rows, best, top = [], None, None
    for h in HOLD_CHOICES:
        if h == LEG_SPECS[leg]["min_hold"]:
            continue
        key = "%s_h%d" % (leg, h)
        if not any(key in data["recs"].get(d["date"], {}) for d in data["market"]):
            continue
        on, n = _base(data, key), list(map(len, _trades(data, key)))
        rows.append((h, thirds(on), enough(n) and passes(on, off, gap)))
        score = sum(thirds(on)[:2])
        if enough(n, 2) and selects(on, off, gap) and (top is None or score > top):
            best, top = h, score
    if best is not None and not next(ok for h, _, ok in rows if h == best):
        best = None                          # 후반 확인 실패: 다른 후보로 다시 고르지 않는다
    return best, rows


def with_hold(run):
    """채택된 최소보유의 기록으로 바꾼 사본. 이미 바꾼 결과는 그대로 둔다."""
    if "hold" in run:
        return run
    picks = {k: h for k in LEGS for h in [hold_judge(run, k)[0]] if h is not None}
    if not picks:
        return dict(run, hold={})
    recs = {}
    for d, day in run["recs"].items():
        new = dict(day)
        for leg, h in picks.items():
            if leg in day and "%s_h%d" % (leg, h) in day:
                new[leg] = day["%s_h%d" % (leg, h)]
        if "s15" in new and all(k in new for k in LEGS):
            tr = [[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for k in LEGS for t in new[k].get("tr", [])]
            new["s15"] = dict(tb._rec(tr, new["s15"]), turn=sum(new[k].get("turn", 0.0) for k in LEGS) / 4)
        recs[d] = new
    return _rows_from(dict(run, recs=recs, hold=picks), set(picks) | {"s15"})


def _rows_from(run, changed):
    """changed 전략의 순위표 행을 기록에서 다시 계산한다."""
    recs = run["recs"]

    def row(r):
        if r["key"] not in changed:
            return dict(r)
        got = [(m["up"], recs[m["date"]][r["key"]]) for m in run["market"] if r["key"] in recs.get(m["date"], {})]
        w = sum(x.get("wins", 0) for _, x in got)
        n = w + sum(x.get("losses", 0) for _, x in got)
        return dict(r, pnl=sum(x.get("pnl", 0.0) for _, x in got), trades=sum(x.get("trades", 0) for _, x in got),
                    win=100.0 * w / n if n else None, up=sum(x.get("pnl", 0.0) for u, x in got if u),
                    down=sum(x.get("pnl", 0.0) for u, x in got if not u))

    out = dict(run)
    for part in ("rows", "night_rows", "hidden_rows"):
        if part in run:
            out[part] = [row(r) for r in run[part]]
    return out


# ---- 앱·checks.py·봇 공통 채택 ----
ADOPTED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "adopted_options.json")


def bot_key(key):
    return "similarity_top" if key == "similarity" else key


def tradable(key):
    """봇이 주문하는 전략만 옵션 대상. 조합4개 합산(s15)은 레그별로 판정한다."""
    return key != "s15" and bot_key(key) in tb._load().ALL_LEDGER_KEYS


def opts_for(run, saved=None, frozen=None):
    """{재현키: 적용 옵션}."""
    run = with_hold(run)                 # 다른 옵션은 채택한 최소보유 위에서 판정한다
    keys = sorted({k for r in run["recs"].values() for k in r})
    # 최소보유를 바꾼 전략의 채택은 고정값에 남기지 않는다(봇 파일은 기본 보유 기록으로 판정)
    return {k: resolve(run, k, (saved or {}).get(k), None if k in run["hold"] else frozen)[0] for k in keys if tradable(k)}


def apply_opts(run, opts):
    """최소보유 채택값과 옵션을 적용한 사본(원본 유지). 조합4개는 레그에서 다시 만든다."""
    run = with_hold(run)
    opts = {k: o for k, o in opts.items() if o != DEFAULT}
    if not opts:
        return dict(run)
    recs, changed = {}, set(opts)
    if changed & set(LEGS):
        changed.add("s15")
    for d, day in run["recs"].items():
        new = dict(day)
        for k, o in opts.items():
            if k not in day:
                continue
            old = day[k]
            kept = filter_day(day, k, o, run["capital"])
            q = sum(t[3] for t in old.get("tr", []))
            new[k] = tb._rec(kept, old)
            new[k].pop("raw", None)
            if "turn" in old:
                new[k]["turn"] = old["turn"] * (sum(t[3] for t in kept) / q if q else 0.0)
        if "s15" in new and "s15" in changed and all(k in new for k in LEGS):
            tr = [[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for k in LEGS for t in new[k].get("tr", [])]
            new["s15"] = dict(tb._rec(tr, new["s15"]), turn=sum(new[k].get("turn", 0.0) for k in LEGS) / 4)
        recs[d] = new
    return _rows_from(dict(run, recs=recs), changed)


def _read_adopted(path):
    """없으면 {}, 읽을 수 없으면 None."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _write_adopted(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def load_adopted(path=None):
    return _read_adopted(path or ADOPTED_FILE) or {}


def update_adopted(path=None, **fields):
    """저장 옵션(saved)·고정값(frozen)·수동 추격금지(chase_manual)를 파일에도 반영. 봇 적용값은 다음 판정 때 바뀐다."""
    path = path or ADOPTED_FILE
    old = _read_adopted(path)
    if old and os.path.exists(path):
        _write_adopted(path, dict(old, **fields))


def export_adopted(on, off, saved=None, frozen=None, manual=None, path=None, force=False):
    """봇이 읽는 채택 파일 저장(추격금지 ON/OFF 재현, 지연 1분·1틱 기준). 반환 (저장 여부, 안내, 내용).
    saved·frozen·manual 이 None 이면 기존 파일 값을 잇는다. force=True 면 더 짧거나 오래된 자료도 저장."""
    path = path or ADOPTED_FILE
    if not (core.FILTER_FLOW_SAME and core.FILTER_CONS_IDX):
        return False, "화면 필터가 봇 기본값과 달라 저장하지 않았습니다", None
    if len(off["market"]) < MIN_DAYS:
        return False, "거래일 %d일 미만이라 저장하지 않았습니다" % MIN_DAYS, None
    old = _read_adopted(path)
    if old is None:
        return False, "기존 파일이 손상돼 덮어쓰지 않았습니다. 확인 후 삭제하세요(손상 중에는 봇이 신규 진입을 막습니다)", None
    start, asof, count = off["market"][0]["date"], off["market"][-1]["date"], len(off["market"])
    if not force:
        if old.get("asof", "") > asof:
            return False, "기존 파일(%s)이 더 최신이라 유지했습니다" % old["asof"], old
        if count < old.get("days", 0) or start > old.get("start", "9999"):
            return False, ("자료가 기존보다 짧아 유지했습니다(%s부터 %d일 < %s부터 %d일)"
                           % (start, count, old.get("start"), old.get("days", 0))), old
    saved = dict(old.get("saved", {}) if saved is None else saved)
    manual = dict(old.get("chase_manual", {}) if manual is None else manual)
    frozen = dict(old.get("frozen", {})) if frozen is None else frozen
    picked, chased, seen = {}, [], set()
    for key in sorted({k for r in off["recs"].values() for k in r}):
        if not tradable(key):
            continue
        seen.add(bot_key(key))
        c = chase(on, off, key)
        use = manual.get(key, bool(c and c["ok"]))
        opt = resolve(on if use else off, key, saved.get(key), frozen)[0]
        if use:
            chased.append(bot_key(key))
        if opt != DEFAULT:
            picked[bot_key(key)] = list(opt)
    # 이번 재현에서 빠진 전략(오류·자료 부족)은 기존 제한을 지우지 않는다
    for k, v in old.get("strategies", {}).items():
        v = list(v[:WAIT]) + [None]
        if k not in seen and v != list(DEFAULT):
            picked[k] = v
    chased += [k for k in old.get("chase", []) if k not in seen]
    data = {"asof": asof, "start": start, "days": count, "strategies": picked, "chase": chased, "amom_chase": "amom" in chased,
            "frozen": frozen, "saved": {k: list(v) for k, v in saved.items()}, "chase_manual": manual}
    if old and old != data:
        with open(path + ".bak", "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False, indent=1)
    _write_adopted(path, data)
    return True, "옵션 %d개 · 추격금지 %d개 (%s 기준)" % (len(picked), len(chased), asof), data


def opt_label(opt):
    out = ["%s=%s" % (n, v) for (n, _), v, d in zip(GRID, opt, DEFAULT) if v != d]
    return ", ".join(out) or "없음"


def sheets(on_data, off_data, amount):
    """[(시트 이름, 탭 구분 글)]: 채택설정, 옵션판정(전 전략 × 전 옵션 × 3구간)."""
    data = on_data or off_data
    names = {}
    for d in (on_data, off_data):
        for r in (d["rows"] + d.get("night_rows", []) + d.get("hidden_rows", [])) if d else []:
            names.setdefault(r["key"], r["name"])
    pick = ["=== 전략별 채택 설정 (매매옵션: 전반·중반으로 선정, 후반 확인, 세 구간 흑자 / 추격금지: 같은 기준) · 현재 자료 재판정이라 고정 적용값과 다를 수 있음 ===",
            "\t".join(["전략", GATE_CHASE, "채택 옵션"] + ["%s %s" % (p, s) for p in PERIODS for s in ("미적용", "적용")])]
    full = ["=== 옵션별 판정 (%s원 기준) ===" % format(amount, ","),
            "\t".join(["전략", "추격금지 조건", "옵션", "값"] + ["%s %s" % (p, s) for p in PERIODS for s in ("미적용", "적용", "차이")] + ["판정", "비고"])]
    num = lambda x: format(round(x), ",")
    from strategies import LEG_SPECS
    hold = ["=== 최소보유 판정 (%s원 기준, 조합4개의 4개 전략) · 채택값은 매매옵션 ON 일 때 적용 ===" % format(amount, ","),
            "\t".join(["전략", "추격금지", "최소보유(분)"] + list(PERIODS) + ["판정"])]
    for state, d in (("ON", on_data), ("OFF", off_data)):
        for leg in LEGS if d else ():
            best, got = hold_judge(d, leg)
            base = LEG_SPECS[leg]["min_hold"]
            for h, part, ok in [(base, thirds(_base(d, leg)), False)] + got:
                mark = ("채택" if h == best or (best is None and h == base) else
                        "기본" if h == base else "통과" if ok else "제외")
                hold.append("\t".join([names.get(leg, leg), state, str(h)] + [num(v * amount / d["capital"]) for v in part] + [mark]))

    def add(name, state, r, k):
        cells = [num(x * k) for a, b in zip(r["off"], r["on"]) for x in (a, b, b - a)]
        full.append("\t".join([name, state, r["name"], str(r["value"])] + cells + ["채택" if r.get("used", r["ok"]) else "통과" if r["ok"] else "제외", r["note"]]))

    for key, name in names.items():
        if key.startswith("M:"):
            pick.append("\t".join([name, "판정 불가", "판정 불가(거래 기록 없음)"]))
            continue
        c = chase(on_data, off_data, key)
        src, state = (on_data, "적용") if c and c["ok"] else (off_data, "미적용")
        if c and c["note"] == NO_EFFECT:
            src, state = on_data, NO_EFFECT
        if c:
            add(name, "비교", c, amount / on_data["capital"])
        else:
            src = data
            state = "판정 불가"
        if not any(_trades(src, key)):
            pick.append("\t".join([name, state, "판정 불가(거래 기록 없음)"]))
            continue
        j = judge(with_hold(src), key)
        k = amount / src["capital"]
        for r in j["rows"]:
            add(name, state, r, k)
        pick.append("\t".join([name, state, opt_label(j["opt"])] + [num(x * k) for a, b in zip(j["off"], j["on"]) for x in (a, b)]))
    return [("채택설정", "\n".join(pick)), ("옵션판정", "\n".join(full)), ("최소보유", "\n".join(hold))]


# ======================================================================
# 원본: unified.py
# 메인화면 장중 전략을 실매매(봇) 재현값으로 통합한다. core.run_backtest(override=...) 입력을 만든다.
# ======================================================================
LOCK = threading.Lock()          # trading_bridge.run_all 은 봇 모듈 값을 바꾸므로 한 번에 하나만
BOT = {"B": "s15", "B-1": "s15a", "B-2": "s15b", "B-3": "s15c", "B-4": "s15d", "A1": "amom_a1", "A2": "amom", "pce": "pce"}
UNIFIED_CHASE = ("2", "1+2")             # 추격금지를 켠 재현이 필요한 전략
W = 0.5                          # 전일 조합4개 손실일의 지수/0.2% 비중


FILTER_NAMES = ("FILTER_FLOW_SAME", "FILTER_CONS_IDX", "FILTER_CH", "FILTER_DIR", "FILTER_VOTE", "FILTER_BB")
BY_KEY = {}                      # {봇 전략키: 필터 6개 (bool)}. 없는 전략은 core 의 공통값을 따른다
LEGS = ("s15a", "s15b", "s15c", "s15d")


def common_filters():
    return tuple(bool(getattr(core, n)) for n in FILTER_NAMES)


def filters_of(key):
    return BY_KEY.get(key) or common_filters()


def _set_filters(flags):
    for n, v in zip(FILTER_NAMES, flags):
        setattr(core, n, v)


def _remix_legs(res):
    """조합4개 = 하위 4개 기록의 합(1/4씩)."""
    for r in res["recs"].values():
        legs = [r.get(k) for k in LEGS]
        if "s15" not in r or None in legs:
            continue
        tr = [[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for x in legs for t in x.get("tr", [])]
        r["s15"] = dict(tb._rec(tr, r["s15"]), turn=sum(x.get("turn", 0.0) for x in legs) / 4)
    got = [(d["up"], res["recs"].get(d["date"], {}).get("s15")) for d in res.get("market", [])]
    got = [(u, x) for u, x in got if x]
    tq = sum(t[3] for _, x in got for t in x.get("tr", []) if t[4])
    wq = sum(x.get("wq", 0) for _, x in got)
    for row in res.get("rows", []):
        if row["key"] == "s15":
            row.update(pnl=sum(x["pnl"] for _, x in got), trades=sum(x.get("trades", 0) for _, x in got),
                       win=100.0 * wq / tq if tq else None,
                       up=sum(x["pnl"] for u, x in got if u), down=sum(x["pnl"] for u, x in got if not u))


def run_all(*a, **k):
    """공통 필터로 재현한 뒤, 따로 설정한 전략만 그 설정으로 재현한 값으로 바꾼다."""
    with LOCK:
        res = trading_bridge.run_all(*a, **k)
        common, groups = common_filters(), {}
        for key, flags in list(BY_KEY.items()):
            if flags != common:
                groups.setdefault(flags, set()).add(key)
        for flags, keys in groups.items():
            try:
                _set_filters(flags)
                other = trading_bridge.run_all(*a, **k)
            finally:
                _set_filters(common)
            errors = other.get("errors") or {}
            failed = {x: errors[x] for x in keys if x in errors}
            if "s15/amom" in errors:
                failed.update({x: errors["s15/amom"] for x in keys & set(LEGS)})
            if failed:              # 공통 필터 값이 대신 남지 않게 빼고 오류로 알린다
                if failed.keys() & set(LEGS):
                    failed["s15"] = next(failed[x] for x in LEGS if x in failed)
                gone = lambda x: x in failed or ("_h" in x and x.split("_h")[0] in failed) or (
                    x.startswith("f_") and x[2:] in failed)
                res["recs"] = {d: {x: v for x, v in r.items() if not gone(x)} for d, r in res["recs"].items()}
                for part in ("rows", "night_rows"):
                    if part in res:
                        res[part] = [r for r in res[part] if r["key"] not in failed]
                res["errors"] = dict(res.get("errors") or {}, **failed)
            for d, recs in res["recs"].items():
                recs.update({x: v for x, v in other["recs"].get(d, {}).items()
                             if x in keys or ("_h" in x and x.split("_h")[0] in keys)})
            for part in ("rows", "night_rows"):
                if part in res:
                    new = {r["key"]: r for r in other.get(part, []) if r["key"] in keys and r["key"] not in errors}
                    res[part] = [new.get(r["key"], r) for r in res[part]]
        if any(keys & set(LEGS) for keys in groups.values()):
            _remix_legs(res)
        return res


FILTER_LABELS = ("개인·지수 동행", "합의 시 지수 역행", "채널 방향", "방향 일치", "다수결 65%", "볼린저 방향")


def pick_filters(path, delay, slip, chase, cache_dir=None, progress=None, start=None, end=None, skip=()):
    """전략마다 필터 6개를 하나씩 뒤집어 재현하고, 기준(전반·중반 선정, 후반 확인, 세 구간 흑자)을 통과한
    것 중 개선이 가장 큰 하나를 고른다. 반환 ({전략키: 필터 6개}, [(전략 이름, 필터, 적용 여부)]). 설정은 바꾸지 않는다."""
    say = progress or (lambda s: None)
    with LOCK:
        keep = common_filters()

        def run(label, flags):
            _set_filters(flags)
            try:
                return trading_bridge.run_all(path, progress=lambda m: say("%s · %s" % (label, m)), delay=delay,
                                              slip=slip, cache_dir=cache_dir, chase=chase,
                                              start=start or None, end=end or None)
            finally:
                _set_filters(keep)

        base = run("최적화 1/7 기준", keep)
        if len(base["market"]) < MIN_DAYS:
            raise ValueError("거래일이 %d일 이상 있어야 최적화할 수 있습니다" % MIN_DAYS)
        names = {r["key"]: r["name"] for r in base["rows"]}
        keys = [k for k in names if tradable(k) and k not in skip]
        gap = base["capital"] * MIN_GAIN
        best = {}
        for i in range(len(keep)):
            flags = tuple(not v if j == i else v for j, v in enumerate(keep))
            other = run("최적화 %d/7 %s" % (i + 2, FILTER_LABELS[i]), flags)
            for k in keys:
                if not any(k in other["recs"].get(d["date"], {}) for d in base["market"]):
                    continue
                off, on = _base(base, k), _base(dict(other, market=base["market"]), k)
                n = list(map(len, _trades(dict(other, market=base["market"]), k)))
                if not (enough(n, 2) and selects(on, off, gap)):      # 선정은 전반·중반만
                    continue
                score = sum(thirds(on)[:2]) - sum(thirds(off)[:2])
                if k not in best or score > best[k][0]:
                    best[k] = (score, i, flags, enough(n) and passes(on, off, gap))
    # 후반 확인에 실패하면 다른 후보로 다시 고르지 않는다(judge 와 같은 원칙)
    chosen = {k: v[2] for k, v in best.items() if v[3]}
    notes = [(names[k], FILTER_LABELS[i], flags[i]) for k, (_s, i, flags, ok) in best.items() if ok]
    return chosen, notes


def engine_variants():
    from strategies import SIDE_KEYS        # 비교용 기록은 해당 레그 설정을 따른다
    return SIDE_KEYS


def auto_chase(path, delay, slip, cache_dir=None, progress=None, start=None, end=None):
    """전략별 추격금지 자동 판정(전반·중반·후반 모두 ON 이 더 나을 때만 적용). 반환 (해제할 키 집합, {True: ON 재현, False: OFF 재현}). 전체 자료 기간 기준."""
    delay, slip = min(20, max(0, int(delay))), max(0, int(slip))
    say = progress or (lambda s: None)
    runs = {flag: run_all(path, progress=lambda s, f=flag: say("추격금지 %s 비교 · %s" % ("ON" if f else "OFF", s)),
                          delay=delay, slip=slip, cache_dir=cache_dir, chase=flag,
                          start=start, end=end) for flag in (True, False)}
    keys = {k for r in runs[True]["recs"].values() for k in r} - {"s15"} - set(engine_variants())      # 조합4개 는 하위 전략을 따른다
    off = {k for k in keys if not (chase(runs[True], runs[False], k) or {}).get("ok")}
    try:                                    # 종가 매수 규칙은 봇 재현이 없어 core 으로 비교
        raw = core.load_cached(path, cache_dir=cache_dir, progress=say)
        res = {flag: core.run_backtest(raw, ["규칙1", "규칙2"], delay=delay, slip=slip, chase=flag) for flag in (True, False)}
        for name in ("규칙1", "규칙2"):
            v = {flag: {d["date"]: d["vals"][name] for d in res[flag]["daily"]} for flag in res}
            if not passes(*([v[f].get(d, 0.0) for d in res[True]["dates"]] for f in (True, False)), core.CAPITAL * MIN_GAIN):
                off.add("M:" + name)
    except Exception:
        traceback.print_exc()
    return off, runs


def build(path, want, delay, slip, chase, cache_dir=None, progress=None, off=(), runs=None, opts=None, apply=False, used=None, frozen=None):
    """apply=True 일 때만 매매옵션 적용(기본 OFF). opts = 저장한 {봇 전략키: 옵션}, 없으면 채택값. used = 적용한 옵션을 담을 dict.
    off = 추격금지를 해제할 전략(2·1+2 는 규칙 자체라 제외). want = 필요한 전략 키. 반환 {키: {"pnl","tr","turn": {날짜: 값}}} (100만원 기준)."""
    delay, slip = min(20, max(0, int(delay))), max(0, int(slip))
    runs = dict(runs or {})          # 이미 재현한 결과가 있으면 다시 계산하지 않는다

    def get(flag):
        if flag not in runs:
            say = (lambda s: progress(("추격금지 " if flag else "") + s)) if progress else None
            runs[flag] = run_all(path, progress=say, delay=delay, slip=slip, cache_dir=cache_dir, chase=flag)
        if apply:                    # 상세·순위 화면과 같게 채택한 최소보유를 반영
            runs[flag] = with_hold(runs[flag])
        return runs[flag]

    def chosen(r, key):
        return resolve(r, key, (opts or {}).get(key), frozen) if apply and tradable(key) else (DEFAULT, "")

    def take(flag, key):
        r = get(flag)
        if key in r["errors"] or "s15/amom" in r["errors"] and key != "pce":
            raise ValueError("봇 재현 실패(%s): %s" % (key, r["errors"].get(key) or r["errors"]["s15/amom"]))
        k = core.CAPITAL / r["capital"]
        out = {"pnl": {}, "tr": {}, "turn": {}}
        opt, src = chosen(r, key)
        if used is not None and (opt != DEFAULT or "탈락" in src):
            used[key] = (opt, src)
        for d in r["market"]:
            rec = r["recs"].get(d["date"], {}).get(key)
            if rec is None:
                continue
            day = d["date"]
            if opt != DEFAULT:
                kept = filter_day(r["recs"][day], key, opt, r["capital"])
                q = sum(t[3] for t in rec.get("tr", []))
                turn = {"turn": rec["turn"] * (sum(t[3] for t in kept) / q if q else 0.0)} if "turn" in rec else {}
                rec = dict(rec, tr=kept, pnl=sum(t[4] for t in kept), **turn)
            w = 0.25 if key == "s15" else 1.0
            out["pnl"][day] = rec.get("pnl", 0.0) * k
            out["tr"][day] = [(t[0], t[1], t[2], t[4] * k, w) for t in rec.get("tr", [])]
            out["turn"][day] = strategy_score.turnover_of(key, [rec])[0]
        if not out["pnl"]:
            raise ValueError("봇 재현 결과가 없습니다: %s" % key)
        return out

    def blend(base, a2):
        out, prev = {"pnl": {}, "tr": {}, "turn": {}}, None
        for day in sorted(base["pnl"]):
            mix = prev is not None and base["pnl"][prev] < 0
            for f in ("pnl", "turn"):
                out[f][day] = (1 - W) * base[f][day] + W * a2[f].get(day, 0.0) if mix else base[f][day]
            out["tr"][day] = base["tr"][day] if not mix else (
                [(s, i, o, v * (1 - W), w * (1 - W)) for s, i, o, v, w in base["tr"][day]] +
                [(s, i, o, v * W, w * W) for s, i, o, v, w in a2["tr"].get(day, [])])
            prev = day
        return out

    def take_b(flag, skip=off):
        """조합4개. 옵션 적용 중이거나 추격금지를 해제한 레그가 있으면 4개를 각각(봇과 같이) 가져와 1/4 씩 합친다."""
        legs = ("B-1", "B-2", "B-3", "B-4")
        if not (apply or flag and set(legs) & set(skip)):
            return take(flag, "s15")
        parts = [take(flag and n not in skip, BOT[n]) for n in legs]
        days = sorted(set.intersection(*(set(p["pnl"]) for p in parts)))
        return {"pnl": {d: sum(p["pnl"][d] for p in parts) / 4 for d in days},
                "turn": {d: sum(p["turn"][d] for p in parts) / 4 for d in days},
                "tr": {d: [(s, i, o, v / 4, w / 4) for p in parts for s, i, o, v, w in p["tr"][d]] for d in days}}

    res = {}
    for key in want:
        flag = bool(chase) and key not in off
        if key == "B":
            res[key] = take_b(bool(chase))
        elif key in BOT:
            res[key] = take(flag, BOT[key])
        elif key == "2":
            res[key] = take_b(True, ())
        elif key in ("1", "1+2"):
            res[key] = blend(take_b(True, ()) if key == "1+2" else take_b(bool(chase)),
                             take(bool(chase) and "A2" not in off, "amom"))
    return res
