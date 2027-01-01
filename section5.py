# -*- coding: utf-8 -*-
"""상세분석 화면의 '권장매매 분석': 개별 레포트 5장을 별도 화면에 보여준다."""
import os
import traceback

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.popup import Popup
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
    import reports
    res = app.trade_res
    data = res.get("all", res)
    full = dict(data, rows=data["rows"] + data.get("night_rows", []) + data.get("hidden_rows", []), chase=bool(res.get("chase")))
    dates = [d["date"] for d in data["market"]]
    cond = "%s ~ %s · 지연 %s분 · 슬리피지 %s틱 · 수수료 %s" % (
        dates[0], dates[-1], res.get("delay", "-"), res.get("slip", "-"), reports.FEE_TEXT)
    got = {"other": None, "judged": None, "filters": None}
    steps = (("other", lambda: gate.run_all(res["path"], delay=res["delay"], slip=res["slip"],
                                           cache_dir=app.user_data_dir, chase=not res.get("chase"))),
             ("judged", lambda: gate.judge(app._raw(app.trade_full), key)),
             ("filters", lambda: solo_report.filter_rows(gate, res, key, dates, app.user_data_dir)))
    for name, fn in steps:
        try:
            got[name] = fn()
        except Exception:
            traceback.print_exc()
    doc = _Capture()
    solo_report.make(os.devnull, full, got["other"], cond, key, got["judged"], got["filters"], doc=doc)
    return doc.blocks


def show(app, key, name, ui):
    if app.run_btn.disabled or app.trade_run.disabled:
        app._notice("계산이 끝난 뒤 눌러 주세요.")
        return
    root = ui["column"](spacing=8, padding=dp(8))
    view = ScrollView(do_scroll_x=False, bar_width=0)
    view.add_widget(root)
    wait = ui["wrap"]("계산 중입니다. 필터 비교 때문에 몇 분 이상 걸릴 수 있습니다.", 13, ui["text_color"])
    root.add_widget(wait)
    popup = Popup(title=name + " · Report 5", title_font=ui["font"], content=view, size_hint=(1, 1), auto_dismiss=False)
    popup.open()

    def finish(blocks, err):
        root.remove_widget(wait)
        close = ui["btn"]("닫기", ui["button_color"], size_hint_y=None, height=dp(44))
        close.bind(on_release=lambda *_: popup.dismiss())
        root.add_widget(close)
        if err:
            root.add_widget(ui["wrap"]("분석 실패: " + err, 13, ui["text_color"]))
            return
        # 최종 권장을 맨 위에
        at = next((i for i, b in enumerate(blocks) if b[0] == "h" and b[1].startswith("5.7")), len(blocks))
        for b in blocks[at:] + blocks[:at]:
            if b[0] == "h":
                root.add_widget(ui["text"](b[1], 14, ui["head_color"], bold=True, h=28))
            elif b[0] == "text":
                root.add_widget(ui["wrap"](b[1], 12, ui["text_color"]))
            elif b[2]:
                rest = len(b[1]) - 1
                root.add_widget(ui["table"](b[1], [[str(x) for x in r] for r in b[2]],
                                            [110] + [60] * rest, fit=Window.width - dp(40)))

    def work():
        blocks, err = [], None
        try:
            blocks = _compute(app, key)
        except Exception as e:
            traceback.print_exc()
            err = "%s: %s" % (type(e).__name__, e)
        Clock.schedule_once(lambda dt: finish(blocks, err))

    keep_awake.Thread(target=work, daemon=True).start()
