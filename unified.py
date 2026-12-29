# -*- coding: utf-8 -*-
"""메인화면 장중 전략을 실매매(봇) 재현값으로 통합한다. engine.run_backtest(override=...) 입력을 만든다."""
import threading, traceback
import engine, strategy_score, trading_bridge

LOCK = threading.Lock()          # trading_bridge.run_all 은 봇 모듈 값을 바꾸므로 한 번에 하나만
BOT = {"B": "s15", "B-1": "s15a", "B-2": "s15b", "B-3": "s15c", "B-4": "s15d", "A1": "amom_a1", "A2": "amom", "pce": "pce"}
CHASE = ("2", "1+2")             # 추격금지를 켠 재현이 필요한 전략
W = 0.5                          # 전일 조합4개 손실일의 지수/0.2% 비중


def run_all(*a, **k):
    with LOCK:
        return trading_bridge.run_all(*a, **k)


def better_off(on, off, days):
    """앞 절반과 뒤 절반 모두에서 OFF 손익이 ON 보다 클 때만 True. on/off = {날짜: 손익}."""
    if len(days) < 10:
        return False
    half = len(days) // 2
    return all(sum(off.get(d, 0.0) for d in part) - sum(on.get(d, 0.0) for d in part) > 0.5
               for part in (days[:half], days[half:]))


def auto_chase(path, delay, slip, cache_dir=None, progress=None):
    """전략별 추격금지 자동 판정. 반환 (해제할 키 집합, {True: ON 재현, False: OFF 재현}). 전체 자료 기간 기준."""
    delay, slip = min(20, max(0, int(delay))), max(0, int(slip))
    say = progress or (lambda s: None)
    runs = {flag: run_all(path, progress=lambda s, f=flag: say("추격금지 %s 비교 · %s" % ("ON" if f else "OFF", s)),
                          delay=delay, slip=slip, cache_dir=cache_dir, chase=flag) for flag in (True, False)}
    days = [d["date"] for d in runs[True]["market"]]

    def daily(run, key):
        return {d: r[key].get("pnl", 0.0) for d, r in run["recs"].items() if key in r}

    keys = {k for r in runs[True]["recs"].values() for k in r} - {"s15"}      # 조합4개 는 하위 전략을 따른다
    off = {k for k in keys if better_off(daily(runs[True], k), daily(runs[False], k), days)}
    try:                                    # 종가 매수 규칙은 봇 재현이 없어 engine 으로 비교
        raw = engine.load_cached(path, cache_dir=cache_dir, progress=say)
        res = {flag: engine.run_backtest(raw, ["규칙1", "규칙2"], delay=delay, slip=slip, chase=flag) for flag in (True, False)}
        for name in ("규칙1", "규칙2"):
            v = {flag: {d["date"]: d["vals"][name] for d in res[flag]["daily"]} for flag in res}
            if better_off(v[True], v[False], res[True]["dates"]):
                off.add("M:" + name)
    except Exception:
        traceback.print_exc()
    return off, runs


def build(path, want, delay, slip, chase, cache_dir=None, progress=None, off=(), runs=None):
    """off = 추격금지를 해제할 전략(2·1+2 는 규칙 자체라 제외). want = 필요한 전략 키. 반환 {키: {"pnl","tr","turn": {날짜: 값}}} (100만원 기준)."""
    delay, slip = min(20, max(0, int(delay))), max(0, int(slip))
    runs = dict(runs or {})          # 이미 재현한 결과가 있으면 다시 계산하지 않는다

    def get(flag):
        if flag not in runs:
            say = (lambda s: progress(("추격금지 " if flag else "") + s)) if progress else None
            runs[flag] = run_all(path, progress=say, delay=delay, slip=slip, cache_dir=cache_dir, chase=flag)
        return runs[flag]

    def take(flag, key):
        r = get(flag)
        if key in r["errors"] or "s15/amom" in r["errors"] and key != "pce":
            raise ValueError("봇 재현 실패(%s): %s" % (key, r["errors"].get(key) or r["errors"]["s15/amom"]))
        k = engine.CAPITAL / r["capital"]
        out = {"pnl": {}, "tr": {}, "turn": {}}
        for d in r["market"]:
            rec = r["recs"].get(d["date"], {}).get(key)
            if rec is None:
                continue
            day = d["date"]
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

    def take_b(flag):
        """조합4개. 하위 전략 중 추격금지를 해제한 것이 있으면 4개를 각각 설정대로 가져와 1/4 씩 합친다."""
        legs = ("B-1", "B-2", "B-3", "B-4")
        if not (flag and set(legs) & set(off)):
            return take(flag, "s15")
        parts = [take(n not in off, BOT[n]) for n in legs]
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
            res[key] = take(True, "s15")
        elif key in ("1", "1+2"):
            res[key] = blend(take(True, "s15") if key == "1+2" else take_b(bool(chase)),
                             take(bool(chase) and "A2" not in off, "amom"))
    return res
