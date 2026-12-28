# -*- coding: utf-8 -*-
"""메인화면 장중 전략을 실매매(봇) 재현값으로 통합한다. engine.run_backtest(override=...) 입력을 만든다."""
import threading
import engine, strategy_score, trading_bridge

LOCK = threading.Lock()          # trading_bridge.run_all 은 봇 모듈 값을 바꾸므로 한 번에 하나만
BOT = {"B": "s15", "B-1": "s15a", "B-2": "s15b", "B-3": "s15c", "B-4": "s15d", "A1": "amom_a1", "A2": "amom", "pce": "pce"}
CHASE = ("2", "1+2")             # 추격금지를 켠 재현이 필요한 전략
W = 0.5                          # 전일 수급4개 손실일의 지수0.2% 비중


def run_all(*a, **k):
    with LOCK:
        return trading_bridge.run_all(*a, **k)


def build(path, want, delay, slip, chase, cache_dir=None, progress=None):
    """want = 필요한 전략 키. 반환 {키: {"pnl","tr","turn": {날짜: 값}}} (100만원 기준)."""
    delay, slip = min(20, max(0, int(delay))), max(0, int(slip))
    runs = {}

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

    res = {}
    for key in want:
        if key in BOT:
            res[key] = take(bool(chase), BOT[key])
        elif key == "2":
            res[key] = take(True, "s15")
        elif key in ("1", "1+2"):
            res[key] = blend(take(bool(chase) or key == "1+2", "s15"), take(bool(chase), "amom"))
    return res
