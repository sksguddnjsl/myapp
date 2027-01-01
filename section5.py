# -*- coding: utf-8 -*-
"""상세분석 화면의 '권장매매 분석': 개별 레포트 5장을 하단 메뉴가 있는 별도 화면에 보여준다."""
import os
import traceback

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

import keep_awake
import solo_report


class _Capture:
    """레포트를 만들면서 5장의 제목·글·표만 모은다."""

    def __init__(self):
        self.blocks, self.on = [], False

    def h(self, t, level=1):
        if level == 1:
            self.on = t.startswith("5.")
        elif self.on:
            self.blocks.append(("h", t))

    def text(self, t, *a, **k):
        if self.on:
            self.blocks.append(("text", t))

    note = text

    def table(self, head, rows, *a, **k):
        if self.on:
            self.blocks.append(("table", head, rows))

    def li(self, *a, **k):
        pass

    para = drawing = save = li


def _compute(app, key):
    import analysis as gate
    import plan_report
    import reports
    res = app.trade_res
    info = plan_report.prepare(gate, res, res.get("all", res), app.user_data_dir, app.chase_off,
                               app._saved_opts(), app._load_frozen(), keep=key)
    dates = [d["date"] for d in info["view"]["market"]]
    cond = "%s ~ %s · 지연 %s분 · 슬리피지 %s틱 · 수수료 %s" % (
        dates[0], dates[-1], res.get("delay", "-"), res.get("slip", "-"), reports.FEE_TEXT)
    got, errors = {"judged": None, "filters": None}, {}
    steps = (("judged", lambda: gate.judge(info["raw"], key)),
             ("filters", lambda: solo_report.filter_rows(gate, res, info, key, dates, app.user_data_dir)))
    for name, fn in steps:
        try:
            got[name] = fn()
        except Exception as e:
            traceback.print_exc()
            errors[name] = "%s: %s" % (type(e).__name__, e)
    doc = _Capture()
    solo_report.make(os.devnull, info, cond, key, got["judged"], got["filters"], doc=doc, errors=errors)
    return doc.blocks


def _open(app, name, blocks, origin, ui):
    if not app.sm.has_screen("sec5"):
        app.sm.add_widget(Screen(name="sec5"))
    scr = app.sm.get_screen("sec5")
    scr.clear_widgets()
    outer = BoxLayout(orientation="vertical", padding=[dp(16), dp(12), dp(16), 0], spacing=dp(8))
    outer.add_widget(ui["text"](name + " · Report 5", 17, ui["head_color"], bold=True, h=32))
    view = ScrollView(do_scroll_x=False, bar_width=0)
    root = ui["column"](spacing=8, padding=[0, 0, 0, dp(22)])
    view.add_widget(root)
    outer.add_widget(view)
    scr.add_widget(outer)
    # 최종 권장을 맨 위에
    at = next((i for i, b in enumerate(blocks) if b[0] == "h" and "최종 권장" in b[1]), len(blocks))
    for b in blocks[at:] + blocks[:at]:
        if b[0] == "h":
            root.add_widget(ui["text"](b[1], 14, ui["head_color"], bold=True, h=28))
        elif b[0] == "text":
            root.add_widget(ui["wrap"](b[1], 12, ui["text_color"]))
        elif b[2]:
            rest = len(b[1]) - 1
            root.add_widget(ui["table"](b[1], [[str(x) for x in r] for r in b[2]],
                                        [110] + [60] * rest, fit=Window.width - dp(32)))
    app.sec5_from = origin
    app.sm.transition.direction = "left"
    app.sm.current = "sec5"


def show(app, key, name, ui):
    if app.run_btn.disabled or app.trade_run.disabled:
        app._notice("계산이 끝난 뒤 눌러 주세요.")
        return
    origin = app.sm.current
    # 계산 중에는 팝업으로 조작을 막는다(설정 변경·동시 계산 방지)
    wait = Popup(title=name + " · Report 5", title_font=ui["font"], size_hint=(0.9, 0.35), auto_dismiss=False,
                 content=ui["wrap"]("계산 중입니다. 필터 비교 때문에 몇 분 이상 걸릴 수 있습니다.", 13, ui["text_color"]))
    wait.open()

    def finish(blocks, err):
        wait.dismiss()
        if err:
            app._notice("분석 실패: " + err)
        else:
            _open(app, name, blocks, origin, ui)

    def work():
        blocks, err = [], None
        try:
            blocks = _compute(app, key)
        except Exception as e:
            traceback.print_exc()
            err = "%s: %s" % (type(e).__name__, e)
        Clock.schedule_once(lambda dt: finish(blocks, err))

    keep_awake.Thread(target=work, daemon=True).start()
