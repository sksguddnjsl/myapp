# -*- coding: utf-8 -*-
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
