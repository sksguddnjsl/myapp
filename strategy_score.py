# -*- coding: utf-8 -*-
"""전략 중복 판정과 100점 채점 (순수 함수, kivy 불필요).

배점: 수익 25 · 위험 25 · 상승/하락 균형 15 · 전/중/후반 안정 20 · 비용 여유 15
균형 = 상승일·하락일 평균 중 약한 쪽의 크기(전략 중 최고 대비). 안정 = 전/중/후반 중 가장 약한 구간의 수익 금액(전략 중 최고 대비).
비용 여유의 거래금액은 실제 매매 비중으로 센다.
등급: A 75+ · B 65+ · C 50+ · D 50 미만 · 제외 = 총손익 0 이하
"""
import re
import engine

# 봇 재현 키 -> 메인화면(engine) 이름. 같은 규칙을 두 코드로 계산한 것이다.
_BOT = {"s15": "B", "s15a": "B-1", "s15b": "B-2", "s15c": "B-3", "s15d": "B-4", "amom": "A2", "amom_a1": "A1"}
_NAME = {"개인지수": "pcf", "조합4개": "s15", "1.개외기/수급": "s15a", "2.개반외기/수급": "s15b", "3.개반/수급": "s15c", "조합4개 4.지수/1.0%": "s15d", "지수/0.2%": "amom", "4.지수/1.0%": "amom_a1", "개반/3구간": "pce", "외기.30분/종가": "M:D", "전일손실/50%": "M:1"}
_LEG_WEIGHT = {"s15": 0.25}          # 4분할 전략의 거래 1건 = 투자금의 1/4


# 키만 다르고 규칙이 같은 봇 전략: {뺄 키: 남길 키}
SAME = {"s15d": "amom_a1", "swhandx": "swx", "swflhx": "swflx", "swpghx": "swpgx"}


def canon(key):
    """키를 engine 이름으로 통일."""
    return key[2:] if key.startswith("M:") else _BOT.get(key, key)


def name_key(name):
    """랭킹 화면의 표시 이름 -> 키 ('메인 B' -> 'M:B', '2.개반외기/수급' -> 's15b', '... 외1' 은 떼고 판단)."""
    name = re.sub(r"( 외\d+)+$", "", name)      # "메인 외기/종가" 는 자르지 않는다
    return "M:" + engine.key_of(name[3:]) if name.startswith("메인 ") else _NAME.get(name, name)


def conflict(a, b):
    """한 조합에 같이 넣으면 안 되는 두 키: 같은 전략, B 와 그 변형·구성 요소, D 계열."""
    x, y = canon(a), canon(b)
    if x == y or engine._conflict(x, y):
        return True
    a, b = ("s15d" if k == "amom_a1" else k for k in (a, b))      # A1 모멘텀은 조합4개 의 한 레그
    return a == b or engine._conflict(canon(a), canon(b))


def aliases(keys):
    """봇 재현본이 함께 있는 메인 전략 키(순위·점수에서 뺄 것). 실매매와 같은 봇 쪽을 남긴다."""
    have = {_BOT[k] for k in keys if k in _BOT}
    if not getattr(engine, "B4_A1", False):      # engine 의 B-4 가 전략14 이면 B·B-4 는 봇과 다른 전략
        have -= {"B", "B-4"}
    return {k for k in keys if k.startswith("M:") and k[2:] in have}


def duplicates(keys):
    """목록·순위·조합에서 뺄 키(메인/봇 중복 + SAME). 남길 쪽이 있을 때만 뺀다."""
    keys = set(keys)
    return aliases(keys) | {k for k, keep in SAME.items() if k in keys and keep in keys}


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
    dd = -engine.mdd(v)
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
    top = max((sum(v) for v in same), default=0.0)
    weak = max((weak_side(v, ups) for v in same), default=0.0)
    third = max((weak_third(v) for v in same), default=0.0)
    out = []
    for v, items in same.items():
        s = score_one(list(v), ups, items[0][1] or None, data["capital"], top, weak, third)
        s["name"] = items[0][0] + (" 외%d" % (len(items) - 1) if len(items) > 1 else "")
        out.append(s)
    out.sort(key=lambda s: (s["grade"] == "제외", -s["score"]))
    return out


HEAD = ("순위", "전략", "점수", "등급", "수익", "위험", "균형", "안정", "비용", "총손익", "MDD")


def table(data, k=1.0):
    return [(str(i), s["name"], "%.0f" % s["score"], s["grade"]) +
            tuple("%.0f" % s[c] for c in ("profit", "risk", "balance", "stable", "fee")) +
            tuple("%.0f" % (s[c] * k) for c in ("total", "mdd"))
            for i, s in enumerate(score_all(data), 1)]


def report(data, k=1.0):
    rows = table(data, k)
    if not rows:
        return "=== 전략 점수 ===\n거래일이 9일 미만이라 채점하지 않습니다."
    return "\n".join(["=== 전략 점수 (100점 · 수익25 위험25 균형15 안정20 비용15) ===", "\t".join(HEAD)] +
                     ["\t".join(r) for r in rows])
