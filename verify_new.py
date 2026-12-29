# -*- coding: utf-8 -*-
"""engine.py(신규)가 기준값을 재현하는지 확인. engine.py, strategy15.py, strategy_amom.py, 통합_일별자료.xlsx와 같은 폴더에서 실행.
v48: 기본 지연·슬리피지가 1·1 로 바뀌어 종전 기준값 점검은 0·0 을 명시. 독립 구현 대조 추가.
(2026-12-22): 자료가 매일 늘어나도 점검이 건너뛰지 않게 58일 점검을 end_date=12-18 로 고정. 구간 선택 일치·B 분해·D2/B-n 회귀 점검 추가, 자료 점검 결과 출력.
v47 (2026-12-23): 종전 기준값은 종전 체결 규칙(rules(False))으로 점검, 새 규칙 회귀값(REG47) 추가.
v46 (2026-12-20): 머리말 갱신, 공식 종가 일수에서 개장 순연일 제외(57일), 총손익 외 거래수·상승/하락 일수 확인 추가. 기준값은 v45와 같다.
v45 (2026-12-19): 공식 시가(D 매도가, 48일)·공식 종가(57일, 개장 순연일 11-19 제외)를 적용한 v45 기준값(§6-34)으로 갱신.
 - 구 기준(OFFICIAL_CLOSE=False)은 v44 값(격자 값만)을 재현해야 한다. 허용오차는 모두 2원(둘 다 같은 규칙이라 원 단위로 일치한다).
 - pce 는 별도로 표시한다: 엔진 JSON(run_report_all.py) 기준과 8일이 달라 합계가 크게 다르다(아래 PCE_NOTE). 종료 코드: 0=모두 일치, 1=핵심 불일치, 2=pce 만 불일치."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine

engine.D_BOTH_ONLY = False    # D 기준값은 종전 매수 조건의 값
engine.B4_A1 = False      # 아래 기준값은 B-4 = 전략14 구성으로 만든 값
engine.D_BY_BUY = False    # 기준값은 D 계열 손익을 매도일에 적던 때의 값
path = sys.argv[1] if len(sys.argv) > 1 else "통합_일별자료.xlsx"
raw = engine.load_cached(path, cache_dir=os.path.dirname(os.path.abspath(path)), progress=print)
OPT = ["B", "1", "2", "1+2", "A1", "A2", "D", "규칙1", "규칙2", "pce"]
TOL = 2

# 구 기준(격자 값만) = v44 §6-33. 51일(~12-09), 54일(~12-14)
REF_OLD = {
    "2026-12-09": {"B": 425235, "1": 455196, "2": 473293, "1+2": 475056, "A1": 458130, "A2": 369799,
                   "D": 247708, "규칙1": 225704, "규칙2": 269711},
    "2026-12-14": {"B": 428299, "D": 256308, "규칙1": 224097, "규칙2": 288519},
}
# 신 기준 = v45 §6-34 (공식 시가·종가)
REF_NEW = {
    "2026-12-09": {"B": 426206, "1": 464972, "2": 463636, "1+2": 464717, "A1": 461923, "A2": 360395, "D": 237468, "규칙1": 215510, "규칙2": 259426},
    "2026-12-14": {"B": 430359, "1": 466370, "2": 478701, "1+2": 475086, "A1": 467841, "A2": 350577, "D": 241926, "규칙1": 207387, "규칙2": 276466},
    "2026-12-17": {"B": 448877, "1": 483842, "2": 496688, "1+2": 492027, "A1": 483354, "A2": 325463, "D": 266356, "규칙1": 229921, "규칙2": 302792},
    "2026-12-18": {"B": 444448, "1": 471431, "2": 492258, "1+2": 479616, "A1": 471070, "A2": 305071, "D": 267000, "규칙1": 229722, "규칙2": 304278},
}
# pce 기준: run_report_all.py 엔진의 pce 일손익을 100만원 환산한 합(v44·v45 같음)
REF_PCE = {"2026-12-09": 191067, "2026-12-14": 197743, "2026-12-18": 179392}
PCE_NOTE = ("pce: engine.py 의 sim_pce 는 8일(10-12, 10-14, 10-20, 11-18, 11-19, 11-26, 12-07, 12-09)에서 기준과 달라 "
            "합계가 약 -66,000원(-35%) 낮다. 3주 환산 방식 차이(약 -0.2%)로는 설명되지 않는다. 원인 조사 전까지 pce 값은 기준으로 쓰지 않는다.")


def check(title, REF, ref_pce=None):
    core, pce_ok = True, True
    print("\n#####", title, "#####")
    ends = sorted(set(REF) | set(ref_pce or {}))
    for end in ends:
        res = engine.run_backtest(raw, OPT, end_date=end, delay=0, slip=0)
        print("\n== %s까지 %d거래일 ==" % (end, res["n"]))
        for s, want in REF.get(end, {}).items():
            v = round(res["summary"][s]["total"])
            good = abs(v - want) <= TOL
            core &= good
            print("%-5s 계산 %10s  기준 %10s  차이 %+d  %s" % (s, "{:,}".format(v), "{:,}".format(want), v - want, "OK" if good else "불일치"))
        if ref_pce and end in ref_pce:
            v = round(res["summary"]["pce"]["total"]); want = ref_pce[end]
            good = abs(v - want) <= max(500, abs(want) * 0.01)
            pce_ok &= good
            print("%-5s 계산 %10s  기준 %10s  차이 %+d  %s" % ("pce", "{:,}".format(v), "{:,}".format(want), v - want, "OK" if good else "불일치(별도 표시)"))
    return core, pce_ok


def rules(v47):
    engine.HALT_FILL, engine.CLOSE_SLIP, engine.A_LAST_CLOCK = (True, False, 919) if v47 else (False, True, None)


rules(False)      # 아래 v44~v46 기준값은 종전 체결 규칙으로 만든 값
engine.OFFICIAL_CLOSE = False
c1, p1 = check("구 기준(격자 값만) - v44 기준값 재현", REF_OLD, {k: v for k, v in REF_PCE.items() if k != "2026-12-18"})
print("\n구 기준 핵심:", "모두 일치" if c1 else "불일치 있음")

engine.OFFICIAL_CLOSE = True
print("\n공식 종가 %d일 · 공식 시가 %d일 (개장 순연일 %s 는 ETF·지수 종가를 격자 값으로)" % (sum(1 for k in getattr(raw, "closes", {}) if k not in engine.SHIFT_NO_CLOSE), len(getattr(raw, "opens", {})), ", ".join(engine.SHIFT_NO_CLOSE)))
c2, p2 = check("신 기준(일별종가 시트, v45) - 51·54·57·58일", REF_NEW, REF_PCE)
print("\n신 기준 핵심:", "모두 일치" if c2 else "불일치 있음")

# (v46) 총손익만으로는 합계가 우연히 맞는 경우를 못 거르므로 §6-34 (4)의 58일 값(상승 26 / 하락 32, D 건수 22 / 30)도 대조한다.
# 자료가 늘어나도 항상 돌도록 12-18 까지로 고정한다.
END = "2026-12-18"
REG47 = {'B': 336590, 'B-1': 412751, 'B-2': 356015, 'B-3': 320411, 'B-4': 257184, '1': 345940, '2': 386919, '1+2': 332784, 'A1': 419139, 'A2': 167365}
r58 = engine.run_backtest(raw, OPT, end_date=END, delay=0, slip=0)
c3 = True


def same(name, got, want, tol=0):
    global c3
    ok = abs(got - want) <= tol
    c3 &= ok
    print("%-10s 계산 %s  기준 %s  %s" % (name, got, want, "OK" if ok else "불일치"))


print("\n##### 12-18 고정 추가 점검 #####")
same("거래일", r58["n"], 58)
same("상승일", r58["up_days"], 26)
same("하락일", r58["down_days"], 32)
same("규칙1 건수", r58["summary"]["규칙1"]["trades"], 22)
same("규칙2 건수", r58["summary"]["규칙2"]["trades"], 30)

# 아래 6개는 수정 전 engine.py 가 낸 값(독립 검증 아님). 값이 바뀌면 알아채기 위한 회귀 점검.
REG = {"B-1": 537631, "B-2": 528423, "B-3": 328610, "B-4": 383127, "D2": 264559, "D2x1": 364077}
rr = engine.run_backtest(raw, ["B"] + list(REG), end_date=END, delay=0, slip=0)
for k, want in REG.items():
    same(k, round(rr["summary"][k]["total"]), want, TOL)
same("B=평균", round(sum(rr["summary"]["B-%d" % i]["total"] for i in range(1, 5)) / 4), round(rr["summary"]["B"]["total"]), 1)

# 시작일을 지정해도 같은 날짜의 값은 전체 실행과 같아야 한다(D 이력, ① 첫날의 전일 손익).
RNG = ["B", "1", "2", "1+2", "A1", "A2", "D", "D2", "D2x1", "규칙1", "규칙2"]
full = engine.run_backtest(raw, RNG, end_date=END, delay=0, slip=0)
days = full["dates"]
loss_next = [days[i + 1] for i in range(len(days) - 1) if full["daily"][i]["vals"]["B"] < 0]
starts = sorted(set(["2026-11-04"] + loss_next[:6]))
ref = {d["date"]: d["vals"] for d in full["daily"]}
bad = []
for st in starts:
    part = engine.run_backtest(raw, RNG, start_date=st, end_date=END, delay=0, slip=0)
    bad += [(st, d["date"], s) for d in part["daily"] for s in RNG if abs(d["vals"][s] - ref[d["date"]][s]) > 0.5]
same("구간 불일치", len(bad), 0)
if bad:
    print("  예:", bad[:5])

# (v47) 실매매 체결 규칙. 아래 값은 수정한 engine.py 가 낸 값(독립 검증 아님, 값 변화 감지용)
rules(True)
print("\n##### v47 체결 규칙 · 12-18 고정 · 지연 1분 1틱 #####")
rn = engine.run_backtest(raw, list(REG47), end_date=END, delay=1, slip=1)
for k, want in REG47.items():
    same(k, round(rn["summary"][k]["total"]), want, TOL)

# (v48) 독립 구현 대조: 같은 1분 격자를 별도 코드에 넣어 일별 수익률이 같은지 본다.
#   1.개외기/수급·2.개반외기/수급·3.개반/수급·14 -> strategy15.py, A1·A2 -> strategy_amom.py 의 신호 함수(실매매가 쓰는 것).
#   대조 범위 밖: 거래정지 체결, 공식 종가, 지연·슬리피지, D 계열, 전처리(build_day).
import strategy15, strategy_amom


def amom_indep(day, p, fee):
    k, inv = day["k_raw"], day["inv_raw"]
    first = day["m0"] - 540
    mins = [m - first for m in strategy_amom.check_minutes(first, p["t0"], p["interval"]) if m <= 379]
    mins = [t for t in mins if t < day["n"] - 1]
    if not mins or k[mins[0]] is None:
        return 0.0
    cap, pos, ent = 1.0, 0, 0.0
    for t in mins:
        if k[t] is None or inv[t] is None:
            continue
        tg = strategy_amom.target_at(k[t], k[mins[0]], day["idx"][t], day["prev_close"], pos, p["k"], p["idx_filter"])
        if tg is None or tg == pos:
            continue
        if pos:
            cap *= (k if pos > 0 else inv)[t] / ent * (1 - fee)
        pos = tg
        if tg:
            ent = (k if tg > 0 else inv)[t]
            cap *= 1 - fee
    if pos:
        cap *= (k if pos > 0 else inv)[day["n"] - 1] / ent * (1 - fee)
    return cap - 1


engine.SLIP_TICKS = 0
engine.CLOSE_SLIP = False
legs = {"3'": "s15a", "7": "s15b", "8": "s15c"}       # s15d = A1 (아래 A1 대조가 담당)
diff, ndays = {}, 0
for d in engine.build_all(raw):
    day = dict(d, halts=[], k_close=None, inv_close=None, _cache=None)
    ndays += 1
    g = {"p": day["p"], "f": day["f"], "o": day["o"], "x": day["idx"]}
    for name, leg in legs.items():
        a = engine.sim_sub(day, name, fee=strategy15.COST)[0]
        b = strategy15._simulate_leg(leg, g, day["k"], day["inv"])
        if abs(a - b) > 1e-9:
            diff.setdefault(strategy15.LEG_SPECS[leg]["label"], []).append(day["date"])
    for name, p, kw in (("A2", strategy_amom.A2_PARAMS, {}),
                        ("A1", strategy_amom.A1_PARAMS, dict(interval=30, kpct=1.0, filt=False))):
        a = engine.sim_A(day, **kw)[0] / engine.CAPITAL
        if abs(a - amom_indep(day, p, engine.FEE)) > 1e-9:
            diff.setdefault(name, []).append(day["date"])
print("\n##### 독립 구현 대조 (%d일) #####" % ndays)
for name in ("1.개외기/수급", "2.개반외기/수급", "3.개반/수급", "A1", "A2"):
    bad_days = diff.get(name, [])
    print("%-6s %s" % (name, "OK" if not bad_days else "불일치 %d일: %s" % (len(bad_days), ", ".join(bad_days[:5]))))
c3 &= not diff

# 위 기준값은 전략14 구성. 현재(A1) 구성은 기준값이 없어 내부 일치만 점검한다.
engine.B4_A1 = True
rules(True)
cur = engine.run_backtest(raw, ["B", "B-1", "B-2", "B-3", "B-4", "A1", "1", "2", "1+2"], end_date=END, delay=1, slip=1)
print("\n##### 현재 구성(B-4 = A1) 내부 일치 #####")
same("B=평균", round(sum(cur["summary"]["B-%d" % i]["total"] for i in range(1, 5)) / 4), round(cur["summary"]["B"]["total"]), 1)
same("B-4=A1", round(cur["summary"]["B-4"]["total"]), round(cur["summary"]["A1"]["total"]), TOL)
for k in ("B", "1", "2", "1+2"):
    print("%-5s %s (참고값)" % (k, "{:,}".format(round(cur["summary"][k]["total"]))))

res = engine.run_backtest(raw, OPT + ["최적"], best=["2", "A1"])
print("\n" + engine.report(res))
print("\n자료 점검(알림이며 실패 아님): %s" % ("이상 없음" if not res["warnings"] else "%d건" % len(res["warnings"])))
if not (p1 and p2):
    print("\n※", PCE_NOTE)
sys.exit(1 if not (c1 and c2 and c3) else (2 if not (p1 and p2) else 0))
