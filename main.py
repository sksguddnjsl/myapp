# -*- coding: utf-8 -*-
"""엑셀 백테스트 앱 (Kivy). 계산은 core.py, 여기는 화면만 담당."""
import json
import os
import re
import sys


def _find_here():
    """Pydroid3는 exec()로 실행해 __file__ 이 없다. core.py가 있는 폴더를 찾아 경로에 추가한다."""
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        pass
    cands = [os.getcwd()] + list(sys.path)
    for c in cands:
        if c and os.path.exists(os.path.join(c, "core.py")):
            return c
    for root in ("/storage/emulated/0", "/sdcard", os.path.expanduser("~")):
        base = root.rstrip("/").count("/")
        for dp, dn, fn in os.walk(root):
            if dp.count("/") - base > 4:
                dn[:] = []
                continue
            if "core.py" in fn:
                return dp
    return os.getcwd()


HERE = _find_here()
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import threading
import keep_awake
import backup
import traceback
import zipfile
from datetime import date, datetime

os.environ.setdefault("KIVY_NO_ARGS", "1")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.graphics import Color, Rectangle, RoundedRectangle, Line, Ellipse, InstructionGroup, Triangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.button import Button
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.widget import Widget
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import ScreenManager, Screen, SlideTransition
from kivy.uix.stencilview import StencilView
from kivy.uix.textinput import TextInput
from kivy.utils import escape_markup, platform

import core
import analysis as unified
import trading_bridge as live_rules
import ranking as strategy_score

FONT = os.path.join(HERE, "NanumGothic.ttf")
if os.path.exists(FONT):                      # 기본 폰트(Roboto)에는 한글이 없어서 교체
    LabelBase.register(name="Roboto", fn_regular=FONT, fn_bold=FONT)
else:
    FONT = "Roboto"                           # 글꼴 파일이 없어도 입력칸·팝업에서 앱이 종료되지 않게

if platform not in ("android", "ios"):
    from kivy.core.window import Window
    Window.size = (430, 860)

OPTIONS = ["B", "B-1", "B-2", "B-3", "A1", "A2", "D", "규칙1", "규칙2", "1", "pce", "최적", "최적1", "최적2"]
BEST_POOL = ["B", "B-1", "B-2", "B-3", "1", "A1", "A2", "D", "pce"]      # 최적을 이룰 수 있는 전략
POOL = [k for k in core.AUTO_POOL if k in BEST_POOL]          # 자동 탐색 후보
MAIN_ROWS = ("1", "D")          # 전체전략에 따로 넣는 메인 전략(나머지는 봇 항목과 같음)
NIGHT = ("D2", "D2x1", "규칙1", "규칙2")          # 외기.30분/종가(D)의 상세분석 옵션 값(목록에는 없음)
DEFAULT_ON = ("B", "B-1", "B-2", "B-3", "A1", "A2", "D", "규칙1", "규칙2")      # 처음부터 켜 두는 전략
SLOT_NAMES = ("최적",) + core.SLOTS
# 랭킹(전체전략) 키 -> 같은 규칙의 메인화면 칩
MAIN_EQ = {"s15": "B", "s15a": "B-1", "s15b": "B-2", "s15c": "B-3", "s15d": "A1", "amom": "A2", "amom_a1": "A1"}
EXTRA_COLORS = ((1.0, 0.55, 0.2, 1), (0.6, 1.0, 0.8, 1), (0.85, 0.7, 1.0, 1), (1.0, 0.9, 0.6, 1), (0.6, 0.85, 1.0, 1))
L = core.label          # 화면 표시 이름
# 마지막 결과를 만든 계산 코드. 지문이 다르면 옛 결과를 다시 보여 주지 않는다
RESULT_CODE = ("core.py", "analysis.py") + backup.REPLAY_CODE
STRAT_DESC = {
    "최적1": "'수동 구성'에서 최적1로 고른 전략들의 균등 평균(100만원 기준).",
    "최적2": "'수동 구성'에서 최적2로 고른 전략들의 균등 평균(100만원 기준).",
    "B": "[조합4개 전체] 하위 전략 4개(1.개외기/수급·2.개반외기/수급·3.개반/수급·4.지수/1.0%)에 투자금을 4등분. 30분마다 수급을 보고 KODEX200·인버스·현금을 정하고 당일 청산.",
    "B-1": "조합4개의 하위 전략 ① 1.개외기/수급. 개인·외국인·기관 중 가장 강한 그룹의 누적 순매수 방향을 30분마다 따라감. 최소 보유 90분. 투자금 전액(조합4개는 4개 평균).",
    "B-2": "조합4개의 하위 전략 ② 2.개반외기/수급. 개인 반대·외국인·기관 중 가장 강한 그룹의 30분 변화 방향을 따라감. 최소 보유 90분. 투자금 전액.",
    "B-3": "조합4개의 하위 전략 ③ 3.개반/수급. 개인 수급의 30분 변화 반대로 진입, 최소 보유 60분, 손실 -200bp에서 청산(당일 종료). 투자금 전액.",
    "B-4": "조합4개의 하위 전략 ④ 4.지수/1.0%. 09:30 KODEX200 대비 하락하면 인버스, 1.0% 이상 오르면 KODEX200(30분 간격). 투자금 전액.",
    "1": "조합4개에서 전일 손익이 손실이면 당일 절반은 지수/0.2%로 운용.",
    "2": "조합4개에서 지수가 당일 첫 값보다 1% 이상 올라 있으면 KODEX200 신규매수 안 함(추격금지).",
    "1+2": "추격금지를 적용한 조합4개 위에 전일손실/50%를 적용. 전일 손익이 손실이면 당일 절반은 지수/0.2%로 운용.",
    "A1": "KODEX200이 09:30 가격보다 1.0% 이상 오르면 매수, 내려가면 인버스, 그 사이면 유지. 30분마다 판단, 지수 필터 없음. 당일 청산. 학습 최적값이라 낙관적.",
    "A2": "KODEX200이 09:30 가격보다 0.2% 이상 오르면 매수, 그보다 내려가면 인버스, 그 사이면 유지. 3분마다 판단. 지수가 전일 종가 아래면 매수 대신 인버스. 당일 청산.",
    "D": "종가에 사서 다음 날 시가에 매도. 외국인+기관의 1시간 수급은 따라가고 지수의 30분 움직임은 반대로. 두 신호가 모두 강하고 방향이 같을 때만 투자금 전액 매수.",
    "D2": "D와 달리 한 규칙만 신호인 날도 절반을 매수. 두 신호의 방향이 다르면 매수 안 함. 종가 매수 → 익일 시가 매도.",
    "D2x1": "종가D2와 같지만 한 규칙만 신호인 날은 투자금 전액(1배)으로 매수. 두 규칙이 같은 방향이면 절반씩, 다르면 매수 안 함.",
    "규칙1": "종가D 중 외국인+기관 1시간 수급을 따라가는 규칙만 단독 운용(1배). 종가 매수 → 익일 시가 매도.",
    "규칙2": "종가D 중 지수의 마지막 30분 움직임과 반대로 가는 규칙만 단독 운용(1배). 종가 매수 → 익일 시가 매도.",
    "pce": "개인 순매수 변화의 반대로 가는 후보 전략(미채택). 실매매(봇) 재현값.",
    "최적": "아래 '최적 구성'의 전략들을 균등 평균(100만원 기준). 수동이면 직접 고른 전략, 자동이면 후보 중 수익극대화·손실최소화·균등 기준으로 찾은 조합.",
}

TABS = ["그래프", "요약", "상승·하락", "전·중·후반", "상품별", "월별", "일별", "반등율"]

C_BG = (0.016, 0.047, 0.094, 1)
C_CARD = (0.039, 0.094, 0.169, 1)
C_BTN = (0.071, 0.145, 0.239, 1)
C_GREEN = (0.07, 0.75, 0.33, 1)
C_CARD2 = (0.027, 0.071, 0.133, 1)
C_BLUE = (0.000, 0.267, 0.349, 1)     # 선택된 칩·탭 배경(어두운 청록)
C_ON = (0.10, 0.90, 0.95, 1)        # 선택된 칩·탭 글자(밝은 청록)
C_TEAL = (0.00, 0.83, 0.90, 1)      # 로고
C_GOLD = (0.86, 0.91, 0.97, 1)      # 섹션 제목(회색)
C_RUN = (0.10, 0.90, 0.55, 1)       # 실행 버튼(연두)
C_RUNTX = (0.02, 0.08, 0.04, 1)
C_AMBER = (0.96, 0.71, 0.04, 1)
C_GREENBG = (0.059, 0.227, 0.2, 1)
C_GREENTX = (0.43, 0.94, 0.78, 1)
C_MUTED = (0.56, 0.66, 0.79, 1)
C_HEAD = (0.31, 0.85, 0.95, 1)
C_TEXT = (0.92, 0.93, 0.95, 1)
C_UP = (1.0, 0.36, 0.36, 1)           # 수익/상승 = 빨강
C_DN = (0.36, 0.62, 1.0, 1)           # 손실/하락 = 파랑
C_IDX = (0.98, 0.50, 0.75, 1)
C_BG1 = C_CARD
C_BG2 = C_CARD2
SERIES_COL = {"B": (0.62, 0.68, 0.78, 1), "B-1": (0.75, 0.80, 0.88, 1), "B-2": (0.55, 0.70, 0.80, 1), "B-3": (0.70, 0.62, 0.55, 1), "B-4": (0.50, 0.62, 0.65, 1), "1": (0.45, 0.85, 0.55, 1), "2": (0.30, 0.64, 1.0, 1),
              "1+2": (0.66, 0.55, 0.98, 1), "A1": (0.98, 0.85, 0.30, 1), "A2": (0.95, 0.65, 0.0, 1),
              "D": (1.0, 0.45, 0.35, 1), "D2": (0.98, 0.45, 0.75, 1), "D2x1": (1.0, 0.65, 0.85, 1), "규칙1": (0.80, 0.40, 0.95, 1), "규칙2": (0.13, 0.83, 0.93, 1), "pce": (0.55, 0.95, 0.35, 1),
              "B+1+2+D2": (0.35, 0.9, 0.5, 1), "최적": (1.0, 1.0, 1.0, 1),
              "최적1": (0.75, 1.0, 0.3, 1), "최적2": (1.0, 0.75, 0.3, 1)}


def _hex(c):
    return "%02x%02x%02x" % tuple(int(x * 255) for x in c[:3])


def won(v):
    return "{:+,.0f}".format(v)


def pct(v, d=1):
    return ("{:+,.%df}%%" % d).format(v)


# ------------------------------------------------------------------ 표 위젯

def _shade(widget, rgba):
    with widget.canvas.before:
        Color(*rgba)
        rect = Rectangle(pos=widget.pos, size=widget.size)

    def upd(*_):
        rect.pos, rect.size = widget.pos, widget.size
    widget.bind(pos=upd, size=upd)


def _pn_color(v, default):
    t = str(v)
    if len(t) > 1 and t[0] in "+-" and t[1].isdigit() and t.strip("+-,.%0") != "":
        return C_UP if t[0] == "+" else C_DN
    return default


_FONT_PROBE = {}


def _fit_size(text, avail, base, bold):
    """칸 너비(avail px)에 text가 들어가도록 글자 크기를 줄여서 돌려준다."""
    from kivy.core.text import Label as CoreLabel
    if "name" not in _FONT_PROBE:
        _FONT_PROBE["name"] = Label().font_name
    try:
        ext = CoreLabel(font_size=base, bold=bold, font_name=_FONT_PROBE["name"]).get_extents(str(text))[0]
    except Exception:
        return base
    avail *= 0.94
    if ext > avail > 0:
        return max(sp(8), base * avail / ext)
    return base


def _row(vals, widths, h, color, bg, first_left=True, bold=False, pn=False, fit=False, box=BoxLayout):
    r = box(orientation="horizontal", size_hint=(None, None), size=(sum(widths), h))
    _shade(r, bg)
    for j, (v, w) in enumerate(zip(vals, widths)):
        c = _pn_color(v, color) if pn else color
        fs = _fit_size(v, w - dp(8), sp(12), bold) if fit else sp(12)
        lb = Label(text=str(v), size_hint=(None, 1), width=w, color=c, font_size=fs,
                   halign="left" if (j == 0 and first_left) else "right", valign="middle", bold=bold)
        lb.text_size = (w - dp(8), h)
        r.add_widget(lb)
    return r


class TapRow(ButtonBehavior, BoxLayout):
    pass


def make_table(headers, rows, widths, red_rows=(), bold_rows=(), pn=True, fit=None, on_row=None):
    """headers/rows: 문자열 리스트. red_rows: 빨간 글자로 표시할 행 번호(상승일).
    fit=px 를 주면 표 전체 너비를 그 값에 맞추고, 긴 글자는 글자 크기를 줄여 잘리지 않게 한다."""
    h = dp(35)
    widths = [dp(w) for w in widths]
    if fit:
        k = fit / float(sum(widths))
        widths = [w * k for w in widths]
    box = BoxLayout(orientation="vertical", size_hint=(None, None), spacing=dp(1))
    box.width = sum(widths)
    box.height = h * (len(rows) + 1) + dp(1) * len(rows)
    box.add_widget(_row(headers, widths, h, C_HEAD, (0.14, 0.19, 0.30, 1), bold=True, fit=bool(fit)))
    for i, r in enumerate(rows):
        col = C_UP if i in red_rows else C_TEXT
        line = _row(r, widths, h, col, C_BG1 if i % 2 == 0 else C_BG2, bold=(i in bold_rows),
                    pn=(pn and i not in red_rows), fit=bool(fit), box=TapRow if on_row else BoxLayout)
        if on_row:
            line.bind(on_release=lambda w, i=i: on_row(i))
        box.add_widget(line)
    return box


# ------------------------------------------------------------------ 결과 탭 내용

def tab_summary(res):
    o = res["order"]
    heads = ["전략", "총손익", "수익률", "MDD", "최악일", "최고일", "승일", "거래수"]
    rows = []
    for s in o:
        m = res["summary"][s]
        rows.append([L(s), won(m["total"]), pct(m["ret"]), won(m["mdd"]), won(m["worst"]), won(m["best"]),
                     "%.0f%%" % m["win"], m["trades"] if m["trades"] is not None else "-"])
    note = "%s ~ %s, %d거래일(상승 %d / 하락 %d), 수수료 편도 0.0037%%·세전 · 지연 %d분 · 슬리피지 %d틱" % (
        res["period"][0], res["period"][1], res["n"], res["up_days"], res["down_days"], res["delay"], res["slip"])
    note += "\n표본 내 · 09:30 · 수수료만(호가폭·정수 주 미반영) · 세전. A·D는 호가폭 미반영, pce는 자체 불리 체결"
    return note, heads, rows, [80, 92, 72, 88, 88, 88, 56, 62], (), ()


def tab_updown(res):
    heads = ["전략", "상승일 합", "일평균", "승일", "하락일 합", "일평균", "승일"]
    rows = []
    for s in res["order"]:
        a, b = res["splits"][s]["상승"], res["splits"][s]["하락"]
        rows.append([L(s), won(a["sum"]), won(a["avg"]), "%.0f%%" % a["win"], won(b["sum"]), won(b["avg"]), "%.0f%%" % b["win"]])
    note = "상승일 %d일 / 하락일 %d일 (지수 종가 vs 전일 종가, 첫날은 당일 첫 지수). D는 매수일 기준" % (
        res["up_days"], res["down_days"])
    return note, heads, rows, [80, 92, 80, 56, 92, 80, 56], (), ()


def tab_halves(res):
    keys = core.PARTS + core.CELL_KEYS
    heads = ["전략"] + list(keys) + ["6칸"]
    rows = []
    for s in res["order"]:
        sp_ = res["splits"][s]
        rows.append([L(s)] + [won(sp_[k]["sum"]) for k in keys] + ["O" if sp_["동시만족"] else "X"])
    note = "분석 기간 거래일 3등분. 6칸 O = 여섯 칸 모두 > 0"
    return note, heads, rows, [80] + [86] * 3 + [92] * 6 + [46], (), ()


def tab_product(res):
    heads = ["전략", "상품", "손익", "상승일", "하락일", "거래", "승률"]
    rows = []
    for s in res["order"]:
        if s not in res["product"]:
            continue
        for side, nm in (("L", "KODEX200"), ("I", "인버스")):
            a = res["product"][s][side]
            wr = 100.0 * a[4] / a[3] if a[3] else 0
            rows.append([L(s), nm, won(a[0]), won(a[1]), won(a[2]), a[3], "%.0f%%" % wr])
    note = "거래 단위(진입~청산) 손익을 보유 상품에 귀속. 1·최적은 여러 전략을 섞은 것이라 제외"
    return note, heads, rows, [56, 84, 90, 90, 90, 52, 56], (), ()


def tab_monthly(res):
    o = res["order"]
    heads = ["월", "일수", "코스피", "월등락", "평균반등"] + [L(s) for s in o]
    rows = []
    for m in res["months"]:
        rows.append([m["month"][2:], m["days"], "{:,.2f}".format(m["close"]), pct(m["chg"], 2), "%.2f%%" % m["rebound"]]
                    + [won(m["vals"][s]) for s in o])
    rows.append(["합계", res["n"], "", "", ""] + [won(sum(m["vals"][s] for m in res["months"])) for s in o])
    note = "월등락 = 월말 종가 ÷ 전월 마지막 종가 - 1 (9월은 09-28 첫 지수 기준). 평균반등 = 일별 반등율의 월 평균"
    widths = [56, 46, 76, 70, 70] + [88] * len(o)
    return note, heads, rows, widths, (), (len(rows) - 1,)


def tab_daily(res):
    o = res["order"]
    prov = set(res.get("provisional") or [])
    heads = ["날짜", "코스피", "등락", "반등"] + [L(s) for s in o]
    rows = [[d["date"][5:] + ("*" if d["date"] in prov else ""), "{:,.2f}".format(d["close"]), pct(d["chg"], 2),
             "%.2f%%" % d["rebound"]] + [won(d["vals"][s]) for s in o]
            for d in reversed(res["daily"])]
    rows.append(["합계", "", "", ""] + [won(sum(d["vals"][s] for d in res["daily"])) for s in o])
    note = "최근 날짜부터. 값은 전략별 하루 손익(원)" + (" · * = 잠정 자료" if prov else "")
    widths = [60, 76, 70, 64] + [88] * len(o)
    return note, heads, rows, widths, (), (len(rows) - 1,)


def tab_rebound(res):
    o = res["order"]
    heads = ["반등율 구간", "일수"] + [L(s) for s in o]
    rows = [[b["name"], b["days"]] + [won(b["avg"][s]) for s in o] for b in res["rebound_buckets"]]
    note = "지수 반등율 = 종가 ÷ 당일 장중 최저 지수 - 1. 값은 전략별 일평균 손익(원)"
    return note, heads, rows, [96, 50] + [88] * len(o), (), ()


# ------------------------------------------------------------------ 누적 손익 그래프

class CurveChart(Widget):
    """누적 손익 곡선. 터치/드래그하면 그날 값을 on_pick(i)로 알린다."""

    def __init__(self, dates, order, cum, on_pick, index, show_index, **kw):
        super().__init__(**kw)
        self.index, self.show_index = index, show_index
        self.dates, self.order, self.cum, self.on_pick = dates, order, cum, on_pick
        self.sel = len(dates) - 1
        self._lbls = []
        self.bind(pos=self._redraw, size=self._redraw)

    def _geom(self):
        l, r, t, b = dp(12), dp(42) if self.show_index else dp(12), dp(8), dp(22)
        return self.x + l, self.y + b, max(1, self.width - l - r), max(1, self.height - t - b)

    def _label(self, text, x, y, w, halign, color=C_MUTED):
        lb = Label(text=text, font_size=sp(10), color=color, size_hint=(None, None),
                   size=(w, dp(14)), pos=(x, y), halign=halign, valign="middle")
        lb.text_size = lb.size
        self.add_widget(lb)
        self._lbls.append(lb)

    def _redraw(self, *_):
        self.canvas.clear()
        for lb in self._lbls:
            self.remove_widget(lb)
        self._lbls = []
        n = len(self.dates)
        if n == 0 or self.width < 10 or self.height < 10:
            return
        x0, y0, w, h = self._geom()
        vals = [v for s in self.order for v in self.cum[s]]
        lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
        if hi - lo < 1:
            hi = lo + 1
        pad = (hi - lo) * 0.08
        lo, hi = lo - pad, hi + pad

        def X(i):
            return x0 + (w * i / (n - 1) if n > 1 else w / 2)

        def Y(v):
            return y0 + h * (v - lo) / (hi - lo)

        lo2, hi2 = min(self.index), max(self.index)
        if hi2 - lo2 < 0.01:
            hi2 = lo2 + 1

        def Y2(v):
            return y0 + h * (0.04 + 0.92 * (v - lo2) / (hi2 - lo2))

        with self.canvas:
            Color(0.16, 0.21, 0.31, 1)
            for k in range(5):
                yy = Y(lo + (hi - lo) * k / 4)
                Line(points=[x0, yy, x0 + w, yy], width=1)
            Color(0.62, 0.67, 0.76, 1)
            Line(points=[x0, Y(0), x0 + w, Y(0)], width=1)
            if n > 1:
                for s in self.order:
                    pts = []
                    for i, v in enumerate(self.cum[s]):
                        pts += [X(i), Y(v)]
                    Color(*SERIES_COL.get(s, (1, 1, 1, 1)))
                    if s != "A2":
                        Line(points=pts, width=dp(1), joint="round")
                        continue
                    left, pen = dp(6), True      # A2는 점선
                    for k in range(0, len(pts) - 2, 2):
                        ax, ay, bx, by = pts[k:k + 4]
                        d = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
                        t = 0.0
                        while d - t > 0.01:
                            st = min(left, d - t)
                            if pen:
                                Line(points=[ax + (bx - ax) * t / d, ay + (by - ay) * t / d,
                                             ax + (bx - ax) * (t + st) / d, ay + (by - ay) * (t + st) / d], width=dp(1))
                            t += st
                            left -= st
                            if left <= 0.01:
                                pen = not pen
                                left = dp(6) if pen else dp(4)
            i = self.sel
            if self.show_index:
                Color(*C_IDX)
                if n > 1:
                    Line(points=[c for k, v in enumerate(self.index) for c in (X(k), Y2(v))], width=dp(0.8), joint="round")
                Ellipse(pos=(X(i) - dp(2.5), Y2(self.index[i]) - dp(2.5)), size=(dp(5), dp(5)))
            Color(0.8, 0.85, 0.95, 0.9)
            Line(points=[X(i), y0, X(i), y0 + h], width=1)
            for s in self.order:
                Color(*SERIES_COL.get(s, (1, 1, 1, 1)))
                Ellipse(pos=(X(i) - dp(3), Y(self.cum[s][i]) - dp(3)), size=(dp(6), dp(6)))
        if self.show_index:
            for v in (lo2, (lo2 + hi2) / 2, hi2):
                self._label("{:,.0f}".format(v), x0 + w + dp(4), Y2(v) - dp(7), dp(38), "left", C_IDX)
        ly = self.y + dp(4)
        self._label(self.dates[0][5:], x0 - dp(4), ly, dp(50), "left")
        if n > 2:
            self._label(self.dates[n // 2][5:], X(n // 2) - dp(25), ly, dp(50), "center")
        self._label(self.dates[-1][5:], x0 + w - dp(46), ly, dp(50), "right")

    def set_index(self, on):
        self.show_index = on
        self._redraw()

    def _pick(self, touch):
        n = len(self.dates)
        if n < 2 or not self.collide_point(*touch.pos):
            return False
        x0, y0, w, h = self._geom()
        i = int(round((touch.x - x0) / w * (n - 1)))
        i = max(0, min(n - 1, i))
        if i != self.sel:
            self.sel = i
            self._redraw()
            self.on_pick(i)
        return True

    def on_touch_down(self, t):
        if self._pick(t):
            t.grab(self)
            return True
        return super().on_touch_down(t)

    def on_touch_move(self, t):
        if t.grab_current is self:
            self._pick(t)
            return True
        return super().on_touch_move(t)

    def on_touch_up(self, t):
        if t.grab_current is self:
            t.ungrab(self)
            return True
        return super().on_touch_up(t)


def _round(widget, rgba, radius):
    """둥근 배경. 반환한 Color를 바꾸면 배경색이 바뀐다."""
    with widget.canvas.before:
        col = Color(*rgba)
        rect = RoundedRectangle(pos=widget.pos, size=widget.size)

    def upd(*_):
        r = min(dp(radius), widget.height / 2.0)
        rect.pos, rect.size, rect.radius = widget.pos, widget.size, [r]
    widget.bind(pos=upd, size=upd)
    upd()
    return col


VERDICT_COL = {"권장": C_RUN, "보류": C_AMBER, "금지": C_UP}


def option_verdict(rows, name, value, default):
    """(판정, 값). 권장 = 채택 기준 통과, 금지 = 세 구간 합계가 미적용보다 감소, 그 밖은 보류.
    기본값이면 선택 가능한 값 전체를 보고, 아니면 지금 고른 값만 본다."""
    def one(r):
        if r["ok"]:
            return "권장"
        short = "거래" in r["note"] or "판정 불가" in r["note"]
        return "금지" if not short and sum(r["on"]) < sum(r["off"]) - 1e-6 else "보류"

    found = [r for r in rows if r["name"] == name and (value == default or r["value"] == value)]
    if not found:
        return None, None
    good = [r for r in found if r["ok"]]
    if good:
        best = max(good, key=lambda r: sum(r["on"]) - sum(r["off"]))
        return "권장", best["value"]
    return ("금지" if all(one(r) == "금지" for r in found) else "보류"), None


def mark_verdict(w, verdict):
    """버튼 테두리와 글자를 판정 색으로(바탕색은 그대로). verdict=None 이면 원래대로."""
    old = getattr(w, "_verdict_edge", None)
    if old:
        w.unbind(pos=old, size=old)
        w.canvas.after.clear()
        w.color = w._verdict_base
        w._verdict_edge = None
    if verdict is None:
        return
    col = VERDICT_COL[verdict]
    w._verdict_base, w.color = list(w.color), col

    def edge(*_):
        w.canvas.after.clear()
        with w.canvas.after:
            Color(*col)
            Line(rounded_rectangle=(w.x, w.y, w.width, w.height, dp(10)), width=dp(1.4))

    w._verdict_edge = edge
    w.bind(pos=edge, size=edge)
    edge()


class RButton(Button):
    def __init__(self, bg, radius=12, **kw):
        kw.setdefault("color", (1, 1, 1, 1))
        super().__init__(background_normal="", background_down="", background_disabled_normal="",
                         background_color=(0, 0, 0, 0), **kw)
        self._col = _round(self, bg, radius)
        self.bg = bg
        self.bind(state=lambda *_: self.paint())

    def paint(self, bg=None):
        self.bg = bg or self.bg
        k = 1.25 if self.state == "down" else 1
        self._col.rgba = [min(1, c * k) for c in self.bg[:3]] + [1]


class Chip(ToggleButton):
    """전략 선택 알약 칩. 켜짐 = 파랑."""

    def __init__(self, key, on=False, title=None, **kw):
        super().__init__(text=title or key, background_normal="", background_down="",
                         background_color=(0, 0, 0, 0), font_size=sp(13), **kw)
        self.key = key
        self._col = _round(self, C_CARD, 10)
        self.bind(state=self._sync)
        if on:
            self.state = "down"
        self._sync()

    def _sync(self, *_):
        on = self.state == "down"
        self._col.rgba = C_BLUE if on else C_CARD
        self.color = C_ON if on else C_TEXT

    @property
    def active(self):
        return self.state == "down"


def _btn(text, bg, **kw):
    return RButton(bg, text=text, **kw)


def _text(text, size, color, halign="left", h=None, **kw):
    lb = Label(text=text, font_size=sp(size), color=color, halign=halign, valign="middle", **kw)
    if h:
        lb.size_hint_y, lb.height = None, dp(h)
    lb.bind(size=lambda w, sz: setattr(w, "text_size", sz))
    return lb


def _wrap(text, size, color, **kw):
    """줄 수에 맞춰 높이가 늘어나는 글자(잘림 방지)."""
    kw.setdefault("line_height", 1.35)
    lb = Label(text=text, font_size=sp(size), color=color, halign="left", size_hint_y=None, **kw)
    lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
            texture_size=lambda w, v: setattr(w, "height", v[1]))
    return lb


def _column(spacing=10, **kw):
    """내용만큼 높이가 늘어나는 세로 상자."""
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(spacing), height=0, **kw)
    box.bind(minimum_height=box.setter("height"))
    return box


class TableView(StencilView):
    """가로로 긴 표를 잘라 보여주는 창. ScrollView가 아니라서 터치를 가로채지 않는다."""

    def __init__(self, table, **kw):
        super().__init__(**kw)
        self.table, self.scroll_x = table, 0.0
        self.add_widget(table)
        self.bind(pos=self._place, size=self._place)

    def _place(self, *_):
        over = max(0, self.table.width - self.width)
        self.table.pos = (self.x - over * self.scroll_x, self.top - self.table.height)

    def slide(self, dx):
        over = self.table.width - self.width
        if over > 0:
            self.scroll_x = min(1.0, max(0.0, self.scroll_x - dx / over))
            self._place()


class Page(ScrollView):
    """전체 화면 스크롤. 표 위에서는 상하 = 화면, 좌우 = 표."""
    table = None

    def on_touch_down(self, touch):
        if not hasattr(self, "_timeout"):
            self._timeout = self.scroll_timeout
        t = self.table
        on = bool(t and t.parent and t.collide_point(*t.parent.to_widget(*touch.pos)))
        touch.ud["on_table"], touch.ud["axis"] = on, None
        self.scroll_timeout = 100000 if on else self._timeout
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.ud.get("on_table"):
            if touch.ud["axis"] is None:
                ax, ay = abs(touch.x - touch.ox), abs(touch.y - touch.oy)
                if max(ax, ay) > dp(8):
                    touch.ud["axis"] = "x" if ax > ay else "y"
            if touch.ud["axis"] == "x":
                self.table.slide(touch.dx)
                return True
        return super().on_touch_move(touch)


def _badge(text, w=70):
    lb = Label(text=text, font_size=sp(11), bold=True, color=C_GREEN, size_hint=(None, None), size=(dp(w), dp(26)))
    lb.col = _round(lb, (0.08, 0.2, 0.2, 1), 100)
    return lb


def _set_badge(lb, text, color=C_GREEN):
    lb.text, lb.color = text, color
    lb.col.rgba = [color[0] * .2, color[1] * .2 + .04, color[2] * .2 + .06, 1]


def _mid(w):
    a = AnchorLayout(size_hint_x=None, width=w.width)
    a.add_widget(w)
    return a


class RingGauge(Widget):
    """원형 게이지(승일 등). value 0~100"""

    def __init__(self, value, text, color, thick=4, tsize=12, **kw):
        super().__init__(**kw)
        self.value, self.color, self.thick = value, color, thick
        self.lb = Label(text=text, font_size=sp(tsize), bold=True, color=C_TEXT, size_hint=(None, None))
        self.add_widget(self.lb)
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_):
        self.canvas.before.clear()
        n = min(self.width, self.height)
        r = max(1, n / 2 - dp(self.thick))
        cx, cy = self.center
        with self.canvas.before:
            Color(0.14, 0.16, 0.19, 1)
            Line(circle=(cx, cy, r), width=dp(self.thick))
            Color(*self.color)
            Line(circle=(cx, cy, r, 0, 360.0 * max(0.0, min(100.0, self.value)) / 100.0), width=dp(self.thick), cap="round")
        self.lb.size = (n, dp(22))
        self.lb.center = (cx, cy)


class TableIcon(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_):
        self.canvas.clear()
        n = dp(20)
        x, y = self.center_x - n / 2, self.center_y - n / 2
        with self.canvas:
            Color(0.38, 0.65, 0.98, 1)
            Line(rounded_rectangle=(x, y, n, n, dp(3)), width=dp(1.2))
            Line(points=[x, y + n / 2, x + n, y + n / 2], width=dp(1.2))
            Line(points=[x + n / 2, y, x + n / 2, y + n], width=dp(1.2))


class OutlineButton(RButton):
    """어두운 바탕 + 색 테두리 + 같은 색 글자 (하단바용)."""

    def __init__(self, color, **kw):
        super().__init__(C_BG, **kw)
        self.line_color = color
        self.color = color
        self.bind(pos=self._edge, size=self._edge)

    def set_active(self, on):
        self.paint(self.line_color if on else C_BG)
        self.color = C_BG if on else self.line_color

    def _edge(self, *_):
        self.canvas.after.clear()
        with self.canvas.after:
            Color(*self.line_color)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(12)), width=dp(1.2))


class RunButton(RButton):
    def __init__(self, **kw):
        kw.setdefault("color", C_RUNTX)
        kw.setdefault("disabled_color", C_RUNTX)     # 계산 중(비활성)에도 글자가 보이게
        kw.setdefault("padding", [dp(22), 0, 0, 0])     # 왼쪽에 심벌 자리: 심벌+글자 묶음이 가운데 온다
        super().__init__(C_RUN, **kw)
        self.bind(pos=self._icon, size=self._icon, texture_size=self._icon)

    def _icon(self, *_):
        self.canvas.after.clear()
        x, y = self.center_x - self.texture_size[0] / 2 + dp(8), self.center_y
        with self.canvas.after:
            Color(*C_RUNTX)
            Line(circle=(x, y, dp(8)), width=dp(1.1))
            Triangle(points=[x - dp(2.5), y - dp(4), x - dp(2.5), y + dp(4), x + dp(4), y])



# ------------------------------------------------------------------ 계열별 상세분석

def _streak(vals, cond):
    best = cur = 0
    for v in vals:
        cur = cur + 1 if cond(v) else 0
        best = max(best, cur)
    return best


def detail_sections(res, s):
    """선택한 전략(계열) 하나의 상세 표들. [(제목, 설명, 머리글, 행, 너비, 빨간행), ...]"""
    daily = res["daily"]
    vals = [d["vals"][s] for d in daily]
    out = []

    sp_ = res["splits"][s]
    rows = [[k, sp_[k]["days"], won(sp_[k]["sum"]), won(sp_[k]["avg"]), "%.0f%%" % sp_[k]["win"]]
            for k in core.SPLIT_KEYS]
    n = len(daily)
    spans = " / ".join("%s %s~%s" % (name, daily[n * i // 3]["date"][5:], daily[n * (i + 1) // 3 - 1]["date"][5:])
                       for i, name in enumerate(core.PARTS) if n * (i + 1) // 3 > n * i // 3)
    out.append(("구간별 손익", "상승·하락 = 지수 종가 vs 전일 종가. %s. 여섯 칸 모두 플러스면 %s" % (
        spans, "O (충족)" if sp_["동시만족"] else "X (미충족)"),
        ["구간", "일수", "합계", "일평균", "승일"], rows, [84, 44, 92, 80, 50], ()))

    rows, cum = [], 0.0
    for m in res["months"]:
        cum += m["vals"][s]
        rows.append([m["month"][2:], m["days"], won(m["vals"][s]), won(cum), pct(m["chg"], 2)])
    out.append(("월별 손익", "월등락은 코스피 기준. 누적은 월말까지의 총손익",
                ["월", "일수", "손익", "누적", "코스피"], rows, [54, 44, 86, 86, 70], ()))

    if s in res["product"]:
        rows = []
        for side, nm in (("L", "KODEX200"), ("I", "인버스")):
            a = res["product"][s][side]
            wr = 100.0 * a[4] / a[3] if a[3] else 0
            rows.append([nm, won(a[0]), won(a[1]), won(a[2]), "%d건 %.0f%%" % (a[3], wr)])
        out.append(("상품별 손익", "거래(진입~청산) 단위 손익을 보유 상품에 귀속",
                    ["상품", "손익", "상승일", "하락일", "거래·승률"], rows, [70, 72, 72, 72, 64], ()))

    rows = [[b["name"], b["days"], won(b["avg"][s])] for b in res["rebound_buckets"]]
    out.append(("지수 반등율 구간별", "반등율 = 종가 ÷ 장중 최저 지수 - 1. 값은 일평균 손익",
                ["반등율", "일수", "일평균"], rows, [110, 60, 110], ()))

    order = sorted(range(len(daily)), key=lambda i: -vals[i])
    def drow(i):
        d = daily[i]
        return [d["date"][5:], won(vals[i]), pct(d["chg"], 2), "%.2f%%" % d["rebound"]]
    top, bot = order[:5], order[::-1][:5]
    out.append(("최고 5일", "", ["날짜", "손익", "지수등락", "반등"], [drow(i) for i in top], [70, 100, 80, 80], ()))
    out.append(("최악 5일", "", ["날짜", "손익", "지수등락", "반등"], [drow(i) for i in bot], [70, 100, 80, 80], ()))
    return out


def detail_stats(res, s):
    """핵심 지표 12칸 [(이름, 값, 색)]"""
    m = res["summary"][s]
    vals = [d["vals"][s] for d in res["daily"]]
    gain = sum(v for v in vals if v > 0)
    loss = -sum(v for v in vals if v < 0)
    pf = "%.2f" % (gain / loss) if loss else "-"
    n = len(vals)
    ratio = m["total"] / abs(m["mdd"]) if m["mdd"] else 0
    UPC, DNC = (lambda v: C_UP if v >= 0 else C_DN), C_DN
    return [
        ("총손익", won(m["total"]), UPC(m["total"])), ("수익률", pct(m["ret"]), UPC(m["ret"])),
        ("투자금", "{:,.0f}만".format(res["capital"][s] / 10000), C_TEXT),
        ("MDD", won(m["mdd"]), DNC), ("최악일", won(m["worst"]), DNC), ("최고일", won(m["best"]), C_UP),
        ("승일", "%.0f%%" % m["win"], C_TEXT), ("손익비(PF)", pf, C_TEXT),
        ("일평균", won(m["total"] / n) if n else "-", UPC(m["total"])),
        ("수익/MDD", "%.1f" % ratio, C_TEXT),
        ("최대연속 손실", "%d일" % _streak(vals, lambda v: v < 0), C_DN),
        ("최대연속 수익", "%d일" % _streak(vals, lambda v: v > 0), C_UP),
        ("최악일 날짜", res["daily"][vals.index(min(vals))]["date"][5:] if vals else "-", C_TEXT),
        ("최고일 날짜", res["daily"][vals.index(max(vals))]["date"][5:] if vals else "-", C_TEXT),
        ("상위5일 비중", ("%.0f%%" % (100.0 * sum(sorted(vals, reverse=True)[:5]) / m["total"])) if m["total"] > 0 else "-", C_TEXT),
    ]


BUILDERS = {"요약": tab_summary, "상승·하락": tab_updown, "전·중·후반": tab_halves, "상품별": tab_product,
            "월별": tab_monthly, "일별": tab_daily, "반등율": tab_rebound}


# ------------------------------------------------------------------ 앱

def _mini(text):
    lb = Label(text=text, font_size=sp(11), color=C_TEXT)
    _round(lb, C_BTN, 8)
    return lb


def auto_card(res, mode):
    """선택한 기준(mode)의 5위 구성. 숫자·설명 없이 구성 칩만"""
    allm = res.get("auto_all") or ({res["auto"]["mode"]: res["auto"]} if res.get("auto") else {})
    if mode not in allm:
        return None
    card = _column(spacing=6, padding=dp(14))
    _round(card, C_CARD, 14)
    card.add_widget(_text(mode + " TOP 5", 13, C_GOLD, bold=True, h=24))
    for r, t in enumerate(allm[mode]["top"], 1):
        row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(4))
        row.add_widget(_text(str(r), 12, C_MUTED, "center", size_hint_x=None, width=dp(16)))
        for j in range(6):
            row.add_widget(_mini(L(t["names"][j])) if j < len(t["names"]) else Widget())
        card.add_widget(row)
    return card


# 목록·순위에서 숨기는 전략(계산 코드는 유지). sw1x~sw4x 는 swx 와 같은 규칙, 나머지는 손실. 되살리려면 여기서 지운다.
HIDDEN_KEYS = frozenset(("sw1x", "sw2x", "sw3x", "sw4x", "cb3", "a8n", "swpre"))


def combo_ok(names, daily):
    """구성 중복(조합4개+레그)과 배수·동일 신호(swkix·swkixx 등)를 한 조합에 넣지 않는다."""
    if any(strategy_score.conflict(a, b) for i, a in enumerate(names) for b in names[i + 1:]):
        return False                    # 같은 전략(메인/봇), B 변형·구성 요소, D 계열
    shape = [tuple(round(x / (max(map(abs, daily[n])) or 1), 3) for x in daily[n]) for n in names]
    return len(set(shape)) == len(shape)


SCORE_MODE = "점수순"
RANK_MODES = tuple(core.AUTO_MODES) + (SCORE_MODE,)      # 전체전략 조합 순위 기준(메인화면 자동 구성은 AUTO_MODES 그대로)


# (키, 선정 기간, 확인 기간, 선정 구간 ((번호, 등분 수), ...))
SPLITS = (("rank13", "전반", "중·후반", ((0, 3),)), ("rank_m", "중반", "전·후반", ((1, 3),)),
          ("rank_l", "후반", "전·중반", ((2, 3),)), ("rank", "전반-중반", "후반", ((0, 3), (1, 3))),
          ("rank_fl", "전반-후반", "중반", ((0, 3), (2, 3))), ("rank_ml", "중반-후반", "전반", ((1, 3), (2, 3))),
          ("rank_h1", "전반(1/2)", "후반(2/2)", ((0, 2),)), ("rank_h2", "후반(2/2)", "전반(1/2)", ((1, 2),)),
          ("rankall", "전체", None, ((0, 1),)))


def rank_combos(res):
    """전체전략 조합 순위(균등 분할). 반환 {SPLITS 키: {기준: TOP 10}}.
    거래일을 3등분(전·중·후반) 또는 2등분(전반 1/2·후반 2/2)하고, 선정 구간만으로 고른 뒤 나머지는 확인용으로만 쓴다.
    단독 상위 14개에서 최대 6개. 수익극대화=총손익 큰 순 / 손실최소화=낙폭 작은 순 / 균등=총손익÷낙폭.
    점수순=선정 구간만으로 매긴 100점 점수(후보도 점수 상위, 조합은 합친 손익으로 다시 채점, 적자 제외).
    total·mdd=전체 기간, train_*=선정 구간, test_*=확인 구간(떨어진 날짜는 이어 붙여 계산),
    wf=워크포워드 2구간(전반→중반, 전반-중반→후반)의 1위 확인 손익 합.
    거래일이 9일 미만이면 나누지 않고 "rank" 에 전체 기간 선정만 담는다(test_total=None, wf=None)."""
    from itertools import accumulate, combinations
    from operator import sub
    dates = [d["date"] for d in res["market"]]
    full, turns = {}, {}
    skip = strategy_score.duplicates([r["key"] for r in res["rows"]])      # 같은 전략은 하나만 후보
    for row in res["rows"]:
        v = [(res["recs"].get(d, {}).get(row["key"]) or {}).get("pnl", 0.0) for d in dates]
        if row["key"] != "s15m" and not row["key"].startswith("M:최적") and row["key"] not in skip and any(v):          # s15m 은 단독 매매 불가
            full[row["key"]] = v
            turns[row["key"]] = strategy_score.turnover_of(
                row["key"], [res["recs"].get(d, {}).get(row["key"]) or {} for d in dates])

    def stat(names, daily, a=0, b=None):
        n = len(names)          # 조합 수천 개를 계산하므로 내장 함수로 처리한다
        cum = list(accumulate(sum(day) / n for day in zip(*[daily[x][a:b] for x in names])))
        peak = accumulate(cum, max, initial=0.0)
        next(peak)
        return {"names": list(names), "total": cum[-1] if cum else 0.0, "mdd": min(0.0, min(map(sub, cum, peak), default=0.0))}

    def by_score(daily, idx):
        """점수 함수. 만점 기준(최고 총손익 등)은 단독 전략에서 정해 모든 조합에 똑같이 쓴다."""
        ups = [res["market"][i]["up"] for i in idx]
        top = max((sum(v) for v in daily.values()), default=0.0)
        weak = max((strategy_score.weak_side(v, ups) for v in daily.values()), default=0.0)
        third = max((strategy_score.weak_third(v) for v in daily.values()), default=0.0)

        def key(t):
            v = [sum(x) / len(t["names"]) for x in zip(*(daily[n] for n in t["names"]))]
            turn = sum(sum(turns[n][i] for i in idx) for n in t["names"]) / len(t["names"])
            t["score"] = strategy_score.score_one(v, ups, turn or None, res["capital"], top, weak, third)["score"]
            return (t["score"], t["total"])
        return key

    def search(idx, score):
        """idx 번째 날들만 보고 고른다."""
        score_mode = score is None
        daily, seen = {}, set()
        for k, v in full.items():
            v = [v[i] for i in idx]
            if any(v) and tuple(v) not in seen:      # 손익 없음·결과가 똑같은 전략은 제외
                seen.add(tuple(v))
                daily[k] = v
        # 거래일이 기간의 1/3 미만이면 낙폭이 작아 보이므로 후보에서 제외
        daily = {k: v for k, v in daily.items() if sum(1 for x in v if x) >= len(idx) // 3} or daily
        single = [stat((x,), daily) for x in daily]
        if score is None:                   # 점수순: 선정 구간의 손익·거래금액만 쓴다
            score = by_score(daily, idx)
            single = [t for t in single if t["total"] > 0]
        pool = [t["names"][0] for t in sorted(single, key=score, reverse=True)[:14]]
        # 같이 넣을 수 없는 쌍(combo_ok 규칙)은 후보 쌍마다 한 번만 판정한다
        bad = {frozenset(p) for p in combinations(pool, 2) if not combo_ok(p, daily)}
        combos = (stat(c, daily) for n in range(1, 7) for c in combinations(pool, n)
                  if not any(frozenset(p) in bad for p in combinations(c, 2)))
        if score_mode:
            combos = (t for t in combos if t["total"] > 0)
        return sorted(combos, key=score, reverse=True)[:10]

    scores = (lambda t: (t["total"], t["mdd"]),
              lambda t: (t["total"] > 0, t["mdd"], t["total"]),
              lambda t: (t["total"] > 0, t["total"] / max(-t["mdd"], 1.0), t["total"]),
              None)                                     # 점수순
    n = len(dates)
    split = n >= 9

    def days(use):
        return [i for p, q in use for i in range(n * p // q, n * (p + 1) // q)]

    out = {key: {} for key, *_ in SPLITS}
    for mode, score in zip(RANK_MODES, scores):
        if not split:
            found = {"rank": search(list(range(n)), score) if score else []}
        else:
            found = {key: search(days(use), score) for key, _f, _b, use in SPLITS}
        wf = None
        if split and found["rank13"] and found["rank"]:
            wf = (stat(found["rank13"][0]["names"], full, n // 3, n * 2 // 3)["total"]
                  + stat(found["rank"][0]["names"], full, n * 2 // 3)["total"])
        for key, _f, _b, use in SPLITS:
            used = set(days(use))
            rest = [i for i in range(n) if i not in used] if split else []
            later = {x: [v[i] for i in rest] for x, v in full.items()}
            items = []
            for t in found.get(key, []):
                names = t["names"]
                test = stat(names, later) if rest else None
                items.append(dict(stat(names, full), train_total=t["total"], train_mdd=t["mdd"],
                                  test_total=test and test["total"], test_mdd=test and test["mdd"],
                                  wf=None if key == "rankall" else wf))
                if "score" in t:
                    items[-1]["score"] = t["score"]
            out[key][mode] = items
    return out


CHASE_COMBINED = {"s15", "M:1", "M:2", "M:1+2", "M:D", "M:D2", "M:D2x1"}     # 2개 이상으로 구성: 하위 전략에서 설정


def remix_s15(res):
    """전체전략의 조합4개 기록을 하위 4개 기록의 합(1/4씩)으로 다시 만든다."""
    recs = res["recs"]
    for d, r in recs.items():
        legs = [r.get(k) for k in ("s15a", "s15b", "s15c", "s15d")]
        if "s15" not in r or None in legs:
            continue
        tr = [[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for x in legs for t in x.get("tr", [])]
        r["s15"] = dict(live_rules._rec(tr, r["s15"]), turn=sum(x.get("turn", 0.0) for x in legs) / 4)
    got = [(d["up"], recs.get(d["date"], {}).get("s15")) for d in res["market"]]
    got = [(u, x) for u, x in got if x]
    wq = sum(x.get("wq", 0) for _, x in got)
    tq = sum(t[3] for _, x in got for t in x.get("tr", []) if t[4])
    for row in res["rows"]:
        if row["key"] == "s15":
            row.update(pnl=sum(x["pnl"] for _, x in got), trades=sum(x.get("trades", 0) for _, x in got),
                       win=100.0 * wq / tq if tq else None,
                       up=sum(x["pnl"] for u, x in got if u), down=sum(x["pnl"] for u, x in got if not u))


def add_main_strategies(res, out, swap=None):
    """메인화면 전략(core 결과, 전략당 100만원)을 전체전략 단위로 바꿔 합친다. 날짜는 공통 날짜만."""
    scale = res["capital"] / 1000000.0
    by_date = {d["date"]: d["vals"] for d in out["daily"]}
    common = [d for d in res["market"] if d["date"] in by_date]
    if not common:
        raise ValueError("전체전략과 겹치는 날짜가 없습니다")
    recs = {d["date"]: dict(res["recs"].get(d["date"], {})) for d in common}
    rows, night = [], []
    for key in MAIN_ROWS + SLOT_NAMES + NIGHT:
        if key not in by_date[common[0]["date"]]:
            continue
        vals = [by_date[d["date"]][key] * scale for d in common]
        turn = dict(zip(out.get("dates", []), out.get("turnover", {}).get(key, [])))
        for d, v in zip(common, vals):
            got = (swap or {}).get(key, {}).get("tr", {}).get(d["date"], [])      # 100만원 기준 거래 내역
            tr = [[t[0], t[1], t[2], t[4], t[3] * scale] for t in got]
            recs[d["date"]]["M:" + key] = {"pnl": v, "trades": len(tr), "tr": tr, "turn": turn.get(d["date"], 0.0)}
        traded = [v for v in vals if v]
        (night if key in NIGHT else rows).append({"key": "M:" + key, "name": L(key), "pnl": sum(vals), "trades": None,
                     "win": 100.0 * sum(v > 0 for v in traded) / len(traded) if traded else None,
                     "up": sum(v for d, v in zip(common, vals) if d["up"]),
                     "down": sum(v for d, v in zip(common, vals) if not d["up"])})
    if not rows:
        raise ValueError("메인화면 전략 결과를 읽지 못했습니다")
    return {"market": common, "recs": recs, "rows": res["rows"] + rows, "main_rows": rows, "night_rows": night, "capital": res["capital"]}


def listed_rows(rows):
    """목록에 보일 전략(중복 제외), 총손익 큰 순."""
    skip = strategy_score.duplicates([r["key"] for r in rows])
    skip = {k for k in skip if not k.startswith("M:")}          # 메인 전략은 봇과 겹쳐도 모두 보여 준다
    return sorted((r for r in rows if r["key"] not in skip), key=lambda r: -r["pnl"])


def combo_data(data, keys, amount, capital):
    """조합(균등 분할)의 날짜별 손익·거래를 투자금 기준으로 만든다."""
    k = amount / capital / len(keys)
    recs = {}
    for d in data["market"]:
        parts = [data["recs"].get(d["date"], {}).get(x) or {} for x in keys]
        recs[d["date"]] = {"C": {"pnl": sum(p.get("pnl", 0.0) for p in parts) * k,
                                 "trades": sum(p.get("trades", 0) for p in parts),
                                 "tr": [(a, b, c, q, v * k) for p in parts for a, b, c, q, v in p.get("tr", [])]}}
    return {"market": data["market"], "recs": recs, "capital": amount}


EXCEL_TOP = 30          # 엑셀의 전략별 상세는 손익 상위만(용량·시간 절약)


def detail_report(data, amount):
    """상세분석 화면의 자료: 시장, 전략별 설명·설정·옵션 최적화·월별 성과·거래 내역(숨긴 전략 포함)."""
    import analysis as trading_opt
    k = amount / data["capital"]
    num = lambda v: "%.0f" % (v * k)
    out = ["=== 전략 상세자료 (%s원 기준) ===" % "{:,}".format(amount), "", "[시장]", "날짜\t구분\t지수등락\t장중반등"]
    pct = lambda d, key: "%.2f%%" % (d[key] * 100) if key in d else "-"
    out += ["\t".join((d["date"], "상승" if d["up"] else "하락", pct(d, "chg"), pct(d, "rebound"))) for d in data["market"]]
    rows = data["rows"] + data.get("hidden_rows", [])
    gain = lambda r: sum((data["recs"].get(d["date"], {}).get(r["key"]) or {}).get("pnl", 0.0) for d in data["market"])
    out += ["", "전략별 상세는 손익 상위 %d개만 기록 (전체 %d개)" % (min(EXCEL_TOP, len(rows)), len(rows))]
    for row in sorted(rows, key=gain, reverse=True)[:EXCEL_TOP]:
        key = row["key"]
        out += ["", "#### %s" % row["name"]]
        try:
            recs = [(d["date"], data["recs"].get(d["date"], {}).get(key) or {}) for d in data["market"]]
            if key.startswith("M:"):
                out += ["[설명] " + STRAT_DESC.get(key[2:], "메인화면 전략"), "[설정]", trading_opt.settings(key)]
            else:
                out += ["[설명] " + trading_opt.describe(key), "[설정]", trading_opt.settings(key)]
            out += ["[월별] 월\t거래\t손익"]
            for month in sorted({d[:7] for d, _ in recs}):
                part = [r for d, r in recs if d.startswith(month)]
                out.append("%s\t%s\t%s" % (month, "-" if key.startswith("M:") else sum(len(r.get("tr", [])) for r in part),
                                            num(sum(r.get("pnl", 0.0) for r in part))))
            if key.startswith("M:"):
                out.append("거래 내역·옵션 최적화 없음(날짜별 손익만 저장)")
                continue
            o = trading_opt.optimize(data, key)
            out += ["[옵션 최적화] 앞 %d일 선정 · 뒤 %d일 확인 · %s" % (
                        o["cut"], o["n"] - o["cut"], "확인 통과" if o["use"] else "확인 미통과 또는 기본과 같음"),
                    trading_opt.option_text(o["opt"]), "구분\t기본손익\t최적손익\t기본MDD\t최적MDD"]
            out += ["\t".join([label] + [num(v) for v in o[p] + o[p + "_mdd"]])
                    for label, p in (("선정", "train"), ("확인", "check"))]
            out.append("[거래] 날짜\t상품\t진입\t청산\t수량\t손익")
            out += ["\t".join((d, "KODEX200" if t[0] == "L" else "인버스", str(t[1]), str(t[2]),
                                "%g" % round(t[3] * k, 2), num(t[4])))
                    for d, r in recs for t in sorted(r.get("tr", []), key=lambda t: t[1])]
        except Exception as e:
            traceback.print_exc()
            out.append("상세자료 실패: %s: %s" % (type(e).__name__, e))
    return "\n".join(out)


def main_export(res):
    """메인 전략의 일별 손익·거래를 탭 구분 글로(상세분석용)."""
    order = [s for s in res["order"] if s in res["daily"][0]["vals"]]
    out = ["[메인 일별 손익]", "\t".join(["날짜", "구분", "지수등락", "장중반등"] + [L(s) for s in order])]
    for d in res["daily"]:
        out.append("\t".join([d["date"], "상승" if d["up"] else "하락", "%.2f%%" % d["chg"], "%.2f%%" % d["rebound"]] +
                             ["%.0f" % d["vals"][s] for s in order]))
    out += ["[메인 거래]", "날짜\t전략\t상품\t손익"]
    for s in order:
        for d, day in zip(res["daily"], res.get("trades", {}).get(s, [])):
            out += ["\t".join((d["date"], L(s), "KODEX200" if side == "L" else "인버스", "%.0f" % v)) for side, v in day]
    return "\n".join(out)


def compare_report(main, trade, amount):
    """ON/OFF 전략별 총손익·MDD 비교. main = {ON/OFF: core 결과}, trade = {ON/OFF: 전체전략 결과}."""
    table = {}
    for tag, res in main.items():
        for s in res["order"]:
            v = [d["vals"][s] for d in res["daily"] if s in d["vals"]]
            table.setdefault(("메인", L(s)), {})[tag] = (sum(v), core.mdd(v))
    for tag, res in trade.items():
        k = amount / res["capital"]
        for r in res["rows"] + res.get("hidden_rows", []):
            v = [(res["recs"].get(d["date"], {}).get(r["key"]) or {}).get("pnl", 0.0) * k for d in res["market"]]
            table.setdefault(("전체전략", r["name"]), {})[tag] = (sum(v), core.mdd(v))
    out = ["구분\t전략\t추격ON 총손익\t추격ON MDD\t추격OFF 총손익\t추격OFF MDD\t총손익 차이(ON-OFF)"]
    for (group, name), got in table.items():
        cells = [("%.0f" % x) for tag in ("ON", "OFF") for x in got.get(tag, ())] if len(got) == 2 else \
                [("%.0f" % got[tag][i]) if tag in got else "-" for tag in ("ON", "OFF") for i in (0, 1)]
        diff = "%.0f" % (got["ON"][0] - got["OFF"][0]) if len(got) == 2 else "-"
        out.append("\t".join([group, name] + cells + [diff]))
    return "\n".join(out)


DOWNLOAD_DIR = "/storage/emulated/0/Download"
EXPORT_NAME = "전체백테스트자료"


def _cell(text):
    """글자 -> (엑셀 값, 표시 형식). 숫자·백분율은 계산할 수 있게 숫자로."""
    t = text.strip()
    body = t[:-1] if t.endswith("%") else t
    if re.fullmatch(r"[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?", body):
        v = float(body.replace(",", ""))
        if t.endswith("%"):
            return v / 100, "0.0%"
        return (int(v), "#,##0") if "." not in body else (v, None)
    return text, None


def report_sheets(parts):
    """[(제목, 탭 구분 글)] -> {시트 이름: 행 목록}. 일별 손익·시장·거래 내역은 따로 나눈다."""
    sheets = {}
    for title, text in parts:
        name, strategy, trades = "전략상세" if title == "상세자료" else title, "", False
        for line in text.split("\n"):
            if line in ("[일별 손익]", "[메인 일별 손익]", "[메인 거래]"):
                name = {"[일별 손익]": "일별손익", "[메인 일별 손익]": "메인일별", "[메인 거래]": "메인거래"}[line]
                continue
            if title == "상세자료":
                if line == "[시장]":
                    name = "시장"
                    continue
                if line.startswith("#### "):
                    name, strategy, trades = "전략상세", line[5:], False
                if line.startswith("[거래] "):
                    trades = True
                    if "거래내역" not in sheets:
                        sheets["거래내역"] = [["전략"] + line[5:].split("\t")]
                    continue
                if trades and line.count("\t") == 5:
                    sheets["거래내역"].append([strategy] + line.split("\t"))
                    continue
            sheets.setdefault(name, []).append(line.split("\t"))
    return sheets


REPORT_PAGE = 40        # 분석 엑셀 보기: 한 화면의 행 수


def read_report(path):
    """저장한 분석 엑셀 -> {시트 이름: [[글자, ...], ...]}."""
    if not zipfile.is_zipfile(path):
        raise ValueError("엑셀 파일(.xlsx)이 아니거나 덜 받은 파일입니다")
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

    def show(cell):
        v = cell.value
        if v is None:
            return ""
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            fmt = getattr(cell, "number_format", None) or ""
            if fmt.endswith("%"):
                return "%.1f%%" % (v * 100)
            if fmt == "#,##0":
                return format(int(round(v)), ",")
            return "%g" % v if isinstance(v, float) else str(v)
        return str(v)
    try:
        sheets = {}
        for ws in wb.worksheets:
            rows = []
            for cells in ws.iter_rows():
                row = [show(c) for c in cells]
                while row and not row[-1]:
                    row.pop()
                rows.append(row)
            while rows and not rows[-1]:
                rows.pop()
            if rows:
                sheets[ws.title] = rows
        return sheets
    finally:
        wb.close()


def report_table(rows, width):
    """행 목록 -> 표. 칸이 하나인 행(제목·설명)은 화면 폭에 맞춰 줄바꿈한다."""
    cols = max([len(r) for r in rows] + [1])
    widths = [dp(110)] + [dp(84)] * (cols - 1)
    total = max(width, sum(widths))
    table = _column(spacing=2)
    table.size_hint_x, table.width = None, total

    def cell(text, w, color):
        lb = Label(text=text, font_size=sp(11), color=color, halign="left", valign="top",
                   size_hint=(None, None), width=w, text_size=(w - dp(4), None))
        lb.texture_update()
        lb.height = max(dp(18), lb.texture_size[1] + dp(4))
        return lb
    for row in rows:
        if len(row) <= 1:
            text = row[0] if row else ""
            table.add_widget(cell(text, width, C_HEAD if text.startswith(("===", "[", "####")) else C_TEXT))
            continue
        cells = [cell(t, w, C_TEXT) for t, w in zip(row, widths)]
        line = BoxLayout(size_hint=(None, None), width=sum(widths[:len(row)]), height=max(c.height for c in cells))
        for c in cells:
            c.height = line.height
            line.add_widget(c)
        table.add_widget(line)
    return table


def write_xlsx(path, groups):
    """groups = [(시트 머리글, [(제목, 글)])]."""
    import openpyxl
    from openpyxl.cell import WriteOnlyCell
    wb = openpyxl.Workbook(write_only=True)
    for name, rows in ((head + n, r) for head, parts in groups for n, r in report_sheets(parts).items()):
        ws = wb.create_sheet(name.replace("/", "·")[:31])      # 시트 이름에는 / 를 쓸 수 없다
        ws.column_dimensions["A"].width = 18
        for letter in "BCDEFGHIJ":
            ws.column_dimensions[letter].width = 13
        for row in rows:
            out = []
            for text in row:
                value, fmt = _cell(text)
                cell = WriteOnlyCell(ws, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"          # '===' 로 시작하는 제목이 수식이 되지 않게
                elif fmt:
                    cell.number_format = fmt
                out.append(cell)
            ws.append(out)
    wb.save(path)


def trade_report(res, data, amount):
    """전체전략 결과를 복사용 글(탭 구분, 엑셀에 붙여넣기 가능)로 만든다. data = 화면에서 고른 범위."""
    k = amount / res["capital"]
    num = lambda v: "%.0f" % (v * k)
    dates = [d["date"] for d in data["market"]]
    rows = listed_rows(data["rows"])
    names = {r["key"]: r["name"] for r in data["rows"]}
    on = [label for label, flag in (("채널 방향", core.FILTER_CH), ("방향 일치", core.FILTER_DIR),
                                    ("개인·지수 동행", core.FILTER_FLOW_SAME), ("합의 시 지수 역행", core.FILTER_CONS_IDX),
                                    ("다수결 65%", core.FILTER_VOTE),
                                    ("볼린저 방향", core.FILTER_BB)) if flag]
    out = ["=== 전체전략 백테스트 ===", "추격금지 " + ("적용" if res.get("chase") else "미적용"),
           "진입 필터 " + (", ".join(on) or "없음"),
           "전체전략 %s ~ %s (%d일) · 전략당 %s원 · 지연 %d분 · 슬리피지 %d틱" % (
               res["market"][0]["date"], res["market"][-1]["date"], res["days"], "{:,}".format(amount),
               res["delay"], res["slip"])]
    if data.get("main_rows"):
        out.append("메인화면 전략 %d개 포함 (메인 전략과 순위는 공통 %d일)" % (len(data["main_rows"]), len(dates)))
    out += ["", "[전략별]", "전략\t총손익\t거래\t승률\t상승일\t하락일"]
    for r in rows:
        out.append("\t".join([r["name"], num(r["pnl"]), "-" if r["trades"] is None else str(r["trades"]),
                              "-" if r["win"] is None else "%.0f%%%s" % (r["win"], "일" if r["trades"] is None else ""), num(r["up"]), num(r["down"])]))
    skipped = sorted(set(res.get("skipped") or []) | set(res.get("errors") or []))
    if skipped:
        out.append("계산 제외: " + ", ".join(skipped))
    scopes = [("", data)]
    if data is not res and res.get("rank"):                  # 메인 전략을 뺀 순위도 함께
        scopes = [("메인 포함 · ", data), ("전체전략만 · ", res)]
    for scope, src in scopes:
        label = {r["key"]: r["name"] for r in src["rows"]}
        for key, front, back, _ in SPLITS:
            for mode, top in src.get(key, {}).items():
                out += ["", "[%s%s TOP 10] %s" % (scope, mode, "%s 선정 · %s 확인" % (front, back) if back else "전체 기간 선정 · 확인 없음"),
                        "순위\t총손익\t전체MDD\t선정MDD\t확인손익\t확인MDD\t선정점수\t구성"]
                out += ["%d\t%s\t%s\t%s\t%s\t%s\t%s\t%s" % (
                            i + 1, num(t["total"]), num(t["mdd"]), num(t["train_mdd"]),
                            "-" if t["test_total"] is None else num(t["test_total"]),
                            "-" if t["test_mdd"] is None else num(t["test_mdd"]),
                            "%.0f" % t["score"] if "score" in t else "-",
                            " & ".join(label[x] for x in t["names"]))
                        for i, t in enumerate(top[:10])]
                if top and top[0]["wf"] is not None:
                    out.append("워크포워드(2구간) 1위 손익 합\t%s" % num(top[0]["wf"]))
    out += ["", "[일별 손익]", "\t".join(["날짜"] + [r["name"] for r in rows])]
    for d in dates:
        day = data["recs"].get(d, {})
        out.append("\t".join([d] + [num(day[r["key"]]["pnl"]) if r["key"] in day else "-" for r in rows]))
    return "\n".join(out)


PRESETS = (("전체", 0, 1), ("전반(1/2)", 0, 2), ("후반(2/2)", 1, 2),
           ("전반(1/3)", 0, 3), ("중반(2/3)", 1, 3), ("후반(3/3)", 2, 3))


def split_range(dates, name):
    """거래일을 n등분한 구간의 (시작일, 종료일). 전체이거나 자료가 부족하면 ("", "")."""
    i, n = next(((i, n) for p, i, n in PRESETS if p == name), (0, 1))
    if n == 1 or len(dates) < n:
        return "", ""
    d = sorted(dates)
    return d[len(d) * i // n], d[len(d) * (i + 1) // n - 1]


def parse_date(text, dates):
    """직접 입력(2026-10-05, 20261005, 10/5, 1005). 빈칸은 "", 잘못된 값은 None."""
    t = text.strip().replace(".", "-").replace("/", "-").strip("-")
    if not t:
        return ""
    p = t.split("-")
    if len(p) == 1 and t.isdigit() and len(t) in (4, 8):
        p = [t[:4], t[4:6], t[6:]] if len(t) == 8 else [t[:2], t[2:]]
    try:
        p = [int(x) for x in p]
        if len(p) == 3:
            return date(*p).isoformat()
        if len(p) == 2:
            years = sorted({int(d[:4]) for d in dates}, reverse=True) or [date.today().year]
            found = [date(y, *p).isoformat() for y in years]
            return next((v for v in found if min(dates, default=v) <= v <= max(dates, default=v)), found[0])
    except (ValueError, TypeError):
        pass
    return None


def slice_trading(res, start, end):
    """계산이 끝난 전체전략 결과를 구간으로 자른다(전일 이력은 전체 자료 그대로). 자료가 없으면 None."""
    if not res or not (start or end):
        return res

    def cut(data):
        market = [d for d in data["market"] if (not start or d["date"] >= start) and (not end or d["date"] <= end)]
        if not market:
            return None
        recs = {d["date"]: data["recs"].get(d["date"], {}) for d in market}
        rows = []
        for r in data["rows"]:
            key = r["key"]
            got = [(d["up"], recs[d["date"]][key]) for d in market if key in recs[d["date"]]]
            pnl = [x.get("pnl", 0.0) for _, x in got]
            if key.startswith("M:"):          # 메인 전략은 이익일 비율
                trades, w, n = None, sum(v > 0 for v in pnl), sum(v != 0 for v in pnl)
            else:                             # 그 외는 거래 건수 승률
                trades = sum(x.get("trades", 0) for _, x in got)
                w = sum(x.get("wins", 0) for _, x in got)
                n = w + sum(x.get("losses", 0) for _, x in got)
            rows.append(dict(r, pnl=sum(pnl), trades=trades, win=100.0 * w / n if n else None,
                             up=sum(x.get("pnl", 0.0) for u, x in got if u),
                             down=sum(x.get("pnl", 0.0) for u, x in got if not u)))
        out = dict(data, market=market, recs=recs, rows=rows, days=len(market))
        out.pop("all", None)
        if "main_rows" in data:
            out["main_rows"] = [r for r in rows if r["key"].startswith("M:")]
        out.update(rank_combos(out))
        return out

    out = cut(res)
    if out and "all" in res:
        sub = cut(res["all"])
        if sub:
            out["all"] = sub
    return out


class BacktestApp(App):
    title = "QUANT LAB | 백테스트 분석"

    def build(self):
        from kivy.core.window import Window
        Window.clearcolor = C_BG
        self.res = None
        self.auto_main = None                 # 마지막 계산에 쓴 최적 기준
        self._copy_lock = threading.Lock()
        self._picking = False                 # 파일 선택 중에는 이전 원본을 다시 복사하지 않는다
        self.tab = "요약"
        self.show_index = False
        page = self.page = Page(do_scroll_x=False, bar_width=0)
        root = _column(padding=[dp(16), dp(14), dp(16), dp(22)], spacing=12)
        page.add_widget(root)

        head = BoxLayout(size_hint_y=None, height=dp(52))
        brand = BoxLayout(orientation="vertical")
        brand.add_widget(_text("QUANT LAB", 22, C_TEAL, bold=True, h=30))
        brand.add_widget(_text("백테스트 분석 시스템", 12, C_MUTED, h=20))
        head.add_widget(brand)
        self.state_badge = _badge("분석 준비")
        head.add_widget(_mid(self.state_badge))
        root.add_widget(head)

        card = _column(spacing=10, padding=dp(14))
        _round(card, C_CARD, 14)
        top = BoxLayout(size_hint_y=None, height=dp(22))
        top.add_widget(_text("분석 데이터", 15, C_GOLD, bold=True))
        self.days_lb = _text("", 11, C_MUTED, "right")
        top.add_widget(self.days_lb)
        card.add_widget(top)
        row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        row.add_widget(TableIcon(size_hint_x=None, width=dp(26)))
        names = BoxLayout(orientation="vertical")
        self.file_lb = _text("", 14, C_TEXT, bold=True, shorten=True)
        self.sub_lb = _text("", 11, C_MUTED, shorten=True)
        names.add_widget(self.file_lb)
        names.add_widget(self.sub_lb)
        row.add_widget(names)
        self.link_badge = _badge("", 62)
        row.add_widget(_mid(self.link_badge))
        card.add_widget(row)
        self.data_lb = _wrap("", 11, C_MUTED, line_height=1.25, height=0)
        card.add_widget(self.data_lb)
        self.warn_lb = _wrap("", 11, C_AMBER, line_height=1.25, height=0)
        card.add_widget(self.warn_lb)
        self.pick_btn = _btn("파일 변경 / 선택", C_BTN, radius=10, bold=True, size_hint_y=None, height=dp(44))
        self.pick_btn.bind(on_release=self.pick_file)
        card.add_widget(self.pick_btn)
        keep_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        for label, fn in (("엑셀 저장", self.save_excel), ("저장분 불러오기", self.pick_backup)):
            b = _btn(label, C_BTN, radius=10, font_size=sp(13))
            b.bind(on_release=fn)
            keep_row.add_widget(b)
        card.add_widget(keep_row)
        self.view_btn = _btn("분석 엑셀 불러오기", C_BTN, radius=10, size_hint_y=None, height=dp(44))
        self.view_btn.bind(on_release=self.pick_report)
        card.add_widget(self.view_btn)
        root.add_widget(card)

        root.add_widget(_text("백테스트 전략 선택", 15, C_GOLD, h=26, bold=True))
        saved0 = self._load_caps()
        self.chase = True          # 추격금지(지수 +1%) 기본 적용
        self._load_chase()                           # 전략별 해제(자동 판정 + 수동)
        self._load_filters()
        self.trade_amount = int(saved0.get("_amount100") or 1000000)          # 기본 100만원. 변경 전에 저장한 값은 쓰지 않는다
        self.combos = {n: list(k for k in saved0.get("_best" + n[2:], ["B", "A1"] if n == "최적" else []) if k in BEST_POOL or k.startswith("X:")) for n in SLOT_NAMES}
        self.slot, self.checks, self.best_chips, self._chip_lock = "최적", {}, {}, False
        self._load_extra()

        def chip_grid(cols):
            g = GridLayout(cols=cols, size_hint_y=None, spacing=dp(6), row_default_height=dp(46), row_force_default=True)
            g.bind(minimum_height=g.setter("height"))
            return g
        self.grid = chip_grid(3)
        root.add_widget(self.grid)
        root.add_widget(_text("수동 구성 (최적은 수동일 때, 최적1·2는 항상 사용)", 12, C_GOLD, h=22))
        srow0 = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        self.slot_btns = {}
        for n in SLOT_NAMES:
            b = _btn(n + " 구성", C_BTN, radius=10, font_size=sp(12))
            b.bind(on_release=lambda w, n=n: self._pick_slot(n))
            srow0.add_widget(b)
            self.slot_btns[n] = b
        root.add_widget(srow0)
        self.bgrid = chip_grid(3)
        root.add_widget(self.bgrid)
        self._build_chips()
        mgrid = GridLayout(cols=4, size_hint_y=None, height=dp(46), spacing=dp(6))
        self.auto_chips = {}
        cur_auto = saved0.get("_auto") if saved0.get("_auto") in core.AUTO_MODES else "수동"
        for key in ("수동",) + tuple(core.AUTO_MODES):
            chip = Chip(key, on=key == cur_auto)
            chip.bind(state=self._mode_state)
            mgrid.add_widget(chip)
            self.auto_chips[key] = chip
        root.add_widget(mgrid)
        self.auto_box = _column(spacing=6)            # 선택한 기준의 5위 구성이 여기(선택지 아래)에 표시됨
        root.add_widget(self.auto_box)

        self.run_btn = RunButton(text="실행", bold=True, font_size=sp(14), size_hint_x=1.0)
        self.run_btn.bind(on_release=self.on_run)
        money = _column(spacing=8, padding=dp(14))
        _round(money, C_CARD, 14)
        money.add_widget(_text("투자금(만원) · 전체 적용", 14, C_GOLD, bold=True, h=22))

        def field(**kw):
            return TextInput(multiline=False, input_filter="int", input_type="number", font_name=FONT,
                             font_size=sp(14), halign="right", padding=[dp(8), dp(9)], background_normal="",
                             background_active="", background_color=C_BTN, foreground_color=C_TEXT,
                             hint_text_color=C_MUTED, cursor_color=C_TEXT, **kw)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.money_btns = {}
        for label, value in (("50만", 500000), ("100만", 1000000)):
            b = _btn(label, C_BTN, radius=10, font_size=sp(13), size_hint_x=None, width=dp(62))
            b.bind(on_release=lambda w, v=value: self._set_amount(v))
            row.add_widget(b)
            self.money_btns[value] = b
        other = self.trade_amount not in self.money_btns
        self.money_in = field(hint_text="기타(만원)", text=str(self.trade_amount // 10000) if other else "")
        row.add_widget(self.money_in)
        ab = _btn("적용", C_BLUE, radius=10, font_size=sp(13), size_hint_x=None, width=dp(56))
        ab.bind(on_release=lambda *_: self._set_amount(None))
        row.add_widget(ab)
        self.money_btns[None] = ab
        money.add_widget(row)
        self._paint_money(None if other else self.trade_amount)
        saved = self._load_caps()
        fill = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        self.cap_in = {}
        for key, label in (("delay", "지연분"), ("slip", "슬립틱")):
            fill.add_widget(_text(label, 13, C_TEXT, size_hint_x=None, width=dp(46)))
            self.cap_in[key] = field(text=str(saved.get(key, 1)))
            fill.add_widget(self.cap_in[key])
        money.add_widget(fill)
        saved_p = self._load_caps()
        self.avail_dates = [d for d in (saved_p.get("_dates") or []) if isinstance(d, str)]
        self.dates_full = bool(self.avail_dates)
        self.range_val = {"start": str(saved_p.get("_start") or ""), "end": str(saved_p.get("_end") or "")}
        self.preset = str(saved_p.get("_preset") or "")
        self.range_ui, self.trade_full = [], None
        money.add_widget(self._range_box())
        self._range_refresh()
        money.add_widget(_wrap("지연분: 신호 뒤 체결까지 / 슬립틱: 체결마다 불리한 호가 수. 바꾼 뒤 다시 실행하세요.", 11, C_MUTED))
        root.add_widget(money)
        self.status = _text("", 11, C_HEAD, "center", h=0)
        root.add_widget(self.status)
        self.top = _column()
        root.add_widget(self.top)

        # 결과 탭 (가로 스크롤)
        sv = ScrollView(size_hint_y=None, height=dp(46), do_scroll_y=False, bar_width=0)
        tabs = BoxLayout(size_hint=(None, 1), spacing=dp(6))
        self.tab_btns = {}
        total = 0
        for t in TABS[1:]:
            w = dp(30 + 14 * len(t))
            b = _btn(t, C_CARD, radius=10, size_hint=(None, 1), width=w, font_size=sp(12))
            b.bind(on_release=lambda wd, name=t: self.show_tab(name))
            tabs.add_widget(b)
            self.tab_btns[t] = b
            total += w + dp(6)
        tabs.width = total
        sv.add_widget(tabs)
        root.add_widget(sv)

        self.body = _column(spacing=6)
        root.add_widget(self.body)
        self.show_tab(self.tab)
        self.copy_btn = _btn("엑셀로 저장", C_CARD, size_hint_y=None, height=dp(44))
        self.copy_btn.bind(on_release=self.copy_result)
        default = "/storage/emulated/0/Download/통합_일별자료.xlsx"
        if not os.path.exists(default):
            default = os.path.join(HERE, "통합_일별자료.xlsx")
        self._set_path(self._load_last() or default)
        Clock.schedule_once(self._refresh_source, 0.3)

        if platform == "android":
            Clock.schedule_once(self._ask_permission, 0.5)
        sm = self.sm = ScreenManager(transition=SlideTransition(duration=0.18))
        main = Screen(name="main")
        main.add_widget(page)
        sm.add_widget(main)
        sm.add_widget(self._build_detail_screen())
        sm.add_widget(self._build_trade_detail_screen())
        sm.add_widget(self._build_trading_screen())
        import ranking as trading_rank
        sm.add_widget(trading_rank.keep_build(self, globals()))
        import ranking as rank_pick
        sm.add_widget(rank_pick.pick_build(self, globals()))
        Window.bind(on_keyboard=self._on_key)
        Clock.schedule_once(self._restore_last_result, 0.5)

        frame = BoxLayout(orientation="vertical")
        frame.add_widget(sm)
        bar = BoxLayout(size_hint_y=None, height=dp(66), padding=[dp(10), dp(10)], spacing=dp(6))
        _shade(bar, (0.020, 0.059, 0.114, 1))
        self.home_btn = OutlineButton((1.0, 0.76, 0.22, 1), text="메인", bold=True, font_size=sp(13), size_hint_x=0.95)
        self.home_btn.bind(on_release=lambda *_: self.go_main())
        bar.add_widget(self.home_btn)
        trade_btn = self.trade_btn = OutlineButton(C_AMBER, text="전체", bold=True, font_size=sp(13), size_hint_x=0.9)
        trade_btn.bind(on_release=lambda *_: self.open_trading())
        bar.add_widget(trade_btn)
        self.rank_btn = OutlineButton(C_TEAL, text="랭킹", bold=True, font_size=sp(13), size_hint_x=0.9)
        self.rank_btn.bind(on_release=lambda *_: setattr(self.sm, "current", "rank"))
        bar.add_widget(self.rank_btn)
        self.pick_nav = OutlineButton(C_AMBER, text="모음", bold=True, font_size=sp(13), size_hint_x=0.9)
        self.pick_nav.bind(on_release=lambda *_: setattr(self.sm, "current", "rankpick"))
        bar.add_widget(self.pick_nav)
        self.run_slot = BoxLayout(size_hint_x=1.0)   # 화면에 따라 실행 버튼 교체
        bar.add_widget(self.run_slot)
        frame.add_widget(bar)
        sm.bind(current=lambda *_: self._bar_state())
        self.sec5_from = "main"
        for b in (self.run_btn, self.trade_run):        # 분석 화면에서 실행하면 이전 화면으로 돌아가 계산
            b.bind(on_release=lambda *_: self.close_section5())
        self._bar_state()
        self._page = page
        return frame

    def _bar_state(self):
        cur = self.sec5_from if self.sm.current == "sec5" else self.sm.current
        on_detail = cur == "detail"
        on_trade = cur in ("trading", "tdetail", "rank", "rankpick")
        self.home_btn.set_active(not on_detail and not on_trade)
        self.trade_btn.set_active(on_trade and cur not in ("rank", "rankpick"))
        self.pick_nav.set_active(cur == "rankpick")
        self.rank_btn.set_active(cur == "rank")
        self.run_slot.clear_widgets()
        self.run_slot.add_widget(self.trade_run if on_trade else self.run_btn)
        self._range_refresh()

    def go_main(self):
        if self.sm.current != "main":
            self.close_detail()
        else:
            self._page.scroll_y = 1

    # --- 전체전략(main_trading 이식) 화면
    def _build_trading_screen(self):
        scr = Screen(name="trading")
        scroll = self.trade_page = ScrollView(do_scroll_x=False, bar_width=0)
        root = _column(padding=[dp(16), dp(14), dp(16), dp(22)], spacing=12)
        scroll.add_widget(root)
        self.trade_res = None
        self.trade_mode, self.trade_combo, self.trade_sel = core.AUTO_MODES[0], None, set()
        self.trade_with_main = True
        self.trade_top = 5
        self.trade_split = "rank"

        head = BoxLayout(size_hint_y=None, height=dp(52))
        brand = BoxLayout(orientation="vertical")
        brand.add_widget(_text("QUANT LAB", 22, C_TEAL, bold=True, h=30))
        brand.add_widget(_text("전체전략 백테스트", 12, C_MUTED, h=20))
        head.add_widget(brand)
        self.trade_badge = _badge("분석 준비")
        head.add_widget(_mid(self.trade_badge))
        root.add_widget(head)

        card = _column(spacing=8, padding=dp(14))
        _round(card, C_CARD, 14)
        card.add_widget(_text("분석 데이터", 15, C_GOLD, bold=True, h=22))
        self.trade_src = _wrap("실행하면 사용한 자료가 표시됩니다", 12, C_TEXT)
        card.add_widget(self.trade_src)
        self.trade_msg = _wrap("", 11, C_HEAD, line_height=1.25)
        card.add_widget(self.trade_msg)
        root.add_widget(card)
        period = _column(padding=dp(14))             # 전체 화면의 분석 구간(실행 때 _commit_range(1)이 읽음)
        _round(period, C_CARD, 14)
        period.add_widget(self._range_box(splits=False))
        root.add_widget(period)
        self.trade_fail = _column(spacing=8)         # 실패했을 때만 채워짐
        root.add_widget(self.trade_fail)

        self.best_btn = _btn("최적화 (전 조건 검토 후 적용)", C_BTN, radius=10, font_size=sp(13), bold=True,
                             size_hint_y=None, height=dp(44))
        self.best_btn.bind(on_release=self.optimize_all)
        root.add_widget(self.best_btn)
        self.trade_body = _column(spacing=8)
        root.add_widget(self.trade_body)
        self.trade_run = RunButton(text="실행", bold=True, font_size=sp(14))   # 하단 바에 배치
        self.trade_run.bind(on_release=self._run_trading)
        for b in (self.run_btn, self.trade_run):
            b.bind(disabled=self._lock_opt)
        scr.add_widget(scroll)
        self._render_trading()
        return scr

    def open_trading(self):
        self.sm.transition.direction = "left"
        self.sm.current = "trading"

    def _trade_paths(self):
        """자료 후보(우선순위 순). day 폴더는 표본 파일이 있을 때만."""
        out, day = [], os.path.join(HERE, "day")
        if os.path.isdir(day) and any(n.startswith("intraday_similarity_history_") for n in os.listdir(day)):
            out.append(day)
        for p in (self.path, self._load_last(), os.path.join(HERE, "통합_일별자료.xlsx")):
            if p and os.path.isfile(p) and p not in out:
                out.append(p)
        return out

    def _delay_slip(self):
        """(지연분, 슬립틱). 빈 칸은 1, 상한은 모든 계산에서 같다."""
        return tuple(min(limit, max(0, int(self.cap_in[k].text or 1))) for k, limit in (("delay", 20), ("slip", 10)))

    def _run_trading(self, *_):
        if self.run_btn.disabled:
            self._notice("계산이 끝난 뒤 눌러 주세요.")
            return
        if self.trade_run.disabled:
            return
        if not self._commit_range(1):
            return
        paths = self._trade_paths()
        main_path = self.path
        self.trade_fail.clear_widgets()
        self.trade_run.disabled = True
        _set_badge(self.trade_badge, "계산 중", C_HEAD)
        delay, slip = self._delay_slip()      # 메인화면 설정 사용
        # 누르자마자 상태와 경과 시간을 표시(첫 메시지가 늦어도 멈춘 것처럼 보이지 않게)
        stage, sec = ["전략 모듈 불러오는 중"], [0]

        def tick(dt):
            sec[0] += 1
            self.trade_msg.text = "%s · %d분 %02d초" % (stage[0], sec[0] // 60, sec[0] % 60)

        self.trade_msg.text = stage[0]
        self._trade_tick = Clock.schedule_interval(tick, 1)
        say = lambda m: stage.__setitem__(0, m.replace("매매전략 재현", "전체재현").replace("매매전략", "전체전략"))

        chase = self.chase

        start, end = self._run_range()

        def work():
            nonlocal start, end
            if self.preset and not self.dates_full:      # 파일만 고른 직후에는 최근 달 날짜만 알고 있다
                try:
                    raw = core.load_cached(main_path, cache_dir=self.user_data_dir, progress=say)
                    self.avail_dates, self.dates_full = sorted(raw), True
                    start, end = split_range(self.avail_dates, self.preset)
                except Exception:
                    traceback.print_exc()
            res, err, _used = self._compute_trading(paths, main_path, delay, slip, chase, say, per=True,
                                                    start=start, end=end)
            Clock.schedule_once(lambda dt: self._done_trading(res, err))

        keep_awake.Thread(target=work, daemon=True).start()

    def optimize_all(self, *_):
        """전략별 필터를 검토해 통과한 것을 저장한 뒤, 매매옵션을 켜고 실행(추격금지·최소보유·매매옵션 적용)."""
        if self.run_btn.disabled or self.trade_run.disabled:
            self._notice("계산이 끝난 뒤 눌러 주세요.")
            return
        if not self._commit_range(1):
            return
        paths, main_path = self._trade_paths(), self.path
        if not paths:
            self._notice("파일이 없습니다. 메인화면에서 파일을 선택하세요")
            return
        delay, slip = self._delay_slip()      # 메인화면 설정 사용
        chase, (start, end) = self.chase, self._run_range()
        self.run_btn.disabled = self.trade_run.disabled = self.best_btn.disabled = True

        def say(text):
            Clock.schedule_once(lambda dt: setattr(self.trade_msg, "text", text))

        def done(got, err):
            self.run_btn.disabled = self.trade_run.disabled = self.best_btn.disabled = False
            if err or got is None:
                self.trade_msg.text = "최적화 실패: %s" % (err or "사용할 자료가 없습니다")
                self._notice(self.trade_msg.text)
                return
            import analysis as gate
            chosen, notes = got
            gate.BY_KEY.clear()
            gate.BY_KEY.update(chosen)
            self._save_own_filters()
            kept, self._kept_badges = self._kept_badges if hasattr(self, "_kept_badges") else None, []
            if not self.opt_chip.active:
                self.opt_chip.state = "down"
            self._kept_badges = kept
            self._run_trading()
            lines = ["%s: %s %s" % (n, f, "적용" if on else "해제") for n, f, on in notes]
            from kivy.uix.popup import Popup
            text = ("전략별 필터 %d개를 바꿨습니다.\n%s" % (len(lines), "\n".join(lines[:12]))
                    if lines else "기준을 통과한 필터 변경이 없어 공통 설정을 씁니다.")
            if len(lines) > 12:
                text += "\n외 %d개" % (len(lines) - 12)
            text += "\n추격금지·최소보유·매매옵션은 이어지는 실행에서 적용합니다."
            Popup(title="최적화", content=_wrap(text, 12, (1, 1, 1, 1)), size_hint=(0.9, 0.7)).open()

        def work():
            nonlocal start, end
            got, err = None, None
            try:
                import analysis as gate
                if self.preset and not self.dates_full:
                    raw = core.load_cached(main_path, cache_dir=self.user_data_dir, progress=say)
                    self.avail_dates, self.dates_full = sorted(raw), True
                    start, end = split_range(self.avail_dates, self.preset)
                for path in paths:
                    try:
                        got = gate.pick_filters(path, delay, slip, chase, cache_dir=self.user_data_dir,
                                                progress=say, start=start, end=end, skip=CHASE_COMBINED)
                        break
                    except ValueError as e:
                        if "재현할 날짜" not in str(e):
                            raise
            except Exception as e:
                traceback.print_exc()
                err = "%s" % e
            Clock.schedule_once(lambda dt: done(got, err))

        keep_awake.Thread(target=work, daemon=True).start()

    def _run_range(self):
        """실행 버튼이 쓸 분석 구간 (시작, 종료). 달력·구간 버튼 값 그대로."""
        if self.preset:
            dates = self.avail_dates or [d["date"] for d in (self.trade_full or {}).get("market", [])]
            return split_range(dates, self.preset)
        return self.range_val["start"], self.range_val["end"]

    def _compute_trading(self, paths, main_path, delay, slip, chase, say, per=False, start=None, end=None):
        """전체전략 계산(작업 스레드용). 반환 (결과, 오류, 사용한 자료)."""
        res, err, used = None, "사용할 자료 파일이 없습니다. 메인화면에서 파일을 선택하세요", None
        try:
            for path in paths:                   # 날짜가 없는 자료는 건너뛰고 다음 후보
                say("자료 읽는 중")
                try:
                    if per:                  # 전략별 설정을 반영(ON/OFF 비교 저장은 per=False 로 순수한 ON/OFF)
                        runs = self._auto_chase(path, delay, slip, say, start=start, end=end)
                    else:
                        runs = {chase: unified.run_all(path, progress=say, delay=delay, slip=slip,
                                                       cache_dir=self.user_data_dir, chase=chase,
                                                       start=start or None, end=end or None)}
                    on = runs[chase]         # 원본은 메인 전략 계산에 다시 쓰므로 복사해서 고친다
                    res = dict(on, recs={d: dict(r) for d, r in on["recs"].items()})
                    for part in ("rows", "night_rows"):
                        if part in on:
                            res[part] = [dict(r) for r in on[part]]
                    off_keys = {k for k in self.chase_off if not k.startswith("M:")} if per else set()
                    used, err = path, None
                    from strategies import SIDE_KEYS            # 비교용 기록은 해당 레그의 추격금지 설정을 따른다
                    off_keys |= {k for k in SIDE_KEYS if k.split("_")[0] in off_keys}
                    if off_keys:          # 해제한 전략만 추격금지 없이 재현한 값으로 바꾼다
                        free = runs[False]
                        for d, recs in res["recs"].items():
                            recs.update({k: v for k, v in free["recs"].get(d, {}).items() if k in off_keys})
                        if off_keys & {"s15a", "s15b", "s15c", "s15d"}:
                            remix_s15(res)          # 조합4개는 하위 4개의 설정을 따른다
                        for part in ("rows", "night_rows"):
                            new = {r["key"]: r for r in free.get(part, []) if r["key"] in off_keys}
                            if part in res:
                                res[part] = [new.get(r["key"], r) for r in res[part]]
                    break
                except ValueError as e:
                    if "재현할 날짜" not in str(e):
                        raise
                    err = str(e)
            if res:
                if per and self.opt_chip.active:      # 랭킹·목록에도 채택 옵션 적용
                    say("전략별 옵션 판정 중")
                    base, saved, frozen = res, self._saved_opts(), self._load_frozen()
                    res = unified.apply_opts(base, unified.opts_for(base, saved, frozen))
                    res["base"] = base
                res["range"] = (start or None, end or None)      # 레포트도 같은 구간을 다시 재현한다
                if per:
                    res["bot_note"] = ("봇 파일 유지 (구간 계산으로는 갱신하지 않음)" if start or end
                                       else self._export_bot(runs, delay, slip))
                say("조합 순위 계산 중")
                res["hidden_rows"] = [r for r in res["rows"] if r["key"] in HIDDEN_KEYS]     # 랭킹 점검에는 포함
                res["rows"] = [r for r in res["rows"] if r["key"] not in HIDDEN_KEYS]
                res.update(rank_combos(res))
                try:                                 # 실패해도 전체전략 결과는 유지
                    say("메인화면 전략 계산 중")
                    raw = core.load_cached(main_path, cache_dir=self.user_data_dir, progress=say)
                    # 메인화면의 최적·최적1·최적2 (구성이 있는 것만). 자동 탐색이면 메인화면에 나온 구성을 그대로 쓴다.
                    combos = {n: list(self.combos[n]) for n in SLOT_NAMES}
                    sel = next((k for k, c in self.auto_chips.items() if c.active), "수동")
                    best, auto = combos["최적"], None
                    if sel in core.AUTO_MODES:
                        best = list((getattr(self, "res", None) or {}).get("best") or [])
                        auto = None if best else "전체"
                    mixes = [n for n in SLOT_NAMES if combos[n] or (n == "최적" and (best or auto))]
                    if not best and not auto:
                        mixes = [n for n in mixes if n != "최적"]
                    need = set(MAIN_ROWS) | set(POOL if auto else best)
                    for n in core.SLOTS:
                        need |= set(combos[n])
                    if need & {"1", "2", "1+2", "B-1", "B-2", "B-3"}:
                        need.add("B")
                    swap = unified.build(main_path, [k for k in BEST_POOL if k in need], delay, slip, chase,
                                         cache_dir=self.user_data_dir, progress=say, off=self._chase_off_names() if per else (),
                                         runs=runs if main_path == used else None, apply=per and self.opt_chip.active,
                                         opts=self._saved_opts(), frozen=self._load_frozen())
                    keys = list(MAIN_ROWS + NIGHT) + mixes
                    out = core.run_backtest(raw, keys, override=swap, progress=say,
                                              capital={x: 1000000 for x in core.STRATS + list(self.extra)},
                                              best=best, auto=auto, auto_pool=(POOL if auto else None),
                                              auto_main=sel, delay=delay, slip=slip,
                                              slots={n: combos[n] for n in core.SLOTS}, extra=dict(self.extra),
                                              max_entries=live_rules.MAX_ENTRIES, chase=chase, chase_off=self._chase_off_names() if per else ())
                    for n in mixes:          # 구성 전략 모두 거래 내역이 있으면 1/n 로 합쳐 상세분석에 보여 준다
                        mem = out["best"] if n == "최적" else combos[n]
                        if mem and all(m in swap for m in mem):
                            k = 1.0 / len(mem)
                            swap[n] = {"tr": {d: [(a, b, c, v * k, w * k) for m in mem for a, b, c, v, w in swap[m]["tr"].get(d, [])]
                                              for d in out["dates"]}}
                            out["turnover"][n] = [sum(swap[m]["turn"].get(d, 0.0) for m in mem) * k for d in out["dates"]]
                    res["all"] = add_main_strategies(res, out, swap)
                    res["all"]["hidden_rows"] = res["hidden_rows"]
                    res["all"].update(rank_combos(res["all"]))
                except Exception as e:
                    traceback.print_exc()
                    res["main_error"] = "%s: %s" % (type(e).__name__, e)
                res["source"] = os.path.basename(used.rstrip("/"))
                res["path"] = used
        except BaseException as e:
            traceback.print_exc()
            res, err = None, "%s: %s" % (type(e).__name__, e)
        return res, err, used

    def _done_trading(self, res, err):
        self._trade_tick.cancel()
        self.trade_run.disabled = False
        self.trade_full = self.trade_res = res
        self._run_sig, self._kept_badges = self._settings_sig(), None
        self._save_last_result()
        self.trade_combo, self.trade_sel = None, set()
        if res:
            self._refresh_extra()
            self._range_refresh()
            self._apply_trade_range()
        else:
            self._render_trading()
        if not err:
            _set_badge(self.trade_badge, "분석 완료")
            self.trade_src.text = res["source"]
            if res["source"] != os.path.basename(self.path):
                self.trade_src.text += "\n※ 메인화면 자료(%s)와 달라 같은 전략도 손익이 다를 수 있습니다" % os.path.basename(self.path)
            self.copy_btn.disabled = False
            return
        _set_badge(self.trade_badge, "오류", C_UP)       # 이전 결과는 위에서 이미 비움
        self.trade_src.text = "실행에 실패했습니다"
        self.trade_msg.text = "실패: %s" % err
        b = _btn("초기화 (저장된 계산·입력값 지우기)", C_AMBER, radius=10, bold=True, size_hint_y=None, height=dp(44))
        b.color = C_BG
        b.bind(on_release=lambda *_: self._reset_trading())
        self.trade_fail.add_widget(b)

    def _reset_trading(self):
        import glob
        n, failed = 0, 0
        for f in glob.glob(os.path.join(glob.escape(self.user_data_dir), "*.trading_cache.pkl*")):
            try:
                os.remove(f)
                n += 1
            except OSError:
                failed += 1
        self.trade_res, self.trade_combo, self.trade_sel = None, None, set()
        self.trade_full = None
        self.trade_mode, self.trade_split = core.AUTO_MODES[0], "rank"
        self.trade_fail.clear_widgets()
        self._render_trading()
        _set_badge(self.trade_badge, "분석 준비")
        self.trade_src.text = "실행하면 사용한 자료가 표시됩니다"
        self.trade_msg.text = "초기화 완료 · 저장 파일 %d개 삭제%s" % (n, " · %d개 실패" % failed if failed else "")

    def _paint_money(self, chosen):
        for v, b in self.money_btns.items():
            b.paint(C_BLUE if v == chosen else C_BTN)
            b.color = C_ON if v == chosen else C_TEXT

    def _set_amount(self, value):
        if value is None:
            if not self.money_in.text or int(self.money_in.text) <= 0:
                return
            value = int(self.money_in.text) * 10000
            self._paint_money(None)
        else:
            self._paint_money(value)
        self.trade_amount = value
        try:
            data = dict(self._load_caps(), _amount100=value)
            with open(os.path.join(self.user_data_dir, "capital.json"), "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            traceback.print_exc()
        if self.res:
            self.set_status("투자금 변경 · 다시 실행하면 메인에 반영")
        if self.trade_res:
            self._render_trading()

    def _render_trading(self):
        res = self.trade_res
        self.trade_body.clear_widgets()
        self.combo_btns, self.trade_lines = [], []
        k = self.trade_amount / res["capital"] if res else 0
        self.trade_body.add_widget(self._rank_card(k))
        if not res:
            return
        self.trade_msg.text = "%d일 · %d개 · %s원 · 지연 %d분 · %d틱 · 매매옵션 미적용 기준" % (
            res["days"], len(listed_rows(res["rows"])), "{:,}".format(self.trade_amount), res["delay"], res["slip"])
        data = self._trade_data()
        self.shown_rows = listed_rows(data["rows"])
        if self.trade_with_main:
            self.trade_msg.text += ("\n메인화면 전략 포함 실패: %s" % res["main_error"] if res.get("main_error") else
                                    "\n메인 전략 %d개 포함 · 순위는 공통 %d일" % (len(data.get("main_rows", [])), len(data["market"])))
        rows = [[r["name"], won(r["pnl"] * k), "-" if r["trades"] is None else str(r["trades"]), "-" if r["win"] is None else "%.0f%%%s" % (r["win"], "일" if r["trades"] is None else ""),
                 won(r["up"] * k), won(r["down"] * k)] for r in self.shown_rows]
        table = make_table(["전략", "총손익", "거래", "승률", "상승일", "하락일"], rows,
                           [92, 68, 36, 40, 62, 62], fit=self.trade_body.width, on_row=self.open_trade_detail)
        self.trade_body.add_widget(table)
        self.trade_lines = list(zip([r["key"] for r in self.shown_rows], table.children[::-1][1:]))
        self._mark_selected()
        if res and res.get("bot_note"):
            self.trade_body.add_widget(_wrap(res["bot_note"], 12, C_MUTED))
        if res and res.get("bad_files"):
            files = res["bad_files"]
            note = "손상 자료: " + " / ".join(files[:5]) + (" 외 %d건" % (len(files) - 5) if len(files) > 5 else "")
            self.trade_body.add_widget(_wrap(note, 12, C_MUTED))
        if res and (res["skipped"] or res["errors"]):
            note = "계산 제외: %s" % ", ".join(sorted(set(res["skipped"]) | set(res["errors"])))
            self.trade_body.add_widget(_wrap(note, 12, C_MUTED))

    def _rank_card(self, k):
        """메인화면처럼 기준 버튼 3개 + 1~5위 버튼. 순위를 누르면 구성 전략을 목록에 표시."""
        res = self.trade_res
        box = _column(spacing=8)
        box.add_widget(_text("선정 기간 (거래일 3등분 · 2등분)", 12, C_GOLD, h=22))
        splits = GridLayout(cols=3, size_hint_y=None, height=dp(132), spacing=dp(6))
        order = ("rankall", "rank_h1", "rank_h2", "rank13", "rank_m", "rank_l", "rank", "rank_fl", "rank_ml")
        for key, front, back, _ in sorted(SPLITS, key=lambda x: order.index(x[0])):
            b = _btn(front, C_BLUE if key == self.trade_split else C_BTN, radius=10, font_size=sp(12))
            b.color = C_ON if key == self.trade_split else C_TEXT
            b.bind(on_release=lambda w, key=key: self._pick_split(key))
            splits.add_widget(b)
        box.add_widget(splits)
        front, back = next((f, b) for key, f, b, _ in SPLITS if key == self.trade_split)
        modes = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        for mode in RANK_MODES:
            chip = _btn(mode, C_BLUE if mode == self.trade_mode else C_CARD, radius=10, font_size=sp(13))
            chip.color = C_ON if mode == self.trade_mode else C_TEXT
            chip.bind(on_release=lambda w, m=mode: self._pick_mode(m))
            modes.add_widget(chip)
        box.add_widget(modes)
        tops = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        for n in (5, 10):
            b = _btn("TOP %d" % n, C_BLUE if n == self.trade_top else C_BTN, radius=10, font_size=sp(13))
            b.color = C_ON if n == self.trade_top else C_TEXT
            b.bind(on_release=lambda w, n=n: self._pick_top(n))
            tops.add_widget(b)
        box.add_widget(tops)
        card = _column(spacing=6, padding=dp(14))
        _round(card, C_CARD, 14)
        card.add_widget(_text("%s TOP %d" % (self.trade_mode, self.trade_top), 13, C_GOLD, bold=True, h=24))
        data = self._trade_data() if res else None
        names = {r["key"]: r["name"] for r in data["rows"]} if res else {}
        top = data.get(self.trade_split, {}).get(self.trade_mode, [])[:self.trade_top] if res else []
        for i in range(self.trade_top):
            t = top[i] if i < len(top) else None
            text = "%d위  %s" % (i + 1, "%s\n%s총손익 %s · MDD %s%s" % (
                " & ".join(names.get(x, x) for x in t["names"]),
                "선정점수 %.0f · " % t["score"] if "score" in t else "", won(t["total"] * k), won(t["mdd"] * k),
                "" if t["test_total"] is None else " · 확인 %s" % won(t["test_total"] * k))
                if t else ("해당 조합 없음" if res else "실행하면 표시됩니다"))
            b = _btn(text, C_BTN, radius=10, font_size=sp(12), size_hint_y=None, height=dp(44),
                     halign="left", valign="middle", line_height=1.3)
            b.bind(width=lambda w, v: setattr(w, "text_size", (v - dp(16), None)),
                   texture_size=lambda w, v: setattr(w, "height", max(dp(44), v[1] + dp(16))))
            if t:
                b.bind(on_release=lambda w, i=i: self._pick_combo(i))
                self.combo_btns.append(b)
            card.add_widget(b)
        if res:
            wf = top[0]["wf"] if top else None
            if back:
                note = "%s 기간으로 골랐고, '확인'은 고를 때 쓰지 않은 %s 손익입니다. " % (front, back)
                if self.trade_split not in ("rank13", "rank", "rank_h1"):     # 확인 구간이 뒤인 선정은 제외
                    note += "확인 구간에 선정 구간보다 앞선 날짜가 있어, 미래 성과 확인으로는 약합니다. "
            else:
                note = "전체 기간으로 골라 확인 구간이 없습니다. 지난 성적에 맞춘 순위라 좋게 보이기 쉽습니다. "
            note = "균등 분할. 단독 상위 14개에서 최대 6개를 고릅니다. " + note
            if self.trade_mode == SCORE_MODE:
                note += "점수순은 선정 기간의 점수를 씁니다. "
            if wf is not None:
                note += "워크포워드(2구간) 1위 합 %s. " % won(wf * k)
            card.add_widget(_wrap(note + "순위를 누르면 상세분석으로 이동합니다.", 10, C_MUTED))
        box.add_widget(card)
        return box

    def _pick_mode(self, mode):
        self.trade_mode, self.trade_combo, self.trade_sel = mode, None, set()
        self._render_trading()

    def _pick_split(self, key):
        self.trade_split, self.trade_combo, self.trade_sel = key, None, set()
        self._render_trading()

    def _filter_rec(self, data, date_, key, v):
        """필터 버전의 하루 기록. 조합4개는 네 레그를 1/4씩 합친다. 없으면 None."""
        day = data["recs"].get(date_, {})
        if key != "s15":
            return day.get(key + "_" + v)
        legs = [day.get(leg + "_" + v) for leg in ("s15a", "s15b", "s15c", "s15d")]
        if not all(legs):
            return None
        out = {f: sum(r.get(f, 0) for r in legs) for f in ("trades", "wins")}
        out["pnl"] = sum(r.get("pnl", 0.0) for r in legs) / 4
        out["tr"] = [[t[0], t[1], t[2], t[3] / 4, t[4] / 4] for r in legs for t in r.get("tr", [])]
        return out

    def _add_filter_compare(self, body, data, key, name):
        """조합4개·레그 상세분석: 진입 필터별 성과 비교(매매옵션 적용 전)."""
        from kivy.core.window import Window
        from strategies import FILTER_VARIANTS
        k = self.trade_amount / data["capital"]
        keys, rows = [], []
        for var, (label, _flt) in FILTER_VARIANTS.items():
            recs = [self._filter_rec(data, d["date"], key, var) for d in data["market"]]
            if not any(recs):
                continue
            v = [(r or {}).get("pnl", 0.0) for r in recs]
            n = sum((r or {}).get("trades", 0) for r in recs)
            w = sum((r or {}).get("wins", 0) for r in recs)
            keys.append((var, label))
            rows.append([label, won(sum(v) * k), str(n), "%.0f%%" % (100.0 * w / n) if n else "-", won(core.mdd(v) * k)])
        card = _column(spacing=6, padding=dp(14))
        _round(card, C_CARD, 14)
        card.add_widget(_text("필터 효과 비교", 14, C_GOLD, bold=True, h=24))
        if rows:
            card.add_widget(make_table(["필터", "손익", "거래", "승률", "MDD"], rows, [100, 80, 36, 40, 76],
                                       fit=Window.width - dp(62), on_row=lambda j: self._fill_variant(data, key, name, *keys[j])))
            card.add_widget(_wrap("행을 누르면 월별·일별 상세. 매매옵션 적용 전, 백테스트 전용(실매매 미적용). "
                                  "채널·볼린저는 KODEX200 3분봉 20개 기준.", 11, C_MUTED))
        else:
            card.add_widget(_wrap("자료가 없습니다. 전체전략을 다시 실행해 주세요.", 11, C_AMBER))
        body.add_widget(card)

    def _fill_variant(self, data, key, name, var, label):
        import trading_bridge
        k, title = self.trade_amount / data["capital"], name + " · " + label
        scaled = {}
        for d in data["market"]:
            r = self._filter_rec(data, d["date"], key, var) or {}
            tr = [[t[0], t[1], t[2], t[3], t[4] * k] for t in sorted(r.get("tr", []), key=lambda t: t[1])]
            scaled[d["date"]] = {key: {"pnl": r.get("pnl", 0.0) * k, "trades": len(tr), "tr": tr}}
        res = trading_bridge.detail_res({"market": data["market"], "capital": self.trade_amount, "recs": scaled}, key, title)
        body = self.tdetail_body
        body.clear_widgets()
        box = _column(spacing=10)
        self._fill_detail(box, title, res, "진입 필터 비교 (매매옵션 적용 전)")
        body.add_widget(box)
        order = list(range(len(res["dates"])))[::-1]
        trades = [scaled[d][key]["tr"] for d in res["dates"]]
        rows = [[res["dates"][i][5:], len(trades[i]), won(res["daily"][i]["vals"][title]),
                 won(res["daily"][i]["cum"][title])] for i in order]
        body.add_widget(make_table(["날짜", "거래", "손익", "누적"], rows, [60, 40, 90, 100],
                                   on_row=lambda j: self._day_trades(res["dates"][order[j]], trades[order[j]])))
        self.tdetail_scroll.scroll_y = 1

    def _trade_data(self):
        res = self.trade_res
        return res["all"] if self.trade_with_main and "all" in res else res

    def _pick_top(self, n):
        self.trade_top, self.trade_combo, self.trade_sel = n, None, set()
        self._render_trading()

    def _pick_combo(self, i):
        keys = self._trade_data()[self.trade_split][self.trade_mode][i]["names"]
        self.trade_combo, self.trade_sel = i, set(keys)
        self._mark_selected()
        self._open_combo(keys, "%s %d위 (%s)" % (self.trade_mode, i + 1, next(f for k, f, _b, _u in SPLITS if k == self.trade_split)))

    def _open_combo(self, keys, title):
        try:
            self._fill_combo(keys, title)
        except Exception as e:
            traceback.print_exc()
            self.trade_msg.text = "상세분석 실패: %s: %s" % (type(e).__name__, e)
            self.trade_page.scroll_y = 1
            return
        self.tdetail_scroll.scroll_y = 1
        self.sm.transition.direction = "left"
        self.sm.current = "tdetail"

    def _fill_combo(self, keys, title):
        import trading_bridge
        from kivy.core.window import Window
        data, amount, capital = self._trade_data(), self.trade_amount, self.trade_res["capital"]
        res = trading_bridge.detail_res(combo_data(data, keys, amount, capital), "C", title)
        info = {r["key"]: r for r in data["rows"]}
        k, fit = amount / capital, Window.width - dp(32)
        body = self.tdetail_body
        body.clear_widgets()

        body.add_widget(_text("구성 전략 (균등 분할)", 14, C_GOLD, h=28, bold=True))
        rows = []
        for x in keys:
            v = [(data["recs"].get(d["date"], {}).get(x) or {}).get("pnl", 0.0) for d in data["market"]]
            rows.append([info[x]["name"], won(sum(v) * k), won(sum(v) * k / len(keys))])
        body.add_widget(make_table(["전략", "단독 손익", "조합 기여"], rows, [120, 90, 90], fit=fit))

        note = "%s\n%d일 · 지연 %d분 · 슬리피지 %d틱" % (
            " & ".join(info[x]["name"] for x in keys), len(data["market"]),
            self.trade_res["delay"], self.trade_res["slip"])
        if any(x.startswith("M:") for x in keys):
            note += "\n메인 전략은 날짜별 손익만 합칩니다. 거래 수·상품별 손익·거래 내역에서는 빠집니다."
        import analysis as trading_opt
        for x in keys:
            body.add_widget(_wrap("[설정 · %s]\n%s" % (info[x]["name"], trading_opt.settings(x)), 11, C_TEXT))
        box = _column(spacing=10)
        self._fill_detail(box, title, res, escape_markup(note))
        body.add_widget(box)

        trades = [combo_data(data, keys, amount, capital)["recs"][d]["C"]["tr"] for d in res["dates"]]
        order = list(range(len(res["dates"])))[::-1]
        rows = [[res["daily"][i]["date"][5:], pct(res["daily"][i]["chg"], 2), len(trades[i]),
                 won(res["daily"][i]["vals"][title]), won(res["daily"][i]["cum"][title])] for i in order]
        body.add_widget(_text("일별 수익 및 거래현황", 14, C_GOLD, h=28, bold=True))
        body.add_widget(_wrap("최근 날짜부터. 날짜를 누르면 거래 내역", 11, C_MUTED))
        body.add_widget(make_table(["날짜", "지수", "거래", "손익", "누적"], rows, [56, 62, 40, 84, 90], fit=fit,
                                   on_row=lambda j: self._day_trades(res["dates"][order[j]], trades[order[j]])))

    def _mark_selected(self):
        for i, b in enumerate(self.combo_btns):
            on = i == self.trade_combo
            b.paint(C_BLUE if on else C_BTN)
            b.color = C_ON if on else C_TEXT
        for key, line in self.trade_lines:
            old = getattr(line, "mark", None)
            if old:
                line.canvas.after.remove(old)
                line.mark = None
            if key in self.trade_sel:
                group = InstructionGroup()
                group.add(Color(C_ON[0], C_ON[1], C_ON[2], 0.22))
                fill = Rectangle(pos=line.pos, size=line.size)
                bar = Rectangle(pos=line.pos, size=(dp(4), line.height))
                group.add(fill)
                group.add(Color(*C_ON))
                group.add(bar)
                line.canvas.after.add(group)
                line.mark = group

                def move(w, *_, fill=fill, bar=bar):
                    fill.pos, fill.size, bar.pos, bar.size = w.pos, w.size, w.pos, (dp(4), w.height)
                line.bind(pos=move, size=move)

    def _build_trade_detail_screen(self):
        scr = Screen(name="tdetail")
        outer = BoxLayout(orientation="vertical", padding=[dp(16), dp(12), dp(16), 0], spacing=dp(8))
        head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        head.add_widget(_text("전체전략 상세분석", 17, C_TEAL, bold=True))
        outer.add_widget(head)
        opts = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        on = self._load_opt_apply()
        self.opt_chip = Chip("opt", on=on, title="[전체] 매매옵션 적용 " + ("ON" if on else "OFF"))
        self.opt_chip.font_size = sp(12)
        self.opt_chip.bind(state=self._save_opt_apply)
        opts.add_widget(self.opt_chip)
        self.unfreeze_btn = _btn("채택 고정 해제", C_BTN, radius=10, font_size=sp(11))
        self.unfreeze_btn.halign = "center"
        self.unfreeze_btn.bind(on_release=self._clear_frozen)
        opts.add_widget(self.unfreeze_btn)
        outer.add_widget(opts)
        self._show_frozen()
        self.tdetail_scroll = ScrollView(do_scroll_x=False, bar_width=0)
        self.tdetail_body = _column(spacing=10, padding=[0, 0, 0, dp(22)])
        self.tdetail_scroll.add_widget(self.tdetail_body)
        outer.add_widget(self.tdetail_scroll)
        scr.add_widget(outer)
        return scr

    def open_trade_detail(self, i):
        row = self.shown_rows[i]
        self.trade_combo, self.trade_sel = None, {row["key"]}
        self._mark_selected()
        if row["key"] == "M:D":
            self._fill_night(row["name"], *self._saved_night())
            self.tdetail_scroll.scroll_y = 1
            self.sm.transition.direction = "left"
            self.sm.current = "tdetail"
            return
        if row["key"].startswith("M:"):
            self._fill_main(row["key"], row["name"])
            self.tdetail_scroll.scroll_y = 1
            self.sm.transition.direction = "left"
            self.sm.current = "tdetail"
            return
        try:
            import analysis as trading_opt
            best = trading_opt.optimize(self._raw(self.trade_res), row["key"])
            import analysis as option_gate
            adopted = (option_gate.resolve(self._raw(self.trade_full), row["key"], self._saved_opts().get(row["key"]), self._load_frozen())[0]
                       if self.opt_chip.active else trading_opt.DEFAULT)
            self._fill_trade(row["key"], row["name"], best, False, adopted)     # ON 일 때만 저장·채택 옵션
        except Exception as e:
            traceback.print_exc()
            self.trade_msg.text = "상세분석 실패: %s: %s" % (type(e).__name__, e)
            self.trade_page.scroll_y = 1
            return
        self.tdetail_scroll.scroll_y = 1
        self.sm.transition.direction = "left"
        self.sm.current = "tdetail"

    def _load_filters(self):
        """진입 필터(백테스트). 저장값이 없으면 기존 2개는 ON, 나머지 4개는 OFF."""
        try:
            with open(os.path.join(self.user_data_dir, "filters.json"), encoding="utf-8") as f:
                flags = [bool(x) for x in json.load(f)]
            flow, cons = flags[:2]
        except Exception:
            flags, flow, cons = [], True, True
        core.FILTER_FLOW_SAME, core.FILTER_CONS_IDX = bool(flow), bool(cons)
        core.FILTER_CH, core.FILTER_DIR, core.FILTER_VOTE, core.FILTER_BB = (flags[2:] + [False] * 4)[:4]
        import analysis as gate
        gate.BY_KEY.clear()
        try:
            with open(os.path.join(self.user_data_dir, "filters_by_key.json"), encoding="utf-8") as f:
                gate.BY_KEY.update({k: tuple(bool(x) for x in v) for k, v in json.load(f).items() if len(v) == 6})
        except Exception:
            pass

    def _own_filter_key(self, key):
        """전략별 필터를 둘 수 있는 봇 전략키. 복합·메인 전용 전략은 None(공통값)."""
        if not key:
            return None
        k = self._chase_key(key)
        return None if k in CHASE_COMBINED or k.startswith("M:") or key[2:] in SLOT_NAMES else k

    def _save_own_filters(self):
        import analysis as gate
        try:
            with open(os.path.join(self.user_data_dir, "filters_by_key.json"), "w", encoding="utf-8") as f:
                json.dump(gate.BY_KEY, f)
        except Exception:
            traceback.print_exc()

    def _reset_own_filters(self, key):
        import analysis as gate
        if self.run_btn.disabled or self.trade_run.disabled:
            self._notice("계산이 끝난 뒤 바꿔 주세요.")
            return
        gate.BY_KEY.pop(key, None)
        self._save_own_filters()
        self._mark_stale()
        if getattr(self, "_detail_redraw", None):
            self._detail_redraw()

    def _filter_buttons(self, card, key=None, redraw=None):
        import analysis as gate
        own = self._own_filter_key(key)
        flags = gate.filters_of(own) if own else gate.common_filters()
        card.add_widget(_wrap("진입 필터 · %s (누르면 ON/OFF)" % ("이 전략만" if own else "전체 공통값"), 11, C_MUTED))
        for i, label in enumerate(("개인·지수 동행 차단", "합의 시 지수 역행 차단", "채널 방향", "방향 일치",
                                   "다수결 65%", "볼린저 방향")):
            on = flags[i]
            if i in (0, 2, 4):
                row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
                card.add_widget(row)
            b = _btn("%s%s\n%s" % ("" if own else "[전체] ", label, "적용" if on else "해제"), C_BLUE if on else C_BTN,
                     radius=10, font_size=sp(11), line_height=1.15)
            b.color = C_ON if on else C_TEXT
            b.halign = "center"
            b.bind(size=lambda x, sz: setattr(x, "text_size", (sz[0] - dp(4), None)))
            b.bind(on_release=lambda _w, i=i: self._toggle_filter(i, own))
            row.add_widget(b)
            got = self._filter_runs()
            if redraw is not None and key is not None and i in got:
                import analysis as gate
                r = gate.chase(got[i][0], got[i][1], self._chase_key(key))   # (필터 ON 재현, OFF 재현) 비교
                verdict = option_verdict([r], r["name"], r["value"], None)[0] if r else "보류"
                b.text += "\n" + verdict       # 자료가 없으면 보류
                b.bind(texture_size=lambda x, v: setattr(x.parent, "height", max(x.parent.height, v[1] + dp(8)))
                       if x.parent else None)
                mark_verdict(b, verdict)
        if own in gate.BY_KEY:
            back = _btn("이 전략 필터를 전체 공통값으로", C_BTN, radius=10, font_size=sp(11), size_hint_y=None, height=dp(38))
            back.bind(on_release=lambda *_: self._reset_own_filters(own))
            card.add_widget(back)
        if redraw is not None and not self._filter_runs():
            go = _btn("진입 필터 판정 계산 (전략 전체 · 몇 분 걸림)", C_BTN, radius=10, font_size=sp(11),
                      size_hint_y=None, height=dp(42))
            go.bind(on_release=lambda w: self._judge_filters(w, redraw))
            card.add_widget(go)

    def _filter_runs(self):
        """{필터 번호: (ON 재현, OFF 재현)}. 결과를 다시 계산하면 버린다."""
        full, sig, got = getattr(self, "_fj", (None, None, {}))
        return got if full is not None and full is self.trade_full and sig == self._settings_sig() else {}

    def _judge_filters(self, button, redraw):
        """필터를 하나씩 뒤집어 다시 재현한다. 추격금지 미적용 기준."""
        if self.run_btn.disabled or self.trade_run.disabled:
            self._notice("계산이 끝난 뒤 눌러 주세요.")
            return
        full = self.trade_full
        if not full or not full.get("path"):
            self._notice("전체전략을 먼저 실행해 주세요.")
            return
        names = ("FILTER_FLOW_SAME", "FILTER_CONS_IDX", "FILTER_CH", "FILTER_DIR", "FILTER_VOTE", "FILTER_BB")
        keep = [getattr(core, n) for n in names]
        path, delay, slip = full["path"], full["delay"], full["slip"]
        self.run_btn.disabled = self.trade_run.disabled = True     # 계산 중 필터 변경·실행 차단
        button.disabled = True

        def say(text):
            Clock.schedule_once(lambda dt: setattr(button, "text", text))

        def done(got, err):
            self.run_btn.disabled = self.trade_run.disabled = False
            if err or full is not self.trade_full:
                button.disabled, button.text = False, "판정 실패 · 다시 누르기"
                if err:
                    self._notice("필터 판정 실패: %s" % err)
                return
            self._fj = (full, self._settings_sig(), got)
            if button.get_root_window() is not None:
                redraw()

        def work():
            got, err, locked = {}, None, False
            try:
                import analysis as gate
                run = lambda label: gate.trading_bridge.run_all(path, progress=lambda m: say("%s · %s" % (label, m)), delay=delay,
                                                 slip=slip, cache_dir=self.user_data_dir, chase=False)
                gate.LOCK.acquire()
                locked = True
                base = run("기준")
                for i, n in enumerate(names):
                    setattr(core, n, not keep[i])
                    try:
                        other = run("필터 %d/6" % (i + 1))
                    finally:
                        setattr(core, n, keep[i])
                    got[i] = (base, other) if keep[i] else (other, base)
            except Exception as e:
                traceback.print_exc()
                err = "%s: %s" % (type(e).__name__, e)
            finally:
                if locked:
                    gate.LOCK.release()
            Clock.schedule_once(lambda dt: done(got, err))

        keep_awake.Thread(target=work, daemon=True).start()

    def _toggle_filter(self, i, own=None):
        if self.run_btn.disabled or self.trade_run.disabled:
            self._notice("계산이 끝난 뒤 바꿔 주세요.")
            return
        import analysis as gate
        flags = list(gate.filters_of(own) if own else gate.common_filters())
        flags[i] = not flags[i]
        if own:                                   # 이 전략만. 공통값과 같아지면 따로 저장하지 않는다
            if tuple(flags) == gate.common_filters():
                gate.BY_KEY.pop(own, None)
            else:
                gate.BY_KEY[own] = tuple(flags)
            self._save_own_filters()
        else:
            for n, v in zip(gate.FILTER_NAMES, flags):
                setattr(core, n, v)
            try:
                with open(os.path.join(self.user_data_dir, "filters.json"), "w", encoding="utf-8") as f:
                    json.dump(flags, f)
            except Exception:
                traceback.print_exc()
        self._mark_stale()
        if self.sm.current == "tdetail" and getattr(self, "_detail_redraw", None):
            self._detail_redraw()

    def _settings_sig(self):
        """결과에 영향을 주는 설정. 계산 때와 같아지면 '다시 실행 필요'를 푼다."""
        names = ("FILTER_FLOW_SAME", "FILTER_CONS_IDX", "FILTER_CH", "FILTER_DIR", "FILTER_VOTE", "FILTER_BB")
        import analysis as gate
        own = tuple(sorted((k, v) for k, v in gate.BY_KEY.items() if v != gate.common_filters()))
        return tuple(getattr(core, n) for n in names) + (self.opt_chip.active, own, json.dumps(self._spec(), sort_keys=True))

    def _is_stale(self):
        return bool(self.trade_res) and self._settings_sig() != getattr(self, "_run_sig", None)

    def _mark_stale(self):
        """이전 결과는 화면에 둔 채 표시만 바꾼다. 실행 전에는 자유롭게 바꾸거나 되돌릴 수 있다."""
        stale = self._is_stale()
        badges = [self.trade_badge] + ([self.state_badge] if self.res else [])
        kept = getattr(self, "_kept_badges", None)
        if stale and kept is None:
            self._kept_badges = [(b, b.text, list(b.color)) for b in badges]
            for b in badges:
                _set_badge(b, "다시 실행 필요", C_UP)
            self._notice("화면은 이전 설정의 결과입니다. 실행 전까지 자유롭게 바꿀 수 있습니다.")
        elif not stale and kept is not None:
            for b, text, color in kept:
                _set_badge(b, text, color)
            self._kept_badges = None

    def _load_opt_apply(self):
        try:
            with open(os.path.join(self.user_data_dir, "opt_apply.json"), encoding="utf-8") as f:
                return json.load(f) is True
        except Exception:
            return True                     # 기본 ON (기준을 통과한 옵션만 적용됨)

    def _save_opt_apply(self, chip, _state):
        chip.text = "[전체] 매매옵션 적용 " + ("ON" if chip.active else "OFF")
        try:
            with open(os.path.join(self.user_data_dir, "opt_apply.json"), "w", encoding="utf-8") as f:
                json.dump(chip.active, f)
        except Exception:
            traceback.print_exc()
        self._sync_chase()
        self._mark_stale()
        if self.sm.current == "tdetail" and getattr(self, "_detail_redraw", None):
            self._detail_redraw()

    def _frozen_file(self):
        return os.path.join(self.user_data_dir, "opt_frozen.json")

    def _merged(self, local, field):
        """앱 저장값에 봇 채택 파일 값을 덮어 읽는다(checks.py 와 같은 저장소)."""
        try:
            with open(local, encoding="utf-8") as f:
                data = dict(json.load(f))
        except Exception:
            data = {}
        data.update(unified.load_adopted().get(field, {}))
        return data

    def _share(self, **fields):
        try:
            unified.update_adopted(**fields)
        except Exception as e:
            traceback.print_exc()
            self._notice("봇 채택 파일 반영 실패: %s" % e)

    def _load_frozen(self):
        """고정한 채택값. 선택지에 없는 값은 버린다."""
        import analysis as trading_opt
        try:
            data = self._merged(self._frozen_file(), "frozen")
            return {k: v for k, v in data.items()
                    if len(v[0]) == len(trading_opt.CHOICES) and all(x in c for x, c in zip(v[0], trading_opt.CHOICES))}
        except Exception:
            return {}

    def _save_frozen(self, data):
        try:
            with open(self._frozen_file(), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            traceback.print_exc()

    def _show_frozen(self):
        """버튼에 채택 고정 상태를 표시한다."""
        n = len(self._load_frozen())
        self.unfreeze_btn.text = "[전체] 채택 고정 %d개\n누르면 해제" % n if n else "[전체] 채택 고정 없음"
        self.unfreeze_btn.color = C_ON if n else C_MUTED

    def _clear_frozen(self, *_):
        if os.path.exists(self._frozen_file()):
            os.remove(self._frozen_file())
        self._share(frozen={})
        self._show_frozen()
        mark_verdict(self.unfreeze_btn, None)
        self._notice("채택 고정을 해제했습니다. 다음 실행에서 다시 판정합니다.")

    def _lock_opt(self, *_):
        busy = self.run_btn.disabled or self.trade_run.disabled
        self.opt_chip.disabled = self.unfreeze_btn.disabled = busy
        if not busy:
            self._show_frozen()          # 실행에서 새로 고정된 값 반영

    def _spec(self):
        """전략별 수동 설정."""
        import trading_bridge
        return dict(trading_bridge.load_spec(self.user_data_dir))

    def _cycle_spec(self, key, field, choices):
        import trading_bridge
        if self.run_btn.disabled or self.trade_run.disabled:
            self._notice("계산이 끝난 뒤 바꿔 주세요.")
            return
        data = self._spec()
        mine = data.setdefault(key, {})
        now = mine.get(field)
        new = choices[(choices.index(now) + 1) % len(choices) if now in choices else 0]
        if new is None:
            mine.pop(field, None)
        else:
            mine[field] = new
        if not mine:
            data.pop(key)
        try:
            with open(os.path.join(self.user_data_dir, trading_bridge.SPEC_FILE), "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception as e:
            traceback.print_exc()
            self._notice("설정 저장 실패: %s" % e)
            return
        self._mark_stale()
        self._detail_redraw()
        self._notice("저장했습니다. 전체전략을 다시 실행하면 손익에 반영됩니다.")

    def _opts_file(self):
        return os.path.join(self.user_data_dir, "detail_opts.json")

    def _saved_opts(self):
        """전략별 저장 옵션. 없거나 선택지에 없는 값은 버린다."""
        import analysis as trading_opt
        try:
            data = self._merged(self._opts_file(), "saved")
            return {k: tuple(v) for k, v in data.items()
                    if len(v) == len(trading_opt.CHOICES) and all(x in c for x, c in zip(v, trading_opt.CHOICES))}
        except Exception:
            return {}

    def _save_opt(self, key, opt):
        try:
            data = self._saved_opts()
            data[key] = opt
            with open(self._opts_file(), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            self._share(saved=data)
            self._notice("설정을 저장했습니다. '매매옵션 적용 ON'이고 판정 기준을 통과하면 반영됩니다.")
        except Exception as e:
            traceback.print_exc()
            self._notice("설정 저장 실패: %s" % e)

    def _fill_trade(self, key, name, best, use_best, custom=None, chase=False):
        self._detail_redraw = lambda: self._fill_trade(key, name, best, use_best, custom, chase)
        import analysis as trading_opt
        from kivy.core.window import Window
        opt = custom or (best["opt"] if use_best else trading_opt.DEFAULT)
        data = self._raw(self.trade_res)
        res, trades = trading_opt.view(data, key, name, self.trade_amount, opt)
        k = self.trade_amount / data["capital"]
        body = self.tdetail_body
        body.clear_widgets()

        card = _column(spacing=6, padding=dp(14))
        _round(card, C_CARD, 14)
        card.add_widget(_text("설정 현황", 14, C_GOLD, bold=True, h=24))
        items, notes = trading_opt.setting_items(key)

        def button(label, on, option=False):
            w = _btn(label, C_BLUE if on else C_BTN, radius=10, font_size=sp(10),
                     size_hint_y=None, height=dp(44), line_height=1.15)
            w.color = C_ON if on else (C_TEXT if option else C_MUTED)
            w.halign = "center"
            w.bind(size=lambda x, sz: setattr(x, "text_size", (sz[0] - dp(4), None)),
                   texture_size=lambda x, v: setattr(x, "height", max(dp(44), v[1] + dp(8))))
            return w

        def new_grid(title, cols):
            card.add_widget(_wrap(title, 11, C_MUTED))
            g = GridLayout(cols=cols, size_hint_y=None, spacing=dp(6))
            g.bind(minimum_height=g.setter("height"))
            card.add_widget(g)
            return g

        grid = new_grid("전략 설정 (흰 글씨는 누르면 값 변경, 파란 버튼 = 적용)", 4)
        legs = ("s15a", "s15b", "s15c", "s15d")
        edit = {}                  # 눌러서 바꿀 수 있는 항목: 이름 -> (저장 이름, 후보. None = 코드 기본값)
        if key in legs:
            edit["최소 보유(분)"] = ("min_hold", (None, 0, 30, 60, 90, 120))
            edit["손절(bp)"] = ("loss_bp", (None, 0, 100, 150, 200, 300))
        if not key.startswith(("sw", "M:")) and key != "s15":
            edit["하루 매수"] = ("max_entries", (None, 1, 3, 4))
        mine = self._spec().get(key, {})
        for label, value in items:
            field, choices = edit.get(label, (None, None))
            if field in mine:
                value = "%s%s\n수동" % (mine[field], "회" if field == "max_entries" else "")
            w = button(label if value is None else "%s\n%s" % (label, value), value is not None, field is not None)
            if field:
                w.bind(on_release=lambda _w, f=field, c=choices: self._cycle_spec(key, f, c))
            grid.add_widget(w)
        if notes:
            card.add_widget(_wrap("\n".join(notes), 11, C_TEXT))
        self._filter_buttons(card, key, lambda: self._fill_trade(key, name, best, False, opt, chase))
        import analysis as option_gate
        judged = option_gate.judge(self._raw(self.trade_full), key)
        kind = "기본" if opt == trading_opt.DEFAULT else (
            "채택" if opt == judged["opt"] else "최적값" if opt == best["opt"] else "수동")
        grid = new_grid("매매옵션 · %s (누르면 값 변경)" % kind, 4)
        short = ("상품", "진입 시작", "진입 마감", "최대 거래", "손실 중단", "연속 손실", "재진입금지")
        card.add_widget(_wrap("[color=%s]권장[/color] · [color=%s]보류[/color] · [color=%s]금지[/color] (전체 자료 기간 판정, 바탕색 = 적용 상태)"
                              % tuple(_hex(VERDICT_COL[x]) for x in ("권장", "보류", "금지")), 10, C_MUTED, markup=True))
        for i, label in enumerate(short):
            v = opt[i]
            shown = "기본" if v is None else ("%.1f%%" % v if i == 4 else "%s회" % v if i in (3, 5) else "%s분" % v if i == 6 else v)
            w = button("%s\n%s" % (label, shown), v != trading_opt.DEFAULT[i], True)
            choices = trading_opt.CHOICES[i]
            nxt = opt[:i] + (choices[(choices.index(v) + 1) % len(choices) if v in choices else 0],) + opt[i + 1:]
            w.bind(on_release=lambda _w, o=nxt: self._fill_trade(key, name, best, False, o, chase))
            # 진입 시작·재진입금지는 판정 대상이 아니라(봇 재현 불가) 항상 보류
            verdict, pick_v = option_verdict(judged["rows"], trading_opt.GRID[i][0], v, trading_opt.DEFAULT[i])
            verdict = verdict or "보류"
            shown_v = "변경 금지" if verdict == "금지" and v == trading_opt.DEFAULT[i] else verdict
            w.text += "\n" + shown_v + (" %s" % pick_v if pick_v is not None and v == trading_opt.DEFAULT[i] else "")
            mark_verdict(w, verdict)
            grid.add_widget(w)
        ck = self._chase_key(key)
        rule = key in ("M:2", "M:1+2")          # 추격금지가 전략 규칙
        combined = ck in CHASE_COMBINED or key[2:] in SLOT_NAMES or key.startswith("M:X:")
        fixed = rule or combined
        on = ck not in self.chase_off
        mode = "수동" if ck in self.chase_manual else "자동"
        w = button("추격금지\n%s" % ("전략 규칙" if rule else "하위 설정" if combined else "%s %s" % (mode, "적용" if on else "해제")),
                   rule or (not combined and on), not combined)
        w.disabled = combined
        if not fixed:          # 자동 판정: 영향이 있는데 세 구간 모두 개선되지 않으면 해제(보류)
            verdict = "보류" if ck in self.chase_auto else "권장"
            w.text += "\n" + verdict
            mark_verdict(w, verdict)
        if not fixed:
            w.bind(on_release=lambda *_: self._toggle_chase(key, name, best, opt))
        grid.add_widget(w)
        cut = best["cut"]
        card.add_widget(_wrap("기본 → 최적화 (선정 앞 %d일 · 확인 뒤 %d일)" % (cut, best["n"] - cut), 11, C_AMBER))
        rows = [[label] + [won(v * k) for v in (best[key_][0], best[key_][1], best[key_][1] - best[key_][0])]
                for label, key_ in (("선정 손익", "train"), ("확인 손익", "check"), ("선정 MDD", "train_mdd"), ("확인 MDD", "check_mdd"))]
        card.add_widget(make_table(["구분", "기본", "최적화", "차이"], rows, [70, 80, 80, 70], fit=Window.width - dp(62)))
        if best["opt"] == trading_opt.DEFAULT:
            card.add_widget(_wrap("기본보다 나은 조합이 없습니다.", 11, C_AMBER))
        elif best["check"][1] <= best["check"][0]:
            card.add_widget(_wrap("확인 구간에서 나아지지 않았습니다. 과최적화 가능성이 큽니다.", 11, C_AMBER))
        card.add_widget(_wrap("전략별 옵션 판정(전체 자료 기간) · 적용-미적용 손익 차이. 채택 조합은 전반·중반으로 고르고 후반으로 확인(세 구간 개선·흑자). 통과=기준은 넘었지만 조합에는 없음", 11, C_AMBER))
        rows = [["%s=%s" % (r["name"], r["value"])] + [won((a - b) * k) for a, b in zip(r["on"], r["off"])] +
                ["채택" if r["used"] else "통과" if r["ok"] else "제외"] for r in judged["rows"]]
        card.add_widget(make_table(["옵션", "전반", "중반", "후반", "판정"], rows, [110, 58, 58, 58, 36], fit=Window.width - dp(62)))
        card.add_widget(_wrap("진입 시작·재진입금지는 봇과 같게 재현할 수 없어 채택에서 제외(눌러 보기만 가능)", 11, C_MUTED))
        card.add_widget(_wrap("채택 조합: %s" % option_gate.opt_label(judged["opt"]), 11, C_TEXT))
        saved = self._saved_opts().get(key)
        # 상단 버튼: 지금 보는 전략 기준
        mark_verdict(self.opt_chip, "권장" if judged["opt"] != trading_opt.DEFAULT else "보류")
        frozen, state = self._load_frozen(), None
        if key in frozen:
            _o, why = option_gate.resolve(self._raw(self.trade_full), key, None, frozen)
            state = "금지" if "미달" in why or "탈락" in why else "권장" if why.startswith("고정") else "보류"
        mark_verdict(self.unfreeze_btn, state)
        card.add_widget(_wrap("상단 버튼 색(이 전략): 매매옵션 = 채택 조합 있으면 권장, 없으면 보류 · 채택 고정 = 유지 통과 권장, 기준 탈락 금지, 고정 없음 무색",
                              10, C_MUTED))
        if self.opt_chip.active:
            o, src = option_gate.resolve(self._raw(self.trade_full), key, saved, self._load_frozen())
            card.add_widget(_wrap("적용값: %s [%s]" % (option_gate.opt_label(o), src), 11, C_AMBER))
        elif saved is not None:
            card.add_widget(_wrap("저장값 있음 · 매매옵션 OFF라 적용 안 함", 11, C_AMBER))
        pick = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        for label, value in (("실매매", trading_opt.DEFAULT), ("채택", judged["opt"]), ("최적값", best["opt"])):
            b = _btn(label, C_BLUE if opt == value else C_BTN, radius=10, font_size=sp(12))
            b.bind(on_release=lambda w, o=value: self._fill_trade(key, name, best, False, o, chase))
            pick.add_widget(b)
        keep = _btn("저장", C_BTN, radius=10, font_size=sp(12))
        keep.bind(on_release=lambda *_: self._save_opt(key, opt))
        pick.add_widget(keep)
        if key in ("s15", "s15a", "s15b", "s15c", "s15d"):
            self._add_filter_compare(body, data, key, name)
        body.add_widget(pick)
        body.add_widget(self._section5_button(key, name))
        body.add_widget(card)

        box = _column(spacing=10)
        note = "%s\n(설명은 봇 원문. 위험관리·분할진입 등은 재현에 다 반영되지 않음)" % trading_opt.describe(key)
        note += "\n체결: 지연 %d분 · 슬리피지 %d틱 (거래 시각은 신호 시각)" % (self.trade_res["delay"], self.trade_res["slip"])
        self._fill_detail(box, name, res, escape_markup(note))
        body.add_widget(box)
        fit = Window.width - dp(32)

        rows = [[m, n, l, v, w, won(p)] for m, n, l, v, w, p in trading_opt.month_rows(res, trades, name)]
        body.add_widget(_text("월별 거래현황", 14, C_GOLD, h=28, bold=True))
        body.add_widget(make_table(["월", "거래", "KODEX", "인버스", "승률", "손익"], rows, [50, 40, 50, 50, 46, 90], fit=fit))

        order = list(range(len(res["dates"])))[::-1]
        rows = []
        for i in order:
            d = res["daily"][i]
            rows.append([d["date"][5:], pct(d["chg"], 2), len(trades[i]), won(d["vals"][name]), won(d["cum"][name])])
        body.add_widget(_text("일별 수익 및 거래현황", 14, C_GOLD, h=28, bold=True))
        body.add_widget(_wrap("최근 날짜부터. 날짜를 누르면 거래 내역", 11, C_MUTED))
        body.add_widget(make_table(["날짜", "지수", "거래", "손익", "누적"], rows, [56, 62, 40, 84, 90], fit=fit,
                                   on_row=lambda j: self._day_trades(res["dates"][order[j]], trades[order[j]])))

    def _section5_button(self, key, name):
        b = _btn("권장매매 분석 (레포트 5장)", C_BLUE, radius=10, font_size=sp(12), size_hint_y=None, height=dp(44))
        b.color = C_ON

        def go(*_):
            import section5
            section5.show(self, key, name, {"column": _column, "wrap": _wrap, "text": _text, "table": make_table, "btn": _btn,
                                            "font": FONT, "text_color": C_TEXT, "head_color": C_GOLD, "button_color": C_BTN})
        b.bind(on_release=go)
        return b

    def _chase_key(self, key):
        """메인 전략과 봇 전략은 같은 설정을 쓴다."""
        import analysis as unified
        return unified.BOT.get(key[2:], key) if key.startswith("M:") else key

    def _chase_off_names(self):
        """추격금지를 해제한 전략의 core 이름."""
        import analysis as unified
        return ({n for n, b in unified.BOT.items() if b in self.chase_off} |
                {k[2:] for k in self.chase_off if k.startswith("M:")})

    def _load_chase(self):
        """chase_manual = {키: 적용 여부}(사용자가 고른 것), chase_auto = 자동 판정으로 해제한 키."""
        self.chase_manual, self.chase_auto = {}, set()
        try:
            with open(os.path.join(self.user_data_dir, "chase_off.json"), encoding="utf-8") as f:
                got = json.load(f)
            if isinstance(got, list):          # 종전 형식: 수동 해제 목록
                got = {"manual": {k: False for k in got}}
            self.chase_manual = {k: bool(v) for k, v in got.get("manual", {}).items() if k not in CHASE_COMBINED}
            self.chase_auto = set(got.get("auto", [])) - CHASE_COMBINED
        except Exception:
            pass
        shared = unified.load_adopted().get("chase_manual", {})
        self.chase_manual.update({k: bool(v) for k, v in shared.items() if k not in CHASE_COMBINED})
        self._sync_chase()

    def _sync_chase(self):
        """수동 선택이 있으면 그것을, 없으면 자동 판정을 따른다."""
        auto = self.chase_auto      # 추격금지는 매매옵션 ON/OFF 와 무관하게 판정 통과 시에만 적용(봇과 같음)
        self.chase_off = ({k for k in auto if self.chase_manual.get(k) is not True} |
                          {k for k, on in self.chase_manual.items() if not on})

    def _save_chase(self):
        self._sync_chase()
        try:
            with open(os.path.join(self.user_data_dir, "chase_off.json"), "w", encoding="utf-8") as f:
                json.dump({"manual": self.chase_manual, "auto": sorted(self.chase_auto)}, f)
        except Exception:
            traceback.print_exc()

    def _auto_chase(self, path, delay, slip, say, start=None, end=None):
        """영향이 있는데 전반·중반·후반 모두 개선되지는 않은 전략을 해제로 판정해 저장. 반환: 재현 결과 {True/False: run}."""
        import analysis as unified
        off, runs = unified.auto_chase(path, delay, slip, cache_dir=self.user_data_dir, progress=say,
                                       start=start, end=end)
        if not (start or end):              # 추격금지 자동 판정은 전체 자료로 계산했을 때만 갱신
            self.chase_auto = off - CHASE_COMBINED
            self._save_chase()
        return runs

    def _export_bot(self, runs, delay, slip):
        """매매옵션 ON · 지연 1분 · 1틱일 때 봇 채택 파일 갱신. 반환: 안내문."""
        if not (self.opt_chip.active and self.chase and delay == 1 and slip == 1 and True in runs and False in runs):
            return "봇 파일 유지 (매매옵션·추격금지 ON, 지연 1분·1틱일 때만 갱신)"
        import analysis as gate
        if core.FILTER_CH or core.FILTER_DIR or core.FILTER_VOTE or core.FILTER_BB or gate.BY_KEY or self._spec():     # 봇에 없는 설정
            return "봇 파일 유지 (채널·방향 일치·다수결·볼린저 필터, 전략별 필터·수동 설정이 있으면 갱신 안 함)"
        android = platform == "android"       # 휴대폰 기록은 봇이 읽지 않는다(고정값·자료 길이 확인용)
        try:
            ok, msg, data = unified.export_adopted(
                runs[True], runs[False], self._saved_opts(), self._load_frozen(), self.chase_manual,
                path=os.path.join(self.user_data_dir, "adopted_local.json") if android else None)
            if ok:
                self._save_frozen(data["frozen"])      # 고정값은 저장에 성공한 판정에서만 남긴다
            if android:
                return ("휴대폰에는 판정 기록만 남깁니다. 봇 PC에서 python checks.py adopt 를 실행하세요"
                        if ok else "판정 기록 유지: " + msg)
            return ("봇 채택 파일 저장: " if ok else "봇 파일 유지: ") + msg
        except Exception as e:
            traceback.print_exc()
            return "봇 채택 파일 저장 실패: %s" % e

    def _raw(self, res):
        """옵션 적용 전 기록. 판정·상세분석은 이중 적용을 피해 원본으로 한다."""
        if "base" not in res:
            return res
        import analysis as gate
        held = gate.with_hold(res["base"])      # 적용값과 같게 채택한 최소보유 위에서 판정
        return dict(res, recs=held["recs"], hold=held["hold"])

    def _toggle_chase(self, key, name, best, opt):
        ck = self._chase_key(key)          # 자동 -> 수동 적용 -> 수동 해제 -> 자동
        now = self.chase_manual.get(ck)
        if now is None:
            self.chase_manual[ck] = True
        elif now:
            self.chase_manual[ck] = False
        else:
            del self.chase_manual[ck]
        self._save_chase()
        self._share(chase_manual=self.chase_manual)
        self._fill_trade(key, name, best, False, opt)
        self._notice("저장했습니다. 메인화면과 전체전략을 다시 실행하면 손익에 적용됩니다.")

    def _night_file(self):
        return os.path.join(self.user_data_dir, "night_opt.json")

    def _saved_night(self):
        """저장한 외기.30분/종가 옵션 (rule, skip, full). 없거나 잘못된 값이면 기본값."""
        try:
            with open(self._night_file(), encoding="utf-8") as f:
                rule, skip, full = json.load(f)
            if rule in (0, 1, 2):
                skip = bool(skip) and not rule
                return rule, skip, bool(full) and skip
        except Exception:
            pass
        return 0, False, False

    def _save_night(self, opt):
        try:
            with open(self._night_file(), "w", encoding="utf-8") as f:
                json.dump(opt, f)
            self._notice("설정을 저장했습니다. 외기.30분/종가 상세분석을 열면 적용됩니다.")
        except Exception as e:
            traceback.print_exc()
            self._notice("설정 저장 실패: %s" % e)

    def _fill_night(self, name, rule=0, skip=False, full=False):
        """외기.30분/종가 상세분석. rule 0=둘 다, 1=외기만, 2=30분만. skip=단독 신호도 매수, full=단독 신호 전액."""
        import trading_bridge
        key = "M:" + (("D", "규칙1", "규칙2")[rule] if rule else "D2x1" if full else "D2" if skip else "D")
        card = _column(spacing=6, padding=dp(14))
        _round(card, C_CARD, 14)
        card.add_widget(_text("매매옵션 (누르면 값 변경)", 14, C_GOLD, bold=True, h=24))

        row = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(6))
        card.add_widget(row)

        def judge(on_key, off_key):
            """on_key 규칙이 off_key 보다 나은지. 자료가 없으면 None."""
            import analysis as gate
            data = self.trade_res.get("all", self.trade_res)
            days = [r for _d, r in sorted(data["recs"].items()) if on_key in r and off_key in r]
            if not days:
                return None
            on, off = ([r[k]["pnl"] for r in days] for k in (on_key, off_key))
            if gate.passes(on, off, data["capital"] * gate.MIN_GAIN):
                return "권장"
            return "금지" if sum(on) < sum(off) - 1e-6 else "보류"

        def button(label, on, args, pairs=()):
            b = _btn(label, C_BLUE if on else C_BTN, radius=10, font_size=sp(11), line_height=1.35)
            b.color = C_ON if on else C_TEXT
            b.halign = "center"
            b.bind(size=lambda x, sz: setattr(x, "text_size", (sz[0] - dp(4), None)))
            if args is not None:
                b.bind(on_release=lambda *_: self._fill_night(name, *args))
            row.add_widget(b)
            got = [v for v in (judge(*p) for p in pairs) if v]
            if got:
                verdict = "권장" if "권장" in got else "금지" if all(v == "금지" for v in got) else "보류"
                b.text += "\n" + ("변경 금지" if verdict == "금지" and not on else verdict)
                mark_verdict(b, verdict)

        button("%s\n매매" % ("외기+30분", "외기만", "30분만")[rule], rule != 0, ((rule + 1) % 3, False, False),
               [(k, "M:D") for k in (("M:규칙1", "M:규칙2") if not rule else ("M:규칙%d" % rule,))])
        button("단독신호\n매수", skip, None if rule else (0, not skip, False), [("M:D2", "M:D")])
        button("단독신호\n전액매수", full, (0, True, not full) if skip else None, [("M:D2x1", "M:D2")])
        keep = _btn("저장", C_BTN, radius=10, font_size=sp(11))
        keep.bind(on_release=lambda *_: self._save_night([rule, skip, full]))
        row.add_widget(keep)
        card.add_widget(_wrap("파란 버튼 = 적용. 기본은 두 신호가 같은 방향일 때만 매수. 전액매수는 단독신호 매수를 켠 뒤 선택되며, 둘 다 외기+30분에서만 선택됩니다. 실매매 미지원.", 11, C_MUTED))
        self._fill_main(key, name, card, "종가에 사서 다음 날 시가에 매도")
        self._detail_redraw = lambda: self._fill_night(name, rule, skip, full)   # 옵션 카드는 새로 만든다

    def _fill_main(self, key, name, option_card=None, desc=None):
        """메인 전략 상세분석. 봇 전략 화면(_fill_trade)과 같은 구성: 설정 현황 · 지표 · 월별 · 일별."""
        self._detail_redraw = lambda: self._fill_main(key, name, option_card, desc)
        import trading_bridge; import analysis as trading_opt
        from kivy.core.window import Window
        data = self.trade_res.get("all", self.trade_res)          # 메인 전략 기록은 all 에만 있다
        mark_verdict(self.opt_chip, None)
        mark_verdict(self.unfreeze_btn, None)
        res = trading_bridge.detail_res(combo_data(data, [key], self.trade_amount, data["capital"]), "C", name)
        trades = [combo_data(data, [key], self.trade_amount, data["capital"])["recs"][d]["C"]["tr"] for d in res["dates"]]
        night = option_card is not None                          # 종가 매수는 장중 거래 내역이 없다
        body = self.tdetail_body
        body.clear_widgets()

        card = _column(spacing=6, padding=dp(14))
        _round(card, C_CARD, 14)
        card.add_widget(_text("설정 현황", 14, C_GOLD, bold=True, h=24))
        items, notes = trading_opt.setting_items(key)
        card.add_widget(_wrap("전략 설정 · 코드 기본값 (변경 불가, 파란 버튼 = 적용)", 11, C_MUTED))
        grid = GridLayout(cols=4, size_hint_y=None, spacing=dp(6))
        grid.bind(minimum_height=grid.setter("height"))
        for label, value in items:
            w = _btn(label if value is None else "%s\n%s" % (label, value), C_BTN if value is None else C_BLUE,
                     radius=10, font_size=sp(10), size_hint_y=None, height=dp(44), line_height=1.15)
            w.color = C_MUTED if value is None else C_ON
            w.halign = "center"
            w.bind(size=lambda x, sz: setattr(x, "text_size", (sz[0] - dp(4), None)))
            grid.add_widget(w)
        card.add_widget(grid)
        if notes:
            card.add_widget(_wrap("\n".join(notes), 11, C_TEXT))
        self._filter_buttons(card, key, None if self._chase_key(key).startswith("M:") else lambda: self._detail_redraw())
        body.add_widget(self._section5_button(key, name))
        body.add_widget(card)
        if option_card is not None:
            body.add_widget(option_card)

        note = "%s\n체결: 지연 %d분 · 슬리피지 %d틱" % (
            desc or STRAT_DESC.get(key[2:], "메인화면 전략"), self.trade_res["delay"], self.trade_res["slip"])
        box = _column(spacing=10)
        self._fill_detail(box, name, res, escape_markup(note))
        body.add_widget(box)
        fit = Window.width - dp(32)

        rows = [[m, "-" if night else n, "-" if night else l, "-" if night else v, "-" if night else w, won(p)]
                for m, n, l, v, w, p in trading_opt.month_rows(res, trades, name)]
        body.add_widget(_text("월별 거래현황", 14, C_GOLD, h=28, bold=True))
        body.add_widget(make_table(["월", "거래", "KODEX", "인버스", "승률", "손익"], rows, [50, 40, 50, 50, 46, 90], fit=fit))

        order = list(range(len(res["dates"])))[::-1]
        rows = [[res["dates"][i][5:], pct(res["daily"][i]["chg"], 2), "-" if night else len(trades[i]),
                 won(res["daily"][i]["vals"][name]), won(res["daily"][i]["cum"][name])] for i in order]
        body.add_widget(_text("일별 수익 및 거래현황", 14, C_GOLD, h=28, bold=True))
        body.add_widget(_wrap("최근 날짜부터" + ("" if night else ". 날짜를 누르면 거래 내역"), 11, C_MUTED))
        body.add_widget(make_table(["날짜", "지수", "거래", "손익", "누적"], rows, [56, 62, 40, 84, 90], fit=fit,
                                   on_row=None if night else lambda j: self._day_trades(res["dates"][order[j]], trades[order[j]])))

    def _day_trades(self, date_, trades):
        from kivy.uix.popup import Popup
        from kivy.core.window import Window
        box = _column(spacing=6, padding=dp(8))
        rows = [["KODEX200" if t[0] == "L" else "인버스", t[1], t[2], won(t[4])] for t in trades]
        if rows:
            box.add_widget(make_table(["상품", "진입", "청산", "손익"], rows, [80, 56, 56, 80], fit=Window.width * 0.84))
        else:
            box.add_widget(_text("거래 없음", 13, C_MUTED, h=30))
        sv = ScrollView(do_scroll_x=False, bar_width=0)
        sv.add_widget(box)
        Popup(title=date_ + " 거래", title_font=FONT, content=sv, size_hint=(0.95, 0.7)).open()

    def close_trade_detail(self):
        self.sm.transition.direction = "right"
        self.sm.current = "trading"

    def _build_detail_screen(self):
        scr = Screen(name="detail")
        outer = BoxLayout(orientation="vertical", padding=[dp(16), dp(12), dp(16), 0], spacing=dp(8))
        head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        head.add_widget(_text("계열별 상세분석", 17, C_TEAL, bold=True))
        outer.add_widget(head)
        self.detail_scroll = ScrollView(do_scroll_x=False, bar_width=0)
        self.detail_body = _column(spacing=8, padding=[0, 0, 0, dp(22)])
        self.detail_scroll.add_widget(self.detail_body)
        outer.add_widget(self.detail_scroll)
        scr.add_widget(outer)
        return scr

    def open_detail(self, key):
        """메인 순위에서 누른 전략의 상세분석."""
        if not self.res:
            return
        self.detail_key = key
        self.detail_body.clear_widgets()
        self._show_detail()
        self.detail_scroll.scroll_y = 1
        self.sm.transition.direction = "left"
        self.sm.current = "detail"

    def close_detail(self):
        self.sm.transition.direction = "right"
        self.sm.current = "main"

    def close_section5(self):
        if self.sm.current == "sec5":
            self.sm.transition.direction = "right"
            self.sm.current = self.sec5_from

    def _on_key(self, window, key, *args):
        if key == 27 and self.sm.current == "sec5":
            self.close_section5()
            return True
        if key == 27 and self.sm.current == "rankpick":
            self.sm.transition.direction = "right"
            self.sm.current = "rank"
            return True
        if key == 27 and self.sm.current == "rank":
            self.open_trading()
            return True
        if key == 27 and self.sm.current == "tdetail":
            self.close_trade_detail()
            return True
        if key == 27 and self.sm.current != "main":      # 안드로이드 뒤로 가기
            self.close_detail()
            return True
        return False

    # --- 보조
    def _last_file(self):
        return os.path.join(self.user_data_dir, "last_path.txt")

    def _load_last(self):
        try:
            with open(self._last_file(), "r", encoding="utf-8") as f:
                p = f.read().strip()
            return p if p and os.path.exists(p) else None
        except Exception:
            return None

    def _load_caps(self):
        try:
            with open(os.path.join(self.user_data_dir, "capital.json"), encoding="utf-8") as f:
                return dict(json.load(f))
        except Exception:
            return {}

    def _save_last(self, p):
        try:
            with open(self._last_file(), "w", encoding="utf-8") as f:
                f.write(p)
        except Exception:
            pass

    def set_status(self, msg):
        self.status.text = msg
        self.status.height = dp(34) if msg else 0

    def _clear(self):
        self.res = self.page.table = None
        if (self.__dict__.get("trade_res") or {}).get("path") not in (None, self.path):
            self.trade_res = self.trade_full = None          # 다른 파일의 결과는 버린다
        self.copy_btn.disabled = True
        self.days_lb.text = self.data_lb.text = self.warn_lb.text = ""
        self.top.clear_widgets()
        self.body.clear_widgets()
        if hasattr(self, "detail_body"):
            self.detail_body.clear_widgets()

    def _set_path(self, p):
        self.path = p
        ok = os.path.isfile(p)
        self.file_lb.text = os.path.basename(p)
        if not ok:
            self.source_note = "파일을 선택하세요"
        elif p == self._internal_copy():
            self.source_note = "원본 자동 다시 읽기" if self._saved_uri() else "내부 사본(재선택 필요)"
        else:
            self.source_note = "데이터 연결됨"
        self.sub_lb.text, self.sub_lb.color = self.source_note, C_MUTED
        self._peek_key = None
        _set_badge(self.link_badge, "연결됨" if ok else "없음", C_GREEN if ok else C_UP)
        _set_badge(self.state_badge, "분석 준비")
        self._clear()
        if ok:
            self._peek(p)

    def _peek(self, p):
        """계산 전에 마지막 자료일을 읽어 보여 준다(작업 스레드)."""
        try:
            key = (p, core._file_key(p))
        except Exception:
            return
        if key == self._peek_key:             # 내용이 그대로면 다시 읽지 않는다
            return
        self._peek_key = key

        def work():
            try:
                ds = core.peek_dates(p)
            except Exception:
                ds = []
            Clock.schedule_once(lambda dt: self._peeked(p, ds))
        threading.Thread(target=work, daemon=True).start()

    def _peeked(self, p, ds):
        if p != self.path or not ds:
            return
        self.avail_dates = sorted(set(self.avail_dates) | set(ds))     # 새 날짜를 달력에서 바로 고를 수 있게
        self._show_last(ds[-1])

    def _show_last(self, last):
        miss = core.missing_weekdays(last, date.today())
        text = "마지막 자료 %s" % last[5:]
        if miss:
            text += " · 평일 %d일 비어 있음" % len(miss)
        self.sub_lb.text = "%s · %s" % (text, self.source_note)
        self.sub_lb.color = C_AMBER if miss else C_MUTED

    # --- 원본 파일 다시 읽기 (안드로이드 시스템 파일 선택창으로 고른 경우)
    def _internal_copy(self):
        try:
            return os.path.join(self.user_data_dir, "data.xlsx")
        except Exception:                     # 앱 폴더를 못 쓰는 환경에서도 시작은 되게
            return os.path.join(HERE, "data.xlsx")

    def _uri_file(self):
        return os.path.join(self.user_data_dir, "source_uri.txt")

    def _saved_uri(self):
        try:
            with open(self._uri_file(), encoding="utf-8") as f:
                return f.read().strip() or None
        except Exception:
            return None

    def _save_uri(self, text):
        try:
            if text:
                with open(self._uri_file(), "w", encoding="utf-8") as f:
                    f.write(text)
            elif os.path.exists(self._uri_file()):
                os.remove(self._uri_file())
        except Exception:
            pass

    def _java(self):
        """자바 클래스는 메인 스레드에서 미리 찾아 둔다(작업 스레드에서는 앱 클래스를 못 찾을 수 있음)."""
        if not hasattr(self, "_jv"):
            from jnius import autoclass
            jv = {k: autoclass(v) for k, v in (
                ("Activity", "org.kivy.android.PythonActivity"), ("Intent", "android.content.Intent"),
                ("Uri", "android.net.Uri"), ("Out", "java.io.FileOutputStream"), ("Files", "java.nio.file.Files"),
                ("Paths", "java.nio.file.Paths"), ("Opt", "java.nio.file.StandardCopyOption"))}
            try:
                jv["FileUtils"] = autoclass("android.os.FileUtils")
            except Exception:
                jv["FileUtils"] = None
            self._jv = jv
        return self._jv

    def _source_uri(self):
        """지금 파일이 원본과 연결된 내부 사본이면 원본 URI 객체, 아니면 None. 메인 스레드에서 호출."""
        text = self._saved_uri()
        if not text or self.path != self._internal_copy():
            return None
        try:
            return self._java()["Uri"].parse(text)
        except Exception:
            return None

    def _copy_to_internal(self, uri):
        """uri -> data.xlsx. 임시 파일에 다 받은 뒤에만 교체하므로 실패해도 이전 사본이 남는다."""
        jv = self._java()
        resolver = jv["Activity"].mActivity.getContentResolver()
        dest = self._internal_copy()
        tmp = dest + ".tmp"
        with self._copy_lock:
            try:
                stream = resolver.openInputStream(uri)
                try:
                    try:                                          # Android 10+
                        out = jv["Out"](tmp)
                        try:
                            jv["FileUtils"].copy(stream, out)
                        finally:
                            out.close()
                    except Exception:                             # 대체: java.nio.file.Files
                        stream.close()
                        stream = resolver.openInputStream(uri)
                        jv["Files"].copy(stream, jv["Paths"].get(tmp), jv["Opt"].REPLACE_EXISTING)
                finally:
                    stream.close()
                if not zipfile.is_zipfile(tmp):
                    raise ValueError("엑셀 파일이 아니거나 덜 받은 파일")
                os.replace(tmp, dest)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
        return dest

    def _detach(self):
        try:
            import jnius
            jnius.detach()
        except Exception:
            pass

    def _refresh_source(self, *_):
        """앱을 열거나 다시 돌아왔을 때: 원본을 다시 복사하고 마지막 자료일을 갱신."""
        if self.run_btn.disabled or self._picking:
            return
        uri = self._source_uri()
        if uri is None:
            if os.path.isfile(self.path):
                self._peek(self.path)
            return
        path = self.path

        def work():
            try:
                self._copy_to_internal(uri)
                Clock.schedule_once(lambda dt: self._peek(path))
            except Exception:
                Clock.schedule_once(lambda dt: self.set_status("원본을 다시 읽지 못했습니다. 파일을 다시 선택하세요"))
            finally:
                self._detach()
        threading.Thread(target=work, daemon=True).start()

    def on_pause(self):
        return True          # 백그라운드로 가도 앱(계산 스레드)을 유지

    def on_resume(self):
        self._refresh_source()

    def _browse(self):
        from kivy.uix.popup import Popup
        from kivy.uix.filechooser import FileChooserListView
        start = os.path.dirname(self.path)
        fc = FileChooserListView(path=start if os.path.isdir(start) else HERE, filters=["*.xlsx", "*.xlsm"])
        box = BoxLayout(orientation="vertical", spacing=dp(8))
        box.add_widget(fc)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        pop = Popup(title="엑셀 파일 선택", content=box, size_hint=(.96, .9))

        def choose(*_):
            if fc.selection:
                self._set_path(fc.selection[0])
                pop.dismiss()
        for text, bg, fn in (("취소", C_CARD, lambda *_: pop.dismiss()), ("선택", C_BLUE, choose)):
            b = _btn(text, bg)
            b.bind(on_release=fn)
            row.add_widget(b)
        box.add_widget(row)
        pop.open()

    def _range_box(self, splits=True):
        """분석 구간: 직접 입력 · 달력 · 구간 버튼. 두 화면이 같은 값을 쓴다."""
        box = _column(spacing=6)
        box.add_widget(_text("분석 구간 (직접 입력 또는 달력 · 비우면 전체)", 12, C_GOLD, h=22))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
        fields, chips = {}, {}
        for k, hint in (("start", "시작일"), ("end", "종료일")):
            ti = TextInput(multiline=False, font_name=FONT, font_size=sp(12), hint_text=hint, halign="center",
                           padding=[dp(4), dp(11)], background_normal="", background_active="",
                           background_color=C_BTN, foreground_color=C_TEXT, hint_text_color=C_MUTED, cursor_color=C_TEXT)
            ti.bind(on_text_validate=lambda w, kk=k: self._typed(kk, w.text),
                    focus=lambda w, f, kk=k: f or self._typed(kk, w.text))
            cal = _btn("달력", C_BTN, radius=8, font_size=sp(11), size_hint_x=None, width=dp(38))
            cal.bind(on_release=lambda _b, kk=k: self._pick_date(kk))
            row.add_widget(ti)
            row.add_widget(cal)
            fields[k] = ti
        box.add_widget(row)
        grid = GridLayout(cols=3 if splits else 1, size_hint_y=None, height=dp(88 if splits else 42), spacing=dp(6))
        for name, _i, _n in (PRESETS if splits else PRESETS[:1]):     # 전체 화면은 "전체"만
            b = _btn(name, C_BTN, radius=10, font_size=sp(12))
            b.bind(on_release=lambda _b, v=name: self._set_preset(v))
            grid.add_widget(b)
            chips[name] = b
        box.add_widget(grid)
        info = _text("", 11, C_MUTED, h=18)
        box.add_widget(info)
        self.range_ui.append((fields, info, chips))
        return box

    def _on_trade_data(self):
        sm = getattr(self, "sm", None)
        return bool(self.trade_full) and sm is not None and sm.current == "trading"

    def _range_dates(self):
        # 달력은 자료 전체 거래일을 쓴다. 전체전략은 구간만 계산하므로 trade_full 은 구간 안 날짜만 가진다.
        if self.avail_dates:
            return self.avail_dates
        if self._on_trade_data():
            return [d["date"] for d in self.trade_full["market"]]
        return []

    def _shown_range(self):
        if not self.preset:
            return self.range_val["start"], self.range_val["end"]
        if self.dates_full or self._on_trade_data():
            return split_range(self._range_dates(), self.preset)
        return "", ""

    def _range_refresh(self):
        st, en = self._shown_range()
        known = self.dates_full or self._on_trade_data()
        name = self.preset or ("직접 지정" if st or en else "전체")
        n = sum(1 for d in self._range_dates() if (not st or d >= st) and (not en or d <= en))
        for fields, info, chips in self.range_ui:
            fields["start"].text, fields["end"].text = st, en
            for key, b in chips.items():
                b.paint(C_BLUE if key == name else C_BTN)
                b.color = C_ON if key == name else C_TEXT
            info.text = "%s · %d거래일" % (name, n) if known else "%s · 실행하면 확정됩니다" % name

    def _typed(self, which, text):
        if text.strip() == self._shown_range()[which == "end"]:
            return True
        value = parse_date(text, self._range_dates())
        if value is None:
            for _f, info, _c in self.range_ui:
                info.text = "날짜를 확인하세요 (예: 2026-10-05 또는 10/5)"
            return False
        self._set_range(which, value)
        return True

    def _commit_range(self, i):
        """엔터를 안 누른 입력값도 실행 전에 반영."""
        fields = self.range_ui[i][0]
        typed = {k: f.text for k, f in fields.items()}
        return all([self._typed(k, v) for k, v in typed.items() if v.strip() != self._shown_range()[k == "end"]])

    def _set_range(self, which, value):
        st, en = self._shown_range()
        self.range_val = {"start": st, "end": en}
        self.range_val[which] = value
        self.preset = ""
        self._range_changed()

    def _set_preset(self, name):
        self.preset = "" if name == "전체" else name
        self.range_val = {"start": "", "end": ""}
        self._range_changed()

    def _range_changed(self):
        self._range_refresh()
        if self.res is not None:
            self.set_status("구간을 바꿨습니다 · 메인화면은 다시 실행하면 반영")
        if self.trade_full:
            self.set_status("구간을 바꿨습니다 · 전체전략은 실행할 때 구간만 계산하므로 다시 실행하세요")
        if self.trade_full:
            self._apply_trade_range()

    def _apply_trade_range(self):
        if self.preset:     # 결과에는 계산한 구간의 날짜만 있으므로 자료 전체 날짜로 나눈다(두 번 나누지 않게)
            st, en = split_range(self.avail_dates if self.dates_full else [d["date"] for d in self.trade_full["market"]], self.preset)
        else:
            st, en = self.range_val["start"], self.range_val["end"]
        self.trade_res = slice_trading(self.trade_full, st, en)
        self.trade_combo, self.trade_sel = None, set()
        self._render_trading()
        if not self.trade_res:
            self.trade_msg.text = "선택한 구간에 전체전략 자료가 없습니다"

    def _pick_date(self, which):
        """달력 팝업. 자료가 읽힌 적이 있으면 그 거래일만 고를 수 있고, 없으면 모든 날짜를 고를 수 있다."""
        import calendar
        from datetime import date as _date
        from kivy.uix.popup import Popup
        avail = set(self._range_dates())
        lo, hi = (min(avail), max(avail)) if avail else ("2000-01-01", "2100-12-31")
        cur = self._shown_range()[which == "end"]
        base = cur or (hi if avail else _date.today().isoformat())
        if which == "end" and not cur and self._shown_range()[0]:
            base = self._shown_range()[0]
        ym = [int(base[:4]), int(base[5:7])]
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(4))
        head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        prev_b = _btn("◀", C_BTN, radius=10, font_size=sp(16), size_hint_x=None, width=dp(52))
        next_b = _btn("▶", C_BTN, radius=10, font_size=sp(16), size_hint_x=None, width=dp(52))
        title = _text("", 16, C_TEXT, "center")
        head.add_widget(prev_b); head.add_widget(title); head.add_widget(next_b)
        box.add_widget(head)
        wk = GridLayout(cols=7, size_hint_y=None, height=dp(24))
        for i, w in enumerate(("일", "월", "화", "수", "목", "금", "토")):
            wk.add_widget(_text(w, 12, C_UP if i == 0 else (C_DN if i == 6 else C_MUTED), "center"))
        box.add_widget(wk)
        grid = GridLayout(cols=7, spacing=dp(3))
        box.add_widget(grid)
        foot = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        pop = Popup(title="시작일 선택" if which == "start" else "종료일 선택", content=box, size_hint=(.96, None), height=dp(470))

        def choose(iso):
            self._set_range(which, iso)
            pop.dismiss()

        def draw():
            y, mo = ym
            title.text = "%d년 %d월" % (y, mo)
            prev_b.opacity = 1 if "%04d-%02d" % (y, mo) > lo[:7] else 0.25
            next_b.opacity = 1 if "%04d-%02d" % (y, mo) < hi[:7] else 0.25
            grid.clear_widgets()
            weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(y, mo)
            while len(weeks) < 6:
                weeks.append([0] * 7)
            for wkrow in weeks:
                for dcol, d in enumerate(wkrow):
                    if not d:
                        grid.add_widget(Widget())
                        continue
                    iso = "%04d-%02d-%02d" % (y, mo, d)
                    ok = (iso in avail) if avail else (lo <= iso <= hi)
                    sel = iso == cur
                    bt = _btn(str(d), C_TEAL if sel else (C_BTN if ok else C_BG), radius=8, font_size=sp(14))
                    bt.color = (0, 0, 0, 1) if sel else ((C_UP if dcol == 0 else C_DN if dcol == 6 else C_TEXT) if ok else (0.32, 0.35, 0.40, 1))
                    if ok:
                        bt.bind(on_release=lambda _b, v=iso: choose(v))
                    grid.add_widget(bt)

        def move(step):
            y, mo = ym
            mo += step
            if mo < 1: y, mo = y - 1, 12
            if mo > 12: y, mo = y + 1, 1
            key = "%04d-%02d" % (y, mo)
            if lo[:7] <= key <= hi[:7]:
                ym[0], ym[1] = y, mo
                draw()

        prev_b.bind(on_release=lambda *_: move(-1))
        next_b.bind(on_release=lambda *_: move(1))
        for text, bg, fn in (("지우기", C_BTN, lambda *_: (self._set_range(which, ""), pop.dismiss())),
                             ("닫기", C_CARD, lambda *_: pop.dismiss())):
            b = _btn(text, bg, radius=10)
            b.bind(on_release=fn)
            foot.add_widget(b)
        box.add_widget(foot)
        draw()
        pop.open()

    def _ask_permission(self, *_):
        try:
            from android.permissions import request_permissions, Permission
            request_permissions([Permission.READ_EXTERNAL_STORAGE])
        except Exception:
            pass

    # --- 파일 선택 (안드로이드: 시스템 파일 선택창 -> 앱 내부로 복사, 저장소 권한 불필요)
    def pick_file(self, *_):
        if platform != "android":
            self._browse()
            return
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("*/*")
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            intent.addFlags(Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
            activity.bind(on_activity_result=self._on_pick)
            self._picking = True
            PythonActivity.mActivity.startActivityForResult(intent, 4242)
        except Exception as e:
            self._picking = False
            self._browse()

    def _on_pick(self, request, result, intent):
        if request != 4242:
            return
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_pick)
        except Exception:
            pass
        if result != -1 or intent is None:      # RESULT_OK = -1
            self._picking = False
            return
        Clock.schedule_once(lambda dt: self._start_copy(intent))

    def _start_copy(self, intent):
        try:
            jv = self._java()
            uri = intent.getData()
        except Exception as e:
            self._picking = False
            self.set_status("복사 실패: %s" % e)
            return
        try:                                    # 다음 실행에도 원본을 읽을 수 있게 권한 유지
            jv["Activity"].mActivity.getContentResolver().takePersistableUriPermission(
                uri, jv["Intent"].FLAG_GRANT_READ_URI_PERMISSION)
            keep = uri.toString()
        except Exception:
            keep = None
        self.set_status("파일 복사 중...")

        def work():
            try:
                dest = self._copy_to_internal(uri)
                Clock.schedule_once(lambda dt: self._picked(dest, keep))
            except Exception as e:
                msg = "복사 실패: %s" % e
                self._picking = False
                Clock.schedule_once(lambda dt: self.set_status(msg))
            finally:
                self._detach()
        keep_awake.Thread(target=work, daemon=True).start()

    def _picked(self, dest, keep):
        self._picking = False
        self._save_uri(keep)
        self._save_last(dest)                 # 실행 전에 앱을 닫아도 이 파일로 다시 열린다
        self._set_path(dest)
        self.set_status("파일 선택됨" + (" · 실행 때마다 원본을 다시 읽습니다" if keep else " (앱 내부 사본)"))

    # --- 실행
    def on_run(self, *_):
        if self.trade_run.disabled:
            self._notice("계산이 끝난 뒤 눌러 주세요.")
            return
        path = self.path
        if not os.path.exists(path):
            self.set_status("파일이 없습니다: %s" % path)
            return
        opts = [k for k, cb in self.checks.items() if cb.active]
        best = list(self.combos["최적"])
        empty = [n for n in core.SLOTS if n in opts and not self.combos[n]]
        if empty:
            self.set_status("%s 구성 전략을 하나 이상 고르세요" % ", ".join(empty))
            return
        if not opts:
            self.set_status("전략을 하나 이상 선택하세요")
            return
        sel = next((k for k, cb in self.auto_chips.items() if cb.active), "수동")
        auto = "전체" if sel in core.AUTO_MODES else None
        if auto:                                  # 순위 검토는 후보 칩과 무관하게 모든 전략 대상
            if "최적" not in opts:
                opts.append("최적")
        elif "최적" in opts and not best:
            self.set_status("최적 구성 전략을 하나 이상 고르세요")
            return
        if not self._commit_range(0):
            self.set_status("분석 구간 날짜를 확인하세요")
            return
        ex = dict(zip(("delay", "slip"), self._delay_slip()))
        try:
            from datetime import datetime as _dt
            st, en = self.range_val["start"], self.range_val["end"]
            for v in (st, en):
                if v:
                    _dt.strptime(v, "%Y-%m-%d")
            if st and en and st > en:
                self.set_status("시작일이 종료일보다 늦습니다")
                return
        except ValueError:
            self.set_status("분석 구간 날짜가 올바르지 않습니다. 달력에서 다시 고르세요")
            return
        ex["start_date"], ex["end_date"] = st or None, en or None
        ex.update(chase=self.chase, chase_off=self._chase_off_names(), slots={n: list(self.combos[n]) for n in core.SLOTS}, extra=dict(self.extra))
        self.run_btn.disabled = True
        self.copy_btn.disabled = True
        self.pick_btn.disabled = True
        self.opts, self.best, self.auto, self.auto_main = opts, best, auto, sel
        _set_badge(self.state_badge, "계산 중", C_HEAD)
        self.exec_opt = ex
        self.exec_opt_apply = self.opt_chip.active
        self.caps = {k: self.trade_amount for k in core.STRATS + list(self.extra)}
        try:
            with open(os.path.join(self.user_data_dir, "capital.json"), "w", encoding="utf-8") as f:
                json.dump(dict(_amount100=self.trade_amount, _best=best, _best1=self.combos["최적1"], _best2=self.combos["최적2"], _chase=self.chase, _auto=sel, _start=st, _end=en, _preset=self.preset, _dates=self.avail_dates, delay=ex["delay"], slip=ex["slip"]), f)
        except Exception:
            pass
        self._save_last(path)
        keep_awake.Thread(target=self._work, args=(path, opts, self._source_uri()), daemon=True).start()

    def _work(self, path, opts, uri=None):
        def prog(msg):
            Clock.schedule_once(lambda dt: self.set_status(msg))
        try:
            extra = []
            if uri is not None:
                prog("원본 다시 읽는 중...")
                try:
                    self._copy_to_internal(uri)
                except Exception:
                    extra.append((date.today().isoformat(), "원본", "다시 읽지 못해 마지막 사본으로 계산. 파일을 다시 선택하세요"))
            raw = core.load_cached(path, cache_dir=self.user_data_dir, progress=prog)
            extra += core.track_history(raw, self.user_data_dir)
            self.avail_dates = sorted(raw)          # 달력에서 고를 수 있는 거래일
            self.dates_full = True
            if self.preset:                         # 구간 버튼은 읽은 자료 기준으로 날짜 확정
                st, en = split_range(self.avail_dates, self.preset)
                self.exec_opt.update(start_date=st or None, end_date=en or None)
            try:
                p = os.path.join(self.user_data_dir, "capital.json")
                with open(p, encoding="utf-8") as f:
                    sv = dict(json.load(f))
                sv["_dates"] = self.avail_dates
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(sv, f)
            except Exception:
                pass
            need = set(opts) | set(self.best)
            for v in self.exec_opt["slots"].values():
                need |= set(v)
            if self.auto:
                need |= set(POOL)
            if need & {"1", "2", "1+2", "B-1", "B-2", "B-3"} or not need & set(unified.BOT):
                need.add("B")
            x = self.exec_opt
            ranged = bool(x.get("start_date") or x.get("end_date"))
            runs = self._auto_chase(path, x["delay"], x["slip"], prog, start=x.get("start_date"), end=x.get("end_date"))
            x["chase_off"] = self._chase_off_names()
            swap = unified.build(path, [k for k in BEST_POOL if k in need], x["delay"], x["slip"], x["chase"],
                                 cache_dir=self.user_data_dir, progress=prog, off=x["chase_off"], runs=runs, opts=self._saved_opts(),
                                 apply=self.exec_opt_apply, used=(applied := {}), frozen=(frozen := self._load_frozen()))
            if self.exec_opt_apply:
                import analysis as trading_opt; import analysis as option_gate
                today = date.today().isoformat()
                extra.append((today, "매매옵션", "ON · 봇 주문 전략에만 적용(실제 봇은 adopted_options.json 기준)" + ("" if applied else " · 적용된 옵션 없음")))
                extra += [(today, "매매옵션", "%s: %s [%s]" % (k, option_gate.opt_label(o), s)) for k, (o, s) in sorted(applied.items())]
            extra.append((date.today().isoformat(), "봇 파일",
                          "봇 파일 유지 (구간 계산으로는 갱신하지 않음)" if ranged else self._export_bot(runs, x["delay"], x["slip"])))
            prog("계산 중...")
            res = core.run_backtest(raw, opts, override=swap, progress=prog, capital=self.caps, best=self.best, auto=self.auto, auto_pool=(POOL if self.auto else None), auto_main=self.auto_main,
                                      max_entries=live_rules.MAX_ENTRIES, **self.exec_opt)
            res["warnings"] = extra + res["warnings"] + self._extra_warnings(res)
            Clock.schedule_once(lambda dt: self._done(res))
        except Exception as e:
            traceback.print_exc()
            msg = "오류: %s" % e
            Clock.schedule_once(lambda dt: self._fail(msg))
        finally:
            if uri is not None:
                self._detach()

    def _fail(self, msg):
        self._clear()
        self.set_status(msg)
        _set_badge(self.state_badge, "오류", C_UP)
        self.run_btn.disabled = self.pick_btn.disabled = False

    def _last_result_file(self):
        return os.path.join(self.user_data_dir, "last_result.pkl")

    def _save_last_result(self):
        """마지막 계산 결과를 앱 전용 폴더에 남겨, 앱을 다시 켜도 순위가 보이게 한다."""
        import pickle
        try:
            payload = {"main": self.res, "trade": self.trade_full, "sig": self._settings_sig(),
                       "code": backup.code_stamp(HERE, RESULT_CODE)}
            with open(self._last_result_file(), "wb") as f:
                pickle.dump(payload, f)
        except Exception:
            traceback.print_exc()          # 저장 실패해도 앱 동작에는 영향 없음

    def _restore_last_result(self, *_):
        """시작 때 저장된 결과를 다시 채운다. 설정이 바뀌었으면 옛 결과는 보여 주지 않는다."""
        import pickle
        try:
            with open(self._last_result_file(), "rb") as f:
                p = pickle.load(f)
            if p.get("sig") != self._settings_sig():
                return
            if p.get("code") != backup.code_stamp(HERE, RESULT_CODE):
                self.set_status("앱이 바뀌어 이전 결과는 표시하지 않습니다. 다시 실행하세요")
                return
            if p.get("main"):
                self._done(p["main"])
            trade = p.get("trade")
            if trade:
                self.trade_full = self.trade_res = trade
                self.trade_combo, self.trade_sel = None, set()
                self._run_sig, self._kept_badges = p["sig"], None
                self._refresh_extra()
                self._range_refresh()
                self._apply_trade_range()
                self._render_trading()
                _set_badge(self.trade_badge, "분석 완료")
                self.trade_src.text = trade.get("source", "")
                self.copy_btn.disabled = False
        except FileNotFoundError:
            return
        except Exception:
            traceback.print_exc()

    def _open_trade_from_main(self, key):
        """메인 전략 수익 순위를 누르면 전체전략 상세분석으로 간다. 없으면 메인 상세분석."""
        if not self.trade_res or not hasattr(self, "shown_rows"):
            return self.open_detail(key)
        idx = next((i for i, r in enumerate(self.shown_rows) if r["key"] == "M:" + key), None)
        if idx is None:
            return self.open_detail(key)
        self.open_trading()
        self.open_trade_detail(idx)

    def _done(self, res):
        self.res = res
        self._save_last_result()
        self.run_btn.disabled = self.pick_btn.disabled = False
        self.copy_btn.disabled = False
        self.set_status("")
        if res["warnings"]:
            _set_badge(self.state_badge, "자료 확인", C_AMBER)
        else:
            _set_badge(self.state_badge, "분석 완료")
        self.warn_lb.text = "\n".join(core.warning_lines(res["warnings"]))
        self.avail_dates = sorted(set(self.avail_dates) | {res["last_date"]})
        self._show_last(res["last_date"])
        self.days_lb.text = "%d 거래일" % res["n"]
        a, b = res["period"]
        info = "데이터 %s ~ %s · 지연 %d분 · 슬리피지 %d틱 · 추격금지 %s" % (a[5:], b[5:], res["delay"], res["slip"], "적용" if res["chase"] else "미적용")
        if res.get("max_entries"):
            info += "\n하루 매수 %d회 제한 적용(D 계열은 영향 없음)" % res["max_entries"]
        sk = res["skipped"]
        if sk:
            info += "\n제외 %d일: %s%s" % (len(sk), ", ".join("%s(%s)" % (x[5:], w) for x, w in sk[-6:]),
                                           " 외" if len(sk) > 6 else "")
        # (v45) 공식 종가가 없으면 구 기준으로 계산되므로 숨기지 않고 보여 준다.
        if res.get("n_close"):
            info += "\n공식 종가 %d일 · 공식 시가 %d일 적용" % (res["n_close"], res.get("n_open", 0))
        else:
            info += "\n※ 일별종가 자료 없음 → 구 기준(격자 값, v44)으로 계산. 공식 종가 0일"
        self.data_lb.text = info
        self._range_refresh()
        self._show_chart()
        self.show_tab(self.tab)
        self._refresh_auto()

    # --- 전략 칩 · 수동 구성 · 추격금지 · 랭킹에서 추가한 전략
    def _build_chips(self):
        old = {k: c.active for k, c in self.checks.items()}
        for g in (self.grid, self.bgrid):
            g.clear_widgets()
        self.checks, self.best_chips = {}, {}
        for key in OPTIONS + list(self.extra):
            extra = key in self.extra
            chip = Chip(key, on=old.get(key, extra or key in DEFAULT_ON), title=L(key))
            self.grid.add_widget(chip)
            self.checks[key] = chip
            if extra or key in BEST_POOL:
                b = Chip(key, title=L(key))
                b.bind(state=self._combo_state)
                self.bgrid.add_widget(b)
                self.best_chips[key] = b
            if extra:
                for c in (chip, self.best_chips[key]):
                    c.shorten, c.font_size = True, sp(11)
                    c.bind(size=lambda w, sz: setattr(w, "text_size", (sz[0] - dp(8), sz[1])))
                    c.halign, c.valign = "center", "middle"
        self._pick_slot(self.slot)

    def _pick_slot(self, name):
        self.slot, self._chip_lock = name, True
        for key, c in self.best_chips.items():
            c.state = "down" if key in self.combos[name] else "normal"
        self._chip_lock = False
        for n, b in self.slot_btns.items():
            b.paint(C_BLUE if n == name else C_BTN)
            b.color = C_ON if n == name else C_TEXT

    def _combo_state(self, *_):
        if not self._chip_lock:
            self.combos[self.slot] = [k for k, c in self.best_chips.items() if c.active]

    def _extra_file(self):
        return os.path.join(self.user_data_dir, "added.json")

    def _register_extra(self):
        core.EXTRA_NAMES.clear()
        for i, (key, x) in enumerate(self.extra.items()):
            for old, new in (("손실지수0.2%", "수급손실50%"), ("메인 수급손실50%", "수급손실50%"), ("전략15(4분할)", "수급4개"), ("전략15", "수급4개"), ("전략3′", "1개외기"), ("전략7", "2개반외기"), ("전략8", "3개반증감"),
                             ("수급4개 A1", "수급4개 4지수1.0%"), ("A1 모멘텀", "4지수1.0%"), ("A2 모멘텀", "지수0.2%")):
                x["name"] = x["name"].replace(old, new)      # added.json 에 남은 옛 이름
            x["name"] = re.sub(r"개반(?!외기|3|증감|/)", "3개반증감", x["name"])
            x["name"] = re.sub(r"(?<![\d.])(개외기|개반외기|개반증감|지수1\.0%)",
                               lambda m: {"개외기": "1", "개반외기": "2", "개반증감": "3"}.get(m[0], "4") + m[0], x["name"])      # 번호 없는 옛 이름
            for old, new in (("4지수1.0%", "4.지수/1.0%"), ("1개외기", "1.개외기/수급"), ("2개반외기", "2.개반외기/수급"), ("3개반증감", "3.개반/수급"), ("수급4개", "조합4개"), ("종가외기30", "외기.30분/종가"), ("종가외기", "외기/종가"), ("종가30분", "30분/종가"), ("개반3", "개반/3구간"), ("수급손실50%", "전일손실/50%"), ("지수0.2%", "지수/0.2%")):
                x["name"] = x["name"].replace(old, new)
            if x["name"].lstrip("★") == "pcf":
                x["name"] = x["name"].replace("pcf", "개인지수")
            core.EXTRA_NAMES[key] = x["name"]
            SERIES_COL[key] = EXTRA_COLORS[i % len(EXTRA_COLORS)]

    def _load_extra(self):
        try:
            with open(self._extra_file(), encoding="utf-8") as f:
                self.extra = dict(json.load(f))
        except Exception:
            self.extra = {}
        old = [k for k in self.extra if k.startswith("X:합의:")]     # 삭제된 합의매매 항목 정리
        for k in old:
            del self.extra[k]
        for n in self.combos:
            self.combos[n] = [k for k in self.combos[n] if k not in old]
        if old:
            self._save_extra()
        else:
            self._register_extra()

    def _save_extra(self):
        self._register_extra()
        try:
            with open(self._extra_file(), "w", encoding="utf-8") as f:
                json.dump(self.extra, f, ensure_ascii=False)
        except Exception:
            traceback.print_exc()

    def _snapshot(self, key):
        """전체전략 결과의 한 전략 -> 메인화면에 넣을 100만원 기준 일손익·거래."""
        full = self.trade_full or self.trade_res
        data = full.get("all", full)
        k = core.CAPITAL / data["capital"]
        got = {d["date"]: data["recs"][d["date"]][key] for d in data["market"] if key in data["recs"].get(d["date"], {})}
        return {"pnl": {d: r.get("pnl", 0.0) * k for d, r in got.items()},
                "tr": {d: [[t[0], t[4] * k] for t in r.get("tr", [])] for d, r in got.items()},
                "turn": {d: strategy_score.turnover_of(key, [r])[0] for d, r in got.items()},
                "delay": full["delay"], "slip": full["slip"], "chase": full.get("chase", False)}

    def _refresh_extra(self):
        for key, x in list(self.extra.items()):
            new = self._snapshot(key[2:])
            if new["pnl"]:
                self.extra[key] = dict(new, name=x["name"])
        if self.extra:
            self._save_extra()

    def _extra_warnings(self, res):
        out = []
        for key, x in self.extra.items():
            if key not in res["order"]:
                continue
            miss = [d for d in res["dates"] if d not in x["pnl"]]
            if miss:
                out.append((miss[-1], "추가전략", "%s %d일 자료 없음(0원 처리). 전체전략을 다시 실행하거나 다시 추가하세요" % (x["name"], len(miss))))
            if (x["delay"], x["slip"], x["chase"]) != (res["delay"], res["slip"], res["chase"]):
                out.append((res["dates"][-1], "추가전략", "%s 는 다른 지연·슬리피지·추격금지 설정으로 계산한 값" % x["name"]))
        return out

    def in_main(self, key):
        eq = MAIN_EQ.get(key) or (key[2:] if key.startswith("M:") else None)
        eq = "A1" if eq == "B-4" else eq
        return self.checks[eq].active if eq in self.checks else "X:" + key in self.extra

    def toggle_main(self, key, name):
        if not key:
            return "%s: 추가할 수 없는 항목입니다" % name
        eq = MAIN_EQ.get(key) or (key[2:] if key.startswith("M:") else None)
        eq = "A1" if eq == "B-4" else eq
        if eq in self.checks:
            on = not self.checks[eq].active
            self.checks[eq].state = "down" if on else "normal"
            return "메인화면 %s %s · 메인에서 다시 실행하세요" % (L(eq), "선택" if on else "선택 해제")
        x = "X:" + key
        return self.toggle_extra(x, "★" + name, None if x in self.extra else self._snapshot(key))

    def toggle_extra(self, key, name, snap):
        if key in self.extra:
            name = self.extra.pop(key)["name"]
            self.checks.pop(key, None)
            for n in self.combos:
                self.combos[n] = [k for k in self.combos[n] if k != key]
            msg = "메인화면에서 %s 뺐습니다" % name
        else:
            self.extra[key] = dict(snap, name=name)
            msg = "메인화면에 %s 추가 · 메인에서 다시 실행하세요" % name
        self._save_extra()
        self._build_chips()
        return msg

    def _mode_state(self, chip, value):
        """모드 칩은 항상 하나만 켜짐(수동/수익극대화/손실최소화/균등)"""
        if getattr(self, "_mode_lock", False):
            return
        self._mode_lock = True
        try:
            if value == "down":
                for c in self.auto_chips.values():
                    if c is not chip and c.state == "down":
                        c.state = "normal"
            elif not any(c.state == "down" for c in self.auto_chips.values()):
                chip.state = "down"
        finally:
            self._mode_lock = False
        self._refresh_auto()
        sel = next((k for k, cb in self.auto_chips.items() if cb.active), "수동")
        if self.res is not None and sel != self.auto_main and not self.run_btn.disabled:
            Clock.schedule_once(self.on_run)          # 상단 '최적' 값·곡선도 새 기준으로

    def _refresh_auto(self):
        box = getattr(self, "auto_box", None)
        if box is None:
            return
        box.clear_widgets()
        res = getattr(self, "res", None)
        sel = next((k for k, cb in self.auto_chips.items() if cb.active), "수동")
        if res and sel in core.AUTO_MODES:
            ac = auto_card(res, sel)
            if ac is not None:
                box.add_widget(ac)

    def _show_detail(self):
        res = self.res
        o = res["order"]
        if getattr(self, "detail_key", None) not in o:
            self.detail_key = max(o, key=lambda k: res["summary"][k]["total"])
        grid = GridLayout(cols=4, size_hint_y=None, spacing=dp(7), height=dp(46) * ((len(o) + 3) // 4) + dp(7) * ((len(o) - 1) // 4))
        btns = {}
        for k in o:
            b = _btn(L(k), C_CARD, radius=10, font_size=sp(13), shorten=True)
            b.bind(on_release=lambda wd, key=k: pick(key))
            grid.add_widget(b)
            btns[k] = b
        box = _column(spacing=10)

        def pick(key):
            self.detail_key = key
            for kk, b in btns.items():
                on = kk == key
                b.paint(C_BLUE if on else C_CARD)
                b.color = C_ON if on else C_TEXT
            self._fill_detail(box, key)
        self.detail_body.add_widget(grid)
        self.detail_body.add_widget(box)
        pick(self.detail_key)

    def _fill_detail(self, box, s, res=None, note=None):
        main_view = res is None
        res = res or self.res
        box.clear_widgets()
        dates = res["dates"]
        col = SERIES_COL.get(s, C_TEXT)
        desc = _column(spacing=6, padding=dp(14))
        _round(desc, C_CARD, 14)
        desc.add_widget(_wrap("[color=%s][b]%s[/b][/color]\n%s" % (_hex(col), L(s), note or STRAT_DESC.get(s, "랭킹에서 추가한 전략 · 전체전략 실행 결과를 그대로 사용")),
                              12, C_MUTED, markup=True, line_height=1.25))
        if s == "최적" and res.get("best"):
            desc.add_widget(_wrap("구성: " + " & ".join(map(L, res["best"])), 12, C_MUTED))
        if main_view and s in res.get("slots", {}):
            desc.add_widget(_wrap("구성: " + " & ".join(map(L, res["slots"][s])), 12, C_MUTED))
        box.add_widget(desc)

        stats = _column(padding=dp(14), spacing=8)
        _round(stats, C_CARD, 14)
        cells = detail_stats(res, s)
        for r in range(0, len(cells), 3):
            line = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
            for t, v, c in cells[r:r + 3]:
                cell = BoxLayout(orientation="vertical")
                cell.add_widget(_text(t, 10, C_MUTED, h=18))
                cell.add_widget(_text(v, 14, c, bold=True))
                line.add_widget(cell)
            stats.add_widget(line)
        box.add_widget(stats)

        if dates:
            cum = {s: [d["cum"][s] for d in res["daily"]]}
            closes = [r["close"] for r in res["daily"]]
            cbox = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(260), padding=dp(12), spacing=dp(6))
            _round(cbox, C_CARD, 14)
            on = getattr(self, "detail_index", False)
            bar = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(6))
            bar.add_widget(_text("%s 누적 수익 곡선" % L(s), 14, C_GOLD, bold=True))
            idx_btn = _btn("지수", C_BLUE if on else C_BTN, radius=100, size_hint=(None, None),
                           size=(dp(56), dp(28)), font_size=sp(11))
            idx_btn.color = C_ON if on else C_TEXT
            bar.add_widget(_mid(idx_btn))
            cbox.add_widget(bar)
            info = _text("", 11, C_MUTED, "right", h=18)
            cbox.add_widget(info)

            def on_pick(i):
                info.text = "%s  %s" % (dates[i][5:], won(cum[s][i]))
                if self.detail_index:
                    info.text += "  지수 {:,.2f}".format(closes[i])
            self.detail_index = on
            chart = CurveChart(dates, [s], cum, on_pick, closes, on)

            def toggle(*_):
                self.detail_index = not self.detail_index
                idx_btn.paint(C_BLUE if self.detail_index else C_BTN)
                idx_btn.color = C_ON if self.detail_index else C_TEXT
                chart.set_index(self.detail_index)
                on_pick(chart.sel)
            idx_btn.bind(on_release=toggle)
            cbox.add_widget(chart)
            box.add_widget(cbox)
            on_pick(len(dates) - 1)

        for title, note, heads, rows, widths, red in detail_sections(res, s):
            box.add_widget(_text(title, 14, C_GOLD, h=28, bold=True))
            if note:
                box.add_widget(_wrap(note, 11, C_MUTED))
            from kivy.core.window import Window
            box.add_widget(make_table(heads, rows, widths, red, (), fit=Window.width - dp(32)))

        if main_view:
            from kivy.core.window import Window
            prov = set(res.get("provisional") or [])
            rows = [[d["date"][5:] + ("*" if d["date"] in prov else ""), pct(d["chg"], 2), won(d["vals"][s]), won(d["cum"][s])]
                    for d in reversed(res["daily"])]
            box.add_widget(_text("일별 손익", 14, C_GOLD, h=28, bold=True))
            box.add_widget(_wrap("최근 날짜부터" + (" · * = 잠정 자료" if prov else ""), 11, C_MUTED))
            box.add_widget(make_table(["날짜", "지수", "손익", "누적"], rows, [60, 70, 90, 90], fit=Window.width - dp(32)))

    def show_tab(self, name):
        self.tab = name
        for t, b in self.tab_btns.items():
            on = t == name
            b.paint(C_BLUE if on else C_CARD)
            b.color = C_ON if on else C_TEXT
        self.body.clear_widgets()
        self.page.table = None
        if self.res is None:
            return
        note, heads, rows, widths, red, bold = BUILDERS[name](self.res)
        lb = Label(text=note, size_hint_y=None, font_size=sp(11), color=C_MUTED, halign="left")
        lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                texture_size=lambda w, v: setattr(w, "height", v[1]))
        table = make_table(heads, rows, widths, red, bold)
        sv = self.page.table = TableView(table, size_hint_y=None, height=table.height + dp(8))
        self.body.add_widget(lb)
        self.body.add_widget(sv)

    def _trade_match(self):
        """전체전략 결과가 지금 메인 결과와 같은 파일·같은 날짜일 때만 돌려준다."""
        tr = self.trade_res
        if not tr or not tr.get("market") or not tr.get("recs"):
            return None
        if tr.get("path") not in (None, self.path):
            return None
        if self.res and [d["date"] for d in tr["market"]] != list(self.res.get("dates", [])):
            return None
        return tr

    def _in_trade(self, s):
        """전체전략 계산 결과에 있는 전략인지. 전체전략을 실행하기 전에는 모두 보인다."""
        tr = self._trade_match()
        if tr is None:
            return True
        d0 = tr["market"][0]["date"]
        recs = tr["recs"].get(d0, {})
        return ("M:" + s) in recs or s in recs

    def _rank_stats(self, s):
        """전략 수익 순위 값. 전체전략 결과에 같은 전략이 있으면 그 값으로 계산해 두 화면의 숫자를 맞춘다."""
        tr = self._trade_match()
        if tr:
            common = tr["market"]
            for key in ("M:" + s, s):
                vals = [tr["recs"].get(d["date"], {}).get(key, {}).get("pnl") for d in common]
                if common and all(v is not None for v in vals):
                    m = core.summarize(vals)
                    m["ret"] = m["total"] / tr["capital"] * 100
                    return m, core.split_stats(None, vals, [d["up"] for d in common])
        return self.res["summary"][s], self.res["splits"][s]

    def _show_chart(self):
        res = self.res
        o, dates = res["order"], res["dates"]
        self.top.clear_widgets()
        if not dates:
            return
        cum = {s: [d["cum"][s] for d in res["daily"]] for s in o}
        shown = [k for k in o if k in self.opts] or o
        main = "최적" if "최적" in shown else shown[0]
        sm = res["summary"][main]
        best = res.get("best") or []
        label = ("최적 · " + " & ".join(map(L, best))) if main == "최적" and best else L(main)
        hero = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(176), padding=dp(16), spacing=dp(10))
        _round(hero, C_CARD, 12)
        hero.add_widget(_text(label + " 성과", 13, C_GOLD, bold=True, h=20, shorten=True))
        r1 = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        amount = _text(won(sm["total"]) + " 원", 32, C_UP if sm["total"] >= 0 else C_DN, bold=True)
        # 금액이 길면 줄바꿈되어 잘리므로 칸 너비에 맞춰 글자 크기를 줄인다
        amount.bind(width=lambda w, v: setattr(w, "font_size", _fit_size(w.text, v, sp(32), True)))
        r1.add_widget(amount)
        rate = _text(pct(sm["ret"]), 18, C_UP if sm["ret"] >= 0 else C_DN, "center", bold=True,
                     size_hint=(None, None))
        rate.size = (dp(92), dp(40))
        _round(rate, C_BTN, 20)
        r1.add_widget(_mid(rate))
        hero.add_widget(r1)
        st = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        for t, v, c in (("MDD", won(sm["mdd"]), C_DN), ("최악의 하루", won(sm["worst"]), C_DN),
                        ("최고의 하루", won(sm["best"]), C_UP), ("승률", "%.0f%%" % sm["win"], C_TEXT)):
            cell = BoxLayout(orientation="vertical")
            cell.add_widget(_text(t, 10, C_MUTED, "center", h=18))
            cell.add_widget(_text(v, 14, c, "center", bold=True))
            st.add_widget(cell)
        hero.add_widget(st)
        cau = _wrap("과거 %d거래일 표본입니다. 조합을 같은 표본에서 골랐다면 값은 상한으로 보세요." % res["n"],
                    11, C_AMBER, line_height=1.25)

        box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(300), padding=dp(12), spacing=dp(6))
        _round(box, C_CARD, 14)
        bar = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(6))
        bar.add_widget(_text("누적 수익 곡선", 15, C_GOLD, bold=True))
        badge = _badge("", 72)
        c = cum[main]
        d = c[-1] - c[-6] if len(c) > 5 else c[-1]      # 최근 5거래일 변화
        _set_badge(badge, *(("상승 추세", C_GREEN) if d > 0 else ("하락 추세", C_DN) if d < 0 else ("보합", C_MUTED)))
        info = _text("", 11, C_MUTED, "right", h=18)
        closes = [r["close"] for r in res["daily"]]

        def pick(i):
            info.text = "%s  %s %s" % (dates[i][5:], L(main), won(cum[main][i]))
            if self.show_index:
                info.text += "  지수 {:,.2f}".format(closes[i])

        def legend_text():
            items = [(SERIES_COL.get(k, (1, 1, 1, 1)), L(k)) for k in shown]
            if self.show_index:
                items.append((C_IDX, "지수(우)"))
            return "   ".join("[color=%s]━[/color] %s" % (_hex(col), name) for col, name in items)

        legend = _wrap(legend_text(), 12, C_MUTED, markup=True)
        chart = CurveChart(dates, shown, cum, pick, closes, self.show_index)
        idx_btn = _btn("지수", C_BLUE if self.show_index else C_BTN, radius=100, size_hint=(None, None),
                       size=(dp(56), dp(28)), font_size=sp(11))

        def toggle(*_):
            self.show_index = not self.show_index
            idx_btn.paint(C_BLUE if self.show_index else C_BTN)
            idx_btn.color = C_ON if self.show_index else C_TEXT
            chart.set_index(self.show_index)
            legend.text = legend_text()
            pick(chart.sel)

        idx_btn.color = C_ON if self.show_index else C_TEXT
        idx_btn.bind(on_release=toggle)
        bar.add_widget(_mid(idx_btn))
        bar.add_widget(badge)
        box.add_widget(bar)
        box.add_widget(info)
        box.add_widget(chart)
        box.add_widget(legend)
        self.top.add_widget(hero)
        self.top.add_widget(box)
        SUB = {"B": "4전략 합산", "B-1": "1.개외기/수급 수급 추종", "B-2": "2.개반외기/수급 수급 30분 변화", "B-3": "3.개반/수급 개인 반대·손절", "B-4": "4.지수/1.0%", "1": "조합4개 + 지수/0.2% 전환", "2": "추격금지", "1+2": "추격금지 + 지수/0.2% 전환", "A1": "09:30·30분·1.0%", "A2": "09:30·3분·0.2%",
               "D": "종가→익일 시가", "D2": "단독신호 절반 매수", "D2x1": "종가D2 단독신호 1배", "규칙1": "종가D 외기 단독", "규칙2": "종가D 30분 단독", "pce": "개인수급 반대 3창", "최적": " & ".join(map(L, best)) or "균등 평균"}
        SUB.update({n: " & ".join(map(L, v)) for n, v in res.get("slots", {}).items()})
        self.top.add_widget(_text("전략 수익 순위", 15, C_GOLD, h=26, bold=True))
        shown = [k for k in shown if self._in_trade(k)] or shown
        stats = {k: self._rank_stats(k) for k in shown}
        for i, s in enumerate(sorted(shown, key=lambda k: -stats[k][0]["total"]), 1):
            m_, sp_ = stats[s]
            row = TapRow(size_hint_y=None, height=dp(74), padding=[dp(12), dp(7)], spacing=dp(8))
            _round(row, C_CARD, 10)
            row.bind(on_release=lambda _w, key=s: self._open_trade_from_main(key))
            row.add_widget(_text(str(i), 15, C_TEAL, bold=True, size_hint_x=None, width=dp(22)))
            mid = BoxLayout(orientation="vertical")
            mid.add_widget(_text(L(s), 15, C_TEXT, bold=True, shorten=True))
            mid.add_widget(_text(SUB.get(s, "랭킹에서 추가"), 10, C_MUTED, shorten=True))
            mid.add_widget(_text("상승일 %s  하락일 %s" % (won(sp_["상승"]["sum"]), won(sp_["하락"]["sum"])), 10, C_MUTED, shorten=True))
            row.add_widget(mid)
            rt = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(108))
            rt.add_widget(_text(won(m_["total"]), 15, C_UP if m_["total"] >= 0 else C_DN, "right", bold=True))
            rt.add_widget(_text(pct(m_["ret"]), 11, C_UP if m_["ret"] >= 0 else C_DN, "right"))
            rt.add_widget(_text("MDD " + won(m_["mdd"]), 11, C_DN, "right"))
            row.add_widget(rt)
            self.top.add_widget(row)
        self.top.add_widget(cau)
        pick(len(dates) - 1)

    def _notice(self, text):
        """저장 결과를 어느 화면에서든 보이게 알린다."""
        from kivy.uix.popup import Popup
        if self.sm.current == "trading":
            self.trade_msg.text = text
        else:
            self.set_status(text)
        Popup(title="알림", content=_wrap(text, 13, (1, 1, 1, 1)), size_hint=(0.9, 0.35)).open()

    def save_excel(self, *_):
        """빠른 저장과 전체 저장 중 하나를 고른다."""
        from kivy.uix.popup import Popup
        box = _column(spacing=8, padding=dp(8))
        pop = Popup(title="엑셀 저장", title_font=FONT, content=box, size_hint=(0.9, None), height=dp(210))
        for label, quick in (("빠른 저장 (매일용)", True), ("전체 저장 (상세·검토·필터 포함)", False)):
            b = _btn(label, C_BTN, radius=10, font_size=sp(13), size_hint_y=None, height=dp(46))
            b.bind(on_release=lambda w, q=quick: (pop.dismiss(), self.copy_result(quick=q)))
            box.add_widget(b)
        pop.open()

    def copy_result(self, *_, quick=False):
        """옵션 모두 ON / 모두 OFF 를 전체 전략으로 새로 계산해 엑셀 하나로 저장한다."""
        if self.run_btn.disabled or self.trade_run.disabled:
            self._notice("계산이 끝난 뒤 저장하세요")
            return
        if not os.path.exists(self.path):
            self._notice("파일이 없습니다. 메인화면에서 파일을 선택하세요")
            return
        if not (self._commit_range(0) and self._commit_range(1)):
            self._notice("분석 구간 날짜를 확인하세요")
            return
        delay, slip = self._delay_slip()
        cfg = dict(path=self.path, paths=self._trade_paths(), delay=delay, slip=slip, preset=self.preset,
                   range=dict(self.range_val), amount=self.trade_amount, extra=dict(self.extra),
                   combos={n: list(v) for n, v in self.combos.items()},
                   sel=next((k for k, c in self.auto_chips.items() if c.active), "수동"),
                   screen=None if self._is_stale() else self.trade_res, chase=self.chase, saved=self._saved_opts(), opt_apply=self.opt_chip.active, chase_off=self._chase_off_names(),
                   quick=quick)
        from kivy.uix.popup import Popup
        label = _wrap("준비 중", 13, (1, 1, 1, 1))
        popup = Popup(title="엑셀 저장 자료 계산 중 (처음에는 오래 걸립니다)", content=label,
                      size_hint=(0.9, 0.35), auto_dismiss=False)
        popup.open()
        say = lambda m: Clock.schedule_once(lambda dt: setattr(label, "text", m))
        buttons = (self.run_btn, self.trade_run, self.copy_btn)
        for b in buttons:
            b.disabled = True

        def finish(temp, note, err, kept):
            popup.dismiss()
            for b in buttons:
                b.disabled = False
            if err:
                self._notice("저장 실패: %s" % err)
                return
            if kept:
                target = self._put_backup(kept)
                note += "\n저장분 백업: %s" % os.path.basename(target) if target else "\n※ 저장분 백업은 못 했습니다"
            name = EXPORT_NAME + ("_빠른" if quick else "") + ("_일부실패" if "※ 일부 실패" in note else "")
            self._export = (temp, name + ".xlsx", note)          # 실패가 있으면 이전 정상 파일을 덮지 않는다
            try:
                self._save_to_folder()
            except Exception as e:
                traceback.print_exc()
                self._notice("저장 실패: %s: %s" % (type(e).__name__, e))

        def work():
            temp, note, err, kept = os.path.join(self.user_data_dir, "export.xlsx"), "", None, None
            try:
                parts, fails = self._export_parts(cfg, say)
                say("엑셀 파일 만드는 중")
                write_xlsx(temp, parts)
                if fails:
                    note = "\n※ 일부 실패: %s" % ", ".join(fails)
                say("저장분 백업 만드는 중")
                try:
                    kept = os.path.join(self.user_data_dir, "backup.zip")
                    if not backup.make(self.user_data_dir, kept):
                        kept = None
                except Exception:               # 백업 실패가 엑셀 저장을 막지 않게
                    traceback.print_exc()
                    kept, note = None, note + "\n※ 저장분 백업은 못 했습니다"
            except BaseException as e:
                traceback.print_exc()
                err = "%s: %s" % (type(e).__name__, e)
            Clock.schedule_once(lambda dt: finish(temp, note, err, kept))

        keep_awake.Thread(target=work, daemon=True).start()

    def _export_parts(self, cfg, say):
        """[(시트 머리글, [(제목, 글)])], 실패 목록. 화면의 결과는 바꾸지 않는다."""
        amount, combos, sel = cfg["amount"], cfg["combos"], cfg["sel"]
        raw = core.load_cached(cfg["path"], cache_dir=self.user_data_dir, progress=say)
        self.avail_dates = sorted(raw)          # 달력에서 고를 수 있는 전체 거래일

        def dates_of(dates):
            if cfg["preset"]:
                return split_range(dates, cfg["preset"])
            return cfg["range"]["start"], cfg["range"]["end"]

        start, end = dates_of(sorted(raw))
        slots = [n for n in core.SLOTS if combos[n]]
        opts = list(dict.fromkeys(BEST_POOL + ["A1"] + slots + list(cfg["extra"]) + ["최적"]))
        caps = {k: amount for k in core.STRATS + list(cfg["extra"])}
        main, trade, fails, groups, parts_of, full_of = {}, {}, [], [], {}, {}
        applied_of, used_path = {}, None
        for tag, on in (("ON", True), ("OFF", False)):
            step = lambda m: say("추격금지 %s (%s/2)\n%s" % (tag, "1" if on else "2", m))
            parts = []
            try:
                step("메인화면 전략 계산 중")
                kw = dict(progress=step, capital=caps, max_entries=live_rules.MAX_ENTRIES, delay=cfg["delay"],
                          slip=cfg["slip"], start_date=start or None, end_date=end or None, chase=on,
                          slots={n: combos[n] for n in core.SLOTS}, extra=cfg["extra"])
                kw["override"] = unified.build(cfg["path"], BEST_POOL, cfg["delay"], cfg["slip"], on,
                                               cache_dir=self.user_data_dir, progress=step, opts=cfg["saved"],
                                               apply=cfg["opt_apply"], used=applied_of.setdefault(tag, {}),
                                               frozen=self._load_frozen())
                auto = dict(auto="전체", auto_pool=POOL, auto_main=sel)
                if sel == "수동" and combos["최적"]:       # 최적 곡선은 직접 고른 구성, 순위표는 자동 탐색
                    res = core.run_backtest(raw, opts, best=combos["최적"], **kw)
                    res["auto_all"] = core.run_backtest(raw, opts, **auto, **kw).get("auto_all")
                else:
                    res = core.run_backtest(raw, opts, **auto, **kw)
                main[tag] = res
                parts.append(("메인", core.report(res) + "\n" + main_export(res)))
            except Exception as e:
                traceback.print_exc()
                fails.append("%s 메인" % tag)
                parts.append(("메인", "메인 계산 실패: %s: %s" % (type(e).__name__, e)))
            full, err, used = self._compute_trading(cfg["paths"], cfg["path"], cfg["delay"], cfg["slip"], on, step,
                                                    start=start, end=end)
            used_path = used_path or used
            if full:
                try:
                    part = slice_trading(full, start, end)      # full 은 이미 구간만 계산한 것(다시 나누지 않는다)
                    if not part:
                        raise ValueError("선택한 구간에 전체전략 자료가 없습니다")
                    data = part.get("all", part)
                    trade[tag] = data
                    parts_of[tag] = part
                    full_of[tag] = full
                    shown, view = part, data
                    if cfg["opt_apply"]:          # 시트에만 적용. 옵션 비교 자료(parts_of)는 원본 유지
                        picks = unified.opts_for(full, cfg["saved"], self._load_frozen())
                        shown = unified.apply_opts(part, picks)
                        shown.update(rank_combos(shown))
                        view = shown
                        if data is not part:
                            view = unified.apply_opts(data, picks)
                            view.update(rank_combos(view))
                    step("전체전략 보고서 만드는 중")
                    parts.append(("전체전략", trade_report(shown, view, amount)))
                    try:
                        import ranking as trading_rank
                        parts.append(("전략점검", trading_rank.review(view, HIDDEN_KEYS, amount)))
                    except Exception as e:
                        traceback.print_exc()
                        fails.append("%s 전략점검" % tag)
                    step("전략별 거래 내역 만드는 중")
                    parts.append(("상세자료", detail_report(view, amount)))
                    if full.get("main_error"):
                        fails.append("%s 전체전략 내 메인 비교" % tag)
                except Exception as e:
                    traceback.print_exc()
                    err = "%s: %s" % (type(e).__name__, e)
            if err:
                fails.append("%s 전체전략" % tag)
                parts.append(("전체전략", "전체전략 실패: %s" % err))
            groups.append(("추격" + tag + "_", parts))
        if not main and not trade:
            raise ValueError("계산된 결과가 없습니다: %s" % ", ".join(fails))
        if parts_of and not cfg.get("quick"):
            say("전 전략·랭킹 그룹 상세분석 (옵션 ON/OFF) 만드는 중")
            try:
                import reports as detail_export
                groups.append(("상세_", detail_export.excel_parts(parts_of, amount)))
            except Exception:
                traceback.print_exc()
                fails.append("옵션별 상세분석")
            say("옵션 판정·점검 레포트·랭킹 전략 만드는 중")
            try:
                import reports as export_extra
                extra, more = export_extra.parts(parts_of, amount, cache_dir=self.user_data_dir, full=full_of)
                groups.append(("검토_", extra))
                fails += more
            except Exception:
                traceback.print_exc()
                fails.append("검토 자료")
        try:                                    # 필터 ON/OFF 비교(화면 버튼과 무관)
            if not cfg.get("quick"):
                groups.append(("필터_", self._filter_compare_sheets(cfg, used_path or cfg["path"], dates_of, say)))
        except Exception:
            traceback.print_exc()
            fails.append("필터 비교")
        if cfg["screen"]:                       # 화면에 보이는 결과(전략별 추격금지 설정 반영)
            say("현재 화면 결과 정리 중")
            try:
                import ranking as trading_rank
                data = cfg["screen"].get("all", cfg["screen"])
                groups.append(("현재_", [("전체전략", trade_report(cfg["screen"], data, amount)),
                                         ("전략점검", trading_rank.review(data, HIDDEN_KEYS, amount)),
                                         ("상세자료", detail_report(data, amount))]))
            except Exception:
                traceback.print_exc()
                fails.append("현재 화면 결과")
        info = ["=== 저장 조건 ===", "시트의 ON/OFF = 추격금지",
                "매매옵션(메인 시트)\t%s" % ("ON" if cfg["opt_apply"] else "OFF"),
                "자료\t%s" % os.path.basename(cfg["path"]), "구간\t%s ~ %s" % (start or "처음", end or "끝"),
                "투자금\t%d" % amount, "지연(분)\t%d" % cfg["delay"], "슬리피지(틱)\t%d" % cfg["slip"]]
        info += ["%s 구성\t%s" % (n, ", ".join(map(L, v)) or "없음") for n, v in combos.items()]
        if cfg["extra"]:
            info.append("랭킹에서 추가한 전략은 저장 당시 값이라 ON/OFF 가 같습니다")
        info.append("진입 필터(다른 시트에 적용)\t" + (", ".join(label for label, on in (
            ("채널 방향", core.FILTER_CH), ("방향 일치", core.FILTER_DIR), ("개인·지수 동행", core.FILTER_FLOW_SAME),
            ("합의 시 지수 역행", core.FILTER_CONS_IDX), ("다수결 65%", core.FILTER_VOTE),
            ("볼린저 방향", core.FILTER_BB)) if on) or "없음"))
        import analysis as gate
        for k, v in sorted(gate.BY_KEY.items()):
            info.append("전략별 진입 필터 %s\t%s" % (k, ", ".join(n for n, on in zip(
                ("개인·지수 동행", "합의 시 지수 역행", "채널 방향", "방향 일치", "다수결 65%", "볼린저 방향"), v) if on) or "모두 해제"))
        info.append("필터_ 시트\t필터별 ON/OFF 비교 · 추격금지 %s 일괄 · 매매옵션 미적용 · 전략별 필터 미적용 · 합의 지수 역행 필터는 화면 설정" % ("ON" if cfg["chase"] else "OFF"))
        import analysis as option_gate
        info.append("추격금지 해제 전략\t%s" % (", ".join(sorted(cfg["chase_off"])) or "없음"))
        info += ["적용(추격%s) %s\t%s [%s]" % (t, k, option_gate.opt_label(o), s)
                 for t, got in applied_of.items() for k, (o, s) in sorted(got.items())]
        info += ["직접 저장한 옵션 %s\t%s" % (k, option_gate.opt_label(v)) for k, v in cfg["saved"].items()]
        info += ["실패\t%s" % (", ".join(fails) or "없음")]
        head = [("조건", "\n".join(info)), ("비교", compare_report(main, trade, amount))]
        return [("", head)] + groups, fails

    def _filter_compare_sheets(self, cfg, path, dates_of, say):
        """필터 조합별로 전체전략을 재현해 비교 시트를 만든다. 필터 설정은 끝나면 되돌린다."""
        import analysis as unified
        import reports
        names = ("CH", "DIR", "FLOW_SAME", "VOTE", "BB")
        keep = [getattr(core, "FILTER_" + n) for n in names]
        runs = {}
        # 전략별 필터가 비교 조합을 덮어쓰지 않게 unified.run_all 대신 trading_bridge.run_all 로 재현한다
        with unified.LOCK:
            try:
                for i, (label, on) in enumerate(reports.FILTER_CASES):
                    for n in names:
                        setattr(core, "FILTER_" + n, n in on)
                    step = lambda m: say("필터 비교 %s (%d/%d)\n%s" % (label, i + 1, len(reports.FILTER_CASES), m))
                    run = unified.trading_bridge.run_all(path, progress=step, delay=cfg["delay"], slip=cfg["slip"],
                                                         cache_dir=self.user_data_dir, chase=cfg["chase"])
                    # 6개 조합을 함께 들고 있으므로 비교 시트에 쓰는 값만 남긴다(거래 내역·분 가격은 버림)
                    runs[label] = {"rows": run["rows"], "capital": run["capital"],
                                   "market": [{"date": d["date"]} for d in run["market"]],
                                   "recs": {d: {k: {f: r.get(f, 0) for f in ("pnl", "trades", "wins")}
                                                for k, r in recs.items()} for d, recs in run["recs"].items()}}
                    del run
            finally:
                for n, v in zip(names, keep):
                    setattr(core, "FILTER_" + n, v)
        market = [d["date"] for d in runs[reports.FILTER_CASES[0][0]]["market"]]
        return reports.filter_sheets(runs, cfg["amount"], *dates_of(market))

    def _ask_save(self, name):
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("application/vnd.openxmlformats-officedocument.wordprocessingml.document" if name.endswith(".docx") else "application/zip" if name.endswith(".zip") else "text/html" if name.endswith(".html") else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            intent.putExtra(Intent.EXTRA_TITLE, name)
            self._java()                                  # 결과를 받기 전에 자바 클래스를 준비
            activity.bind(on_activity_result=self._on_save)
            autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent, 4243)
            return True
        except Exception:
            traceback.print_exc()
            return False

    def _on_save(self, request, result, intent):
        if request != 4243:
            return
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_save)
        except Exception:
            pass
        uri = intent.getData() if result == -1 and intent is not None else None
        Clock.schedule_once(lambda dt: self._write_to(uri))

    def _write_to(self, uri):
        temp, name, note = self._export
        if uri is None:
            self._notice("저장을 취소했습니다")
            return
        try:
            stream = self._java()["Activity"].mActivity.getContentResolver().openOutputStream(uri, "wt")
            try:
                with open(temp, "rb") as f:
                    stream.write(f.read())
                stream.flush()
            finally:
                stream.close()
            self._notice("파일을 저장했습니다: %s%s" % (name, note))
        except Exception as e:
            traceback.print_exc()
            self._notice("저장 실패: %s: %s" % (type(e).__name__, e))

    # --- 저장분 백업·불러오기 (앱 삭제·앱 데이터 삭제 대비)
    def _backup_folders(self):
        folders = [DOWNLOAD_DIR]
        if platform != "android":
            folders += [os.path.expanduser("~/Downloads"), HERE]
        return [f for f in folders if os.path.isdir(f)]

    def _put_backup(self, temp):
        """다운로드 폴더에 복사하고 경로를 반환(실패하면 None). 재설치 전에 만든 파일은 덮어쓸 수 없어,
        그때는 이 설치에서 계속 쓸 다른 이름을 하나 정한다."""
        import shutil
        memo = os.path.join(self.user_data_dir, "backup_name.txt")
        try:
            with open(memo, encoding="utf-8") as f:
                spare = os.path.basename(f.read().strip())
        except OSError:
            spare = ""
        spare = spare or "%s_%s.zip" % (backup.NAME, datetime.now().strftime("%Y%m%d_%H%M%S"))
        for folder in self._backup_folders():
            for name in (backup.NAME + ".zip", spare):
                target = os.path.join(folder, name)
                try:
                    if os.path.isfile(target) and backup.smaller(temp, target):
                        prev = os.path.join(folder, backup.NAME + "_이전.zip")
                        if not backup.smaller(target, prev):        # 이미 더 큰 이전본이 있으면 둔다
                            try:
                                shutil.copyfile(target, prev)
                            except OSError:                          # 못 남기면 덮지 않고 다른 이름으로
                                if name != spare:
                                    continue
                    shutil.copyfile(temp, target)
                except OSError:
                    traceback.print_exc()
                    continue
                if name == spare:
                    try:
                        with open(memo, "w", encoding="utf-8") as f:
                            f.write(spare)
                    except OSError:
                        pass
                return target
        return None

    def _busy(self):
        return self.run_btn.disabled or self.trade_run.disabled

    def _hold(self, on):
        for b in (self.run_btn, self.trade_run, self.copy_btn):
            b.disabled = on

    def pick_backup(self, *_):
        if self._busy():
            self._notice("계산이 끝난 뒤 불러오세요")
            return
        if platform != "android":
            self._browse_backup()
            return
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("*/*")
            self._java()                                  # 결과를 받기 전에 자바 클래스를 준비
            activity.bind(on_activity_result=self._on_backup_pick)
            self._picking = True
            autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent, 4244)
        except Exception as e:
            traceback.print_exc()
            self._picking = False
            self._notice("파일 선택창을 열지 못했습니다: %s" % e)

    def _browse_backup(self):
        from kivy.uix.popup import Popup
        from kivy.uix.filechooser import FileChooserListView
        start = (self._backup_folders() or [HERE])[0]
        fc = FileChooserListView(path=start, filters=["*.zip"])
        box = BoxLayout(orientation="vertical", spacing=dp(8))
        box.add_widget(fc)
        pop = Popup(title="저장분 백업 파일 선택", content=box, size_hint=(.96, .9))

        def choose(*_):
            if fc.selection:
                pop.dismiss()
                self._restore_backup(fc.selection[0])
        b = _btn("선택", C_BLUE, size_hint_y=None, height=dp(48))
        b.bind(on_release=choose)
        box.add_widget(b)
        pop.open()

    def _on_backup_pick(self, request, result, intent):
        if request != 4244:
            return
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_backup_pick)
        except Exception:
            pass
        uri = intent.getData() if result == -1 and intent is not None else None
        Clock.schedule_once(lambda dt: self._restore_backup(uri))

    def _restore_backup(self, source):
        """source = 파일 경로(PC) 또는 안드로이드 URI."""
        self._picking = False
        if source is None or self._busy():
            return
        self._hold(True)
        self.set_status("저장분 불러오는 중...")

        def work():
            temp, got, err = os.path.join(self.user_data_dir, "restore.zip"), None, None
            try:
                if not isinstance(source, str):
                    jv = self._java()
                    resolver = jv["Activity"].mActivity.getContentResolver()
                    stream = resolver.openInputStream(source)
                    try:
                        try:                                          # Android 10+
                            out = jv["Out"](temp)
                            try:
                                jv["FileUtils"].copy(stream, out)
                            finally:
                                out.close()
                        except Exception:                             # 대체: java.nio.file.Files
                            stream.close()
                            stream = resolver.openInputStream(source)
                            jv["Files"].copy(stream, jv["Paths"].get(temp), jv["Opt"].REPLACE_EXISTING)
                    finally:
                        stream.close()
                got = backup.restore(self.user_data_dir, temp if not isinstance(source, str) else source, HERE)
            except Exception as e:
                traceback.print_exc()
                err = "%s" % e
            finally:
                if os.path.exists(temp):
                    os.remove(temp)
                if not isinstance(source, str):
                    self._detach()
            Clock.schedule_once(lambda dt: self._restored(got, err))
        threading.Thread(target=work, daemon=True).start()

    def _restored(self, got, err):
        from kivy.uix.popup import Popup
        self.set_status("")
        if err:
            self._hold(False)
            self._notice("불러오기 실패: %s" % err)
            return
        usable, stale, settings = got
        text = "저장분 %d일치, 설정 %d개를 불러왔습니다." % (usable, settings)
        if stale:
            text += "\n예전 앱 코드로 만든 기록은 쓰지 않고 다시 계산합니다."
        # 켜져 있는 화면의 옛 설정이 불러온 설정을 덮어쓰지 않도록 여기서 종료한다
        text += "\n앱을 종료한 뒤 다시 켜고 자료 파일을 선택하세요."
        box = BoxLayout(orientation="vertical", spacing=dp(8))
        box.add_widget(_wrap(text, 13, (1, 1, 1, 1)))
        b = _btn("앱 종료", C_BLUE, size_hint_y=None, height=dp(48))
        b.bind(on_release=lambda *_: self.stop())
        box.add_widget(b)
        Popup(title="불러오기 완료", content=box, size_hint=(0.9, 0.45), auto_dismiss=False).open()

    # --- 국면 판정용 일봉 CSV 불러오기 (전략 탐색·검증 리포트)
    def pick_daily(self, *_):
        if platform != "android":
            self._browse_daily()
            return
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("*/*")
            self._java()                                  # 결과를 받기 전에 자바 클래스를 준비
            activity.bind(on_activity_result=self._on_daily_pick)
            self._picking = True
            autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent, 4246)
        except Exception as e:
            traceback.print_exc()
            self._picking = False
            self._notice("파일 선택창을 열지 못했습니다: %s" % e)

    def _browse_daily(self):
        from kivy.uix.popup import Popup
        from kivy.uix.filechooser import FileChooserListView
        fc = FileChooserListView(path=HERE, filters=["*.csv"])
        box = BoxLayout(orientation="vertical", spacing=dp(8))
        box.add_widget(fc)
        pop = Popup(title="일봉 CSV 선택", content=box, size_hint=(.96, .9))

        def choose(*_):
            if fc.selection:
                pop.dismiss()
                self._load_daily(fc.selection[0])
        b = _btn("선택", C_BLUE, size_hint_y=None, height=dp(48))
        b.bind(on_release=choose)
        box.add_widget(b)
        pop.open()

    def _on_daily_pick(self, request, result, intent):
        if request != 4246:
            return
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_daily_pick)
        except Exception:
            pass
        uri = intent.getData() if result == -1 and intent is not None else None
        Clock.schedule_once(lambda dt: self._load_daily(uri))

    def _load_daily(self, source):
        """source = 파일 경로(PC) 또는 안드로이드 URI."""
        self._picking = False
        if source is None:
            return
        temp = os.path.join(self.user_data_dir, "daily_pick.csv")
        try:
            import guide_report
            if not isinstance(source, str):
                jv = self._java()
                resolver = jv["Activity"].mActivity.getContentResolver()
                stream = resolver.openInputStream(source)
                try:
                    try:                                          # Android 10+
                        out = jv["Out"](temp)
                        try:
                            jv["FileUtils"].copy(stream, out)
                        finally:
                            out.close()
                    except Exception:                             # 대체: java.nio.file.Files
                        stream.close()
                        stream = resolver.openInputStream(source)
                        jv["Files"].copy(stream, jv["Paths"].get(temp), jv["Opt"].REPLACE_EXISTING)
                finally:
                    stream.close()
            got = guide_report.save_daily(self.user_data_dir, temp if not isinstance(source, str) else source)
            self._notice("일봉 %d일(%s ~ %s)을 불러왔습니다." % got)
        except Exception as e:
            traceback.print_exc()
            self._notice("일봉 불러오기 실패: %s" % e)
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    # --- 분석 엑셀 불러오기 (저장해 둔 결과를 화면에서 보기. 계산 저장분은 바꾸지 않는다)
    def pick_report(self, *_):
        if platform != "android":
            self._browse_report()
            return
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
            intent.addCategory(Intent.CATEGORY_OPENABLE)
            intent.setType("*/*")
            self._java()                                  # 결과를 받기 전에 자바 클래스를 준비
            activity.bind(on_activity_result=self._on_report_pick)
            self._picking = True
            autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent, 4245)
        except Exception as e:
            traceback.print_exc()
            self._picking = False
            self._notice("파일 선택창을 열지 못했습니다: %s" % e)

    def _browse_report(self):
        from kivy.uix.popup import Popup
        from kivy.uix.filechooser import FileChooserListView
        start = (self._backup_folders() or [HERE])[0]
        fc = FileChooserListView(path=start, filters=["*.xlsx", "*.xlsm"])
        box = BoxLayout(orientation="vertical", spacing=dp(8))
        box.add_widget(fc)
        pop = Popup(title="분석 엑셀 파일 선택", content=box, size_hint=(.96, .9))

        def choose(*_):
            if fc.selection:
                pop.dismiss()
                self._load_report(fc.selection[0])
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        for text, bg, fn in (("취소", C_CARD, lambda *_: pop.dismiss()), ("선택", C_BLUE, choose)):
            b = _btn(text, bg)
            b.bind(on_release=fn)
            row.add_widget(b)
        box.add_widget(row)
        pop.open()

    def _on_report_pick(self, request, result, intent):
        if request != 4245:
            return
        try:
            from android import activity
            activity.unbind(on_activity_result=self._on_report_pick)
        except Exception:
            pass
        uri = intent.getData() if result == -1 and intent is not None else None
        Clock.schedule_once(lambda dt: self._load_report(uri))

    def _load_report(self, source):
        """source = 파일 경로(PC) 또는 안드로이드 URI."""
        self._picking = False
        if source is None or self.view_btn.disabled:
            return
        self.view_btn.disabled = True            # 읽는 동안 다시 고르면 임시 파일이 겹친다
        self.set_status("분석 엑셀 읽는 중...")

        def work():
            temp, sheets, err = os.path.join(self.user_data_dir, "view.xlsx"), None, None
            try:
                if not isinstance(source, str):
                    jv = self._java()
                    resolver = jv["Activity"].mActivity.getContentResolver()
                    stream = resolver.openInputStream(source)
                    try:
                        try:                                          # Android 10+
                            out = jv["Out"](temp)
                            try:
                                jv["FileUtils"].copy(stream, out)
                            finally:
                                out.close()
                        except Exception:                             # 대체: java.nio.file.Files
                            stream.close()
                            stream = resolver.openInputStream(source)
                            jv["Files"].copy(stream, jv["Paths"].get(temp), jv["Opt"].REPLACE_EXISTING)
                    finally:
                        stream.close()
                sheets = read_report(source if isinstance(source, str) else temp)
            except Exception as e:
                traceback.print_exc()
                err = "%s" % e
            finally:
                if os.path.exists(temp):
                    os.remove(temp)
                if not isinstance(source, str):
                    self._detach()
            Clock.schedule_once(lambda dt: self._show_report(sheets, err))
        threading.Thread(target=work, daemon=True).start()

    def _show_report(self, sheets, err):
        from kivy.uix.popup import Popup
        from kivy.uix.spinner import Spinner
        self.view_btn.disabled = False
        self.set_status("")
        if err or not sheets:
            self._notice("불러오기 실패: %s" % (err or "내용이 없습니다"))
            return
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(4))
        names = list(sheets)
        pick = Spinner(text=names[0], values=names, size_hint_y=None, height=dp(44),
                       background_normal="", background_color=C_BTN, color=C_TEXT, font_size=sp(13))
        box.add_widget(pick)
        view = ScrollView(do_scroll_x=True, do_scroll_y=True, bar_width=dp(3),
                          scroll_type=["content", "bars"])
        box.add_widget(view)
        nav = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        prev_b, next_b, close_b = _btn("이전", C_BTN), _btn("다음", C_BTN), _btn("닫기", C_BLUE)
        page_lb = _text("", 12, C_MUTED, "center")
        for w in (prev_b, page_lb, next_b, close_b):
            nav.add_widget(w)
        box.add_widget(nav)
        popup = Popup(title="분석 엑셀", content=box, size_hint=(1, 1), auto_dismiss=False)
        page = [0]

        def draw(*_):
            rows = sheets[pick.text]
            pages = max(1, (len(rows) + REPORT_PAGE - 1) // REPORT_PAGE)
            page[0] = min(max(page[0], 0), pages - 1)
            page_lb.text = "%d / %d" % (page[0] + 1, pages)
            view.clear_widgets()
            view.add_widget(report_table(rows[page[0] * REPORT_PAGE:(page[0] + 1) * REPORT_PAGE],
                                         max(dp(200), view.width)))
            view.scroll_x, view.scroll_y = 0, 1

        def move(step):
            page[0] += step
            draw()

        def change(*_):
            page[0] = 0
            draw()
        pick.bind(text=change)
        prev_b.bind(on_release=lambda *_: move(-1))
        next_b.bind(on_release=lambda *_: move(1))
        close_b.bind(on_release=lambda *_: popup.dismiss())
        popup.bind(on_open=lambda *_: Clock.schedule_once(draw, 0.1))       # 폭이 정해진 뒤 그린다
        popup.open()

    def _save_to_folder(self):
        """다운로드 폴더에 저장(같은 이름은 덮어씀). 쓸 수 없으면 안드로이드는 저장 위치 선택창, PC는 다른 폴더."""
        import shutil
        temp, name, note = self._export
        stem, ext = os.path.splitext(name)
        spare = "%s_%s%s" % (stem, datetime.now().strftime("%Y%m%d_%H%M%S"), ext)
        folders = [DOWNLOAD_DIR]
        if platform != "android":
            folders += [os.path.expanduser("~/Downloads"), HERE, self.user_data_dir]
        for folder in folders:
            if not os.path.isdir(folder):
                continue
            for file in (name, spare):          # 기존 파일을 덮어쓸 권한이 없으면 시각을 붙인 이름으로
                target = os.path.join(folder, file)
                try:
                    shutil.copyfile(temp, target)
                except OSError:
                    traceback.print_exc()
                    continue
                self._notice("파일을 저장했습니다\n%s%s" % (target, note))
                return True
        if platform == "android" and self._ask_save(name):
            return True
        self._notice("저장 실패: %s 에 쓸 수 없습니다" % DOWNLOAD_DIR)


if __name__ == "__main__":
    BacktestApp().run()
