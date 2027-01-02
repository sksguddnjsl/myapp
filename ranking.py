# -*- coding: utf-8 -*-
"""전략 채점·랭킹·합의 화면. 통합: strategy_score.py + trading_rank.py + rank_pick.py + consensus_pick.py"""
import json
import re
import core
from itertools import combinations
import os
import threading
import traceback
import keep_awake
from datetime import datetime
from html import escape
from bisect import bisect_right


# ======================================================================
# 원본: strategy_score.py
# 전략 중복 판정과 100점 채점 (순수 함수, kivy 불필요).
# 
# 배점: 수익 25 · 위험 25 · 상승/하락 균형 15 · 전/중/후반 안정 20 · 비용 여유 15
# 균형 = 상승일·하락일 평균 중 약한 쪽의 크기(전략 중 최고 대비). 안정 = 전/중/후반 중 가장 약한 구간의 수익 금액(전략 중 최고 대비).
# 비용 여유의 거래금액은 실제 매매 비중으로 센다.
# 등급: A 75+ · B 65+ · C 50+ · D 50 미만 · 제외 = 총손익 0 이하
# ======================================================================
# 봇 재현 키 -> 메인화면(core) 이름. 같은 규칙을 두 코드로 계산한 것이다.
_BOT = {"s15": "B", "s15a": "B-1", "s15b": "B-2", "s15c": "B-3", "s15d": "B-4", "amom": "A2", "amom_a1": "A1"}
_NAME = {"개인지수": "pcf", "조합4개": "s15", "1.개외기/수급": "s15a", "2.개반외기/수급": "s15b", "3.개반/수급": "s15c", "조합4개 4.지수/1.0%": "s15d", "지수/0.2%": "amom", "4.지수/1.0%": "amom_a1", "개반/3구간": "pce", "외기.30분/종가": "M:D", "전일손실/50%": "M:1"}
_LEG_WEIGHT = {"s15": 0.25}          # 4분할 전략의 거래 1건 = 투자금의 1/4


# 키만 다르고 규칙이 같은 봇 전략: {뺄 키: 남길 키}
SAME = {"s15d": "amom_a1", "swhandx": "swx", "swflhx": "swflx", "swpghx": "swpgx"}


def canon(key):
    """키를 core 이름으로 통일."""
    return key[2:] if key.startswith("M:") else _BOT.get(key, key)


def name_key(name):
    """랭킹 화면의 표시 이름 -> 키 ('메인 B' -> 'M:B', '2.개반외기/수급' -> 's15b', '... 외1' 은 떼고 판단)."""
    name = re.sub(r"( 외\d+)+$", "", name)      # "메인 외기/종가" 는 자르지 않는다
    return "M:" + core.key_of(name[3:]) if name.startswith("메인 ") else _NAME.get(name, name)


def conflict(a, b):
    """한 조합에 같이 넣으면 안 되는 두 키: 같은 전략, B 와 그 변형·구성 요소, D 계열."""
    x, y = canon(a), canon(b)
    if x == y or core._conflict(x, y):
        return True
    a, b = ("s15d" if k == "amom_a1" else k for k in (a, b))      # A1 모멘텀은 조합4개 의 한 레그
    return a == b or core._conflict(canon(a), canon(b))


def aliases(keys):
    """봇 재현본이 함께 있는 메인 전략 키(순위·점수에서 뺄 것). 실매매와 같은 봇 쪽을 남긴다."""
    have = {_BOT[k] for k in keys if k in _BOT}
    if not getattr(core, "B4_A1", False):      # core 의 B-4 가 전략14 이면 B·B-4 는 봇과 다른 전략
        have -= {"B", "B-4"}
    return {k for k in keys if k.startswith("M:") and k[2:] in have}


def duplicates(keys):
    """목록·순위·조합에서 뺄 키(메인/봇 중복 + SAME). 남길 쪽이 있을 때만 뺀다."""
    keys = set(keys)
    return aliases(keys) | {k for k, keep in SAME.items() if k in keys and keep in keys}


EXCLUDE = set()      # 랭킹 선정에서 뺄 수익일 순위 {1, 2, 3}. 비어 있으면 종전과 같음
_EXCLUDE_FILE = [None]


def drop_days(v, exclude=None):
    """전략의 일손익에서 EXCLUDE 순위(가장 높은 날=1)의 수익일을 0 으로 바꾼다. 손실일·0 인 날은 빼지 않는다."""
    exclude = EXCLUDE if exclude is None else exclude
    if not exclude:
        return v
    order = sorted(range(len(v)), key=lambda i: v[i], reverse=True)
    out = {order[r - 1] for r in exclude if r <= len(order) and v[order[r - 1]] > 0}
    return tuple(0.0 if i in out else x for i, x in enumerate(v))


def exclude_note():
    return "수익 %s위 날 제외" % "·".join(map(str, sorted(EXCLUDE))) if EXCLUDE else ""


def exclude_load(folder):
    _EXCLUDE_FILE[0] = os.path.join(folder, "rank_exclude.json")
    try:
        with open(_EXCLUDE_FILE[0], encoding="utf-8") as fp:
            saved = json.load(fp)
        EXCLUDE.clear()
        EXCLUDE.update(r for r in saved if r in (1, 2, 3))
    except FileNotFoundError:
        pass
    except Exception:
        traceback.print_exc()


def exclude_toggle(rank):
    EXCLUDE.symmetric_difference_update({rank})
    if _EXCLUDE_FILE[0]:
        try:
            with open(_EXCLUDE_FILE[0], "w", encoding="utf-8") as fp:
                json.dump(sorted(EXCLUDE), fp)
        except Exception:
            traceback.print_exc()


def exclude_chips(ui, root, redraw):
    """랭킹 화면의 제외 선택 버튼 3개(각각 켜고 끔)."""
    dp, sp = ui["dp"], ui["sp"]
    root.add_widget(ui["_text"]("수익 높은 날 제외 (선택)", 14, ui["C_GOLD"], bold=True, h=24))
    box = ui["BoxLayout"](size_hint_y=None, height=dp(40), spacing=dp(6))
    for rank, label in ((1, "1위 날"), (2, "2위 날"), (3, "3위 날")):
        on = rank in EXCLUDE
        b = ui["_btn"](label + (" 제외 ✓" if on else " 제외"), ui["C_BLUE"] if on else ui["C_BTN"], radius=10, font_size=sp(13))
        b.color = ui["C_ON"] if on else ui["C_TEXT"]
        b.bind(on_release=lambda w, r=rank: (exclude_toggle(r), redraw()))
        box.add_widget(b)
    root.add_widget(box)
    if EXCLUDE:
        root.add_widget(ui["_wrap"]("전략마다 자기 " + exclude_note() + " 후 순위를 정합니다. 점수·상승하락 순위의 수치는 제외 반영값, 확인 구간·성과표는 실제 손익입니다.",
                                    11, ui["C_MUTED"]))


def _clip(x):
    return min(max(x, 0.0), 1.0)


def weak_side(v, ups):
    """상승일 평균과 하락일 평균 중 작은 값(원)."""
    up, down = [x for x, u in zip(v, ups) if u], [x for x, u in zip(v, ups) if not u]
    return min(sum(up) / len(up) if up else 0.0, sum(down) / len(down) if down else 0.0)


def weak_third(v):
    """전/중/후반 중 수익이 가장 적은 구간의 합(원)."""
    n = len(v)
    return min(sum(v[n * p // 3:n * (p + 1) // 3]) for p in range(3))


def turnover_of(key, recs):
    """날짜별 거래금액/기준 금액(1/3·1/2 비중 반영). 없는 기록만 거래 건수로 근사."""
    return [x["turn"] if "turn" in x else len(x.get("tr", [])) * _LEG_WEIGHT.get(key, 1.0) for x in recs]


def score_one(v, ups, turnover, capital, top_total, top_weak, top_third):
    """v=일손익(원), ups=날짜별 상승일 여부, turnover=거래금액/투자금 합(모르면 None), top_total=최고 총손익,
    top_weak=전략들의 weak_side 중 최고값,
    top_third=전략들의 weak_third 중 최고값."""
    n, total = len(v), sum(v)
    dd = -core.mdd(v)
    profit = 25.0 * _clip(total / top_total) if top_total > 0 else 0.0
    risk = 15.0 * _clip((0.11 - dd / capital) / 0.09) + (10.0 * _clip(total / dd / 10.0) if dd > 0 else (10.0 if total > 0 else 0.0))
    balance = 15.0 * _clip(weak_side(v, ups) / top_weak) if top_weak > 0 else 0.0
    thirds = [sum(v[n * p // 3:n * (p + 1) // 3]) for p in range(3)]
    stable = 20.0 * _clip(min(thirds) / top_third) if top_third > 0 else 0.0
    margin = total / (turnover * capital) if turnover else None
    fee = 15.0 * _clip(margin / 0.005) if margin is not None else 0.0
    if total <= 0:
        risk = 0.0                  # 적자 전략은 낙폭이 작아도 위험 점수를 주지 않는다
    score = profit + risk + balance + stable + fee
    grade = "제외" if total <= 0 else "A" if score >= 75 else "B" if score >= 65 else "C" if score >= 50 else "D"
    return {"score": score, "grade": grade, "profit": profit, "risk": risk, "balance": balance, "stable": stable,
            "fee": fee, "total": total, "mdd": -dd, "thirds": thirds, "margin": margin}


def score_all(data):
    """전체전략 결과(data) -> 점수 높은 순 [dict(name, ...)]. 9거래일 미만이면 []."""
    market = data["market"]
    dates = [d["date"] for d in market]
    if len(dates) < 9:
        return []
    ups = [d["up"] for d in market]
    rows = data["rows"] + data.get("hidden_rows", [])
    skip = duplicates([r["key"] for r in rows])
    same = {}
    for r in rows:
        key = r["key"]
        if key == "s15m" or key in skip:
            continue
        recs = [data["recs"].get(d, {}).get(key) or {} for d in dates]
        v = tuple(x.get("pnl", 0.0) for x in recs)
        if sum(1 for x in v if x) < max(len(dates) // 3, 1):
            continue
        turn = sum(turnover_of(key, recs))
        same.setdefault(v, []).append((r["name"], turn))
    same = [(drop_days(v), items) for v, items in same.items()]      # 중복 판정은 원래 손익, 채점은 제외 반영
    top = max((sum(v) for v, _ in same), default=0.0)
    weak = max((weak_side(v, ups) for v, _ in same), default=0.0)
    third = max((weak_third(v) for v, _ in same), default=0.0)
    out = []
    for v, items in same:
        s = score_one(list(v), ups, items[0][1] or None, data["capital"], top, weak, third)
        s["name"] = items[0][0] + (" 외%d" % (len(items) - 1) if len(items) > 1 else "")
        out.append(s)
    out.sort(key=lambda s: (s["grade"] == "제외", -s["score"]))
    return out


SCORE_HEAD = ("순위", "전략", "점수", "등급", "수익", "위험", "균형", "안정", "비용", "총손익", "MDD")


def score_table(data, k=1.0):
    return [(str(i), s["name"], "%.0f" % s["score"], s["grade"]) +
            tuple("%.0f" % s[c] for c in ("profit", "risk", "balance", "stable", "fee")) +
            tuple("%.0f" % (s[c] * k) for c in ("total", "mdd"))
            for i, s in enumerate(score_all(data), 1)]


def report(data, k=1.0):
    rows = score_table(data, k)
    if not rows:
        return "=== 전략 점수 ===\n거래일이 9일 미만이라 채점하지 않습니다."
    return "\n".join(["=== 전략 점수 (100점 · 수익25 위험25 균형15 안정20 비용15) ===", "\t".join(SCORE_HEAD)] +
                     ["\t".join(r) for r in rows])


# ======================================================================
# 원본: trading_rank.py
# 랭킹 유지 점검: 5일·10일 구간마다 여섯 기준으로 단독 전략 순위를 다시 매기고 유지율을 비교한다.
# ======================================================================
MODES = ("수익극대화", "손실최소화", "균등", "상승일", "하락일", "양방향")
SIZES = (5, 10)
TOP = 5
TOPS = (5, 10)
FLOOR = [1.0]          # 균등 기준의 MDD 하한(원) = 기준 금액의 0.5%
UPS = []               # 날짜별 상승일 여부(series_of 가 채운다). 구간은 [a:b] 로 같이 자른다

def series_of(data, k=1.0):
    """전체전략 결과 -> (날짜, {이름: 일손익}). k = 투자금/기준금액. 손익이 완전히 같은 전략은 하나로 합친다."""
    dates = [d["date"] for d in data["market"]]
    same = {}
    FLOOR[0] = max(data.get("capital", 0) * k * 0.005, 1.0)
    UPS[:] = [bool(d["up"]) for d in data["market"]]
    rows = data["rows"] + data.get("hidden_rows", [])
    skip = duplicates([r["key"] for r in rows])      # 같은 전략은 하나만 순위에
    for r in rows:
        v = tuple((data["recs"].get(d, {}).get(r["key"]) or {}).get("pnl", 0.0) * k for d in dates)
        if r["key"] != "s15m" and r["key"] not in skip and sum(1 for x in v if x) >= max(len(dates) // 3, 1):     # 거래일 1/3 미만 제외
            same.setdefault(v, []).append(r["name"])
    return dates, {n[0] + (" 외%d" % (len(n) - 1) if len(n) > 1 else ""): v for v, n in same.items()}

def _stat(v):
    cum = peak = mdd = 0.0
    for x in v:
        cum += x
        peak = max(peak, cum)
        mdd = min(mdd, cum - peak)
    return cum, mdd

def _sides(v, ups):
    return [x for x, u in zip(v, ups) if u], [x for x, u in zip(v, ups) if not u]

def _valid(mode, ups):
    """구간에 그 기준을 잴 날이 있는지."""
    if mode == MODES[3]:
        return any(ups)
    if mode == MODES[4]:
        return not all(ups)
    if mode == MODES[5]:
        return any(ups) and not all(ups)
    return True

def _good(mode, v, ups):
    """순위에 들 수 있는 흑자인지. 상승일/하락일은 그 날들의 합, 양방향은 둘 다 흑자."""
    if mode not in MODES[3:]:
        return sum(v) > 0
    if not _valid(mode, ups):
        return False
    up, down = _sides(v, ups)
    if mode == MODES[3]:
        return sum(up) > 0
    if mode == MODES[4]:
        return sum(down) > 0
    return sum(up) > 0 and sum(down) > 0

def _score(mode, v, ups):
    total, mdd = _stat(v)
    if mode == MODES[0]:
        return (total,)
    if mode == MODES[1]:
        return (mdd, total)
    if mode == MODES[2]:
        return (total / max(-mdd, FLOOR[0]), total)
    up, down = _sides(v, ups)
    if mode == MODES[3]:
        return (sum(up), total)
    if mode == MODES[4]:
        return (sum(down), total)
    return (min(sum(up) / max(len(up), 1), sum(down) / max(len(down), 1)), total)     # 양방향 = 약한 쪽 일평균

def keep_analyze(dates, series, size, mode, top=TOP, exclude=None):
    """구간은 최신일 기준으로 끊고 남는 앞 날짜는 뺀다. 이익이 난 전략만 순위에 든다."""
    spans = [(i, i + size) for i in range(len(dates) % size, len(dates), size)]
    picks = []
    for a, b in spans:
        part = {n: drop_days(tuple(v[:b]), exclude)[a:b] for n, v in series.items()}
        ok = [n for n, v in part.items() if _good(mode, v, UPS[a:b])]
        picks.append(sorted(ok, key=lambda n: _score(mode, part[n], UPS[a:b]), reverse=True)[:top])
    keep, nxt, base = [], [], []
    for i in range(len(spans) - 1):
        a, b = spans[i + 1]
        if not picks[i] or not _valid(mode, UPS[a:b]):
            continue
        keep.append(len(set(picks[i]) & set(picks[i + 1])) / len(picks[i]))
        nxt.append(sum(_good(mode, series[n][a:b], UPS[a:b]) for n in picks[i]) / len(picks[i]))
        base.append(sum(_good(mode, v[a:b], UPS[a:b]) for v in series.values()) / len(series))
    rows = []
    for n in series:
        hit = [n in p for p in picks]
        if not any(hit):
            continue
        best = run = 0
        for h in hit:
            run = run + 1 if h else 0
            best = max(best, run)
        rows.append((n, sum(hit), sum(hit) / len(hit), best, run))
    rows.sort(key=lambda r: (-r[1], -r[3], -r[4]))
    avg = lambda x: sum(x) / len(x) if x else 0.0
    return {"spans": [(dates[a], dates[b - 1]) for a, b in spans], "picks": picks, "rows": rows,
            "keep": avg(keep), "random": min(1.0, top / max(len(series), 1)), "next": avg(nxt), "base": avg(base)}

def steady(dates, series, size, mode, top=TOP, best=None, holdout=True):
    """꾸준히 상위인 전략(2회 이상 선정) 2~4개 균등 조합.
    holdout: 앞 2/3 구간으로만 후보를 고르고 정렬하고, 남은 구간에서 유지율(rate)을 잰다. 구간이 3개 미만이면 나누지 않는다(oos=False).
    유지율 = 조합 점수가 단독 전략 TOP N 안에 드는 구간 비율. sel_rate = 선정 구간의 유지율."""
    pool, best = (8 if top <= 5 else 10), best or top
    spans = [(i, i + size) for i in range(len(dates) % size, len(dates), size)]
    if not spans:
        return []
    nsel = len(spans) * 2 // 3 if holdout and len(spans) >= 3 else len(spans)
    end = spans[nsel - 1][1]
    sel = {m: v[:end] for m, v in series.items()}
    cand = [r[0] for r in keep_analyze(dates[:end], sel, size, mode, top)["rows"] if r[1] >= 2][:pool]
    picked = {m: drop_days(tuple(v)) for m, v in sel.items()}
    def seen(m, v, i):                       # i 번째 구간 판정에 쓰는 값
        a, b = spans[i]
        return (picked[m] if i < nsel else v)[a:b]
    thr = []
    for i, (a, b) in enumerate(spans):
        vals = [seen(m, v, i) for m, v in series.items()]
        sc = sorted((_score(mode, v, UPS[a:b]) for v in vals if _good(mode, v, UPS[a:b])), reverse=True)
        thr.append(sc[:top][-1] if sc else None)
    near = {frozenset(p) for p in combinations(cand, 2)
            if sum(x == y for x, y in zip(sel[p[0]], sel[p[1]])) >= 0.8 * end}       # 거의 같은 전략끼리는 묶지 않는다
    shape = {m: tuple(round(x / (max(map(abs, sel[m])) or 1), 3) for x in sel[m]) for m in cand}
    near |= {frozenset(p) for p in combinations(cand, 2) if shape[p[0]] == shape[p[1]]}      # 배수 신호
    near |= {frozenset(p) for p in combinations(cand, 2)
             if conflict(*map(name_key, p))}      # 같은 전략·B 변형·D 계열

    def streak(hit):
        now = 0
        for h in hit:
            now = now + 1 if h else 0
        return now

    out = []
    for n in (2, 3, 4):
        for c in combinations(cand, n):
            if any(frozenset(p) in near for p in combinations(c, 2)):
                continue
            v = [sum(x) / n for x in zip(*(series[m] for m in c))]
            chosen = [sum(x) / n for x in zip(*(picked[m] for m in c))]
            judged = [(chosen if i < nsel else v)[a:b] for i, (a, b) in enumerate(spans)]
            hit = [t is not None and _good(mode, w, UPS[a:b]) and _score(mode, w, UPS[a:b]) >= t for w, (a, b), t in zip(judged, spans, thr)]
            if _stat(chosen)[0] <= 0 or not _good(mode, chosen, UPS[:end]):
                continue
            total, mdd = _stat(v)
            later = hit[nsel:] or hit
            out.append({"names": c, "rate": sum(later) / len(later), "sel_rate": sum(hit[:nsel]) / nsel,
                        "oos": nsel < len(spans), "now": streak(hit), "total": total, "mdd": mdd, "hit": hit, "v": v,
                        "key": (sum(hit[:nsel]) / nsel, streak(hit[:nsel]), _score(mode, chosen, UPS[:end]))})
    out.sort(key=lambda x: x["key"], reverse=True)          # 확인 구간 성적은 정렬에 쓰지 않는다
    return out[:best]

def check(dates, series, size, mode, top=TOP):
    """워크포워드: 뒤 1/3 구간마다 그 앞 자료만으로 1위 조합을 다시 골라 유지 여부를 본다."""
    later = max(1, len(dates) // size // 3)
    hit = done = 0
    for a in range(len(dates) - later * size, len(dates), size):
        if a <= 0:
            continue
        first = steady(dates[:a], {n: v[:a] for n, v in series.items()}, size, mode, top, best=1, holdout=False)
        if not first:
            continue
        v = [sum(x) / len(first[0]["names"]) for x in zip(*(series[m] for m in first[0]["names"]))]
        w = UPS[a:a + size]
        if not _valid(mode, w):
            continue
        sc = sorted((_score(mode, s[a:a + size], w) for s in series.values() if _good(mode, s[a:a + size], w)), reverse=True)
        hit += bool(sc) and _good(mode, v[a:a + size], w) and _score(mode, v[a:a + size], w) >= sc[:top][-1]
        done += 1
    if not done:
        return "검증 불가"
    return "워크포워드 %d구간 중 유지 %d회 (단독 전략 무작위 기대 %.0f%%)" % (done, hit, 100.0 * min(1.0, top / max(len(series), 1)))

def summary(dates, series, top=TOP):
    out = []
    for size in SIZES:
        for mode in MODES:
            r = keep_analyze(dates, series, size, mode, top)
            out.append(("%d일" % size, mode, "%.0f%%" % (r["keep"] * 100), "%.0f%%" % (r["random"] * 100),
                        "%.0f%%" % (r["next"] * 100), "%.0f%%" % (r["base"] * 100)))
    return out

KEEP_HEAD = ("간격", "기준", "유지율", "무작위", "다음흑자", "전체평균")

SIDES = ("상승일", "하락일", "양방향")

def side_head(side):
    """정렬 기준 열에 ▼. 양방향은 정렬값(약한 쪽 일평균)을 앞에 보여 준다."""
    if side == SIDES[0]:
        return ("순위", "전략", "상승일▼", "하락일", "총손익", "MDD", "구간")
    if side == SIDES[1]:
        return ("순위", "전략", "상승일", "하락일▼", "총손익", "MDD", "구간")
    return ("순위", "전략", "약한쪽▼", "상승평균", "하락평균", "총손익", "구간")

def _thirds(v, ups, side):
    """참고 표시(정렬에는 쓰지 않음): 전/중/후반 중 해당 방향 흑자 구간 수. 양방향은 둘 다 흑자여야 함. ★ = 세 구간 모두."""
    n, good, seen = len(v), 0, 0
    for p in range(3):
        a, b = n * p // 3, n * (p + 1) // 3
        up, down = _sides(v[a:b], ups[a:b])
        need = [up] if side == SIDES[0] else [down] if side == SIDES[1] else [up, down]
        if all(need):
            seen += 1
            good += all(sum(x) > 0 for x in need)
    return "%d/%d%s" % (good, seen, "★" if good == 3 else "")

def _merge_twins(series):
    """일손익 차이가 1% 이내인 전략(조합4개 A1 / A1 모멘텀 등)은 순위에 한 번만 올린다."""
    kept = []          # [대표 이름, 일손익, 합친 수]
    for n, v in series.items():
        for g in kept:
            if sum(abs(x - y) for x, y in zip(v, g[1])) <= 0.01 * sum(map(abs, g[1])):
                g[2] += 1
                break
        else:
            kept.append([n, v, 0])
    return {n + (" 외%d" % c if c else ""): v for n, v, c in kept}

def side_rank(data, series, side):
    """상승일·하락일 = 해당 날짜 손익 합 순. 양방향 = 둘 다 흑자인 전략을 약한 쪽 일평균 순."""
    ups = [d["up"] for d in data["market"]]
    n_up = sum(map(bool, ups))
    n_down = len(ups) - n_up
    rows = []
    for n, v in _merge_twins(series).items():
        v = drop_days(v)
        up = sum(x for x, u in zip(v, ups) if u)
        down = sum(x for x, u in zip(v, ups) if not u)
        total, mdd = _stat(v)
        if side == SIDES[0]:
            key, ok, cols = up, up > 0, (up, down, total, mdd)
        elif side == SIDES[1]:
            key, ok, cols = down, down > 0, (up, down, total, mdd)
        else:
            key, ok = weak_side(v, ups), up > 0 and down > 0
            cols = (key, up / max(n_up, 1), down / max(n_down, 1), total)
        if ok:
            rows.append((key, total, n, cols, _thirds(v, ups, side)))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [(str(i), r[2]) + tuple(format(round(x), ",") for x in r[3]) + (r[4],) for i, r in enumerate(rows, 1)]

def _tsv(title, head, rows):
    return "\n".join(["=== %s ===" % title, "\t".join(head)] + ["\t".join(str(x) for x in r) for r in rows])

def side_report(data, series):
    """상승일·하락일·양방향 순위 전체(자르지 않음)."""
    return "\n\n".join(_tsv("%s 순위" % side, side_head(side), side_rank(data, series, side)) for side in SIDES)

def report_parts(dates, series):
    """[(시트 이름, 글)]: TOP 5·10 × 간격 × 기준 전부."""
    num = lambda x: format(round(x), ",")
    pct = lambda x: "%.0f%%" % (x * 100)
    ratio, combos, walk, keeps, blocks = [], [], [], [], []
    for top in TOPS:
        ratio += [(top,) + x for x in summary(dates, series, top)]
        for size in SIZES:
            for mode in MODES:
                key = (top, "%d일" % size, mode)
                r = keep_analyze(dates, series, size, mode, top)
                combos += [key + (i, " & ".join(x["names"]), pct(x["rate"]) if x["oos"] else "-", pct(x["sel_rate"]),
                                  x["now"], num(x["total"]), num(x["mdd"]))
                           for i, x in enumerate(steady(dates, series, size, mode, top), 1)]
                walk.append(key + (check(dates, series, size, mode, top),))
                keeps += [key + (n, c, len(r["spans"]), pct(p), m, now) for n, c, p, m, now in r["rows"]]
                blocks += [key + ("%s~%s" % (a[5:], b[5:]), ", ".join(p) or "흑자 전략 없음")
                           for (a, b), p in zip(r["spans"], r["picks"])]
    key = ("TOP", "간격", "기준")
    return [("유지율비교", _tsv("유지율 비교 (전략 %d개)" % len(series), ("TOP",) + KEEP_HEAD, ratio)),
            ("지속구성", _tsv("지속 구성 랭킹", key + ("순위", "구성", "확인유지율", "선정유지율", "현재연속", "총손익", "MDD"), combos)
             + "\n\n" + _tsv("워크포워드", key + ("결과",), walk)),
            ("지속전략", _tsv("지속 전략", key + ("전략", "선정횟수", "구간수", "선정률", "최장연속", "현재연속"), keeps)),
            ("구간순위", _tsv("구간별 순위", key + ("구간", "순위 전략"), blocks))]

def review_parts(data, hidden=(), amount=None):
    """검토 자료 전부 [(시트 이름, 탭 구분 글)]: 중복·거래 없음·숨김 전략, 점수, 순위, 랭킹 점검."""
    dates = [d["date"] for d in data["market"]]
    k = amount / data["capital"] if amount else 1.0
    same, idle = {}, []
    for r in data["rows"]:
        v = tuple((data["recs"].get(d, {}).get(r["key"]) or {}).get("pnl", 0.0) for d in dates)
        if any(v):
            same.setdefault(v, []).append(r["name"])
        else:
            idle.append(r["name"])
    out = ["=== 전략 정리 (%d일 · 금액 기준 %s원) ===" % (len(dates), format(round(data["capital"] * k), ",")), "[랭킹 제외 옵션] " + (exclude_note() or "없음"),
           "[손익이 완전히 같은 전략]"]
    out += [" = ".join(n) for n in same.values() if len(n) > 1] or ["없음"]
    out += ["[손익이 전혀 없는 전략] " + (", ".join(idle) or "없음"),
            "[목록에서 숨긴 전략] " + (", ".join(sorted(set(hidden) | duplicates([r["key"] for r in data["rows"]]))) or "없음")]
    dates, series = series_of(data, k)
    return [("전략정리", "\n".join(out)), ("전략점수", report(data, k)),
            ("상승하락순위", side_report(data, series))] + report_parts(dates, series)

def review(data, hidden=(), amount=None):
    """복사용·전체백테스트 저장용 글."""
    return "\n\n".join(text for _, text in review_parts(data, hidden, amount))

# ---------------------------------------------------------------- 화면 (ui = main.py 의 globals())
def keep_build(app, ui):
    exclude_load(app.user_data_dir)
    scr = ui["Screen"](name="rank")
    scroll = ui["ScrollView"](do_scroll_x=False, bar_width=0)
    root = ui["_column"](padding=[ui["dp"](16)] * 4, spacing=10)
    scroll.add_widget(root)
    scr.add_widget(scroll)
    state = {"size": SIZES[0], "mode": MODES[0], "top": TOPS[0], "side": SIDES[0]}
    dp, sp, text, wrap, btn = (ui[k] for k in ("dp", "sp", "_text", "_wrap", "_btn"))

    def chips(key, values, label):
        box = ui["BoxLayout"](size_hint_y=None, height=dp(40), spacing=dp(6))
        for v in values:
            on = state[key] == v
            b = btn(label % v, ui["C_BLUE"] if on else ui["C_BTN"], radius=10, font_size=sp(13))
            b.color = ui["C_ON"] if on else ui["C_TEXT"]
            b.bind(on_release=lambda w, v=v: (state.update({key: v}), draw()))
            box.add_widget(b)
        root.add_widget(box)

    def table(head, rows, widths):
        from kivy.core.window import Window      # 첫 진입 때는 root.width 가 아직 정해지지 않아 화면 폭을 쓴다
        root.add_widget(ui["make_table"](list(head), [list(r) for r in rows], widths, fit=Window.width - dp(32)))

    def draw():
        root.clear_widgets()
        root.add_widget(text("랭킹 유지 점검", 20, ui["C_TEAL"], bold=True, h=32))
        chips("top", TOPS, "TOP %d")
        exclude_chips(ui, root, draw)
        if not app.trade_res:
            root.add_widget(wrap("전체전략 화면에서 먼저 실행해 주세요.", 13, ui["C_MUTED"]))
            return
        data = app.trade_res.get("all", app.trade_res)
        k = app.trade_amount / data["capital"]
        dates, series = series_of(data, k)
        root.add_widget(text("전략 점수 (100점)", 14, ui["C_GOLD"], bold=True, h=24))
        scores = score_table(data, k)
        if scores:
            root.add_widget(wrap("수익25 · 위험25 · 상승·하락 중 약한 쪽15 · 전중후반 중 약한 구간20 · 비용15. A 75+ · B 65+ · C 50+. "
                                 "과거 성적표이며 몇 점 차이는 의미가 없습니다.", 11, ui["C_MUTED"]))
            table(("순위", "전략", "점수", "등급", "수익", "위험", "균형", "안정", "비용"),
                  [r[:9] for r in scores[:state["top"] * 4]], [32, 100, 36, 32, 32, 32, 32, 32, 32])
        else:
            root.add_widget(wrap("거래일이 9일 미만이라 채점하지 않습니다.", 11, ui["C_MUTED"]))
        root.add_widget(text("상승일 · 하락일 · 양방향 순위", 14, ui["C_GOLD"], bold=True, h=24))
        chips("side", SIDES, "%s")
        root.add_widget(wrap("구간(참고) = 전·중·후반 중 흑자 수, ★ 전부. 상승일·하락일은 장 마감 뒤에야 알 수 있습니다.", 11, ui["C_MUTED"]))
        table(side_head(state["side"]), side_rank(data, series, state["side"])[:state["top"]], [32, 100, 52, 52, 52, 52, 40])
        root.add_widget(text("유지율 비교", 14, ui["C_GOLD"], bold=True, h=24))
        table(KEEP_HEAD, summary(dates, series, state["top"]), [40, 70, 50, 50, 60, 60])
        chips("size", SIZES, "%d일 간격")
        chips("mode", MODES[:3], "%s")
        chips("mode", MODES[3:], "%s")
        r = keep_analyze(dates, series, state["size"], state["mode"], state["top"])
        root.add_widget(text("지속 구성 랭킹 TOP %d" % state["top"], 14, ui["C_GOLD"], bold=True, h=24))
        for i, x in enumerate(steady(dates, series, state["size"], state["mode"], state["top"]), 1):
            root.add_widget(wrap("%d위  %s\n확인 %s · 선정 %.0f%% · 연속 %d · 총손익 %s · MDD %s" % (
                i, " & ".join(x["names"]), "%.0f%%" % (x["rate"] * 100) if x["oos"] else "-", x["sel_rate"] * 100,
                x["now"], format(round(x["total"]), ","),
                format(round(x["mdd"]), ",")), 13, ui["C_TEXT"]))
        root.add_widget(wrap(check(dates, series, state["size"], state["mode"], state["top"]), 11, ui["C_MUTED"]))
        root.add_widget(text("지속 전략 (구간 %d개)" % len(r["spans"]), 14, ui["C_GOLD"], bold=True, h=24))
        table(("전략", "선정", "선정률", "최장", "현재"),
              [(n, str(c), "%.0f%%" % (p * 100), str(m), str(now)) for n, c, p, m, now in r["rows"][:state["top"]]],
              [120, 40, 52, 40, 40])
        for (a, b), p in reversed(list(zip(r["spans"], r["picks"]))):
            root.add_widget(wrap("%s~%s\n%s" % (a[5:], b[5:], " · ".join(p) or "흑자 전략 없음"), 12, ui["C_TEXT"]))
    scr.bind(on_pre_enter=lambda *_: draw())
    return scr


# ======================================================================
# 원본: rank_pick.py
# 랭킹 진입 전략 모음 화면 + 최고 전략 선정 레포트(HTML) 저장. v1 (2026-12-26)
# ======================================================================
SHORT = ("수익", "방어", "균등", "상승", "하락", "양방")
ALL = MODES[5]
base = lambda n: re.sub(r"( 외\d+)+$", "", n)
won = lambda x: format(round(x), ",")


def stat(v, ups):
    total, mdd = _stat(v)
    up, dn = _sides(v, ups)
    return total, mdd, sum(up) / max(len(up), 1), sum(dn) / max(len(dn), 1)


def passed(v, ups):
    return sum(v) > 0 and _good(ALL, v, ups)


def pick_analyze(data, k, top):
    dates, series = series_of(data, k)
    series, ups = _merge_twins(series), list(UPS)
    keys = {r["name"]: r["key"] for r in data["rows"] + data.get("hidden_rows", [])}
    ranks, leaders = {}, {}
    scoring = {n: drop_days(v) for n, v in series.items()}
    for label, mode in zip(SHORT, MODES):
        order = sorted((n for n, v in scoring.items() if _good(mode, v, ups)),
                       key=lambda n: _score(mode, scoring[n], ups), reverse=True)
        leaders[mode] = order[0] if order else None
        for i, n in enumerate(order[:top], 1):
            ranks.setdefault(n, {})[label] = i
    names = {base(n): n for n in series}
    scored = [s for s in score_all(data) if s["grade"] != "제외"]
    for i, s in enumerate(scored[:top], 1):
        if base(s["name"]) in names:
            ranks.setdefault(names[base(s["name"])], {})["점수"] = i
    n = len(dates)
    cut = n * 2 // 3 if n >= 9 else n
    early = {m: drop_days(tuple(v[:cut])) for m, v in series.items()}      # 확인 구간은 제외일 결정에 쓰지 않는다
    cand = [m for m, v in early.items() if not base(m).startswith("최적") and passed(v, ups[:cut])]
    met = {m: stat(early[m], ups[:cut]) for m in cand}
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


def pick_table(head, rows):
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
           pick_table(["기준", "전략"] + cols, [[mode, m] + row(s[m], ups) if m else [mode, "해당 없음", "", "", "", ""]
                                          for mode, m in a["leaders"].items()]),
           "<h2>4. 최종 후보 TOP 5</h2>",
           pick_table(["순위", "전략", "점수", "구간"] + cols + ["판정"],
                 [[i, m, "%.0f" % a["pts"][m], label] + (row(s[m][lo:hi], ups[lo:hi]) if d[lo:hi] else ["-"] * 4) + [mark]
                  for i, m in enumerate(a["final"][:5], 1)
                  for label, lo, hi, mark in (("선정", 0, cut, ""), ("확인", cut, len(d), verdict(a, m)))])]
    if a["final"]:
        m = a["final"][0]
        v, key = s[m], a["keys"].get(base(m), "")
        try:
            import analysis as trading_opt
            desc = "메인화면(core.py) 전략" if key.startswith("M:") else trading_opt.describe(key)
            setting = trading_opt.settings(key)
        except Exception as e:
            traceback.print_exc()
            desc, setting = "설명 조회 실패", str(e)
        trades = [t for day in d for t in (data["recs"].get(day, {}).get(key) or {}).get("tr", [])]
        run = worst = 0
        for x in v:
            run = run + 1 if x < 0 else 0
            worst = max(worst, run)
        total, mdd = _stat(v)
        active = [x for x in v if x]
        out += ["<h2>5. 1위 상세: %s</h2><p>%s</p><pre>%s</pre>" % (escape(m), escape(desc), escape(setting)),
                pick_table(["총손익", "MDD", "손익/MDD", "일 승률", "최장 연속손실일", "거래 수"],
                      [[won(total), won(mdd), "%.2f" % (total / -mdd) if mdd else "-",
                        "%.0f%%" % (100 * sum(x > 0 for x in active) / max(len(active), 1)), worst, len(trades) or "-"]])]
        sides = list(zip(("상승일", "하락일"), _sides(v, ups)))
        out += ["<h3>상승일·하락일</h3>", pick_table(["구분", "일수", "합계", "평균", "승률"],
                [[n, len(x), won(sum(x)), won(sum(x) / max(len(x), 1)), "%.0f%%" % (100 * sum(y > 0 for y in x) / max(len(x), 1))] for n, x in sides])]
        n = len(v)
        out += ["<h3>전·중·후반</h3>", pick_table(["구간", "총손익", "MDD", "상승일평균", "하락일평균"],
                [[name] + row(v[n * p // 3:n * (p + 1) // 3], ups[n * p // 3:n * (p + 1) // 3]) for p, name in enumerate(("전반", "중반", "후반"))])]
        months = sorted({x[:7] for x in d})
        out += ["<h3>월별</h3>", pick_table(["월", "손익", "거래일"], [[mo, won(sum(x for x, day in zip(v, d) if day[:7] == mo)), sum(day[:7] == mo for day in d)] for mo in months])]
        if trades:
            out += ["<h3>상품별</h3>", pick_table(["상품", "거래", "손익"], [[name, sum(t[0] == c for t in trades), won(sum(t[4] for t in trades if t[0] == c) * k)] for c, name in (("L", "KODEX200"), ("I", "인버스"))])]
        out += ["<h3>손실 큰 날 5</h3>", pick_table(["날짜", "방향", "손익"], [[day, "상승" if u else "하락", won(x)] for x, day, u in sorted(zip(v, d, ups))[:5] if x < 0])]
        hold = []
        for size in SIZES:
            for mode in (MODES[0], MODES[1], ALL):
                r = keep_analyze(d, s, size, mode, top)
                hit = next((x for x in r["rows"] if x[0] == m), None)
                hold.append([size, mode, "%d/%d" % (hit[1] if hit else 0, len(r["spans"])), hit[3] if hit else 0, hit[4] if hit else 0])
        out += ["<h3>구간별 TOP %d 유지</h3>" % top, pick_table(["간격(일)", "기준", "선정", "최장연속", "현재연속"], hold)]
    out += ["<h2>6. 랭킹 진입 전략 (TOP %d)</h2>" % top,
            pick_table(["전략", "점수"] + list(SHORT) + cols, [[m] + [a["ranks"][m].get(c, "-") for c in ("점수",) + SHORT] + row(s[m], ups) for m in a["members"]]),
            "<h2>7. 한계</h2><ul><li>%d거래일 표본이며, 전략 %d개 중 1위라 성과가 부풀려졌을 수 있음.</li>" % (len(d), len(s)),
            "<li>상승일·하락일은 장 마감 후에만 알 수 있음. 모든 방향의 미래 수익은 보장되지 않음.</li>",
            "<li>지연·슬리피지를 늘린 시험(checks.py stress)은 이 레포트에 포함되지 않음.</li></ul>"]
    css = "body{font-family:sans-serif;margin:14px}.w{overflow-x:auto}table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #bbb;padding:4px 7px;white-space:nowrap;text-align:right}th{background:#eef}pre{white-space:pre-wrap}"
    return "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><style>%s</style>%s" % (css, "".join(out))


def pick_build(app, ui):
    exclude_load(app.user_data_dir)
    scr = ui["Screen"](name="rankpick")
    scroll = ui["ScrollView"](do_scroll_x=False, bar_width=0)
    root = ui["_column"](padding=[ui["dp"](16)] * 4, spacing=10)
    scroll.add_widget(root)
    scr.add_widget(scroll)
    state = {"top": TOPS[0]}
    dp, sp, text, wrap, btn = (ui[x] for x in ("dp", "sp", "_text", "_wrap", "_btn"))

    def button(row, label, color, fn, **kw):
        b = btn(label, color, font_size=sp(13), **kw)
        b.bind(on_release=lambda *_: fn())
        row.add_widget(b)

    def grid(head, rows, widths, on_row=None, picked=()):
        from kivy.core.window import Window
        root.add_widget(ui["make_table"](head, rows, widths, red_rows=picked, bold_rows=picked,
                                          fit=Window.width - dp(32), on_row=on_row))

    def save(a, data, k, single=None):
        """분석·전수탐색이 오래 걸려 별도 스레드에서 만들고, 저장은 화면 스레드에서 한다."""
        from kivy.clock import Clock
        from kivy.uix.popup import Popup
        res, amount = app.trade_res, app.trade_amount
        if not single and "base" in res:
            app._notice("전략 탐색·검증 리포트는 매매옵션을 끄고 전체전략을 다시 실행한 뒤 저장해 주세요.")
            return
        popup = Popup(title="레포트 작성 중", content=wrap("통계 검정과 필터 검증까지 계산합니다. 몇 분 걸릴 수 있습니다.", 13, (1, 1, 1, 1)),
                      size_hint=(0.9, 0.3), auto_dismiss=False)
        popup.open()
        name = "전략_탐색검증_리포트_%s.docx" % datetime.now().strftime("%Y-%m-%d_%H%M")
        temp = os.path.join(app.user_data_dir, "report.docx")
        if single:
            title = single[1].replace("/", "_").replace(" ", "")
            name = "%s_종합레포트_%s.docx" % (title, datetime.now().strftime("%Y-%m-%d_%H%M"))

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
                import reports as report_docx; import reports as report_rank; import analysis as unified
                import plan_report
                info = plan_report.prepare(unified, res, data, app.user_data_dir, app.chase_off,
                                           app._saved_opts(), app._load_frozen(), keep=single and single[0])
                dates = [d["date"] for d in data["market"]]
                cond = "%s ~ %s (%d거래일) · 지연 %s분 · 슬리피지 %s틱 · 수수료 %s · 손익: 봇 조건 재현" % (
                    dates[0], dates[-1][5:], len(dates), res.get("delay", "-"), res.get("slip", "-"),
                    report_docx.FEE_TEXT)
                if single:
                    import solo_report
                    judged, errors = None, {}
                    try:
                        judged = unified.judge(info["raw"], single[0])
                    except Exception as e:
                        traceback.print_exc()
                        errors["judged"] = "%s: %s" % (type(e).__name__, e)
                    filters = None
                    try:
                        filters = solo_report.filter_rows(unified, res, info, single[0], dates, app.user_data_dir)
                    except Exception as e:
                        traceback.print_exc()
                        errors["filters"] = "%s: %s" % (type(e).__name__, e)
                    solo_report.make(temp, info, cond, single[0], judged, filters, errors=errors)
                else:
                    import guide_report      # 전략 탐색·검증 프롬프트 V2 규격
                    guide_report.make(temp, info, cond)
            except BaseException as e:
                traceback.print_exc()
                err = "%s: %s" % (type(e).__name__, e)
            Clock.schedule_once(lambda dt: finish(err))

        keep_awake.Thread(target=work, daemon=True).start()

    def freeze():
        """가장 최근 리포트의 후보를 확인받아 확정 판정 대상으로 동결한다."""
        from kivy.uix.popup import Popup
        from kivy.uix.scrollview import ScrollView
        try:
            import guide_report
            plan = guide_report.freeze_candidates(app.user_data_dir, replace=True, dry=True)
        except Exception as e:
            traceback.print_exc()
            app._notice("후보 동결: %s" % e)
            return
        titles = (("동결", "새로 동결"), ("교체", "교체하면 확정 구간이 새로 시작"), ("유지", "이미 동결(그대로)"))
        lines = []
        for key, title in titles:
            if plan[key]:
                lines += ["[%s %d건]" % (title, len(plan[key]))] + plan[key]
        box = ui["BoxLayout"](orientation="vertical", spacing=dp(8))
        view = ScrollView(do_scroll_x=False)
        inner = ui["BoxLayout"](orientation="vertical", size_hint_y=None)
        inner.bind(minimum_height=inner.setter("height"))
        inner.add_widget(wrap("\n".join(lines), 13, (1, 1, 1, 1)))
        view.add_widget(inner)
        box.add_widget(view)
        popup = Popup(title="후보 동결", content=box, size_hint=(0.92, 0.85))

        def run(replace):
            popup.dismiss()
            try:
                got = guide_report.freeze_candidates(app.user_data_dir, replace=replace)
                app._notice("동결 %d건 · 교체 %d건. 확정 판정은 다음 거래일 자료부터입니다." % (len(got["동결"]), len(got["교체"])))
            except Exception as e:
                traceback.print_exc()
                app._notice("후보 동결 실패: %s" % e)

        choices = []
        if plan["동결"]:
            choices.append(("빈 칸만 동결", lambda: run(False)))
        if plan["교체"]:
            choices.append(("교체까지 동결", lambda: run(True)))
        for label, fn in choices + [("닫기", popup.dismiss)]:
            line = ui["BoxLayout"](size_hint_y=None, height=dp(44))
            button(line, label, ui["C_BLUE"] if label != "닫기" else ui["C_BTN"], fn)
            box.add_widget(line)
        popup.open()

    def choose(data, k):
        """전략을 고르면 그 전략의 종합레포트를 만든다."""
        from kivy.uix.popup import Popup
        from kivy.uix.scrollview import ScrollView
        box = ui["BoxLayout"](orientation="vertical", size_hint_y=None, spacing=dp(6))
        box.bind(minimum_height=box.setter("height"))
        view = ScrollView(do_scroll_x=False)
        view.add_widget(box)
        popup = Popup(title="Report", content=view, size_hint=(0.92, 0.85))

        def go(key, label):
            popup.dismiss()
            save(None, data, k, (key, label))

        for r in data["rows"] + data.get("hidden_rows", []):
            line = ui["BoxLayout"](size_hint_y=None, height=dp(44))
            label = r.get("name") or r["key"]
            button(line, label, ui["C_BTN"], lambda key=r["key"], label=label: go(key, label))
            box.add_widget(line)
        popup.open()

    def draw():
        root.clear_widgets()
        root.add_widget(text("랭킹 전략 모음", 20, ui["C_TEAL"], bold=True, h=32))
        bar = ui["BoxLayout"](size_hint_y=None, height=dp(44), spacing=dp(6))
        root.add_widget(bar)
        for t in TOPS:
            button(bar, "TOP %d" % t, ui["C_BLUE"] if t == state["top"] else ui["C_BTN"],
                   lambda t=t: (state.update(top=t), draw()))
        exclude_chips(ui, root, draw)
        daily = ui["BoxLayout"](size_hint_y=None, height=dp(40))
        root.add_widget(daily)
        daily.spacing = dp(6)
        button(daily, "일봉 CSV 불러오기", ui["C_BTN"], app.pick_daily)
        button(daily, "후보 동결", ui["C_BTN"], freeze)
        if not app.trade_res:
            root.add_widget(wrap("전체전략 화면에서 먼저 실행해 주세요.", 13, ui["C_MUTED"]))
            return
        data = app.trade_res.get("all", app.trade_res)
        k = app.trade_amount / data["capital"]
        a = pick_analyze(data, k, state["top"])
        button(bar, "선정 레포트 저장", ui["C_BLUE"], lambda: save(a, data, k), size_hint_x=2)
        button(bar, "개별 레포트", ui["C_BLUE"], lambda: choose(data, k), size_hint_x=2)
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
             [[n] + [won(x) for x in _stat(a["series"][m]) + tuple(sum(y) for y in _sides(a["series"][m], a["ups"]))] for n, m in zip(mark, a["members"])],
             [110, 58, 58, 58, 58], pick, bold)

    scr.bind(on_pre_enter=lambda *_: draw())
    return scr


# ======================================================================
# 원본: consensus_pick.py
# 합의매매 비교 화면: 랭킹(5일·10일 × 6기준)별로 고른 전략에 합의 옵션 ON/OFF 결과를 비교한다.
# ON  : 모두 같은 방향 = 100% / 50% 초과 = 1/3 / 50% 이하 = 보유 금지
# OFF : 같은 전략들의 균등분할 손익
# 직전 구간 랭킹으로 고른 전략을 다음 구간에 적용한다(사후 선택 없음).
# ======================================================================
PARTIAL = 1.0 / 3.0
FEE = 0.000037       # 편도 0.0037% (core.py 와 같음)
CHASE = 0.01         # 추격금지: 당일 첫 지수 대비 +1%
MAX_BUYS = 2         # 하루 신규 진입 한도 (live_rules.MAX_ENTRIES 와 같음)


def _sec(t):
    """'HH:MM' 또는 'HH:MM:SS' -> 0시 기준 초."""
    p = [int(x) for x in str(t).split(":")]
    return p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0)



def weight_of(dirs):
    """구성 전략 방향(+1/-1/0) -> (상품, 투자 비중). 무포지션 전략도 분모에 넣는다."""
    n = len(dirs)
    for d, side in ((1, "L"), (-1, "I")):
        c = dirs.count(d)
        if c == n:
            return side, 1.0
        if 2 * c > n:
            return side, PARTIAL
    return None, 0.0


def sim_day(day_px, members, delay, slip, chase):
    """하루 손익(투자금 대비 비율), 신규 진입 수. members = 전략별 거래 [상품, 진입, 청산, 수량, 손익]."""
    tss, k, inv, idx, close = day_px
    if not tss or len(members) < 2:
        return 0.0, 0
    series = {"L": k, "I": inv}

    def px(side, sec):
        i = bisect_right(tss, sec)
        return series[side][i - 1] if i else None

    tick = lambda p: 1 if p < 2000 else 5
    final = int(tss[-1]) // 60 * 60
    trades = [[(s, _sec(i), _sec(o), q * (px(s, _sec(i) + 59) or 0)) for s, i, o, q, _ in day] for day in members]
    events = sorted({t for day in trades for _s, i, o, _w in day for t in (i, o) if t < final})
    first = next((x for x in idx if x), None)
    side, held, units, cost, ret, buys = None, 0.0, 0.0, 0.0, 0.0, 0

    def sell(part, price):
        nonlocal units, cost, ret
        ret += units * part * price * (1 - FEE) - cost * part
        units *= 1 - part
        cost *= 1 - part

    for t in events:
        dirs = []
        for day in trades:
            net = sum(w if s == "L" else -w for s, i, o, w in day if i <= t < o)
            dirs.append((net > 1e-9) - (net < -1e-9))
        new, w = weight_of(dirs)
        if new == "L" and chase and first and (side != "L" or w > held):     # 추격금지: 매수·증액만 막는다
            i = bisect_right(tss, t)
            if i and idx[i - 1] and idx[i - 1] / first - 1 >= CHASE - 1e-12:
                new, w = ("L", held) if side == "L" else (None, 0.0)
        if new == side and abs(w - held) < 1e-9:
            continue
        if side and (new != side or w < held):
            price = px(side, t + delay * 60)
            if not price:
                continue
            sell(1.0 if new != side else 1 - w / held, price - slip * tick(price))
            if new != side:
                side, held = None, 0.0
            else:
                held = w
        if new and (new != side or w > held):
            price = px(new, t + delay * 60)
            if not price or (new != side and buys >= MAX_BUYS):
                continue
            buys += new != side
            add = w - held
            buy = price + slip * tick(price)
            units += add / (buy * (1 + FEE))
            cost += add
            side, held = new, w
    if side:
        sell(1.0, close.get(side) or px(side, tss[-1]))
    return ret, buys


def universe(data, series):
    """장중 거래 시각이 있는 전략만(메인 전략은 거래 내역이 없어 제외). {이름: 키}"""
    keys = {r["name"]: r["key"] for r in data["rows"] + data.get("hidden_rows", [])}
    out = {}
    for name in series:
        key = keys.get(base(name), "")
        if key and not key.startswith("M:") and any((r.get(key) or {}).get("tr") for r in data["recs"].values()):
            out[name] = key
    return out


def choose(order, keys, top):
    """순위 순으로 겹치지 않는 전략 top 개."""
    group = []
    for name in order:
        if not any(conflict(keys[name], keys[g]) for g in group):
            group.append(name)
        if len(group) >= top:
            break
    return group


def compare(data, res, amount, top, exclude=None):
    """[dict(size, mode, on, off, on_mdd, off_mdd, count, blocks, next)] (손익 단위 원)"""
    dates, series = series_of(data, amount / data["capital"])
    series = _merge_twins(series)
    keys = universe(data, series)
    series = {n: series[n] for n in keys}
    px, cache, out = res.get("px") or {}, {}, []
    for size in SIZES:
        for mode in MODES:
            r = keep_analyze(dates, series, size, mode, max(len(series), 1), exclude)
            start = len(dates) % size
            on, off, blocks, count = [], [], [], 0
            for b in range(1, len(r["spans"])):
                group = choose(r["picks"][b - 1], keys, top)
                lo = start + b * size
                x, y = [], []
                for i in range(lo, lo + size):
                    d = dates[i]
                    if d not in px or len(group) < 2:
                        x.append(0.0)
                        y.append(0.0)
                        continue
                    tag = (d, tuple(keys[n] for n in group))
                    if tag not in cache:
                        members = [(data["recs"].get(d, {}).get(k) or {}).get("tr", []) for k in tag[1]]
                        cache[tag] = sim_day(px[d], members, res["delay"], res["slip"], res.get("chase"))
                    x.append(cache[tag][0] * amount)
                    count += cache[tag][1]
                    y.append(sum(series[n][i] for n in group) / len(group))
                on += x
                off += y
                blocks.append((dates[lo], dates[lo + size - 1], sum(x), sum(y), len(group)))
            (a, am), (c, cm) = _stat(on), _stat(off)
            out.append(dict(size=size, mode=mode, on=a, on_mdd=am, off=c, off_mdd=cm, count=count, blocks=blocks,
                            next=choose(r["picks"][-1], keys, top) if r["picks"] else []))
    return out


def agree_build(app, ui):
    scr = ui["Screen"](name="consensus")
    scroll = ui["ScrollView"](do_scroll_x=False, bar_width=0)
    root = ui["_column"](padding=[ui["dp"](16)] * 4, spacing=10)
    scroll.add_widget(root)
    scr.add_widget(scroll)
    state = {"top": TOPS[0], "size": SIZES[0], "mode": MODES[0], "key": None, "rows": None, "busy": False, "err": ""}
    dp, sp, text, wrap, btn = (ui[x] for x in ("dp", "sp", "_text", "_wrap", "_btn"))

    def chips(key, values, label):
        box = ui["BoxLayout"](size_hint_y=None, height=dp(40), spacing=dp(6))
        for v in values:
            on = state[key] == v
            b = btn(label % v, ui["C_BLUE"] if on else ui["C_BTN"], radius=10, font_size=sp(13))
            b.color = ui["C_ON"] if on else ui["C_TEXT"]
            b.bind(on_release=lambda w, v=v: (state.update({key: v}), draw()))
            box.add_widget(b)
        root.add_widget(box)

    def table(head, rows, widths, bold=()):
        from kivy.core.window import Window
        root.add_widget(ui["make_table"](head, rows, widths, bold_rows=bold, fit=Window.width - dp(32)))

    def start(key, res, data, amount, top):
        from kivy.clock import Clock
        state.update(busy=True, err="")

        def work():
            rows, err = None, ""
            try:
                rows = compare(data, res, amount, top)
            except Exception as e:
                traceback.print_exc()
                err = "%s: %s" % (type(e).__name__, e)

            def done(dt):
                state.update(busy=False, rows=rows, err=err, key=key)
                draw()
            Clock.schedule_once(done)

        keep_awake.Thread(target=work, daemon=True).start()

    def draw():
        root.clear_widgets()
        root.add_widget(text("합의매매 비교", 20, ui["C_TEAL"], bold=True, h=32))
        root.add_widget(wrap("ON: 모두 같은 방향 100% · 50%% 초과 1/3 · 50%% 이하 매매 금지\nOFF: 같은 전략 균등분할\n"
                             "직전 5일·10일 랭킹으로 고른 전략을 다음 구간에 적용. 거래 내역이 없는 메인 전략은 제외." .replace("%%", "%"), 12, ui["C_MUTED"]))
        chips("top", TOPS, "TOP %d")
        res = app.trade_res
        if not res:
            root.add_widget(wrap("전체전략 화면에서 먼저 실행해 주세요.", 13, ui["C_MUTED"]))
            return
        key = (id(res), app.trade_amount, state["top"], tuple(sorted(EXCLUDE)))
        if state["key"] != key:
            if not state["busy"]:
                start(key, res, res.get("all", res), app.trade_amount, state["top"])
            root.add_widget(wrap("계산 중…", 13, ui["C_GOLD"]))
            return
        if state["err"]:
            root.add_widget(wrap("계산 실패: %s" % state["err"], 13, ui["C_TEXT"]))
            return
        rows = state["rows"]
        root.add_widget(text("옵션 ON / OFF (굵은 행 = ON 손익이 큼)", 14, ui["C_GOLD"], bold=True, h=24))
        table(["간격", "기준", "ON손익", "ON MDD", "OFF손익", "OFF MDD", "차이", "진입"],
              [["%d일" % r["size"], r["mode"], won(r["on"]), won(r["on_mdd"]), won(r["off"]), won(r["off_mdd"]),
                won(r["on"] - r["off"]), str(r["count"])] for r in rows],
              [30, 62, 56, 52, 56, 52, 54, 32], [i for i, r in enumerate(rows) if r["on"] > r["off"]])
        chips("size", SIZES, "%d일 간격")
        chips("mode", MODES[:3], "%s")
        chips("mode", MODES[3:], "%s")
        r = next(r for r in rows if r["size"] == state["size"] and r["mode"] == state["mode"])
        root.add_widget(text("다음 구간 구성 (%d개)" % len(r["next"]), 14, ui["C_GOLD"], bold=True, h=24))
        root.add_widget(wrap("\n".join("%d. %s" % (i, n) for i, n in enumerate(r["next"], 1)) if len(r["next"]) >= 2
                             else "2개 미만 · 매매 없음", 13, ui["C_TEXT"]))
        root.add_widget(text("구간별 손익", 14, ui["C_GOLD"], bold=True, h=24))
        table(["구간", "전략", "ON", "OFF"], [["%s~%s" % (a[5:], b[5:]), str(n), won(x), won(y)]
                                          for a, b, x, y, n in reversed(r["blocks"])], [110, 40, 70, 70])

    scr.bind(on_pre_enter=lambda *_: draw())
    return scr
