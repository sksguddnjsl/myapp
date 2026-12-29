# -*- coding: utf-8 -*-
"""시험·검증 모음(실주문 없음). 통합: test_orders.py + verify_new.py + stress.py
사용: python checks.py orders
      python checks.py adopt [통합_일별자료.xlsx]   (채택 옵션을 봇이 읽는 파일로 저장)
      python checks.py verify [통합_일별자료.xlsx]
      python checks.py stress [통합_일별자료.xlsx] [--all]"""
import sys

CMD = sys.argv[1] if len(sys.argv) > 1 else ""
if CMD not in ("orders", "verify", "stress", "adopt"):
    sys.exit(__doc__)
del sys.argv[1]          # 아래 각 시험은 원래와 같은 인자를 받는다

if CMD == "orders":   # 원본: test_orders.py
    """주문 안전장치 시험(가짜 증권사, 실주문 없음). main_trading.py 와 같은 폴더에서 python test_orders.py"""
    import logging, os, sys, tempfile, types

    logging.disable(logging.CRITICAL)
    fake = types.ModuleType("kis_client_v2")
    fake.OrderAmbiguousError = type("OrderAmbiguousError", (Exception,), {})
    fake.__getattr__ = lambda name: (lambda *a, **k: None)
    sys.modules["kis_client_v2"] = fake          # 실제 클라이언트는 절대 불러오지 않는다
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import main_trading as m

    TMP = tempfile.mkdtemp()
    for n in dir(m):
        if n.endswith("_FILE") and isinstance(getattr(m, n), str):
            setattr(m, n, os.path.join(TMP, os.path.basename(getattr(m, n))))
    acct, sells, state = {}, [], {"fill": True, "lost": False, "unsent": False}


    class Order:
        odno = "1"
        last_fill_result = None


    def place_sell(kis, sym, qty):
        sells.append(qty)
        if state["unsent"]:                      # 접수되지 않았고 응답도 없음
            raise m.OrderAmbiguousError("timeout")
        if state["lost"]:                        # 체결됐지만 응답 유실 + 주문내역에도 없음
            acct[sym] -= qty
            e = m.OrderAmbiguousError("timeout")
            raise e
        if state["fill"]:
            acct[sym] -= qty
        return Order()


    class Kis:
        def check_order_filled(self, odno, retries=1):
            return {"filled": state["fill"], "filled_qty": sells[-1] if state["fill"] else 0, "avg_price": 100.0}


    m.DRY_RUN = False
    m.get_holding_qty = lambda kis, s, force=False: acct.get(s, 0)
    m.get_sellable_qty = lambda kis, s, force=False: acct.get(s, 0)
    m.place_sell_order = place_sell
    m.wait_for_fill = lambda *a, **k: state["fill"]
    m._handle_ambiguous_order = lambda *a: None
    m._get_price_quick = lambda *a: {"output": {"stck_prpr": "100"}}
    m._resolve_actual_fill_price = lambda kis, s, o, p: (100.0, None)
    for n in ("notify_alert", "notify_trade", "notify_trade_price_update", "_log_trade_exec", "_push_strategy_summary",
              "_set_warning", "_rest_log_event"):
        setattr(m, n, lambda *a, **k: None)
    m.get_strategy_settings = m._get_strategy_settings_raw = lambda: {}

    KS, A, B, kis = m.KOSPI200_SYMBOL, "s15a", "s15c", Kis()
    fails = []


    def reset(holdings, account=None, fill=True, lost=False):
        for f in os.listdir(TMP):
            os.remove(os.path.join(TMP, f))
        led = m._new_ledger(m.datetime.now(m.KST).date().isoformat())
        for k, q in holdings.items():
            led["strategies"][k]["kospi200"] = {"qty": q, "cost": 100.0 * q}
        m._save_strategy_ledger(led)
        acct[KS] = sum(holdings.values()) if account is None else account
        sells.clear()
        state.update(fill=fill, lost=lost, unsent=False)
        m._unsure_sells.clear()


    def qty(k):
        return m._load_strategy_ledger()["strategies"][k]["kospi200"]["qty"]


    def check(name, ok):
        print("OK  " if ok else "FAIL", name)
        if not ok:
            fails.append(name)


    reset({A: 1, B: 2})
    ok = m._b8b_close(kis, 1, "시험", key=A)
    check("정상 매도", ok and sells == [1] and acct[KS] == 2 and qty(A) == 0)

    reset({A: 1, B: 2}, lost=True)
    for _ in range(3):
        m._b8b_close(kis, 1, "시험", key=A)
    check("응답 유실 후 재판매 없음", sells == [1] and acct[KS] == 2)
    state["lost"] = False
    check("다른 전략의 청산은 가능", m._b8b_close(kis, 1, "시험", key=B) and acct[KS] == 0)

    reset({A: 1, B: 2}, fill=False)
    for _ in range(3):
        m._b8b_close(kis, 1, "시험", key=A)
    check("미확정 중 재주문 없음", sells == [1])
    acct[KS] -= 1
    state["fill"] = True
    check("늦은 체결 정산", m._b8b_close(kis, 1, "시험", key=A) and sells == [1] and qty(A) == 0 and qty(B) == 2)

    reset({B: 1})
    m._s15_state = {"date": "x", "done": {}, "t0": 0, "legs": {}}
    ls = m._s15_leg(B)
    ls.update(order_t=30, order_dir=1)
    m._s15_sync_leg(m._load_strategy_ledger(), B)
    check("3.개반/수급 늦은 매수: 진입가·시각 복원", ls["entry_t"] == 30 and round(ls["entry_px"]) == 100)

    reset({A: 1})
    with open(m.STRATEGY_LEDGER_FILE, "w") as f:
        f.write("{broken")
    m._load_strategy_ledger()
    check("원장 손상: 신규 매수 차단", m._ledger_broken())
    m._ledger_broken_ack()
    check("원장 리셋 후 해제", not m._ledger_broken())

    def close(n=1, **kw):
        for _ in range(n):
            m._b8b_close(kis, 1, "시험", key=A, **kw)


    def age_unsure():
        for r in m._unsure_sells.values():
            if isinstance(r, dict):
                r["ts"] -= 10000


    reset({A: 1}, account=3, lost=True)
    close(4)
    check("원장 밖 보유분은 다시 팔지 않음", sells == [1] and acct[KS] == 2 and qty(A) == 0)

    reset({A: 5}, lost=True)
    close(2, part_qty=2)
    check("부분 청산 응답 유실: 두 번 줄이지 않음", sells == [2] and acct[KS] == 3 and qty(A) == 3)

    reset({A: 1}, account=3)
    state["unsent"] = True
    close(3)
    check("미접수 가능성: 대기 중 재주문 없음", sells == [1] and qty(A) == 1)
    m._unsure_sells.clear()
    m._unsure_loaded = False
    close()
    check("재시작해도 재주문 없음", sells == [1])
    m.get_sellable_qty = lambda kis, s, force=False: acct.get(s, 0) - 1
    age_unsure()
    close()
    check("미체결 주문이 남아 있으면 계속 보류", sells == [1])
    m.get_sellable_qty = lambda kis, s, force=False: acct.get(s, 0)
    state["unsent"] = False
    close()
    check("대기 후 잔고 그대로면 다시 매도", sells == [1, 1] and acct[KS] == 2 and qty(A) == 0)

    reset({A: 1})
    with open(m.STRATEGY_LEDGER_FILE, "w") as f:
        f.write("{broken")
    m._load_strategy_ledger()
    m._ledger_reset_to_account(kis)
    check("손상 원장: 리셋이 파일을 다시 씀", not m._ledger_broken() and m._ledger_reconcile(kis)
          and m._load_strategy_ledger(strict=True)["strategies"][A]["kospi200"]["qty"] == 0)

    class DT(m.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 28, 10, 0, 0, tzinfo=tz)


    m.datetime = DT
    reset({B: 1, A: 2}, fill=False)
    pts = [{"t": "%02d:%02d:00" % (9 + i // 60, i % 60), "prsn": 0, "frgn": 0, "orgn": 0, "idx": 300,
            "k200": 100 if i <= 30 else 97, "inv": 100} for i in range(61)]
    m._load_similarity_history = lambda d: {"points": pts}
    m._s15_state = {"date": "2026-12-28", "done": {}, "t0": 0, "legs": {}}
    ls = m._s15_leg(B)
    ls.update(entry_t=30, dir=1, entry_px=100.0)
    for _ in range(3):
        m._s15_stop_retry_after = 0
        m._s15_loss_scan(kis)
    check("3.개반/수급 손절 미확정: 주문 1건 + 재진입 금지", sells == [1] and ls["halted"])
    acct[KS] -= 1
    state["fill"] = True
    m._s15_stop_retry_after = 0
    m._s15_loss_scan(kis)
    check("3.개반/수급 손절 늦은 체결 정리", sells == [1] and qty(B) == 0 and qty(A) == 2)

    check("2027 수능 순연", "2027-11-18" in m.SPECIAL_SCHEDULE_DAYS)
    print("\n실패 %d건" % len(fails))
    sys.exit(1 if fails else 0)

elif CMD == "verify":   # 원본: verify_new.py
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
    import strategies as strategy15; import strategies as strategy_amom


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

elif CMD == "stress":   # 원본: stress.py
    """지연(분) x 슬리피지(틱) 스트레스 시험.
사용: python stress.py 통합_일별자료.xlsx          (메인 전략, 빠름)
      python stress.py 통합_일별자료.xlsx --all    (봇 재현 전략까지, 조합마다 전체 재계산이라 느림)
결과는 화면과 stress_result.csv 에 남는다. 각 칸 = 총손익 / MDD (100만원 기준)."""
    import csv, os, sys
    import engine; import trading_bridge as live_rules

    DELAYS, SLIPS = (1, 2, 3), (1, 2, 3)
    MAIN = ["B", "B-1", "B-2", "B-3", "B-4", "1", "2", "1+2", "A1", "A2", "D", "D2", "D2x1", "규칙1", "규칙2"]


    def main(path, use_all=False):
        raw = engine.load_cached(path, cache_dir=os.path.dirname(os.path.abspath(path)), progress=print)
        cells = {}
        for d in DELAYS:
            for s in SLIPS:
                print("지연 %d분 · %d틱 계산 중" % (d, s))
                res = engine.run_backtest(raw, MAIN, delay=d, slip=s, max_entries=live_rules.MAX_ENTRIES)
                for k in MAIN:
                    m = res["summary"][k]
                    cells.setdefault("메인 " + k, {})[d, s] = (m["total"], m["mdd"])
                if use_all:
                    import trading_bridge as trading_bridge
                    bot = trading_bridge.run_all(path, progress=None, delay=d, slip=s)
                    scale = engine.CAPITAL / bot["capital"]
                    for r in bot["rows"]:
                        v = [(bot["recs"].get(x["date"], {}).get(r["key"]) or {}).get("pnl", 0.0) * scale for x in bot["market"]]
                        cells.setdefault(r["name"], {})[d, s] = (sum(v), engine.mdd(v))
        grid = [(d, s) for d in DELAYS for s in SLIPS]
        head = ["전략"] + ["%d분%d틱" % g for g in grid] + ["9개 중 흑자"]
        rows = []
        for name, c in sorted(cells.items(), key=lambda kv: -min(v[0] for v in kv[1].values())):   # 최악 칸이 좋은 순
            rows.append([name] + ["%.0f / %.0f" % c[g] if g in c else "-" for g in grid] +
                        ["%d" % sum(v[0] > 0 for v in c.values())])
        print("\t".join(head))
        for r in rows:
            print("\t".join(r))
        out = os.path.join(os.path.dirname(os.path.abspath(path)), "stress_result.csv")
        with open(out, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows([head] + rows)
        print("저장:", out)


    if __name__ == "__main__":
        args = [a for a in sys.argv[1:] if a != "--all"]
        main(args[0] if args else "통합_일별자료.xlsx", "--all" in sys.argv)

elif CMD == "adopt":   # 앱과 같은 판정(analysis)으로 adopted_options.json 생성
    import json, os
    import analysis as A
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "통합_일별자료.xlsx")
    out = os.path.join(here, "adopted_options.json")
    frozen = {}
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            frozen = json.load(f).get("frozen", {})
    cache = os.path.join(os.path.expanduser("~"), ".adopt_cache")   # pickle 은 공용 폴더에 두지 않는다
    os.makedirs(cache, exist_ok=True)
    runs = {c: A.run_all(path, progress=print, delay=1, slip=1, cache_dir=cache, chase=c) for c in (True, False)}
    on, off = (runs[c].get("all", runs[c]) for c in (True, False))
    picked, chased = {}, []
    bot_keys, skipped = set(A.tb._load().ALL_LEDGER_KEYS), []
    for key in sorted({k for r in off["recs"].values() for k in r}):
        bot = "similarity_top" if key == "similarity" else key      # 재현 이름 -> 봇 원장 이름
        if bot not in bot_keys:          # 조합4개 합산(s15) 등: 봇은 레그별로 주문하므로 레그에서 판정
            skipped.append(key)
            continue
        c = A.chase(on, off, key)
        if c and c["ok"]:
            chased.append(bot)
        src = on if c and c["ok"] else off
        opt = A.resolve(src, key, frozen=frozen)[0]
        if opt != A.DEFAULT:
            picked[bot] = list(opt)
    with open(out + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"asof": off["market"][-1]["date"], "strategies": picked, "chase": chased, "amom_chase": "amom" in chased,
                   "frozen": frozen}, f, ensure_ascii=False, indent=1)
    os.replace(out + ".tmp", out)
    print("자료 기준일", off["market"][-1]["date"])
    print("채택 옵션:", {k: A.opt_label(tuple(v)) for k, v in picked.items()} or "없음")
    print("추격금지 통과:", chased or "없음")
    print("봇에 없어 제외한 재현 전략:", skipped or "없음")
    report = os.path.join(os.path.dirname(path), "adopted_report.tsv")   # 전략×옵션×3구간 적용/미적용
    with open(report, "w", encoding="utf-8-sig") as f:
        f.write("\n\n".join(text for _name, text in A.sheets(on, off, 1_000_000)))
    print("구간별 비교표:", report)
    print("저장:", out)
