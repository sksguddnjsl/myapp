# -*- coding: utf-8 -*-
"""전략 탐색·검증 프롬프트 V2 규격 리포트(docx). 금액 단위 원(총 운용자금 100만원), 비용 후.
분석 구간에서만 선정하고 점검 구간은 탈락 판정에만 쓴다.
잠금일 이후 성과는 동결한 후보의 확정 판정에만, 최소 표본이 찬 뒤 1회 계산한다."""
import csv
import datetime
import hashlib
import itertools
import json
import os
import random
from bisect import bisect_left
from itertools import compress
from math import sqrt
from operator import itemgetter

import backup
import core
import ranking as strategy_score
from reports import Doc, boot_paths, corr, is_night, pct

ANALYSIS_END, CHECK_END, LOCK_FROM = "2026-11-20", "2026-12-28", "2026-12-29"
DAILY_CSV = "daily_kospi200.csv"        # 선택: 날짜,종가(KOSPI200 또는 KODEX200). 1분 자료와 하루 이상 겹쳐야 한다
RULE_VER = 4          # 라벨·선정 계산 방식의 번호. 바꾸면 동결일이 새로 기록된다
CAND_FILE, DRAFT_FILE = "guide_candidates.json", "guide_draft.json"   # 동결 후보와 판정 / 최근 리포트의 1순위
ALPHA, REPS = 0.025, 1000   # '우위 확인' 기준(단측)과 모의 횟수
MAX_GAP = 12          # 일봉 끝과 1분 자료 시작 사이에 허용하는 공백(달력일)
# 사전 고정 항목(4장). 사용자 확정 전 기본안이며, 바꾸면 동결일이 새로 기록된다
CFG = {"총자금": 1_000_000, "초기일수": 5, "일평균하한": 0.0,
       "수익_MDD한도": 40_000, "수익_최악일한도": 20_000, "손실_MDD한도": 30_000, "손실_최악일한도": 15_000,
       "셀_최소일수": 10, "셀_최소거래": 10, "통합_최소일수": 20, "동시손실_상한": 0.30, "조합_후보수": 30,
       "셀_조합_후보수": 12, "확정_최소일수": 20}
CELLS = ("상승 초기", "상승 후기", "하락 초기", "하락 후기", "중립")
GOALS = ("수익", "손실")
GOAL_NAME = {"수익": "수익극대화", "손실": "손실최소화"}
LEGS = ("s15a", "s15b", "s15c", "s15d")
TOTALS = ("통합형", "전환")
REVISED = {"s15": "2026-12-25", "s15d": "2026-12-25", "amom_a1": "2026-12-25"}   # 분석 종료 뒤 고친 전략


def pair(c):
    """조합의 두 구성 이름. 단일·전환은 None."""
    p = c.get("parts")
    return p if isinstance(p, (list, tuple)) else None


def won(x):
    return format(int(round(x)), ",")


def mean(v):
    return sum(v) / len(v) if v else 0.0


def mdd(v):
    total = peak = low = 0.0
    for x in v:
        total += x
        peak = max(peak, total)
        low = min(low, total - peak)
    return low


def ci(v, reps=600):
    """일평균의 95% 구간(5일 블록 부트스트랩)."""
    if len(v) < 2:
        return None
    m = sorted(mean(p) for p in boot_paths(v, reps))
    return pct(m, .025), pct(m, .975)


def edge(a, b):
    """같은 날짜를 함께 재표본한 일평균 차이."""
    got = ci([x - y for x, y in zip(a, b)])
    return "우위 확인" if got and (got[0] > 0 or got[1] < 0) else "구분 안 됨"


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, value):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def criteria():
    return dict(CFG, 분석종료=ANALYSIS_END, 점검종료=CHECK_END, 규칙=RULE_VER)


def freeze(folder):
    """정의·기준이 바뀌면 그날이 새 동결일. 반환 이력 [{동결일, 기준}]."""
    path = os.path.join(folder, "guide_frozen.json")
    hist = _read(path, [])
    now = criteria()
    if not hist or hist[-1]["기준"] != now:
        old = hist[-1]["기준"] if hist else {}
        why = "변경: " + ", ".join(sorted(k for k in set(old) | set(now) if old.get(k) != now.get(k))) if hist else "최초"
        hist.append({"동결일": str(datetime.date.today()), "기준": now, "사유": why})
        _write(path, hist)
    return hist


def confirm_start(frozen, dates):
    """확정 구간 시작 = 12/29 와 동결일 다음 거래일 중 늦은 날. 자료에 없으면 다음 거래일."""
    later = [d for d in dates if d > frozen]
    if later:
        nxt = later[0]
    else:
        day = datetime.date.fromisoformat(frozen) + datetime.timedelta(1)
        while day.weekday() > 4 or str(day) in core.HOLIDAYS:
            day += datetime.timedelta(1)
        nxt = str(day)
    return max(LOCK_FROM, nxt)


def read_daily(path):
    """일봉 CSV -> {YYYY-MM-DD: 종가}. utf-8/cp949, 날짜 구분자 - . /, 종가 열은 머리글(종가·close)로 찾는다."""
    with open(path, "rb") as f:
        blob = f.read()
    for enc in ("utf-8-sig", "cp949"):
        try:
            body = blob.decode(enc)
            break
        except UnicodeDecodeError:
            body = None
    if body is None:
        raise ValueError("CSV 글자 형식을 읽을 수 없습니다(UTF-8 또는 CP949)")
    out, col = {}, 1
    for row in csv.reader(body.splitlines()):
        head = [x.strip().lower() for x in row]
        named = [i for i, x in enumerate(head) if x in ("종가", "close", "현재가")]
        if named and not out:
            col = named[0]
            continue
        try:
            text = row[0].replace(" ", "").replace(".", "-").replace("/", "-").strip("-")
            if len(text) == 8 and text.isdigit():
                text = "%s-%s-%s" % (text[:4], text[4:6], text[6:])
            day = datetime.date(*map(int, text.split("-")[:3]))
            value = float(row[col].replace(",", ""))
        except (ValueError, IndexError, TypeError):
            continue
        if value > 0:
            out[str(day)] = value
    return out


def save_daily(folder, src):
    """고른 CSV 를 확인해 앱 폴더에 넣는다. 반환 (일수, 첫 날, 끝 날)."""
    got = read_daily(src)
    if len(got) < 26:
        raise ValueError("날짜·종가를 26일 이상 읽지 못했습니다(읽은 날 %d)" % len(got))
    path = os.path.join(folder, DAILY_CSV)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("".join("%s,%s\n" % (d, got[d]) for d in sorted(got)))
    os.replace(path + ".tmp", path)
    return len(got), min(got), max(got)


def closes_of(info, market):
    """국면 판정용 {날짜: KODEX200 종가}. 없는 날이 있으면 전체를 지수(KOSPI)로 대신한다. 반환 (종가, 이름)."""
    px = info["runs"][True].get("px") or {}
    out = {}
    for d in market:
        got = px.get(d["date"])
        value = got and ((got[4] or {}).get("L") or next((x for x in reversed(got[1]) if x), None))
        if not value:
            return {m["date"]: m["close"] for m in market}, "KOSPI 지수(KODEX200 종가 없음)"
        out[d["date"]] = value
    return out, "KODEX200"


def merge_daily(base, extra):
    """1분 자료 종가 base 앞에 일봉 extra 를 붙이고, 겹치는 날은 일봉 값을 base 눈금으로 쓴다.
    반환 (종가, 앞에 붙인 일수, 상태 글)."""
    if not extra:
        return dict(base), 0, "일봉 CSV 없음"
    both = sorted(set(base) & set(extra))
    if not both:
        return dict(base), 0, "일봉 CSV 무시: 1분 자료와 겹치는 날짜가 없어 눈금을 맞출 수 없음"
    first = min(base)
    ratio = base[both[0]] / extra[both[0]]
    before = {d: c * ratio for d, c in extra.items() if d < first}
    if before:
        gap = (datetime.date.fromisoformat(first) - datetime.date.fromisoformat(max(before))).days
        if gap > MAX_GAP:
            return dict(base), 0, "일봉 CSV 무시: 1분 자료 앞에 %d일 공백" % gap
    out, adj = dict(before), 1.0
    for d in sorted(set(base) | {d for d in extra if d > first}):   # 1분 자료가 빠진 날도 일봉에는 남긴다
        if d in extra:
            out[d] = extra[d] * ratio
            if d in base:
                adj = out[d] / base[d]
        else:
            out[d] = base[d] * adj
    return out, len(before), "일봉 CSV 사용(앞 %d일, 겹침 %d일)" % (len(before), len(both))


def labels(dates, closes, lag=1):
    """날짜별 (셀 또는 None, 국면 구간 번호). lag=1 은 전일까지(매매용), 0 은 당일 종가 포함(사후 진단용).
    라벨을 처음 계산할 수 있는 날부터 이어진 구간은 시작일을 몰라, 초기일수 안에는 라벨을 비운다."""
    series = sorted(closes)
    c = [closes[d] for d in series]
    out, prev, run, block = {}, None, 0, 0
    for i, d in enumerate(series):
        state, j = None, i - lag
        if j >= 24:
            ma, ago = mean(c[j - 19:j + 1]), mean(c[j - 24:j - 4])
            state = "상승" if c[j] > ma > ago else "하락" if c[j] < ma < ago else "중립"
        run = run + 1 if state == prev else 1
        block += state != prev
        prev = state
        if state in (None, "중립"):
            cell = state
        elif run > CFG["초기일수"]:
            cell = state + " 후기"
        else:
            cell = None if block == 1 else state + " 초기"
        out[d] = (cell, block)
    return [out[d] for d in dates]


def collect(info, dates):
    """후보 = 전략(추격금지 ON/OFF). -> {이름: {v 일손익, n 거래 수, key}}. 야간 보유·'최적'은 비교 조건이 달라 뺀다."""
    data, runs = info["view"], info["runs"]
    k = CFG["총자금"] / data["capital"]
    skip = strategy_score.duplicates([r["key"] for r in data["rows"]])
    out, seen = {}, set()
    open_n = sum(d < LOCK_FROM for d in dates)      # 잠금 자료는 후보 구성에 쓰지 않는다
    for r in data["rows"]:
        key, name = r["key"], r.get("name") or r["key"]
        if key in skip or key == "s15m" or "최적" in name or is_night(key):
            continue
        sources = [("", data)] if key.startswith("M:") else [("(ON)", runs[True]), ("(OFF)", runs[False])]
        for tag, src in sources:
            recs = [src["recs"].get(d, {}).get(key) or {} for d in dates]
            v = [x.get("pnl", 0.0) * k for x in recs]
            sig = tuple(round(x, 2) for x in v[:open_n])
            if not any(v[:open_n]) or sig in seen:
                continue
            seen.add(sig)
            label = name + tag
            if label in out:
                label += " " + key
            out[label] = {"v": v, "n": [len(x.get("tr", [])) for x in recs], "key": key}
    return out


def stats(c, idx, block):
    v = [c["v"][i] for i in idx]
    active = [x for x in v if x]
    win, lose = [x for x in v if x > 0], [x for x in v if x < 0]
    top = sorted(v, reverse=True)
    return {"v": v, "days": len(v), "trades": sum(c["n"][i] for i in idx), "runs": len({block[i] for i in idx}),
            "mean": mean(v), "mdd": mdd(v), "worst": min(v + [0.0]),
            "win": 100.0 * len(win) / len(active) if active else 0.0,
            "ratio": mean(win) / -mean(lose) if win and lose else None,
            "drop": [mean(top[j:]) for j in (1, 2, 3)]}


def enough(s, total=False):
    return s["days"] >= (CFG["통합_최소일수"] if total else CFG["셀_최소일수"]) and s["trades"] >= CFG["셀_최소거래"]


def fails(s, goal):
    out = []
    if s["mean"] < CFG["일평균하한"]:
        out.append("일평균 하한 미달")
    if -s["mdd"] > CFG[goal + "_MDD한도"]:
        out.append("MDD 한도 초과")
    if -s["worst"] > CFG[goal + "_최악일한도"]:
        out.append("최악일 한도 초과")
    return out


def order(s, goal):
    return (s["mean"], s["mdd"]) if goal == "수익" else (s["mdd"], s["worst"], s["mean"])


def total_fails(c, cands, idx, goal, block, cells, up):
    """통합형 = 공통 기준 + 판정 가능한 모든 셀·상승일·하락일 + 조합 동시 손실."""
    out = fails(stats(c, idx, block), goal)
    for cell in CELLS:
        s = stats(c, [i for i in idx if cells[i] == cell], block)
        if enough(s) and s["mean"] < CFG["일평균하한"]:
            out.append(cell + " 미달")
    for name, flag in (("상승일", True), ("하락일", False)):
        got = [c["v"][i] for i in idx if up[i] is flag]
        if got and mean(got) <= 0:               # 해당 날이 없으면 판정하지 않는다
            out.append(name + " 평균 0 이하")
    if pair(c) and both_loss(cands, pair(c), idx) > CFG["동시손실_상한"]:
        out.append("동시 손실일 초과")
    return out


def both_loss(cands, parts, idx):
    return mean([float(cands[parts[0]]["v"][i] < 0 and cands[parts[1]]["v"][i] < 0) for i in idx])


def mixed(two, names):
    x, y = two
    return {"v": [(p + q) / 2 for p, q in zip(x["v"], y["v"])], "n": [p + q for p, q in zip(x["n"], y["n"])],
            "key": None, "parts": tuple(names)}


def switched(singles, parts, cells):
    """전환 시스템: parts = {칸: [전략 이름 1~2개]}. 그 밖의 날은 현금."""
    if any(m not in singles for names in parts.values() for m in names):
        return None
    v, n = [0.0] * len(cells), [0] * len(cells)
    for i, c in enumerate(cells):
        for m in parts.get(c, ()):
            v[i] += singles[m]["v"][i] / len(parts[c])
            n[i] += singles[m]["n"][i]
    return {"v": v, "n": n, "key": None, "parts": parts}


def combos(singles, idx, cells, block):
    """50:50. 전체 상위와 칸·목표별 상위 안에서 각각 짝짓는다(칸 전용 조합이 빠지지 않게)."""
    lists = [(idx, "수익", CFG["조합_후보수"]), (idx, "손실", CFG["셀_조합_후보수"])]
    lists += [([i for i in idx if cells[i] == c], g, CFG["셀_조합_후보수"]) for c in CELLS for g in GOALS]
    out = {}
    for ix, goal, n in lists:
        if len(ix) < CFG["셀_최소일수"]:
            continue
        got = {m: stats(c, ix, block) for m, c in singles.items()}
        top = sorted((m for m in singles if got[m]["trades"] >= CFG["셀_최소거래"]),
                     key=lambda m: order(got[m], goal), reverse=True)[:n]
        for two in itertools.combinations(top, 2):
            a, b = sorted(two)
            if not strategy_score.conflict(singles[a]["key"], singles[b]["key"]):
                out["%s + %s" % (a, b)] = mixed((singles[a], singles[b]), (a, b))
    return out


def proven(tests, ndays, wanted):
    """'0(또는 비교 대상)보다 낫다'고 할 수 있는가. 후보 전체를 함께 보정해 1등만 골라 생기는 우연을 거른다.
    tests = [(날짜 번호, [일손익, ...])], wanted = {이름표: (날짜 번호, 일손익)}. 반환 {이름표: bool}.
    같은 날짜는 같은 부호로 뒤집어 우위 없는 세상을 만들고, 매번 후보 전체의 최고값과 비교한다."""
    r = random.Random(1)
    masks = [[r.random() < .5 for _ in range(ndays)] for _ in range(REPS)]
    peak = [0.0] * REPS
    for idx, group in tests:
        if len(idx) < 2:
            continue
        get = itemgetter(*idx)
        flips = [get(m) for m in masks]
        for v in group:
            total, norm = sum(v), sqrt(sum(x * x for x in v))
            if not norm:
                continue
            for k, flip in enumerate(flips):
                got = (2 * sum(compress(v, flip)) - total) / norm
                if got > peak[k]:
                    peak[k] = got
    peak.sort()
    out = {}
    for tag, (idx, v) in wanted.items():
        norm = sqrt(sum(x * x for x in v))
        score = sum(v) / norm if norm else 0.0
        out[tag] = len(idx) > 1 and 1 + REPS - bisect_left(peak, score - 1e-9) <= ALPHA * (REPS + 1)
    return out


def candidates(folder):
    """동결 후보 목록. 파일이 깨졌으면 빈 목록으로 덮어쓰지 않도록 오류를 낸다."""
    path = os.path.join(folder, CAND_FILE)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def active(items):
    return {(i["cell"], i["goal"]): i for i in items if not i["replaced"]}


def rebuild(singles, name, parts, cells=()):
    """저장한 후보를 이번 자료의 단일 전략으로 다시 만든다. 없으면 None."""
    if isinstance(parts, dict):
        return switched(singles, parts, cells)
    if not parts:
        return singles.get(name)
    if any(p not in singles for p in parts):
        return None
    return mixed([singles[p] for p in parts], parts)


def _same_rule(item, pick, draft):
    if (item["name"], item["parts"], item["cond"], item["기준"]) != (pick["name"], pick["parts"], draft["cond"], draft["기준"]):
        return False
    if (item.get("cells"), item.get("csv")) != (draft["cells"], draft["csv"]):
        return False
    now = dict(zip(draft["dates"], pick["v"]))
    return all(d in now and abs(now[d] - v) <= 1 for d, v in zip(item["dates"], item["v"]))


def freeze_candidates(folder, replace=False, dry=False):
    """가장 최근 리포트의 1순위를 확정 판정 대상으로 동결한다. 반환 {"동결"|"교체"|"유지"|"다름": [글]}.
    replace=False 면 이미 동결한 칸은 바꾸지 않는다. 교체하면 그 칸의 확정 구간이 새로 시작한다."""
    draft = _read(os.path.join(folder, DRAFT_FILE), None)
    if not draft or draft["기준"] != criteria():
        raise ValueError("전략 탐색·검증 리포트를 먼저(다시) 저장하고 내용을 확인해 주세요")
    if not draft["picks"]:
        raise ValueError("동결할 잠정 후보가 없습니다")
    items = candidates(folder)
    live, today = active(items), str(datetime.date.today())
    out = {"동결": [], "교체": [], "유지": [], "다름": []}
    for p in draft["picks"]:
        slot = (p["cell"], p["goal"])
        cur = live.get(slot)
        label = "%s·%s: %s" % (slot[0], GOAL_NAME[slot[1]], p["name"])
        if cur and _same_rule(cur, p, draft):
            out["유지"].append(label)
            continue
        if cur and not replace:
            out["다름"].append(label)
            continue
        # 이미 판정한 규칙을 다시 동결하면 예전 판정을 되살린다(다시 판정하지 않는다)
        old = next((i for i in items if i["result"] and (i["cell"], i["goal"]) == slot and _same_rule(i, p, draft)), None)
        if cur:
            cur["replaced"] = today
        if old:
            old["replaced"] = None
        else:
            items.append(dict(p, frozen=today, replaced=None, result=None, dates=draft["dates"], cond=draft["cond"],
                              기준=draft["기준"], code=draft["code"],
                              cells=draft["cells"], csv=draft["csv"]))
        out["교체" if cur else "동결"].append(label)
    if not dry:
        _write(os.path.join(folder, CAND_FILE), items)
    return out


def judge_frozen(item, env):
    """동결한 규칙 1개의 확정 판정. 표본이 처음 차는 날까지만 쓰므로 언제 실행해도 같고, 기록한 뒤에는 다시 하지 않는다.
    반환 (상태 '완료'|'대기'|'보류', 설명). 대기 중에는 날 수·거래 수만 알리고 성과는 계산하지 않는다."""
    if item["result"]:
        return "완료", item["result"]["why"]
    if item["기준"] != criteria():
        return "보류", "동결 뒤 판정 기준이 바뀜"
    if item["cond"] != env["cond"]:
        return "보류", "지연·슬리피지가 동결 때와 다름"
    dates, cells, block, up = (env[k] for k in ("dates", "cells", "block", "up"))
    c = rebuild(env["singles"], item["name"], item["parts"], cells)
    if c is None:
        return "보류", "전략 기록이 없음"
    if item["csv"] != env["csv"]:
        return "보류", "일봉 CSV 사용 여부가 동결 때와 다름"
    at = {d: i for i, d in enumerate(dates)}
    for d, old, cell in zip(item["dates"], item["v"], item["cells"]):
        if d not in at:
            return "보류", "동결 때 자료의 날짜가 없음(%s)" % d
        if abs(c["v"][at[d]] - old) > 1:
            return "보류", "과거 손익이 동결 때와 다름(%s, 규칙 또는 자료 변경)" % d
        if cells[at[d]] != cell:
            return "보류", "과거 국면 라벨이 동결 때와 다름(%s, 일봉 CSV 확인)" % d
    total = item["cell"] in TOTALS
    start = confirm_start(item["frozen"], dates)
    days = [i for i, d in enumerate(dates) if start <= d < env["today"] and (total or cells[i] == item["cell"])]
    need = max(CFG["확정_최소일수"], CFG["통합_최소일수"] if total else CFG["셀_최소일수"])
    for k in range(need, len(days) + 1):
        use = days[:k]
        s = stats(c, use, block)
        # 통합형은 상승일·하락일이 모두 있어야 판정한다(없는 것을 탈락으로 치지 않는다)
        if enough(s, total) and (not total or {True, False} <= {up[i] for i in use}):
            break
    else:
        return "대기", "%d/%d일 · 거래 %d/%d건" % (len(days), need, sum(c["n"][i] for i in days), CFG["셀_최소거래"])
    why = total_fails(c, env["singles"], use, item["goal"], block, cells, up) if total else fails(s, item["goal"])
    grade, note = "기각", ", ".join(why)
    if not why:
        seen = [i for i, d in enumerate(dates) if d <= CHECK_END] + use       # 등급 상한은 분석~확정 누적으로 본다
        grade, note = "확정", "확정 구간 통과"
        if total:
            lack = [x for x in CELLS if not enough(stats(c, [i for i in seen if cells[i] == x], block))]
            if lack:
                grade, note = "잠정", "확정 구간 통과 · 판정 불가 셀: " + ", ".join(lack)
            elif item["cell"] == "전환" and any(len({block[i] for i in seen if cells[i] == x}) <= 2 for x in item["parts"]):
                grade, note = "잠정", "확정 구간 통과 · 독립 구간 2개 이하(설계안)"
        else:
            runs = len({block[i] for i in seen if cells[i] == item["cell"]})
            if runs <= 2:
                grade, note = "잠정", "확정 구간 통과 · 독립 구간 %d개" % runs
    if grade == "확정":
        note += " · 인접 파라미터 미확인"
    if item["code"] != env["code"]:
        note += " · 전략 코드는 바뀌었으나 과거 손익은 같음"
    ix = list(range(len(use)))
    better = proven([(ix, [s["v"]])], len(use), {0: (ix, s["v"])})[0]
    item["result"] = {"grade": grade, "why": note, "from": dates[use[0]], "to": dates[use[-1]], "days": s["days"],
                      "trades": s["trades"], "mean": s["mean"], "mdd": s["mdd"], "worst": s["worst"],
                      "zero": "우위 확인" if better else "구분 안 됨", "판정일": env["today"]}
    return "완료", note


def select(pool, goal, idx, block, check, total=None):
    """분석 구간 선정 -> 점검 구간은 탈락 판정만(차순위로 바꾸지 않는다)."""
    is_total = total is not None
    got = {m: stats(c, idx, block) for m, c in pool.items()}
    got = {m: s for m, s in got.items() if enough(s, is_total)}
    if not got:
        return {"grade": "판정 불가", "why": "표본 부족", "name": None, "dropped": {}}
    dropped, passed = {}, []
    for m, s in got.items():
        why = total(pool[m], idx, goal) if is_total else fails(s, goal)
        if why:
            dropped[m] = why
        else:
            passed.append(m)
    if not passed:
        return {"grade": "기각", "why": "통과 후보 없음", "name": None, "dropped": dropped}
    passed.sort(key=lambda m: order(got[m], goal), reverse=True)
    best = passed[0]
    if goal == "수익" and pair(pool[best]):         # 차이가 구간 안이면 단순한 규칙(단일)
        one = next((m for m in passed if not pair(pool[m])), None)
        if one and edge(got[best]["v"], got[one]["v"]) == "구분 안 됨":
            best = one
    rest = [m for m in passed if m != best]
    s, t = got[best], stats(pool[best], check, block)
    why = total(pool[best], check, goal) if is_total and enough(t) else fails(t, goal) if t["days"] else []
    if not enough(t):                         # 표본이 적으면 평균으로는 떨어뜨리지 않는다
        why = [w for w in why if "한도" in w]
    note = ", ".join(why) if why else "점검 표본 부족" if not enough(t) else "점검 통과"
    if s["runs"] <= 2 and not is_total:
        note += " · 독립 구간 %d개" % s["runs"]
    return {"grade": "기각" if why else "잠정", "why": note, "name": best, "spare": rest[0] if rest else None,
            "edge": "비교 대상 없음" if not rest else "구분 안 됨" if edge(s["v"], got[rest[0]]["v"]) == "구분 안 됨"
            else "선정 구간(판정 안 함)", "s": s, "t": t, "dropped": dropped}


def shift_rank(v, cells, idx, cell):
    """라벨을 구간 길이를 보존해 밀었을 때보다 실제 셀 평균이 높은 비율."""
    seq = [cells[i] for i in idx]
    x = [v[i] for i in idx]
    real = mean([a for a, c in zip(x, seq) if c == cell])
    others = []
    for k in range(1, len(seq)):
        got = [a for a, c in zip(x, seq[k:] + seq[:k]) if c == cell]
        others.append(mean(got))
    return mean([float(real > o) for o in others]) if others else None


def drawdown_share(v, cells, idx):
    """최대 낙폭 구간(고점~저점) 안의 셀별 손익."""
    total = peak = low = 0.0
    start = lo = hi = 0
    for j, i in enumerate(idx):
        total += v[i]
        if total > peak:
            peak, start = total, j + 1
        if total - peak < low:
            low, lo, hi = total - peak, start, j + 1
    out = {}
    for i in idx[lo:hi]:
        name = cells[i] or "라벨 없음"
        out[name] = out.get(name, 0.0) + v[i]
    return out


def make(path, info, cond):
    if info.get("options"):
        raise ValueError("매매옵션은 점검·잠금 구간 자료까지 써서 고르므로, 옵션을 끄고 전체전략을 다시 실행한 뒤 저장해 주세요")
    data = info["view"]
    folder = info["ctx"][2]
    market = data["market"]
    dates = [d["date"] for d in market]
    history = freeze(folder)
    frozen_day = history[-1]["동결일"]
    base, source = closes_of(info, market)
    try:
        extra = read_daily(os.path.join(folder, DAILY_CSV))
    except (OSError, ValueError):
        extra = {}
    closes, before, daily_state = merge_daily(base, extra)
    got = labels(dates, closes)
    post = [c for c, _ in labels(dates, closes, lag=0)]      # 사후 라벨: 진단 전용
    cells = [c for c, _ in got]
    block = [b for _, b in got]
    up = [d.get("up") for d in market]
    ana = [i for i, d in enumerate(dates) if d <= ANALYSIS_END]
    chk = [i for i, d in enumerate(dates) if ANALYSIS_END < d <= CHECK_END]
    locked = sum(d >= LOCK_FROM for d in dates)
    seen = ana + chk
    if len(ana) < 9:
        raise ValueError("%s 까지의 거래일이 9일 이상 필요합니다" % ANALYSIS_END)
    singles = collect(info, dates)
    if not singles:
        raise ValueError("비교할 전략이 없습니다")
    pool = dict(singles, **combos(singles, ana, cells, block))

    def total(c, idx, goal):
        return total_fails(c, singles, idx, goal, block, cells, up)

    picks = {}
    for goal in GOALS:
        for cell in CELLS:
            cut = lambda ix: [i for i in ix if cells[i] == cell]
            picks[cell, goal] = select(pool, goal, cut(ana), block, cut(chk))
        if {True, False} <= {up[i] for i in ana}:
            picks["통합형", goal] = select(pool, goal, ana, block, chk, total)
        else:
            picks["통합형", goal] = {"grade": "판정 불가", "why": "분석 구간에 상승일·하락일 모두 필요", "name": None, "dropped": {}}
    # 전환 시스템(사전 라벨, 빈 칸은 현금)도 후보로 만들어 점검·동결·확정 판정한다
    switch, later = {}, {}
    for goal in GOALS:
        parts = {c: list(pair(pool[picks[c, goal]["name"]]) or [picks[c, goal]["name"]])
                 for c in CELLS[:4] if picks[c, goal]["grade"] == "잠정"}
        nm = "전환(%s)" % GOAL_NAME[goal]
        if parts:
            pool[nm] = switched(singles, parts, cells)
            switch[goal], later[goal] = pool[nm]["v"], switched(singles, parts, post)["v"]
            picks["전환", goal] = select({nm: pool[nm]}, goal, ana, block, chk, total)
        else:
            picks["전환", goal] = {"grade": "판정 불가", "why": "쓸 수 있는 국면 칸 없음", "name": None, "dropped": {}}
    csv_used = daily_state.startswith("일봉 CSV 사용")

    # 이번 1순위는 동결 대기본으로 저장하고, 이미 동결한 칸은 동결한 규칙을 보여 주며 확정 판정한다
    res = info["ctx"][1] or {}
    cond_now = {"delay": res.get("delay"), "slip": res.get("slip")}
    stamp = backup.code_stamp(os.path.dirname(os.path.abspath(__file__)))
    _write(os.path.join(folder, DRAFT_FILE), {
        "기준": criteria(), "cond": cond_now, "code": stamp, "dates": [dates[i] for i in seen],
        "cells": [cells[i] for i in seen], "csv": csv_used,
        "picks": [{"cell": c, "goal": g, "name": p["name"],
                   "parts": pool[p["name"]].get("parts"),
                   "v": [pool[p["name"]]["v"][i] for i in seen]}
                  for (c, g), p in picks.items() if p["grade"] == "잠정"]})
    items = candidates(folder)
    env = {"singles": singles, "dates": dates, "cells": cells, "block": block, "up": up, "cond": cond_now,
           "code": stamp, "csv": csv_used, "today": str(datetime.date.today())}

    def box(cell, ix):
        return ix if cell in TOTALS else [i for i in ix if cells[i] == cell]

    status = {}
    for slot, item in active(items).items():
        state, text = judge_frozen(item, env)
        status[slot] = (item, state, text)
        c = rebuild(singles, item["name"], item["parts"], cells)
        new = picks[slot]["name"]
        if c is None:
            picks[slot] = {"grade": "보류", "why": "%s: %s" % (item["name"], text), "name": None,
                           "dropped": picks[slot]["dropped"]}
            continue
        pool[item["name"]] = c
        note = "확정 대기 " + text if state == "대기" else text
        if new != item["name"]:
            note += " · 이번 계산 1순위는 %s" % (new or "없음")
        picks[slot] = {"name": item["name"], "why": note, "spare": None, "edge": "-", "dropped": picks[slot]["dropped"],
                       "grade": item["result"]["grade"] if state == "완료" else "보류" if state == "보류" else "잠정",
                       "s": stats(c, box(slot[0], ana), block), "t": stats(c, box(slot[0], chk), block)}
    if items:
        _write(os.path.join(folder, CAND_FILE), items)

    # 고정형: 후보 중복 제거에서 s15d 가 빠지므로 ON 재현 기록에서 직접 만든다
    recs, k = info["runs"][True]["recs"], CFG["총자금"] / data["capital"]
    have = all(any(x in r for r in recs.values()) for x in LEGS)
    fixed = [mean([(recs.get(d, {}).get(x) or {}).get("pnl", 0.0) * k for x in LEGS]) for d in dates] if have else None

    tests, wanted = [], {}
    for cell in CELLS + ("통합형",):
        idx = box(cell, ana)
        need = CFG["통합_최소일수"] if cell == "통합형" else CFG["셀_최소일수"]
        group = [[c["v"][i] for i in idx] for c in pool.values()
                 if len(idx) >= need and sum(c["n"][i] for i in idx) >= CFG["셀_최소거래"]]
        tests.append((idx, group))
        if cell == "통합형" and fixed:
            tests.append((idx, [[x - fixed[i] for x, i in zip(v, idx)] for v in group]))
        for slot in (TOTALS if cell == "통합형" else (cell,)):
            for g in GOALS:
                name = picks[slot, g]["name"]
                if name:
                    wanted["0", slot, g] = (idx, [pool[name]["v"][i] for i in idx])
                    if slot in TOTALS and fixed:
                        wanted["고정", slot, g] = (idx, [pool[name]["v"][i] - fixed[i] for i in idx])
    better = proven(tests, ana[-1] + 1, wanted)
    for (cell, g), p in picks.items():
        if p["name"]:
            p["zero"] = "우위 확인" if better["0", cell, g] else "구분 안 됨"

    # 탐색 수 N 누적: 규칙(조합·전환·가중치)마다 파라미터가 다르면 따로 센다
    params = dict(CFG, 규칙=RULE_VER, 분석종료=ANALYSIS_END, 지연=res.get("delay"), 슬리피지=res.get("slip"),
                  옵션=bool(info.get("options")), 일봉=bool(before))
    sig = hashlib.md5(json.dumps(params, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:6]
    tried = list(pool)
    tried += ["가중 %d:%d %s" % (w, 100 - w, m) for m in sorted({p["name"] for p in picks.values() if p["name"]})
              if pair(pool[m]) for w in (25, 75)]
    log_path = os.path.join(folder, "guide_log.json")
    log = _read(log_path, {"rules": [], "runs": []})
    known = set(log["rules"])
    new = [k for k in ("%s@%s" % (m, sig) for m in tried) if k not in known]
    log["rules"] += new
    log.setdefault("params", {}).setdefault(sig, params)
    log["runs"].append({"일시": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "평가": len(tried), "신규": len(new),
                        "분석구간": "%s~%s" % (dates[ana[0]], dates[ana[-1]]), "조건": cond, "파라미터": sig})
    _write(log_path, log)
    n_total = len(log["rules"])

    def cell_text(p):
        if not p["name"]:
            return "%s (%s)" % (p["grade"], p["why"])
        return "%s / %s / %s (%s)" % (p["name"], p["grade"], p["zero"], p["why"])

    doc = Doc()
    doc.text("전략 탐색·검증 리포트", 32, None, 80, True)
    doc.note("작성 %s · 원(총 %s원) · 비용 후 · 분석 자료이며 투자 자문이 아닙니다" % (datetime.date.today(), won(CFG["총자금"])))

    doc.h("1. 결론")
    grades = [picks[c, g]["grade"] for c in CELLS for g in GOALS]
    doc.li("", "국면별 칸: 10칸 중 확정 %d칸, 잠정 %d칸. 나머지는 쓰지 않습니다." % (grades.count("확정"), grades.count("잠정")))
    lines = []
    for cell in TOTALS:
        parts = []
        for goal in GOALS:
            p = picks[cell, goal]
            against = "고정형 비교 불가" if not (p["name"] and fixed) else \
                "고정형 대비 " + ("우위 확인" if better["고정", cell, goal] else "구분 안 됨")
            parts.append("%s %s(%s, %s)" % (GOAL_NAME[goal], p["name"] or "없음", p["grade"], against))
        lines.append("%s: %s" % (cell, " / ".join(parts)))
    doc.li("", " · ".join(lines) + ".")
    states = [x[1] for x in status.values()]
    doc.li("", "확정 판정: 완료 %d건, 대기 %d건, 보류 %d건, 아직 동결 전인 잠정 후보 %d건." % (
        states.count("완료"), states.count("대기"), states.count("보류"),
        sum(p["grade"] == "잠정" and slot not in status for slot, p in picks.items())))

    doc.h("2. 목적·정의·고정 사항")
    doc.text("상승·하락의 초기·후기에 맞는 전략을 수익극대화형과 손실최소화형으로 나눠 찾고 통합형과 비교합니다.")
    doc.table(["항목", "내용"], [
        ["국면", "KODEX200(일봉 CSV가 겹치는 날은 CSV) 전일 종가와 20일선, 20일선의 5일 전 대비 방향"],
        ["초기·후기", "인식일부터 %d일째까지 초기, 이후 후기" % CFG["초기일수"]],
        ["분석 / 점검 / 잠금", "~%s / ~%s / %s~" % (ANALYSIS_END, CHECK_END, LOCK_FROM)],
        ["확정 구간", "후보별로 12/29와 후보 동결 다음 거래일 중 늦은 날부터 (7장)"],
        ["우위 표기", "후보 전체를 함께 보정한 부호 뒤집기 검정, 단측 %.1f%%" % (100 * ALPHA)],
        ["실행 조건", cond],
        ["기준 동결일", frozen_day]], [25, 75])
    doc.table(["고정 항목(기본안, 사용자 확정 전)", "값"], [[k, str(v)] for k, v in CFG.items()], [60, 40])
    doc.table(["동결 이력", "내용", "사유"], [[h["동결일"], "분석 ~%s, MDD 한도 %s/%s" % (
        h["기준"]["분석종료"], won(h["기준"]["수익_MDD한도"]), won(h["기준"]["손실_MDD한도"])), h.get("사유", "-")]
        for h in history], [20, 40, 40])

    doc.h("3. 자료와 한계")
    doc.text("1분 자료 %s ~ %s. 분석 %d일, 점검 %d일, 잠금 %d일(동결 후보의 확정 판정에만 사용)." % (dates[0], dates[-1], len(ana), len(chk), locked))
    doc.table(["라벨", "분석 일수", "분석 독립 구간", "점검 일수"], [
        [c or "라벨 없음", sum(cells[i] == c for i in ana), len({block[i] for i in ana if cells[i] == c}),
         sum(cells[i] == c for i in chk)] for c in CELLS + (None,)], [40, 20, 20, 20])
    doc.li("", "국면 지수: %s. %s." % (source, daily_state))
    if before < 25:
        doc.li("", "1분 자료 전 일봉이 %d일뿐입니다(25일 필요). 랭킹 전략 모음 화면의 '일봉 CSV 불러오기'로 "
                   "1분 자료 첫날 앞 25일 이상과 겹치는 날이 든 파일을 넣으세요." % before)
    doc.li("", "라벨이 처음 생긴 구간은 시작일을 알 수 없어 %d일째까지 '라벨 없음'입니다." % CFG["초기일수"])
    if not any((cells[i] or "").startswith("상승") for i in ana):
        doc.li("", "분석 구간에 상승 국면이 없어 상승 칸은 판정 불가이며 대기 목록입니다.")
    doc.li("", "기존 전략의 생성·수정일은 앱에 기록이 없습니다. 점검 구간은 이미 본 자료로 보고 탈락 판정에만 씁니다.")

    doc.h("4. 이전 보고서 감사")
    a = next((m for n, m in singles.items() if m["key"] == "s15c" and not n.endswith("(OFF)")), None)
    b = next((m for n, m in singles.items() if m["key"] == "s15a" and not n.endswith("(OFF)")), None)
    if a and b:
        mix = [(x + y) / 2 for x, y in zip(a["v"], b["v"])]
        doc.table(["A안 재현(~%s)" % CHECK_END, "손익 합", "MDD", "일 승률"], [
            [name, won(sum(v[i] for i in seen)), won(mdd([v[i] for i in seen])),
             "%.0f%%" % (100 * mean([float(v[i] > 0) for i in seen if v[i]]))]
            for name, v in (("3.개반", a["v"]), ("1.개외기", b["v"]), ("50:50", mix))], [40, 20, 20, 20])
        down = [i for i in seen if up[i] is False]
        doc.li("", "일손익 상관 %.2f, 하락일 상관 %.2f." % (corr([a["v"][i] for i in seen], [b["v"][i] for i in seen]),
                                                    corr([a["v"][i] for i in down], [b["v"][i] for i in down])))
        for name, months in (("9~11월", ("09", "10", "11")), ("12월", ("12",))):
            x = [a["v"][i] for i in seen if dates[i][5:7] in months and a["v"][i]]
            doc.li("", "3.개반 %s 일 승률 %s (이전 보고서의 승률과 분모가 다를 수 있음)." % (
                name, "%.0f%%" % (100 * mean([float(y > 0) for y in x])) if x else "자료 없음"))
    else:
        doc.text("3.개반 또는 1.개외기 기록이 없어 재현하지 못했습니다.")
    doc.li("", "평가 시각 30개 분포, 166·188 분모, 42/21 분할은 앱에 원자료가 없어 재현하지 않았습니다.")

    doc.h("5. 핵심 산출표")
    doc.table(["칸", "수익극대화형", "손실최소화형"], [[c] + [cell_text(picks[c, g]) for g in GOALS]
                                              for c in CELLS + TOTALS], [16, 42, 42])
    doc.note("칸 표기: 전략 / 등급 / 0 대비 우위(분석 구간, 후보 수 보정) (점검·확정 상태). 전용 전략은 담당 칸이 아닌 날은 현금입니다.")

    doc.h("6. 셀별 결과")
    rows, extra = [], []
    for cell in CELLS + TOTALS:
        for g in GOALS:
            p = picks[cell, g]
            if not p["name"]:
                continue
            s, band = p["s"], ci(p["s"]["v"])
            rows.append([cell, g, won(s["mean"]), "%.0f%%" % s["win"], "-" if s["ratio"] is None else "%.2f" % s["ratio"],
                         won(s["mdd"]), won(s["worst"]), s["trades"], "%d/%d" % (s["days"], s["runs"]),
                         "-" if not band else "%s~%s" % (won(band[0]), won(band[1]))])
            extra.append([cell, g, p["spare"] or "-", p["edge"]])
    if rows:
        doc.table(["칸", "목표", "일평균", "승률", "손익비", "MDD", "최악일", "거래", "일/구간", "95% 구간"], rows,
                  [12, 7, 9, 7, 7, 10, 10, 6, 8, 18])
        doc.table(["칸", "목표", "예비", "1순위와 예비의 차이"], extra, [16, 10, 54, 20])
        doc.note("95% 구간은 후보를 고른 구간의 값이라 우위의 근거가 아닙니다.")
    else:
        doc.text("통과한 후보가 없습니다.")
    doc.h("6.1 탈락 사유", 2)
    why = []
    for (cell, g), p in picks.items():
        count = {}
        for reasons in p["dropped"].values():
            for r in reasons:
                count[r] = count.get(r, 0) + 1
        if count:
            why.append([cell, g, len(p["dropped"]), ", ".join("%s %d" % x for x in sorted(count.items(), key=lambda x: -x[1]))])
    if why:
        doc.table(["칸", "목표", "탈락 수", "사유별 수(중복)"], why, [16, 10, 10, 64])
    doc.h("6.2 손실 기여도(통합형 최대 낙폭 안)", 2)
    for g in GOALS:
        m = picks["통합형", g]["name"]
        if m:
            share = drawdown_share(pool[m]["v"], cells, ana)
            doc.li(GOAL_NAME[g], ", ".join("%s %s원" % (k, won(v)) for k, v in share.items()) or "낙폭 없음")
    doc.h("6.3 전환 시스템과 고정형", 2)
    rows = [["4종 균등분산", fixed]] if fixed else []
    rows += [["전환(%s형)" % GOAL_NAME[g], v] for g, v in switch.items()]
    if rows:
        labeled = [i for i in ana if cells[i]]
        change = {j for i in labeled if i and block[i] != block[i - 1] for j in range(max(0, i - 3), i + 3)}
        doc.table(["구성", "일평균", "MDD", "전환 전후 일평균", "고정형 대비"], [
            [n, won(mean([v[i] for i in ana])), won(mdd([v[i] for i in ana])), won(mean([v[i] for i in ana if i in change])),
             "-" if not fixed or v is fixed else "선정 구간(판정 안 함)"] for n, v in rows],
            [34, 16, 16, 18, 16])
        few = any(len({block[i] for i in ana if (cells[i] or "").startswith(s)}) <= 2 for s in ("상승", "하락"))
        doc.note("인식 지연은 전일까지의 라벨로 반영했습니다. %s10시 판정 스위치는 미구현입니다." % (
            "국면의 독립 구간이 2개 이하라 설계안입니다. " if few else ""))
        for g, v in later.items():
            real, peek = mean([switch[g][i] for i in ana]), mean([v[i] for i in ana])
            doc.li("", "전환(%s형)에 사후 라벨(당일 종가 포함)을 쓰면 일평균 %s원, 인식일 라벨 %s원, 차이(미래정보 효과) %s원. "
                       "실현할 수 없는 값입니다." % (GOAL_NAME[g], won(peek), won(real), won(peek - real)))
    else:
        doc.text("비교할 구성이 없습니다.")

    doc.h("7. 구간별 성과와 감소폭")
    rows = []
    for (cell, g), p in picks.items():
        if not p["name"]:
            continue
        s, t = p["s"], p["t"]
        item, state, text = status.get((cell, g), (None, None, None))
        result = item and item["result"]
        now = "동결 전" if not item else result["grade"] if result else "%s %s" % (state, text)
        rows.append([cell, g, won(s["mean"]), won(t["mean"]) if t["days"] else "-",
                     won(t["mean"] - s["mean"]) if t["days"] else "-", t["days"], now,
                     won(result["mean"]) if result else "-"])
    if rows:
        doc.table(["칸", "목표", "분석 일평균", "점검 일평균", "변화", "점검 일수", "확정 구간", "확정 일평균"], rows,
                  [12, 8, 12, 12, 11, 9, 24, 12])
    else:
        doc.text("대상 후보가 없습니다.")
    rows = []
    for item in items:
        r = item["result"]
        if item["replaced"] and not r:
            continue
        rows.append(["%s·%s%s" % (item["cell"], item["goal"], " (교체됨)" if item["replaced"] else ""), item["name"],
                     item["frozen"], ANALYSIS_END, confirm_start(item["frozen"], dates),
                     r["to"] if r else "-", "%s / %s (%d일·%d건)" % (r["grade"], r["zero"], r["days"], r["trades"]) if r else "미판정"])
    if rows:
        doc.table(["칸·목표", "동결 후보", "동결일", "분석 종료", "판정 시작", "판정 종료", "확정 결과"], rows,
                  [15, 27, 11, 11, 11, 11, 14])

    doc.h("8. 강건성과 경고")
    rows = []
    for (cell, g), p in picks.items():
        if not p["name"]:
            continue
        s = p["s"]
        warn = []
        if s["drop"][2] <= 0:
            warn.append("상위일 의존")
        shifted = None if cell in TOTALS else shift_rank(pool[p["name"]]["v"], cells, ana, cell)
        if shifted is not None and shifted < 0.9:
            warn.append("국면 특화 근거 없음")
        used = pool[p["name"]].get("parts") or [p["name"]]
        if isinstance(used, dict):
            used = [m for names_ in used.values() for m in names_]
        if any(singles.get(m, {}).get("key") in REVISED for m in used):
            warn.append("12/25 수정(분석·점검 사후 적합)")
        rows.append([cell, g] + [won(x) for x in s["drop"]] + ["-" if shifted is None else "%.0f%%" % (100 * shifted),
                                                                 ", ".join(warn) or "-"])
    if rows:
        doc.table(["칸", "목표", "상위1 제외", "2 제외", "3 제외", "라벨 밀기 대비", "경고"], rows, [14, 8, 12, 12, 12, 14, 28])
    rows = []
    for m in sorted({p["name"] for p in picks.values() if p["name"]}):
        if pair(pool[m]):
            x, y = (singles[n]["v"] for n in pool[m]["parts"])
            for w in (0, .25, .5, .75, 1):
                v = [w * x[i] + (1 - w) * y[i] for i in ana]
                rows.append([m, "%d:%d" % (w * 100, 100 - w * 100), won(mean(v)), won(mdd(v)),
                             "%.0f%%" % (100 * both_loss(singles, pool[m]["parts"], ana))])
    if rows:
        doc.table(["조합", "가중치", "일평균", "MDD", "동시 손실일"], rows, [52, 12, 12, 12, 12])
    doc.li("", "인접 파라미터 통과 여부와 평가 시각 분포는 확인하지 않았습니다. 확정 전에 필요합니다.")
    doc.li("", "조합은 두 일손익의 가중합 근사입니다. 정수 수량, 남는 현금, KODEX200·인버스 상쇄 주문은 반영하지 않았습니다.")
    doc.li("", "우위 표기는 이번 후보 %d개를 함께 보정했고 손익 분포의 대칭을 가정합니다. 앱의 다른 화면이나 이전 보고서에서 "
               "시험한 것은 반영하지 못합니다(N=%d, Deflated Sharpe·PBO 미계산)." % (len(pool), n_total))

    doc.h("9. 실전 적용 점검과 다음 단계")
    doc.table(["점검 항목(main_trading.py 대조)", "상태"], [[x, "미확인"] for x in (
        "주문 시점", "중복 주문", "KODEX200·인버스 동시 보유", "전환 시 기존 포지션", "주문 실패·거래 정지",
        "장 마감 청산", "일일·전체 손실 중지선")], [70, 30])
    doc.li("", "다음: 고정 항목과 이 리포트의 후보를 확인한 뒤 랭킹 전략 모음 화면의 '후보 동결'을 누릅니다. 통합형은 %d일, "
               "셀 전용은 셀별 %d일·거래 %d건이 처음 차는 날까지의 자료로 규칙마다 1회 판정합니다." % (
                   CFG["확정_최소일수"], CFG["확정_최소일수"], CFG["셀_최소거래"]))

    doc.h("10. 부록")
    doc.text("탐색 수 N=%d (이번 평가 %d개, 신규 %d개, 누적 실행 %d회). 로그: guide_log.json" % (
        n_total, len(tried), len(new), len(log["runs"])))
    doc.table(["일시", "평가", "신규", "분석 구간", "파라미터"], [[r["일시"], r["평가"], r["신규"], r["분석구간"], r.get("파라미터", "-")]
                                                       for r in log["runs"][-10:]], [28, 12, 12, 34, 14])
    doc.table(["파라미터", "지연", "슬리피지", "옵션", "일봉", "초기일수", "규칙"], [
        [k, p["지연"], p["슬리피지"], p["옵션"], p["일봉"], p["초기일수"], p["규칙"]] for k, p in log["params"].items()],
        [20, 12, 14, 12, 12, 16, 14])
    names = sorted({p["name"] for p in picks.values() if p["name"]})[:6]
    if len(names) > 1:
        doc.table(["후보 간 상관"] + [str(i + 1) for i in range(len(names))], [
            ["%d. %s" % (i + 1, m)] + ["%.2f" % corr([pool[m]["v"][j] for j in ana], [pool[o]["v"][j] for j in ana])
                                      for o in names] for i, m in enumerate(names)], [40] + [10] * len(names))
    doc.li("", "수식: 일평균 = 일손익 합 ÷ 일수(거래 없는 날 0), MDD = 누적손익의 고점 대비 최대 하락, 신뢰구간 = 5일 블록 부트스트랩, 우위 = 날짜별 부호를 %d번 뒤집은 후보 전체 최고값과 비교." % REPS)
    doc.li("", "선정 순서: 수익극대화 일평균→MDD, 손실최소화 MDD→최악일→일평균. 재현 코드: guide_report.py")
    doc.li("", "원인 진단(수급·변동성·거래량·보유 시간 분해)과 새 규칙 탐색은 이 리포트에 포함되지 않습니다.")
    doc.save(path)
