# -*- coding: utf-8 -*-
"""지연(분) x 슬리피지(틱) 스트레스 시험.
사용: python stress.py 통합_일별자료.xlsx          (메인 전략, 빠름)
      python stress.py 통합_일별자료.xlsx --all    (봇 재현 전략까지, 조합마다 전체 재계산이라 느림)
결과는 화면과 stress_result.csv 에 남는다. 각 칸 = 총손익 / MDD (100만원 기준)."""
import csv, os, sys
import engine, live_rules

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
                import trading_bridge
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
