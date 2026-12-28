# -*- coding: utf-8 -*-
"""실매매 기본 규칙을 재현 기록에 적용한다(봇 main_trading.py 의 기본값)."""
MAX_ENTRIES = 2
B8B_LOSS_KRW = 15000
CHASE_BP = 100.0         # 추격금지: 당일 첫 지수 대비 +1%
_F = ("m5", "m7", "m11")

def _limit(key, tr):
    out, entries = [], set()
    for t in sorted(tr, key=lambda t: t[1]):
        if t[1] not in entries and len(entries) >= MAX_ENTRIES:
            continue
        if key == "b8b" and sum(x[4] for x in out if x[2] <= t[1]) <= -B8B_LOSS_KRW:
            continue          # 신규 진입만 막는다
        entries.add(t[1])
        out.append(t)
    return out

def _rec(tr, old):
    p = [t[4] for t in tr]
    return dict(old, tr=tr, pnl=sum(p), trades=len(tr), wins=sum(x > 0 for x in p), losses=sum(x < 0 for x in p),
                wq=sum(t[3] for t in tr if t[4] > 0), tq=sum(t[3] for t in tr),
                long=sum(t[4] for t in tr if t[0] == "L"), inv=sum(t[4] for t in tr if t[0] == "I"))

def apply(days):
    """SW 계열은 여러 레그를 합친 기록이라 건드리지 않는다."""
    for recs in days.values():
        for key in list(recs):
            if not key.startswith("sw") and key != "s15":
                recs[key] = _rec(_limit(key, recs[key]["tr"]), recs[key])
        legs = [recs[k] for k in ("s15a", "s15b", "s15c", "s15d") if k in recs]
        if "s15" in recs and len(legs) == 4:
            recs["s15"] = _rec([[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for r in legs for t in r["tr"]], recs["s15"])

def split(m, key, points, tss, halts, hist, spec, ref_n):
    """분산 전략: 청산필터, 청산 후 대기, 당일 손실 -2% 중지, 1/3 비중."""
    want, i, pos, ent, cool, out = 0, 0, 0, 0, 0, []
    for sec in range(m._secs("09:50:00"), m._secs("15:19:00") + 1, 60):
        while i < len(hist) and hist[i][0] <= sec:
            want, i = hist[i][1], i + 1
        new = want
        if pos and want == pos and m._cx_exit_reason(points, sec, pos, ent, spec):
            new, cool = 0, sec + spec["cooldown_min"] * 60
        if new and new != pos and sec < cool:
            new = 0
        if new != pos:
            out.append((sec, new, 1.0))
            pos, ent = new, sec
    kept = []
    for t in sorted(m._rb_run_changes(points, tss, halts, out), key=lambda t: t["t_in"]):
        done = sum(x["pnl"] for x in kept if x["t_out"] <= t["t_in"])
        if not ref_n or done > -ref_n * spec["loss_limit_pct"] / 100:
            kept.append(t)
    w = spec["qty_mult"]
    return m._rb_rec([dict(t, qty=t["qty"] * w, pnl=t["pnl"] * w) for t in kept])

def text(key):
    if key.startswith("M:"):
        name = key[2:]
        if name.startswith(("D", "규칙")):
            return "종가 매수 전략: 하루 매수 제한의 영향 없음(실매매 미지원)"
        if name.startswith("최적"):
            return "구성 전략별 매수 제한을 적용한 손익의 평균"
        return "하루 매수: %d회 (4분할 레그·지수0.2%% 혼합분 각각)" % MAX_ENTRIES
    if key.startswith("sw"):
        return "SW 계열: 매수 횟수 제한 미적용(합산 기록)"
    s = "하루 매수: %d회" % MAX_ENTRIES + (" (4분할 레그별)" if key == "s15" else "")
    if key == "b8b":
        s += "\n당일 손실한도: %s원(신규 진입 중지)" % format(B8B_LOSS_KRW, ",")
    if key in _F:
        s += "\n청산필터: 이격 1.5% · 20분 역방향 1.25% · 대기 10분\n손실한도: 2% · 비중 1/3"
    return s
