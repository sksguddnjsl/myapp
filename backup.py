# -*- coding: utf-8 -*-
"""날짜별 계산 저장분과 설정을 파일 하나(zip)로 백업·복원한다. 앱 삭제·앱 데이터 삭제 대비."""
import glob
import hashlib
import io
import json
import os
import pickle
import zipfile

NAME = "백테스트_저장분"
MARK = "backup.json"
END = ".trading_cache.pkl"
SETTINGS = ("filters.json", "filters_by_key.json", "opt_apply.json", "opt_frozen.json", "detail_opts.json",
            "capital.json", "chase_off.json", "night_opt.json", "added.json", "adopted_local.json",
            "rank_exclude.json", "bt_history.json",
            "spec_by_key.json", "guide_frozen.json", "guide_log.json", "guide_candidates.json")


class _Plain(pickle.Unpickler):
    """숫자·글자·목록 같은 기본 값만 읽는다. 공용 폴더의 파일은 바뀌었을 수 있어 코드 실행을 막는다."""
    def find_class(self, module, name):
        raise pickle.UnpicklingError("허용하지 않는 자료: %s.%s" % (module, name))


def _records(blob):
    """저장분 내용 -> {(코드 지문, 자료 지문): 하루 결과}. 깨진 곳부터는 버린다."""
    f, out = io.BytesIO(blob), {}
    while True:
        try:
            key, value = _Plain(f).load()
            if not (isinstance(key, tuple) and len(key) == 2 and isinstance(value, tuple) and len(value) == 5):
                return out
            out[key] = value
        except Exception:
            return out


def _write(path, blob):
    with open(path + ".tmp", "wb") as f:
        f.write(blob)
    os.replace(path + ".tmp", path)


REPLAY_CODE = ("trading_bridge.py", "main_trading.py", "strategies.py")


def _merge_candidates(mine, theirs):
    """동결 후보·확정 판정 기록을 합친다. 예전 백업을 복원해도 판정 기록이 지워지지 않게(판정은 1회)."""
    out = {}
    for i in mine + theirs:                              # 지금 앱의 항목을 우선한다
        key = (i["cell"], i["goal"], i["name"], i["frozen"])
        if key not in out:
            out[key] = dict(i)
        elif not out[key]["result"]:
            out[key]["result"] = i["result"]
    latest = {}
    for i in sorted(out.values(), key=lambda i: i["frozen"]):
        if not i["replaced"]:
            old = latest.get((i["cell"], i["goal"]))
            if old:
                old["replaced"] = i["frozen"]            # 한 칸의 판정 대상은 하나
            latest[i["cell"], i["goal"]] = i
    return list(out.values())


def _merge_log(mine, theirs):
    """탐색 로그는 합집합(N 이 줄지 않게)."""
    old = [r for r in theirs.get("runs", []) if r not in mine.get("runs", [])]
    return {"rules": list(dict.fromkeys(mine.get("rules", []) + theirs.get("rules", []))),
            "runs": sorted(old + mine.get("runs", []), key=lambda r: r.get("일시", "")),
            "params": dict(theirs.get("params", {}), **mine.get("params", {}))}


def _merge_frozen(mine, theirs):
    """동결 이력 병합. 같은 날은 지금 앱의 항목이 뒤(현재 기준)."""
    return sorted([x for x in theirs if x not in mine] + mine, key=lambda x: x["동결일"])


MERGE = {"guide_candidates.json": _merge_candidates, "guide_log.json": _merge_log, "guide_frozen.json": _merge_frozen}


def code_stamp(here, names=REPLAY_CODE):
    """names 파일 내용의 지문. 기본값은 trading_bridge.run_all 의 코드 지문과 같아 저장분 재사용 확인에 쓴다."""
    chain = hashlib.md5()
    for n in names:
        for fn in (n, n + "c"):
            try:
                with open(os.path.join(here, fn), "rb") as f:
                    body = f.read()
                chain.update(body[:4] + body[16:] if fn.endswith(".pyc") else body)
                break
            except OSError:
                pass
    return chain.hexdigest()


def sizes(path):
    """백업 파일의 저장분별 크기 {파일 이름: 바이트}. 읽을 수 없으면 {}."""
    try:
        with zipfile.ZipFile(path) as z:
            return {i.filename: i.file_size for i in z.infolist() if i.filename.endswith(END)}
    except (OSError, zipfile.BadZipFile):
        return {}


def smaller(new, old):
    """new 에는 old 의 저장분 중 없거나 10% 넘게 줄어든 것이 있는가."""
    a = sizes(new)
    return any(a.get(n, 0) < size * 0.9 for n, size in sizes(old).items())


def make(data_dir, dest):
    """data_dir 의 저장분·설정 -> dest. 반환 저장분 파일 수. 저장분이 없으면 만들지 않고 0
    (초기화 직후의 빈 백업이 기존 백업을 덮지 않게)."""
    stores = sorted(glob.glob(os.path.join(glob.escape(data_dir), "replay.*" + END)))
    if not stores:
        return 0
    with zipfile.ZipFile(dest + ".tmp", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        z.writestr(MARK, json.dumps({"kind": "backtest-store", "version": 1}))
        for path in stores:
            z.write(path, os.path.basename(path))
        for n in SETTINGS:
            path = os.path.join(data_dir, n)
            if os.path.isfile(path):
                z.write(path, n)
    os.replace(dest + ".tmp", dest)
    return len(stores)


def restore(data_dir, src, here):
    """백업 src 를 data_dir 에 합친다. 같은 날짜는 지금 앱의 값을 남기고, 설정은 백업 값으로 바꾼다.
    반환 (이 앱에서 다시 쓸 수 있는 날짜 수, 예전 코드의 기록 수, 설정 파일 수)."""
    code = code_stamp(here)
    usable, stale, settings = 0, 0, 0
    try:
        z = zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        raise ValueError("저장분 백업 파일(.zip)이 아니거나 덜 받은 파일입니다")
    with z:
        if MARK not in z.namelist():
            raise ValueError("저장분 백업 파일이 아닙니다")
        for n in z.namelist():
            if os.path.basename(n) != n or "\\" in n:
                continue
            path = os.path.join(data_dir, n)
            if n.startswith("replay.") and n.endswith(END):
                old = _records(z.read(n))
                if not old:
                    continue
                mine = [k for k in old if k[0] == code]
                full = [k for k in mine if "start:" not in k[1]]          # 구간 계산분은 날짜가 겹치므로 따로 세지 않는다
                usable = max(usable, len(full or mine))
                stale = max(stale, len(old) - len(mine))
                try:
                    with open(path, "rb") as f:
                        old.update(_records(f.read()))
                except OSError:
                    pass
                _write(path, b"".join(pickle.dumps(kv, -1) for kv in old.items()))
            elif n in SETTINGS:
                blob = z.read(n)
                try:
                    got = json.loads(blob.decode("utf-8"))      # 깨진 설정 파일은 건너뛴다
                    if n in MERGE and os.path.exists(path):
                        with open(path, encoding="utf-8") as f:
                            blob = json.dumps(MERGE[n](json.load(f), got), ensure_ascii=False).encode("utf-8")
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                _write(path, blob)
                settings += 1
    return usable, stale, settings
