# -*- coding: utf-8 -*-
"""레포트·엑셀 저장용 자료 생성. 통합: report_docx.py + report_rank.py + detail_export.py + export_extra.py"""
import hashlib
import random
import zipfile
from bisect import bisect_left, bisect_right
from itertools import accumulate, combinations
from math import e, inf, sqrt
from operator import add, itemgetter, mul, sub
from statistics import NormalDist, median, pstdev
from xml.sax.saxutils import escape
import ranking as strategy_score
from bisect import bisect_right
from itertools import combinations
from statistics import median
import core
import traceback
import analysis as op
import ranking as tr
import ranking as cp
import analysis as option_gate


# ======================================================================
# 원본: report_docx.py
# 구성전략 분석 보고서(Word) 생성. 표준 라이브러리만 사용.
# 서식·목차는 'KOSPI200 구성전략 분석 보고서 v2' 기준. 전략 이름은 화면 표시 이름을 쓴다. 문장 속 숫자와 판정은 저장 시점의 자료로 계산한다.
# ======================================================================
NAVY, YELLOW, SIG, POS, NEG = "1F4E79", "FFF2CC", "C6E0B4", "EEF6E9", "FCE8E8"
WIDTH = 9746
FEE_TEXT = "0.0037%"
mean = lambda v: sum(v) / len(v) if v else 0.0
sign = lambda x, d=1: ("%+.*f" % (d, x)).replace("-", "−")
man = lambda v: sign(v / 1e4)                     # 원 -> 만원(부호)
mag = lambda v: "%.1f" % (abs(v) / 1e4)


def josa(word, pair):
    """받침에 맞는 조사를 붙인다. pair = "을를" · "이가" · "은는". 숫자·영문·% 로 끝나는 전략명도 읽는 소리 기준."""
    c = word[-1]
    final = (ord(c) - 0xAC00) % 28 != 0 if "가" <= c <= "힣" else c.lower() in "013678lmnr"
    return word + pair[0 if final else 1]


def mdd(v):
    c = p = d = 0.0
    for x in v:
        c += x
        if c > p:
            p = c
        elif c - p < d:
            d = c - p
    return d


def ratio(v):
    d = mdd(v)
    return sum(v) / -d if d else 0.0


def winrate(v):
    return 100.0 * sum(x > 0 for x in v) / max(sum(x != 0 for x in v), 1)


def sharpe(v):
    s = pstdev(v) if len(v) > 1 else 0.0
    return mean(v) / s if s else 0.0


def corr(a, b):
    ma, mb = mean(a), mean(b)
    s = sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / s if s else 0.0


def _samples(n, reps, block=5, seed=1):
    r = random.Random(seed)
    return [[r.randrange(n) for _ in range(-(-n // block))] for _ in range(reps)]


def boot_paths(v, reps=1000, block=5):
    """5일 블록 부트스트랩 경로."""
    n = len(v)
    return [[v[(s + i) % n] for s in starts for i in range(block)][:n] for starts in _samples(n, reps, block)]


def boot_sum(v, reps=1000):
    return sorted(map(sum, boot_paths(v, reps))) if v else [0.0]


def pct(xs, q):
    return xs[min(len(xs) - 1, max(0, int(len(xs) * q)))]


def is_night(key):
    return key.startswith(("M:D", "M:규칙"))


FAMILY_KEYS = (
    ("개인 반대매매", ("pc8", "pcf", "pcm", "pcn", "pcs", "pcw", "pce", "personal_rev")),
    ("합의 투표", ("c5", "c6", "c7", "c11", "c13", "cc1", "cc2", "cc3", "cmax", "cmin", "m5", "m7", "m11", "top4", "a2a4v", "consensus")),
    ("유사도·지수 신호", ("similarity", "idx_momentum", "s5u", "s6", "vh9", "vh11", "pair")),
    ("가격 모멘텀", ("amom", "amom_a1", "M:A1", "M:A2")),
    ("기본 수급전략·4분할", ("s15", "s15a", "s15b", "s15c", "s15d")),
)


def family(key):
    if is_night(key):
        return "오버나잇(종가→시가)"
    for name, keys in FAMILY_KEYS:
        if key in keys:
            return name
    if key.startswith("M:"):
        return "메인 장중"
    if key.startswith("sw"):
        return "SW 10시 스위치"
    return "주체 수급 단일신호"


# ------------------------------------------------------------------ Word XML
def run(text, size=None, bold=False, color=None):
    pr = ("<w:b/><w:bCs/>" if bold else "") + ('<w:color w:val="%s"/>' % color if color else "") + \
         ('<w:sz w:val="%d"/><w:szCs w:val="%d"/>' % (size, size) if size else "")
    return '<w:r><w:rPr>%s</w:rPr><w:t xml:space="preserve">%s</w:t></w:r>' % (pr, escape(str(text)))


class Doc:
    def __init__(self):
        self.body, self.charts = [], []

    def para(self, runs, style=None, ppr=""):
        head = ('<w:pStyle w:val="%s"/>' % style if style else "") + ppr
        self.body.append("<w:p><w:pPr>%s</w:pPr>%s</w:p>" % (head, runs))

    def text(self, t, size=None, color=None, after=160, bold=False):
        self.para(run(t, size, bold, color), ppr='<w:spacing w:after="%d" w:line="276" w:lineRule="auto"/>' % after)

    def note(self, t):
        self.text(t, 17, "595959")

    def h(self, t, level=1):
        self.para(run(t), "Heading%d" % level)

    def li(self, head, t):
        self.para((run(head + ": ", bold=True) if head else "") + run(t), "ListParagraph",
                  '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:after="60" w:line="264" w:lineRule="auto"/>')

    def table(self, head, rows, widths, fills=None, left=(0,)):
        """fills = {(행, 열): 색} 또는 {행: 색}. left = 왼쪽 정렬 열."""
        fills = fills or {}
        scale = WIDTH / float(sum(widths))
        widths = [int(w * scale) for w in widths]
        edge = "".join('<w:%s w:val="single" w:color="BFBFBF" w:sz="4"/>' % s for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        size = 16 if len(head) > 9 else 17

        def cell(x, w, fill, jc, bold, color):
            shade = '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % fill if fill else ""
            return ('<w:tc><w:tcPr><w:tcW w:type="dxa" w:w="%d"/>%s<w:tcMar><w:top w:w="40" w:type="dxa"/><w:left w:w="60" w:type="dxa"/>'
                    '<w:bottom w:w="40" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tcMar><w:vAlign w:val="center"/></w:tcPr>'
                    '<w:p><w:pPr><w:keepLines/><w:jc w:val="%s"/></w:pPr>%s</w:p></w:tc>') % (w, shade, jc, run(x, size, bold, color))
        out = ['<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>%s</w:tr>' %
               "".join(cell(x, w, NAVY, "center", True, "FFFFFF") for x, w in zip(head, widths))]
        for i, row in enumerate(rows):
            out.append('<w:tr><w:trPr><w:cantSplit/></w:trPr>%s</w:tr>' % "".join(
                cell(x, w, fills.get((i, j), fills.get(i)), "left" if j in left else "center", False, None)
                for j, (x, w) in enumerate(zip(row, widths))))
        self.body.append('<w:tbl><w:tblPr><w:tblW w:type="dxa" w:w="%d"/><w:tblBorders>%s</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>%s</w:tblGrid>%s</w:tbl>' % (
            sum(widths), edge, "".join('<w:gridCol w:w="%d"/>' % w for w in widths), "".join(out)))
        self.para("", ppr='<w:spacing w:after="0" w:line="200" w:lineRule="auto"/>')

    def drawing(self, xml, cx, cy):
        """그래프 XML 1개 -> 문단에 넣을 run."""
        self.charts.append(xml)
        n = len(self.charts)
        return ('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="chart%d"/>'
                '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="c%d"/></a:graphicData></a:graphic>'
                '</wp:inline></w:drawing></w:r>') % (cx, cy, n, n, n)

    def save(self, path):
        url = "http://schemas.openxmlformats.org/"
        ns = " ".join('xmlns:%s="%s%s"' % (k, url, v) for k, v in (
            ("w", "wordprocessingml/2006/main"), ("r", "officeDocument/2006/relationships"), ("wp", "drawingml/2006/wordprocessingDrawing"),
            ("a", "drawingml/2006/main"), ("c", "drawingml/2006/chart")))
        kind = url + "officeDocument/2006/relationships/"
        rels = lambda items: '<Relationships xmlns="%spackage/2006/relationships">%s</Relationships>' % (url, "".join(
            '<Relationship Id="%s" Type="%s%s" Target="%s"/>' % (i, kind, t, g) for i, t, g in items))
        ct = "application/vnd.openxmlformats-officedocument."
        over = [("/word/document.xml", "wordprocessingml.document.main+xml"), ("/word/styles.xml", "wordprocessingml.styles+xml"),
                ("/word/numbering.xml", "wordprocessingml.numbering+xml"), ("/word/footer1.xml", "wordprocessingml.footer+xml")]
        over += [("/word/charts/chart%d.xml" % i, "drawingml.chart+xml") for i in range(1, len(self.charts) + 1)]
        types = ('<Types xmlns="%spackage/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/>%s</Types>') % (url, "".join('<Override PartName="%s" ContentType="%s%s"/>' % (p, ct, t) for p, t in over))
        fonts = '<w:rFonts w:ascii="맑은 고딕" w:hAnsi="맑은 고딕" w:eastAsia="맑은 고딕" w:cs="맑은 고딕"/>'

        def style(sid, name, size, color=NAVY, before=0, after=0, bold=True):
            return ('<w:style w:type="paragraph" w:styleId="%s"><w:name w:val="%s"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>'
                    '<w:pPr><w:keepNext/><w:spacing w:before="%d" w:after="%d"/></w:pPr><w:rPr>%s<w:color w:val="%s"/><w:sz w:val="%d"/><w:szCs w:val="%d"/></w:rPr></w:style>') % (
                        sid, name, before, after, "<w:b/><w:bCs/>" if bold else "", color, size, size)
        w = 'xmlns:w="%swordprocessingml/2006/main"' % url
        styles = ('<w:styles %s><w:docDefaults><w:rPrDefault><w:rPr>%s<w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr></w:rPrDefault><w:pPrDefault/></w:docDefaults>'
                  '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>%s%s%s'
                  '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/><w:qFormat/></w:style></w:styles>') % (
                      w, fonts, style("Title", "Title", 36, after=80), style("Heading1", "heading 1", 28, before=260, after=140),
                      style("Heading2", "heading 2", 23, before=160, after=100))
        numbering = ('<w:numbering %s><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>'
                     '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="360" w:hanging="240"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>') % w
        footer = ('<w:ftr %s><w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:fldSimple w:instr=" PAGE "><w:r><w:rPr><w:color w:val="7F7F7F"/><w:sz w:val="16"/></w:rPr>'
                  '<w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>') % w
        document = ('<w:document %s><w:body>%s<w:sectPr><w:footerReference w:type="default" r:id="rFooter"/><w:pgSz w:w="11906" w:h="16838"/>'
                    '<w:pgMar w:top="1080" w:right="1080" w:bottom="1080" w:left="1080" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>') % (ns, "".join(self.body))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", types)
            z.writestr("_rels/.rels", rels([("r1", "officeDocument", "word/document.xml")]))
            z.writestr("word/_rels/document.xml.rels", rels(
                [("rStyles", "styles", "styles.xml"), ("rNum", "numbering", "numbering.xml"), ("rFooter", "footer", "footer1.xml")] +
                [("c%d" % i, "chart", "charts/chart%d.xml" % i) for i in range(1, len(self.charts) + 1)]))
            z.writestr("word/document.xml", document)
            z.writestr("word/styles.xml", styles)
            z.writestr("word/numbering.xml", numbering)
            z.writestr("word/footer1.xml", footer)
            for i, xml in enumerate(self.charts, 1):
                z.writestr("word/charts/chart%d.xml" % i, xml)


# ------------------------------------------------------------------ 그래프(Word 기본 차트)
def _txpr(size=750):
    return '<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="%d"/></a:pPr><a:endParaRPr lang="ko-KR"/></a:p></c:txPr>' % size


def _title(t):
    return ('<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="850" b="0"/></a:pPr><a:r><a:rPr lang="ko-KR" sz="850" b="0"/>'
            '<a:t>%s</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>') % escape(t)


def _cat(labels):
    return '<c:cat><c:strLit><c:ptCount val="%d"/>%s</c:strLit></c:cat>' % (
        len(labels), "".join('<c:pt idx="%d"><c:v>%s</c:v></c:pt>' % (i, escape(x)) for i, x in enumerate(labels)))


def _val(values):
    return '<c:val><c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="%d"/>%s</c:numLit></c:val>' % (
        len(values), "".join('<c:pt idx="%d"><c:v>%.2f</c:v></c:pt>' % (i, x) for i, x in enumerate(values)))


def _docx_fill(color):
    return '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>' % color


def _name(t):
    return "<c:tx><c:v>%s</c:v></c:tx>" % escape(t)


def _axis(tag, aid, cross, pos, title="", grid=False, delete=False, extra="", crosses="autoZero", fmt="General"):
    return ('<c:%s><c:axId val="%d"/><c:scaling><c:orientation val="%s"/></c:scaling><c:delete val="%d"/><c:axPos val="%s"/>%s%s'
            '<c:numFmt formatCode="%s" sourceLinked="0"/><c:majorTickMark val="out"/><c:minorTickMark val="none"/><c:tickLblPos val="%s"/>%s<c:crossAx val="%d"/><c:crosses val="%s"/>%s</c:%s>') % (
                tag, aid, "maxMin" if extra == "reverse" else "minMax", delete, pos,
                '<c:majorGridlines><c:spPr><a:ln w="3175">%s</a:ln></c:spPr></c:majorGridlines>' % _docx_fill("E0E0E0") if grid else "",
                _title(title) if title else "", fmt, "low" if tag == "catAx" else "nextTo", _txpr(), cross, crosses,
                "" if extra == "reverse" else extra, tag)


def _space(plot, legend=False):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><c:roundedCorners val="0"/><c:chart><c:autoTitleDeleted val="1"/>'
            '<c:plotArea><c:layout/>%s</c:plotArea>%s<c:plotVisOnly val="1"/></c:chart><c:spPr><a:ln><a:noFill/></a:ln></c:spPr></c:chartSpace>') % (
                plot, '<c:legend><c:legendPos val="t"/><c:overlay val="0"/>%s</c:legend>' % _txpr() if legend else "")


def _line(series, labels, ids):
    body = "".join(
        '<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr><a:ln w="%d">%s%s</a:ln></c:spPr><c:marker><c:symbol val="none"/></c:marker>%s%s<c:smooth val="0"/></c:ser>' % (
            i, i, _name(n), width, _docx_fill(color), '<a:prstDash val="sysDot"/>' if dash else "", _cat(labels), _val(v))
        for i, (n, v, color, width, dash) in series)
    return '<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>%s<c:marker val="1"/><c:axId val="%d"/><c:axId val="%d"/></c:lineChart>' % ((body,) + ids)


def cumulative_chart(labels, lines, index):
    """lines = [(이름, 누적 값(천원), 색)], index = KOSPI 종가(오른쪽 축, 점선)."""
    step = max(1, len(labels) // 6)
    cat = '<c:tickLblSkip val="%d"/><c:tickMarkSkip val="%d"/>' % (step, step)
    left = _line([(i, (n, v, c, 19050, False)) for i, (n, v, c) in enumerate(lines)], labels, (1, 2))
    right = _line([(len(lines), ("KOSPI(점선)", index, "404040", 9525, True))], labels, (3, 4))
    lo, hi = min(index), max(index)
    plot = (left + right + _axis("catAx", 1, 2, "b", extra=cat) + _axis("valAx", 2, 1, "l", "누적손익 (천원)", True) +
            _axis("catAx", 3, 4, "b", delete=True) +
            _axis("valAx", 4, 3, "r", "KOSPI (점선)", crosses="max").replace(
                '<c:orientation val="minMax"/>', '<c:orientation val="minMax"/><c:max val="%d"/><c:min val="%d"/>' % (hi * 1.02 + 1, lo * 0.98)))
    return _space(plot, True)


def drawdown_chart(labels, lines):
    step = max(1, len(labels) // 6)
    cat = '<c:tickLblSkip val="%d"/><c:tickMarkSkip val="%d"/>' % (step, step)
    plot = (_line([(i, (n, v, c, 12700, False)) for i, (n, v, c) in enumerate(lines)], labels, (1, 2)) +
            _axis("catAx", 1, 2, "b", extra=cat) + _axis("valAx", 2, 1, "l", "낙폭 (천원)", True))
    return _space(plot)


def bar_chart(title, labels, values, colors, show_labels=True):
    points = "".join('<c:dPt><c:idx val="%d"/><c:invertIfNegative val="0"/><c:bubble3D val="0"/><c:spPr>%s</c:spPr></c:dPt>' % (i, _docx_fill(c)) for i, c in enumerate(colors))
    labels_on = ('<c:dLbls><c:numFmt formatCode="0" sourceLinked="0"/><c:spPr><a:noFill/></c:spPr>%s<c:dLblPos val="outEnd"/><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/>'
                 '<c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls>') % _txpr(700)
    ser = '<c:ser><c:idx val="0"/><c:order val="0"/>%s<c:invertIfNegative val="0"/>%s%s%s%s</c:ser>' % (_name(title), points, labels_on, _cat(labels), _val(values))
    head = ('<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="900" b="0"/></a:pPr><a:r><a:rPr lang="ko-KR" sz="900" b="0"/>'
            '<a:t>%s</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>') % escape(title)
    plot = ('<c:barChart><c:barDir val="bar"/><c:grouping val="clustered"/><c:varyColors val="0"/>%s<c:gapWidth val="45"/><c:axId val="1"/><c:axId val="2"/></c:barChart>' % ser +
            _axis("catAx", 1, 2, "l", delete=not show_labels, extra="reverse") + _axis("valAx", 2, 1, "b", crosses="max"))
    return _space(plot).replace('<c:autoTitleDeleted val="1"/>', head + '<c:autoTitleDeleted val="0"/>')


# ------------------------------------------------------------------ 분석
def load_series(data, k):
    """-> (키 -> 일손익(원), 키 -> 이름). 같은 전략(메인/봇 중복, 손익이 완전히 같음)은 하나만."""
    dates = [d["date"] for d in data["market"]]
    rows = data["rows"]
    skip = strategy_score.duplicates([r["key"] for r in rows])
    S, names, seen, same = {}, {}, set(), 0
    for r in rows:
        key = r["key"]
        if key in skip or key == "s15m" or "최적" in r["name"]:
            continue
        v = [(data["recs"].get(d, {}).get(key) or {}).get("pnl", 0.0) * k for d in dates]
        if not any(v):
            continue
        sig = (is_night(key), tuple(round(x, 4) for x in v))
        if sig in seen:
            same += 1
            continue
        seen.add(sig)
        S[key], names[key] = v, r.get("name") or key          # 화면 표시 이름
    return S, names, same


def day_trades(data, px, key, date, amount, k):
    """[(상품, 진입, 청산, 금액 기준 수량, 손익(원))] 시간순."""
    r = data["recs"].get(date, {}).get(key) or {}
    tr = [t for t in r.get("tr", []) if len(t) >= 5]
    if not tr:
        return []
    factor = k
    if date in px and r.get("turn"):
        tss, kp, inv = px[date][0], px[date][1], px[date][2]
        gross = 0.0
        for s, t_in, _o, q, _p in tr:
            i = bisect_right(tss, int(t_in[:2]) * 3600 + int(t_in[3:5]) * 60 + 59) - 1
            gross += q * ((kp if s == "L" else inv)[max(i, 0)] or 0)
        if gross:
            factor = r["turn"] * amount / gross
    return sorted(((s, i, o, q * factor, p * k) for s, i, o, q, p in tr), key=lambda t: t[1])


def open_close_market(market, px):
    """상승·하락 = 당일 첫 지수(시가) 대비 종가. 시가 자료가 없는 날은 up=None. 원본은 바꾸지 않는다."""
    out = []
    for d in market:
        p = px.get(d["date"])
        first = next((x for s, x in zip(p[0], p[3]) if s >= 32400 and x), None) if p else None
        up = None if first is None else d["close"] > first
        out.append(dict(d, up=up, flip=up is not None and up != (d["chg"] > 0)))
    return out


def regimes(market):
    """국면 이름 -> 날짜 번호."""
    up = [i for i, d in enumerate(market) if d["up"] is True]
    dn = [i for i, d in enumerate(market) if d["up"] is False]
    out = {"상승": up, "하락": dn, "상승전": up[:len(up) // 2], "상승후": up[len(up) // 2:],
           "하락전": dn[:(len(dn) + 1) // 2], "하락후": dn[(len(dn) + 1) // 2:],
           "급등": [i for i, d in enumerate(market) if d["chg"] >= .02],
           "급락": [i for i, d in enumerate(market) if d["chg"] <= -.02]}
    months = {}
    for i, d in enumerate(market):
        months.setdefault("%d월" % int(d["date"][5:7]), []).append(i)
    out.update((m, ix) for m, ix in months.items() if len(ix) >= 5)
    return {n: ix for n, ix in out.items() if ix}


def regime_cell(v, ix):
    x = [v[i] for i in ix]
    m, sig = mean(x), False
    if len(x) >= 5:
        b = boot_sum(x, 400)
        sig = pct(b, .025) > 0 or pct(b, .975) < 0
    fill = SIG if sig and m > 0 else NEG if m < 0 and (sig or m < -500) else POS if m > 0 else None
    return sign(m / 1e3).lstrip("+") + ("*" if sig else ""), fill, sig and m > 0


def tstat(x):
    n = len(x)
    if n < 2:
        return 0.0
    m = mean(x)
    var = sum((y - m) ** 2 for y in x) / (n - 1)
    return m / sqrt(var / n) if var > 0 else 0.0


def judge(v, reg):
    """필수 조건 5개. 반환 dict(값들, fail=미달 항목 이름, ok)."""
    sides = [[v[i] for i in reg.get(r, [])] for r in ("상승", "하락")]
    avg = [mean(x) for x in sides]
    t = [tstat(x) for x in sides]
    seg = min(sum(v[i] for i in reg.get(r, [])) for r in ("상승전", "상승후", "하락전", "하락후"))
    cut2 = [mean(sorted(x)[:-2]) for x in sides]
    wr = [winrate(x) for x in sides]
    bad = [name for name, good in (("avg", min(avg) > 0), ("t", min(t) >= 1.5), ("seg", seg > 0),
                                   ("cut2", min(cut2) > 0), ("wr", min(wr) >= 50)) if not good]
    return {"avg": avg, "t": t, "seg": seg, "cut2": cut2, "wr": wr, "fail": bad, "ok": not bad}


def search(S, keys, reg, floor):
    """1~4개 균등 결합 전수탐색. 반환 (전체 조합 수, 필수 조건 통과 수, {목적: (키들, 총손익, MDD, (상승, 하락 평균))})."""
    U, D = reg.get("상승", []), reg.get("하락", [])
    if min(len(U), len(D)) < 4:
        return 0, 0, {}
    get_u, get_d = itemgetter(*U), itemgetter(*D)
    V = [S[m] for m in keys]
    T = [sum(v) for v in V]
    G = [[sum(v[i] for i in reg[r]) for r in ("상승전", "상승후", "하락전", "하락후")] for v in V]
    N = len(keys)
    best = {}
    count = [0, 0]

    def side(x):
        x = sorted(x)
        n = len(x)
        total = sum(x)
        if total - x[-1] - x[-2] <= 0:
            return False
        m = total / n
        var = (sum(map(mul, x, x)) - total * m) / (n - 1)
        if m * m * n < 2.25 * var:
            return False
        lo, hi = bisect_left(x, 0), bisect_right(x, 0)
        return 2 * (n - hi) >= n - (hi - lo)

    def series(c):
        v = V[c[0]]
        for j in c[1:]:
            v = map(add, v, V[j])
        return list(v)

    def keep(name, score, c):
        if name not in best or score > best[name][0]:
            best[name] = (score, c)

    def see(c, seg, tsum):
        count[0] += 1
        if min(seg) <= 0:
            return
        v = series(c)
        u, d = get_u(v), get_d(v)
        if not (side(u) and side(d)):
            return
        count[1] += 1
        size = len(c)
        total = tsum / size
        keep("weak", min(sum(u) / len(u), sum(d) / len(d)) / size, c)
        keep("total", total, c)
        if total >= floor:
            cum = list(accumulate(v))
            dd = min(0.0, min(map(sub, cum, accumulate(cum, max, initial=0.0)))) / size
            keep("mdd", dd, c)
            keep("ratio", total / -dd if dd else 0.0, c)

    for i in range(N):
        see((i,), G[i], T[i])
        for j in range(i + 1, N):
            g2, t2 = list(map(add, G[i], G[j])), T[i] + T[j]
            see((i, j), g2, t2)
            for x in range(j + 1, N):
                g3, t3 = list(map(add, g2, G[x])), t2 + T[x]
                see((i, j, x), g3, t3)
                for y in range(x + 1, N):
                    see((i, j, x, y), list(map(add, g3, G[y])), t3 + T[y])
    out = {}
    for name, (_score, c) in best.items():
        v = [x / len(c) for x in series(c)]
        out[name] = ([keys[j] for j in c], sum(v), mdd(v), (mean([v[i] for i in U]), mean([v[i] for i in D])))
    return count[0], count[1], out


def best_trio(S, keys, lo, hi):
    """[lo, hi) 구간에서 샤프가 가장 큰 3개 조합."""
    m = len(keys)
    mu = [mean(S[key][lo:hi]) for key in keys]
    dev = [[x - u for x in S[key][lo:hi]] for key, u in zip(keys, mu)]
    C = [[sum(map(float.__mul__, a, b)) for b in dev] for a in dev]
    top, pick, n = -1e18, keys[:3], hi - lo
    for i in range(m):
        for j in range(i + 1, m):
            s2, v2, ci, cj = mu[i] + mu[j], C[i][i] + C[j][j] + 2 * C[i][j], C[i], C[j]
            for x in range(j + 1, m):
                var = v2 + C[x][x] + 2 * (ci[x] + cj[x])
                if var > 0:
                    q = (s2 + mu[x]) / sqrt(var / n)
                    if q > top:
                        top, pick = q, [keys[i], keys[j], keys[x]]
    return pick


def statistics_tests(S, keys, main):
    n = len(S[keys[0]])
    samples = _samples(n, 1000)
    block = 5
    means = [mean(S[m]) for m in keys]
    # White Reality Check: 중심화한 블록 부트스트랩의 최댓값 분포
    sums = [[sum(S[m][(s + i) % n] for i in range(block)) for s in range(n)] for m in keys]
    length = len(samples[0]) * block
    stat = max(means)
    hits = sum(max(sum(map(bs.__getitem__, st)) / length - u for bs, u in zip(sums, means)) >= stat for st in samples)
    white = (hits + 1.0) / (len(samples) + 1)
    # Deflated Sharpe
    sr = [sharpe(S[m]) for m in keys]
    v = S[main]
    u, sd, s0 = mean(v), pstdev(v), sharpe(v)
    skew = mean([((x - u) / sd) ** 3 for x in v]) if sd else 0.0
    kurt = mean([((x - u) / sd) ** 4 for x in v]) if sd else 3.0
    z, gamma = NormalDist(), 0.5772156649

    def dsr(trials):
        bar = pstdev(sr) * ((1 - gamma) * z.inv_cdf(1 - 1.0 / trials) + gamma * z.inv_cdf(1 - 1.0 / (trials * e)))
        den = sqrt(max(1 - skew * s0 + (kurt - 1) / 4 * s0 * s0, 1e-12))
        return z.cdf((s0 - bar) * sqrt(n - 1) / den)
    # PBO (8블록 CSCV)
    parts = [range(n * p // 8, n * (p + 1) // 8) for p in range(8)]
    pbo = {}
    for label, f in (("sharpe", sharpe), ("total", sum)):
        bad = cases = 0
        for chosen in combinations(range(8), 4):
            tr = [i for p in chosen for i in parts[p]]
            te = [i for p in range(8) if p not in chosen for i in parts[p]]
            best = max(keys, key=lambda m: f([S[m][i] for i in tr]))
            got = f([S[best][i] for i in te])
            below = sum(f([S[m][i] for i in te]) < got for m in keys)
            bad += (below + 1.0) / (len(keys) + 1) <= 0.5
            cases += 1
        pbo[label] = bad / cases
    # 실질 독립 전략 수 = N^2 / 상관계수 제곱합
    unit = []
    for m in keys:
        u = mean(S[m])
        norm = sqrt(sum((x - u) ** 2 for x in S[m])) or 1.0
        unit.append([(x - u) / norm for x in S[m]])
    square = sum((1.0 if i == j else 2 * sum(map(float.__mul__, unit[i], unit[j])) ** 2) for i in range(len(unit)) for j in range(i, len(unit)))
    return {"white": white, "dsr": (dsr(max(len(keys), 2)), dsr(100000)), "pbo": pbo, "effective": len(keys) ** 2 / square}


def retention(S, keys, span, top=5):
    n = len(S[keys[0]])
    tops = [set(sorted(keys, key=lambda m: -sum(S[m][a:a + span]))[:top]) for a in range(0, n - span + 1, span)]
    got = [len(a & b) / float(top) for a, b in zip(tops, tops[1:])]
    return mean(got) if got else None


def docx_make(path, a, data, px, amount, cond, k, extra=None):
    market = open_close_market(data["market"], px)
    dates = [d["date"] for d in market]
    n = len(dates)
    if n < 9:
        raise ValueError("거래일이 9일 이상 필요합니다")
    S, names, same = load_series(data, k)
    keys = list(S)
    day_keys = [m for m in keys if not is_night(m)]
    night_keys = [m for m in keys if is_night(m)]
    if not day_keys or not night_keys:
        raise ValueError("메인화면 전략(종가 전략 포함)이 있는 전체전략 결과가 필요합니다")
    nm = names.__getitem__
    mix = lambda ms: [mean(x) for x in zip(*(S[m] for m in ms))]
    pick = lambda *want, fallback=None: next((m for m in want if m in S), fallback)
    A = pick("M:2", fallback=max(day_keys, key=lambda m: ratio(S[m])))
    D = pick("M:D2", fallback=max(night_keys, key=lambda m: ratio(S[m])))
    # A1 은 A 와 달라야 한다. A 가 A1 자신이면 A1 이 들어 있는 전략(조합4개 계열)도 뺀다.
    a1_keys = ("amom_a1", "M:A1")
    others = sorted((m for m in day_keys if m != A and not (A in a1_keys and strategy_score.conflict(A, m))), key=lambda m: -ratio(S[m]))
    A1 = next((m for m in a1_keys if m in others),
              next((m for m in others if corr(S[A], S[m]) <= .7), others[0] if others else A))
    base15 = pick("s15", "M:B")
    X, Y = pick("swpghc", "swpgc"), pick("cmin")
    equal = mix(keys)
    cut = n - min(40, n * 2 // 3)
    reg = regimes(market)
    against = sum(d["flip"] for d in market)
    n_open = sum(d["up"] is not None for d in market)

    # ---- 거래 비용(+1틱)
    proxy = {"M:2": "s15", "M:B": "s15"}
    trades_of = {}

    def trades(key):
        if key not in trades_of:
            trades_of[key] = [day_trades(data, px, key, d, amount, k) for d in dates]
        return trades_of[key]

    def tick_cost(key):
        """1틱 더 잡을 때 줄어드는 날짜별 금액. 거래내역이 없으면 None."""
        if is_night(key):
            return [0.0] * n
        src = proxy.get(key, key)
        if src == key and key.startswith("M:"):
            src = {"M:1": "s15", "M:1+2": "s15", "M:A1": "amom_a1", "M:A2": "amom", "M:B-1": "s15a", "M:B-2": "s15b", "M:B-3": "s15c"}.get(key, key)
        got = trades(src)
        if not any(got):
            return None
        return [sum(t[3] * (5 if t[0] == "L" else 1) * (1 if t[2] >= "15:30" else 2) for t in day) for day in got]

    def candidate(label, short, parts, weights, use):
        v = [sum(S[m][i] * w for m, w in zip(parts, weights)) for i in range(n)]
        costs = [tick_cost(m) for m in parts]
        plus = None
        if all(c is not None for c in costs):
            plus = sum(v) - sum(c[i] * w for c, w in zip(costs, weights) for i in range(n))
        return {"label": label, "short": short, "v": v, "parts": parts, "weights": weights, "use": use, "plus": plus}

    c1 = candidate("① %s 단독" % nm(A), "① %s" % nm(A), [A], [1], "단순")
    c2 = candidate("② 안정형 (%s·%s 각 ½)" % (nm(A), nm(D)), "② 안정형", [A, D], [.5, .5], "단순 대안")
    c3 = candidate("③ 균형형 (%s·%s·%s 각 ⅓)" % (nm(A), nm(A1), nm(D)), "③ 균형형", [A, A1, D], [1 / 3.0] * 3, "기본 권장")
    c4 = candidate("④ 방어형 (%s 각 ¼)" % "·".join(map(nm, (A, D, X, Y))), "④ 방어형", [A, D, X, Y], [.25] * 4, "손실 최소(사후선택 강함)") if X and Y else None
    c5 = candidate("⑤ 재사용형 (장중 %s + 야간 %s)" % (nm(A), nm(D)), "⑤ 재사용형", [A, D], [1, 1], "수익 확대")
    c6 = candidate("⑥ 재사용형 (장중 %s·%s 반반 + 야간 %s)" % (nm(A), nm(A1), nm(D)), "⑥ 재사용형", [A, A1, D], [.5, .5, 1], "수익 확대(체결 확인 후)")
    c7 = candidate("⑦ 장중형 (%s·%s 각 ½)" % (nm(A), nm(A1)), "⑦ 장중형", [A, A1], [.5, .5], "오버나잇 없을 때")
    cands = [c for c in (c1, c2, c3, c4, c5, c6, c7) if c]
    total_of = {m: sum(S[m]) for m in keys}
    order = sorted(keys, key=lambda m: -total_of[m])
    cells = {}

    def cell(tag, v, r):
        if (tag, r) not in cells:
            cells[tag, r] = regime_cell(v, reg[r])
        return cells[tag, r]
    J = {m: judge(S[m], reg) for m in keys}
    passed_keys = [m for m in order if J[m]["ok"]]
    verdict = lambda j: "통과" if j["ok"] else "미통과"
    cum_index = 1.0
    for d in market:
        cum_index *= 1 + d["chg"]
    cum_index -= 1
    vol = pstdev([d["chg"] for d in market])

    # ---- 교체 검증
    def walk(choose, step=5):
        got = []
        for s in range(cut, n, step):
            ms = choose(s)
            got += [mean([S[m][i] for m in ms]) for i in range(s, min(s + step, n))]
        return got

    fixed = [("고정 · %s" % nm(A), S[A][cut:]), ("고정 · %s+%s" % (nm(A), nm(D)), c2["v"][cut:]), ("고정 · %s" % nm(A1), S[A1][cut:])]
    if base15:
        fixed.append(("고정 · %s" % nm(base15), S[base15][cut:]))
    by = lambda f, lo, size=1: (lambda s: sorted(keys, key=lambda m: -f(S[m][lo(s):s]))[:size])
    recent = lambda days: (lambda s: max(0, s - days))
    start0 = lambda s: 0
    moved = [("최근10일 · 손익1위", walk(by(sum, recent(10)))), ("최근20일 · 손익1위", walk(by(sum, recent(20)))),
             ("누적 · 샤프1위", walk(by(sharpe, start0))), ("누적 · 샤프상위5", walk(by(sharpe, start0, 5))),
             ("누적 · 3조합 샤프1위", walk(lambda s: best_trio(S, keys, 0, s))),
             ("최근20일 · 3조합 샤프1위", walk(lambda s: best_trio(S, keys, max(0, s - 20), s)))]

    def switch(state):
        got = []
        for t in range(cut, n):
            past = [i for i in range(1, t) if state(i - 1) == state(t - 1)] or list(range(t))
            got.append(S[max(keys, key=lambda m: sum(S[m][i] for i in past))][t])
        return got
    cond_rules = [switch(lambda i: market[i]["up"]), switch(lambda i: abs(market[i]["chg"]) >= .02), switch(lambda i: equal[i] >= 0)]
    all_rules = fixed + moved + [("전 전략 균등", equal[cut:])]

    tests = statistics_tests(S, keys, A)
    combos, n_pass, found = search(S, keys, reg, amount * .25)

    # ================================================== 본문
    s1, s3 = c1["v"], c3["v"]
    for c in cands:
        c["j"] = judge(c["v"], reg)
    doc = Doc()
    doc.para(run("KOSPI200 구성전략 분석 보고서"), "Title")
    doc.text("전 국면(상승·하락) 수익극대화·손실최소화", 26, NAVY, 40)
    doc.note(cond)
    doc.h("1. 핵심 결론")
    brief = lambda c: "%s만원, MDD %s만원" % (man(sum(c["v"])), man(mdd(c["v"])))
    doc.li("기본안(③)", "%s ⅓씩. %s, 최악일 %s만원. 필수 조건%s(상승일 t %.1f, 하락일 t %.1f)." % (
        josa(" + ".join(map(nm, c3["parts"])), "을를"), brief(c3), man(min(s3)),
        " 5개를 모두 통과합니다" if c3["j"]["ok"] else "에 미달합니다", c3["j"]["t"][0], c3["j"]["t"][1]))
    doc.li("장중만 운용(⑦)", "%s ½씩. %s, %s. 오버나잇을 구현하기 전의 대안입니다." % (josa(" + ".join(map(nm, c7["parts"])), "을를"), brief(c7), verdict(c7["j"])))
    doc.li("수익 확대(⑥)", "같은 자금을 장중과 야간에 번갈아 쓰면 %s입니다. 체결 가능 여부를 먼저 확인해야 합니다." % brief(c6))
    doc.li("%s 단독" % nm(A), "상승일 t %.1f, 승률 %.0f%%로 필수 조건%s." % (
        c1["j"]["t"][0], c1["j"]["wr"][0], "을 통과합니다" if c1["j"]["ok"] else "에 미달합니다. 단독 운용은 권하지 않습니다"))
    doc.li("단독 전략", "%d개 중 %d개만 통과합니다%s." % (len(keys), len(passed_keys),
           " (%s%s)" % (", ".join(map(nm, passed_keys[:8])), " 외" if len(passed_keys) > 8 else "") if passed_keys else ""))
    ref_total = sum(S[base15][cut:]) if base15 else sum(s1[cut:])
    base_label = "단순 4분할(%s)" % nm(base15) if base15 else nm(A)
    beaten = max(sum(v) for _n, v in moved) > ref_total
    doc.li("교체보다 고정", "최근 성과에 따른 교체와 조합 최적화는 워크포워드에서 %s." % (
        "일부가 %s보다 높았지만 규칙에 따라 편차가 큽니다" % base_label if beaten else "%s도 넘지 못했습니다" % base_label))
    doc.li("신뢰 한계", "%s장 %d일 결과입니다. 실매매 지연·슬리피지 실측이 먼저입니다." % ("하락" if cum_index < 0 else "상승", n))
    shown = [c for c in (c3, c7, c6, c2, c4, c1) if c]
    doc.table(["구성", "총손익(만원)", "MDD(만원)", "최악일(만원)", "승률", "필수 조건", "용도"],
              [[c["label"], man(sum(c["v"])), man(mdd(c["v"])), man(min(c["v"])), "%.0f%%" % winrate(c["v"]), verdict(c["j"]),
                c["use"] if c is not c1 or c["j"]["ok"] else "비권장"] for c in shown],
              [2900, 1100, 1000, 1100, 700, 900, 2046], {0: YELLOW})

    doc.h("2. 자료·시장 환경·판정 기준")
    n_trades = sum(len((data["recs"].get(d, {}).get(m) or {}).get("tr", [])) for d in dates for m in keys)
    doc.text("일별손익 %d개 전략%s과 거래내역 %s건을 분석했습니다. KOSPI는 전일 종가 대비 누적 %s%%, 일간 표준편차 %.1f%%입니다." % (
        len(keys) + same, " 중 손익이 같은 %d개를 뺀 %d개" % (same, len(keys)) if same else "", format(n_trades, ","), sign(cum_index * 100), vol * 100))
    month_rows = []
    for mo in sorted({d[:7] for d in dates}):
        ix = [i for i, d in enumerate(dates) if d.startswith(mo)]
        g = 1.0
        for i in ix:
            g *= 1 + market[i]["chg"]
        month_rows.append(["%d월" % int(mo[5:]), len(ix), sign((g - 1) * 100) + "%", sum(market[i]["up"] is True for i in ix),
                           sum(market[i]["up"] is False for i in ix), man(sum(s1[i] for i in ix)), man(sum(s3[i] for i in ix))])
    doc.table(["월", "거래일", "KOSPI(전일비)", "상승일", "하락일", "%s(만원)" % nm(A), "③(만원)"], month_rows, [1000, 1000, 1546, 1200, 1200, 1900, 1900])
    doc.li("상승·하락일", "장 마감 후의 평가 기준입니다. 당일 시가 대비 종가로 나눕니다(%d일: 상승 %d, 하락 %d).%s %d일 중 %d일은 전일 대비 방향과 반대입니다." % (
        n_open, len(reg.get("상승", [])), len(reg.get("하락", [])), " 시가 자료가 없는 %d일은 상승·하락 구분에서 뺐습니다." % (n - n_open) if n > n_open else "", n_open, against))
    doc.li("4구간", "상승일과 하락일을 각각 시간순으로 앞·뒤 절반으로 나눕니다(상승 %d·%d, 하락 %d·%d)." % tuple(
        len(reg.get(r, [])) for r in ("상승전", "상승후", "하락전", "하락후")))
    doc.li("급등·급락", "전일 종가 대비 ±2%% 이상인 날입니다(%d일)." % (len(reg.get("급등", [])) + len(reg.get("급락", []))))
    doc.li("필수 조건", "① 상승·하락일 평균 모두 흑자 ② 두 t값 모두 1.5 이상 ③ 4구간 모두 흑자 ④ 이익 상위 2일을 빼도 양쪽 흑자 ⑤ 양쪽 승률 50% 이상.")

    doc.h("3. 전략 계열별 성과")
    fam = {}
    for m in keys:
        fam.setdefault(family(m), []).append(m)
    info = {}
    for f, ms in fam.items():
        cs = [corr(S[x], S[y]) for x, y in combinations(ms, 2)]
        info[f] = (len(ms), median(total_of[m] for m in ms), median(mdd(S[m]) for m in ms), sum(total_of[m] > 0 for m in ms), sum(J[m]["ok"] for m in ms), mean(cs) if cs else None)
    ranked = sorted(info, key=lambda f: -info[f][1])
    doc.table(["계열", "개수", "총손익 중앙(만원)", "MDD 중앙(만원)", "흑자 수", "조건 통과", "계열 내 상관"],
              [[f, c, man(t), man(d), w, p, "-" if r is None else "%.2f" % r] for f in ranked for c, t, d, w, p, r in [info[f]]],
              [2746, 700, 1500, 1500, 900, 1200, 1200])
    good = sorted((f for f in ranked if info[f][4]), key=lambda f: -info[f][4] / float(info[f][0]))[:2]
    if good:
        doc.li("우수", "%s 계열이 필수 조건을 잘 지킵니다(%s)." % (", ".join(good), ", ".join("%d개 중 %d개 통과" % (info[f][0], info[f][4]) for f in good)))
    many = [f for f in ranked if info[f][0] >= 8 and info[f][4] <= info[f][0] // 10]
    if many:
        doc.li("중복", "%s만 통과합니다." % ", ".join("%s %d개 중 %d개" % (f, info[f][0], info[f][4]) for f in many[:3]))
    deep = [f for f in ranked if -info[f][2] >= amount * .12]
    if deep:
        doc.li("제외", "%s 계열은 MDD 중앙값이 원금의 %.0f~%.0f%%여서 제외합니다." % (
            "·".join(deep), min(-info[f][2] for f in deep) / amount * 100, max(-info[f][2] for f in deep) / amount * 100))

    doc.h("4. 개별 전략 상위 12")
    top = order[:12]
    rows, fills = [], {}
    for i, m in enumerate(top):
        v = S[m]
        cost = tick_cost(m)
        src = proxy.get(m, m)
        count = sum(map(len, trades(src))) if not is_night(m) else 0
        mark = "†" if src != m and count else ""
        rows.append([nm(m), man(sum(v)), man(mdd(v)), man(min(v)), "%.1f" % ratio(v), "%.0f%%" % winrate(v), count or "-",
                     man(sum(v) - sum(cost)) + mark if cost is not None and count else "-", verdict(J[m])])
        if m in (A, A1):
            fills[i] = YELLOW
    doc.table(["전략", "총손익", "MDD", "최악일", "손익/MDD", "승률", "거래", "+1틱 후", "조건"], rows, [2146, 950, 950, 950, 950, 750, 750, 1200, 900], fills)
    doc.note("금액 단위 만원. +1틱 후 = 슬리피지를 1틱 더 잡은 총손익(추정, 15:30 청산분 제외). † 하위 4전략 거래로 근사. - 거래내역 없음.")
    doc.li("", "총손익은 %s 가장 큽니다(%s만원, 필수 조건 %s).%s" % (josa(nm(order[0]), "이가"), man(total_of[order[0]]), verdict(J[order[0]]),
           " 통과 전략 중 최고는 %s(%s만원)입니다." % (nm(passed_keys[0]), man(total_of[passed_keys[0]])) if passed_keys and passed_keys[0] != order[0] else ""))
    drop = sorted(sum(tick_cost(m)) for m in top if not is_night(m) and tick_cost(m) is not None and sum(map(len, trades(proxy.get(m, m)))))
    if drop:
        doc.li("", "표의 전략은 1틱을 더 잡으면 %s~%s만원이 줄어듭니다." % (mag(drop[0]), mag(drop[-1])))

    cols = list(reg)
    widths = [1606] + [8140 // len(cols)] * len(cols)

    def regime_table(first, items):
        rows, fills = [], {}
        for i, (label, tag, v) in enumerate(items):
            got = [cell(tag, v, r) for r in cols]
            rows.append([label] + [g[0] for g in got])
            fills.update({(i, j + 1): g[1] for j, g in enumerate(got) if g[1]})
        doc.table([first] + cols, rows, widths, fills)

    def judge_table(first, items):
        rows, fills = [], {}
        pair = lambda f, x: " / ".join(f % y for y in x)
        k1 = lambda x: ["%.1f" % (y / 1e3) for y in x]
        for i, (label, v, j) in enumerate(items):
            row = [label]
            if first == "전략":
                row += [man(sum(v)), pair("%.1f", j["t"]), man(j["seg"]), " / ".join(k1(j["cut2"])), pair("%.0f%%", j["wr"])]
                col = {"t": 2, "seg": 3, "cut2": 4, "wr": 5}
            else:
                row += [" / ".join(k1(j["avg"])), pair("%.1f", j["t"]), man(j["seg"]), " / ".join(k1(j["cut2"])), pair("%.0f%%", j["wr"])]
                col = {"avg": 1, "t": 2, "seg": 3, "cut2": 4, "wr": 5}
            rows.append(row + [verdict(j)])
            fills.update({(i, col[x]): NEG for x in j["fail"] if x in col})
        head = [first, "총손익(만원)" if first == "전략" else "상승/하락 평균(천원)", "t 상/하", "4구간 최소(만원)", "상위2일 제외 상/하(천원)", "승률 상/하", "판정"]
        doc.table(head, rows, [1800, 1400, 1100, 1200, 1700, 1346, 1200], fills)

    listed = list(dict.fromkeys([A] + passed_keys[:10] + [D]))
    doc.h("5. 국면별 성과")
    doc.text("하루 평균 손익(천원). *는 부트스트랩 95% 구간이 0을 벗어난 값이며, 표시가 없으면 0과 구분되지 않습니다.")
    regime_table("전략", [(nm(m), m, S[m]) for m in listed])
    doc.h("필수 조건 판정 (단독 전략)", 2)
    judge_table("전략", [(nm(m), S[m], J[m]) for m in sorted(listed, key=lambda m: (not J[m]["ok"], -total_of[m]))])
    doc.note("통과 전략 %d개%s와 비교용 %s·%s입니다. 붉은 칸이 미달 항목입니다." % (
        len(passed_keys), "(상위 10개 표시)" if len(passed_keys) > 10 else "", nm(A), nm(D)))

    doc.h("6. 구성 전략")
    doc.h("6.1 분산 근거 (일손익 상관)", 2)
    mem = list(dict.fromkeys(m for m in (A, A1, base15, "s15c" if "s15c" in S else None, D) if m))
    fills = {}
    table = []
    for i, x in enumerate(mem):
        row = [nm(x)]
        for j, y in enumerate(mem):
            r = corr(S[x], S[y])
            row.append("%.2f" % r if r >= 0 else "−%.2f" % -r)
            if abs(r) < .2:
                fills[i, j + 1] = SIG
        table.append(row)
    doc.table([""] + [nm(m) for m in mem], table, [2246] + [1500] * len(mem), fills)
    night_corr = corr(S[A], S[D])
    doc.text("장중 전략과 %s의 상관은 %.2f입니다. %s" % (nm(D), night_corr, "보유 시간대가 달라 낙폭이 서로 상쇄됩니다." if abs(night_corr) < .2 else "상관이 있어 분산 효과가 제한적입니다."))
    doc.h("6.2 후보 비교", 2)
    later = "뒤 %d일" % (n - cut)
    rows = [[c["label"], man(sum(c["v"])), man(mdd(c["v"])), man(min(c["v"])), "%.1f" % ratio(c["v"]), "%.0f%%" % winrate(c["v"]),
             man(sum(c["v"][cut:])), "-" if c["plus"] is None else man(c["plus"])] for c in cands]
    rows.append(["비교: %d개 전략 균등" % len(keys), man(sum(equal)), man(mdd(equal)), man(min(equal)), "%.1f" % ratio(equal), "%.0f%%" % winrate(equal), man(sum(equal[cut:])), "-"])
    doc.table(["구성", "총손익", "MDD", "최악일", "손익/MDD", "승률", later, "+1틱 후"], rows, [3446, 900, 850, 850, 950, 750, 1000, 1000], {cands.index(c3): YELLOW})
    doc.note("금액 단위 만원. ①~④는 %d만원을 비율대로 나눔. ⑤⑥은 장중 %d만원을 청산 후 야간에 다시 투입(손익 합산). %s = %d~%d일차. +1틱은 장중 전략만 적용(오버나잇은 단일가 주문 가정)." % (
        amount // 10000, amount // 10000, later, cut + 1, n))
    doc.h("6.3 필수 조건 판정 (구성)", 2)
    judge_table("구성", [(c["short"], c["v"], c["j"]) for c in cands] + [("비교: %d개 전략 균등" % len(keys), equal, judge(equal, reg))])
    doc.text("후보의 국면별 하루 평균 손익(천원)", bold=True, after=80)
    regime_table("구성", [(c["short"], c["label"], c["v"]) for c in (c1, c2, c3, c7, c6)])
    labels = [d[5:] for d in dates]
    lines = [(c["short"] if c is not c1 else c1["short"] + " 단독", c["v"], color) for c, color in ((c1, NAVY), (c2, "2E8B57"), (c3, "C55A11"), (c6, "7030A0"))] + [("전 전략 균등", equal, "999999")]
    cums = [(nme, [x / 1e3 for x in accumulate(v)], col) for nme, v, col in lines]
    downs = [(nme, [x - max(0.0, p) for x, p in zip(c, accumulate(c, max))], col) for nme, c, col in cums]
    doc.para(doc.drawing(cumulative_chart(labels, cums, [d["close"] for d in market]), 6100000, 3000000), ppr='<w:keepNext/>')
    doc.para(doc.drawing(drawdown_chart(labels, downs[:-1]), 6100000, 1400000), ppr='<w:keepNext/>')
    doc.note("위: 누적손익과 KOSPI(점선). 아래: 고점 대비 낙폭.")

    doc.h("6.4 주의: 특정일·특정 전략 쏠림", 2)
    dv = S[D]
    tops = sorted(range(n), key=lambda i: -dv[i])[:3]
    rest = [x for i, x in enumerate(dv) if i not in tops]
    if sum(dv) > 0:
        doc.li(nm(D), "총손익의 %.0f%%가 %s 하루, %.0f%%가 상위 3일에서 나왔습니다. 상위 3일을 빼면 %s만원, MDD %s만원입니다." % (
            dv[tops[0]] / sum(dv) * 100, dates[tops[0]][5:], sum(dv[i] for i in tops) / sum(dv) * 100, man(sum(rest)), man(mdd(rest))))
    t3 = sum(sorted(s3, reverse=True)[:3])
    if sum(s3) > 0:
        s7 = c7["v"]
        doc.li("③·⑦", "상위 3일 비중은 ③ %.0f%%, ⑦ %.0f%%입니다. ③은 그 3일을 빼도 %s만원입니다. %s 비중은 ⅓을 넘기지 않는 편이 안전합니다." % (
            t3 / sum(s3) * 100, sum(sorted(s7, reverse=True)[:3]) / sum(s7) * 100 if sum(s7) else 0, man(sum(s3) - t3), nm(D)))
    # 4분할 전략(조합4개 계열)은 4번째 레그가 A1 이므로 amom_a1 과 함께 담으면 A1 이 겹친다.
    if A in ("s15", "M:B", "M:2", "M:1", "M:1+2") and A1 == "amom_a1":
        when = " (지수/0.2%% 전환이 없는 날 기준)" if A in ("M:1", "M:1+2") else ""
        doc.li("③·⑦의 %s 중복" % nm(A1), "%s 안에 %s 규칙이 ¼ 들어 있습니다. 합치면 실질 비중%s은 ③에서 %s %.1f%%, 1.개외기/수급·2.개반외기/수급·3.개반/수급 각 %.1f%%, %s %.1f%%이고, ⑦에서 %s %.1f%%, 나머지 세 레그 각 %.1f%%입니다. %s 학습 최적값(낙관적)이어서, 낮게 보려면 ②를 택하십시오." % (
            nm(A), nm(A1), when, nm(A1), 100 / 3.0 + 100 / 12.0, 100 / 12.0, nm(D), 100 / 3.0, nm(A1), 62.5, 12.5, josa(nm(A1), "은는")))

    doc.h("7. 교체·과최적화 검증")
    doc.text("%d~%d일차(%d일)를 대상으로 5일마다 그 시점까지의 자료만 써서 전략을 다시 골랐습니다." % (cut + 1, n, n - cut))
    labels = [r[0] for r in all_rules]
    colors = [NAVY] * len(fixed) + ["A6A6A6"] * (len(all_rules) - len(fixed))
    left = doc.drawing(bar_chart("총손익 (천원)", labels, [sum(v) / 1e3 for _l, v in all_rules], colors), 3750000, 3100000)
    right = doc.drawing(bar_chart("MDD 크기 (천원)", labels, [-mdd(v) / 1e3 for _l, v in all_rules], colors, False), 2350000, 3100000)
    doc.para(left + right)
    fx = [sum(v) for _l, v in fixed]
    mv = [sum(v) for _l, v in moved]
    doc.li("", "고정 구성은 %s~%s만원입니다. 다만 고정 대상은 전체 결과를 보고 골랐으므로 유리한 비교입니다." % (man(min(fx)), man(max(fx))))
    trio = mv[-2:]
    above = sum(v > ref_total for v in mv)
    doc.li("", "재선정 규칙은 %s~%s만원으로, %s(%s만원)를 넘은 규칙이 %s. 3개 조합 최적화(샤프 기준)는 %s~%s만원이었습니다." % (
        man(min(mv)), man(max(mv)), base_label, man(ref_total), "%d개 있습니다" % above if above else "없습니다", man(min(trio)), man(max(trio))))
    cv = [sum(v) for v in cond_rules]
    doc.li("", "전일 지수 방향·변동폭·손익에 따라 갈아타는 규칙은 %s~%s만원으로 %s 고정(%s만원)%s." % (
        man(min(cv)), man(max(cv)), nm(A), man(sum(S[A][cut:])), "에 못 미쳤습니다" if max(cv) < sum(S[A][cut:]) else "을 넘은 것이 있습니다"))
    half = [mean(s3[:n // 2]), mean(s3[n // 2:])]
    if half[0] > 0:
        doc.li("", "③의 하루 평균 손익은 전반 %.1f천 → 후반 %.1f천원(유지율 %.0f%%)입니다." % (half[0] / 1e3, half[1] / 1e3, half[1] / half[0] * 100))
    r5, r10 = retention(S, keys, 5), retention(S, keys, 10)
    if r5 is not None and r10 is not None:
        chance = 5.0 / len(keys)
        doc.li("", "랭킹 유지 점검에서 수익 TOP5 유지율은 5일 %.0f%%, 10일 %.0f%%입니다(무작위 %.0f%%)." % (r5 * 100, r10 * 100, chance * 100))
    lo, hi = pct(boot_sum(s1), .025), pct(boot_sum(s1), .975)
    w, (d1, d2), pbo, eff = tests["white"], tests["dsr"], tests["pbo"], tests["effective"]
    doc.table(["검정", "결과", "해석"], [
        ["White Reality Check (%d개 중 최고 > 0)" % len(keys), "p = %.3f" % w, "현금 대비로는 우연 이상" if w < .05 else "우연과 구분되지 않음"],
        ["Deflated Sharpe, %s" % nm(A), "%.2f (시도 %d회) / %.2f (10만회, 보수적)" % (d1, len(keys), d2), "시도 횟수를 크게 보면 유의성 소멸" if d2 < .95 <= d1 else "보수적으로 봐도 유의" if d2 >= .95 else "유의하다고 보기 어려움"],
        ["PBO, 단일 전략 선정 (8블록)", "샤프 %.2f / 손익 %.2f" % (pbo["sharpe"], pbo["total"]), "선정 기준은 손익보다 샤프가 안정적" if pbo["sharpe"] < pbo["total"] else "선정 기준은 샤프보다 손익이 안정적" if pbo["total"] < pbo["sharpe"] else "두 기준이 비슷"],
        ["실질 독립 전략 수", "약 %.1f개" % eff, "%d개 대부분이 서로 겹침" % len(keys) if eff < len(keys) / 3.0 else "서로 다른 전략이 많음"],
        ["%s 총손익 95%% 구간" % nm(A), "%s ~ %s만원" % (man(lo), man(hi)), "5일 블록 부트스트랩"]], [3400, 2800, 3546])

    doc.h("8. 운용안 (③)")
    day_parts = [m for m in c3["parts"] if not is_night(m)]
    doc.table(["시각", "동작"], [["09:00 시가 단일가", "%s 보유분 청산" % nm(D)], ["장중", "%s 매매 후 당일 청산 (실매매 15:25, 백테스트 15:30)" % ", ".join(map(nm, day_parts))],
              ["15:20~15:30 종가 단일가", "%s 신호가 있으면 매수" % nm(D)]], [2600, 7146], left=(0, 1))
    doc.li("구현", "실매매(main_trading.py) 전략 목록에 %s 있는지(이식 여부) 먼저 확인하십시오." % josa("·".join(map(nm, c3["parts"])), "이가"))
    doc.li("청산 분리", "실매매의 15:25 전량 청산이 %s 보유분까지 팔지 않도록 분리해야 합니다." % nm(D))
    doc.li("자금 재사용", "⑥은 장중분을 15:20 전에 청산해야 그 대금을 종가 매수에 쓸 수 있습니다.")
    tried, better = 0, []
    for m in ("s15a", "s15b", "s15c", "amom_a1"):
        if m not in S or not any(trades(m)):
            continue
        for limit in (5000, 10000, 15000):
            kept = []
            for day in trades(m):
                real, ok = [], 0.0
                for t in day:
                    if sum(p for o, p in real if o <= t[1]) > -limit * amount / 1e6:
                        real.append((t[2], t[4]))
                        ok += t[4]
                kept.append(ok)
            full = [sum(t[4] for t in day) for day in trades(m)]
            tried += 1
            if sum(kept) >= sum(full) and mdd(kept) > mdd(full):
                better.append("%s %s원" % (nm(m), format(int(limit * amount / 1e6), ",")))
    if tried:
        doc.li("손실한도", "1.개외기/수급·2.개반외기/수급·3.개반/수급·4.지수/1.0%%에 일 실현손실 한도(5천~1.5만원, 100만원 기준)를 적용한 %d가지 중 손익을 지키면서 낙폭을 줄인 것은 %d가지입니다%s. %s" % (
            tried, len(better), " (%s)" % ", ".join(better[:4]) if better else "", "일관된 개선이 없어 도입을 보류합니다." if len(better) < tried / 2 else "전진검증에서 함께 관찰합니다."))
    doc.h("9. 전진검증 계획")
    fwd = min(40, n)
    paths = boot_paths((s3 * (40 // n + 1))[:max(fwd, 1)] if n < 40 else s3, 1000)
    paths = [p[:40] for p in paths]
    ref = pct(sorted(map(sum, paths)), .05)
    dd_ok = pct(sorted(-mdd(p) for p in paths), .95)
    dd_stop = max(-mdd(s3) * 2, dd_ok)
    doc.text("구성·규칙을 동결하고 %s 이후 40거래일을 관찰합니다. 비교군은 ⑦, ②, %s 단독입니다." % (dates[-1], nm(A)))
    doc.table(["항목", "통과", "중단·재검토"], [
        ["누적손익", "40일 > 0 (참고선 %s만원)" % man(ref), "20일 누적 < 0"],
        ["낙폭", "MDD %s만원 이내" % mag(dd_ok), "MDD %s만원 초과" % mag(dd_stop)],
        ["방향성", "상승·하락일 평균과 4구간 모두 흑자", "한쪽 평균이 음수"],
        ["체결", "평균 슬리피지 1틱 이내", "평균 2틱 이상"]], [1800, 4000, 3946])
    doc.note("③ 기준. 참고선 %s만원과 MDD %s만원은 40일 부트스트랩의 5%%·95%% 분위, %s만원은 %s입니다." % (
        man(ref), mag(dd_ok), mag(dd_stop), "백테스트 MDD의 2배" if -mdd(s3) * 2 >= dd_ok else "95% 분위와 같은 값"))

    doc.h("10. 한계")
    if cum_index < -.05:
        doc.li("", "상승 추세장은 검증되지 않았습니다. 상승일은 %d일뿐이고 하락장 속 반등이 많습니다." % len(reg.get("상승", [])))
    else:
        doc.li("", "%d거래일 표본이며 표본 밖 국면은 검증되지 않았습니다." % n)
    doc.li("", "전략 설명에 '35거래일 표본에서 고른 조합', '학습 최적값' 표기가 있어 설계 자체가 이 기간에 맞춰졌을 수 있습니다.")
    doc.li("", "③·⑦은 결과를 본 뒤 고른 구성이고 판정도 같은 표본 안입니다. 노출보정초과(방향 운 제거)는 계산하지 않았습니다.")
    qty = {s: {round(max((t[3] for t in (data["recs"].get(d, {}).get(m) or {}).get("tr", []) if t[0] == s), default=0), 2) for d in dates for m in keys} - {0} for s in "LI"}
    if n >= 5 and len(qty["L"]) == 1 and len(qty["I"]) > 1:
        doc.li("확인 필요", "거래내역의 KODEX200 최대 수량이 매일 같고 인버스만 날마다 다릅니다. 가격 변화에 따라 KODEX200 투입금이 원금에서 벗어날 수 있으니 엔진의 수량 계산을 확인하십시오.")
    doc.li("", "오버나잇 갭 손실은 표본의 최악(%s만원)보다 커질 수 있고, 부트스트랩은 같은 분포를 가정해 낙관적입니다." % man(min(S[D])))

    doc.h("부록 A. 필수 조건 통과 조합 탐색 (참고)")
    total_text = "약 %.0f만" % (combos / 1e4) if combos >= 10000 else "%d" % combos
    doc.text("%d개에서 1~4개를 균등 결합한 %s 조합 중 %s개가 통과했습니다. 아래는 사후 선택이므로 같은 성과를 기대하면 안 됩니다." % (
        len(keys), total_text, "%.1f만" % (n_pass / 1e4) if n_pass >= 10000 else format(n_pass, ",")))
    rows = [[title, " + ".join(map(nm, got[0])), man(got[1]), man(got[2]), "%.1f / %.1f" % (got[3][0] / 1e3, got[3][1] / 1e3)]
            for title, key in (("약한 쪽 평균 최대", "weak"), ("총손익 최대", "total"), ("MDD 최소†", "mdd"), ("손익/MDD 최대†", "ratio"))
            if key in found for got in [found[key]]]
    if rows:
        doc.table(["목적", "구성", "총손익", "MDD", "상승/하락(천원/일)"], rows, [1800, 4346, 1000, 1000, 1600], left=(0, 1))
        doc.note("† 총손익 %d만원 이상 조건. 금액 단위 만원. MDD는 일 누적손익 기준, 부트스트랩은 5일 블록." % (amount // 40000))
    else:
        doc.text("필수 조건을 모두 통과하는 조합이 없습니다.")
    if extra:
        extra(doc)
    doc.save(path)


# ======================================================================
# 원본: report_rank.py
# 전략 랭킹 점검 레포트(Word). '전략_랭킹_점검_레포트_2026-12-28_개정2' 양식. 숫자·판정은 저장 시점 자료로 계산한다.
# 표준 라이브러리 + report_docx(문서·차트 도구)만 사용. 금액 단위 만원.
# ======================================================================
u = lambda x: "%.1f" % (x / 1e4)                       # 원 -> 만원
pc = lambda x: "%.0f%%" % (100 * x)
rat = lambda v: sum(v) / -mdd(v) if mdd(v) else 0.0
COLORS = ("1F4E79", "C55A11", "2E8B57", "7030A0", "C00000", "BF9000", "00B0F0", "7F7F7F", "FF66CC")
COMBINED = ("s15", "M:B", "M:1", "M:2", "M:1+2")
PROXY = {"M:B": "s15", "M:2": "s15", "M:A1": "amom_a1", "M:A2": "amom", "M:B-1": "s15a", "M:B-2": "s15b", "M:B-3": "s15c"}
NAMES3 = ("수익형", "균형형", "방어형")


# ------------------------------------------------------------------ 차트
def line_chart(cats, series, ytitle, marks=False, hilo=False):
    """series = [(이름, 값, 색)]. marks=True 면 선 없이 점만(신뢰구간)."""
    body = _line([(i, (n, v, c, 15875, False)) for i, (n, v, c) in enumerate(series)], cats, (1, 2))
    if marks:
        for _n, _v, c in series:
            body = body.replace('<a:ln w="15875">%s</a:ln></c:spPr><c:marker><c:symbol val="none"/></c:marker>' % _docx_fill(c),
                                '<a:ln w="15875"><a:noFill/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="6"/><c:spPr>%s</c:spPr></c:marker>' % _docx_fill(c), 1)
    if hilo:
        body = body.replace('<c:marker val="1"/>', '<c:hiLowLines/><c:marker val="1"/>')
    step = max(1, len(cats) // 8)
    skip = '<c:tickLblSkip val="%d"/><c:tickMarkSkip val="%d"/>' % (step, step)
    return _space(body + _axis("catAx", 1, 2, "b", extra=skip) + _axis("valAx", 2, 1, "l", ytitle, True), True)


def column_chart(cats, series, ytitle):
    body = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr>%s</c:spPr><c:invertIfNegative val="0"/>%s%s</c:ser>' % (
        i, i, _name(n), _docx_fill(c), _cat(cats), _val(v)) for i, (n, v, c) in enumerate(series))
    plot = '<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>%s<c:axId val="1"/><c:axId val="2"/></c:barChart>' % body
    return _space(plot + _axis("catAx", 1, 2, "b") + _axis("valAx", 2, 1, "l", ytitle, True), True)


def scatter_chart(series, xtitle, ytitle):
    """series = [(이름, [(x, y)], 색, 점 크기)]."""
    def ref(tag, v):
        return '<c:%s><c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="%d"/>%s</c:numLit></c:%s>' % (
            tag, len(v), "".join('<c:pt idx="%d"><c:v>%.3f</c:v></c:pt>' % p for p in enumerate(v)), tag)
    body = "".join('<c:ser><c:idx val="%d"/><c:order val="%d"/>%s<c:spPr><a:ln><a:noFill/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="%d"/>'
                   '<c:spPr>%s</c:spPr></c:marker>%s%s<c:smooth val="0"/></c:ser>' % (i, i, _name(n), s, _docx_fill(c), ref("xVal", [p[0] for p in pts]), ref("yVal", [p[1] for p in pts]))
                   for i, (n, pts, c, s) in enumerate(series))
    plot = '<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>%s<c:axId val="1"/><c:axId val="2"/></c:scatterChart>' % body
    return _space(plot + _axis("valAx", 1, 2, "b", xtitle) + _axis("valAx", 2, 1, "l", ytitle, True), True).replace('val="nextTo"', 'val="low"')


# ------------------------------------------------------------------ 개인반대 필터
_study = [None, None]      # (자료 지문, 결과)


def filter_study(days):
    """같은 자료면 앞서 계산한 결과를 쓴다(추격금지 ON·OFF 레포트가 같은 분봉으로 같은 검증을 한다)."""
    stamp = hashlib.md5(repr([(d["date"], d["m0"], d["n"], d["p"], d["idx"], d["k"], d["inv"]) for d in days]).encode()).digest()
    if _study[0] != stamp:
        _study[:] = stamp, _filter_study(days)
    return _study[1]


def _filter_study(days):
    """직전 W분 개인 순매수 감소->KODEX200, 증가->인버스. 72개 설정 x 필터 4종 x 3회 확인 여부."""
    n = len(days)
    pre = []
    for d in days:
        base = d["m0"]
        at = [min(d["n"] - 1, max(0, 540 + t - base)) for t in range(392)]      # t = 09:00 기준 분
        p, x, k, v = ([d[c][i] for i in at] for c in ("p", "idx", "k", "inv"))
        up, cr = [0] * 392, [False] * 392
        for t in range(30, 361):
            up[t] = (x[t] > x[t - 30]) - (x[t] < x[t - 30])
            cr[t] = corr(p[t - 30:t + 1], x[t - 30:t + 1]) > 0
        pre.append((p, k, v, up, cr))

    def sells(y_list, slip):
        """분마다 팔 때 받는 값(slip 호가 불리). 값이 없으면 0, 비교에서 빠지는 값(NaN)은 inf."""
        out = [y - slip * (1 if y < 2000 else 5) if y else 0.0 for y in y_list]
        return [q if q == q else inf for q in out]

    low = [[(sells(k, slip), sells(v, slip)) for slip in (0, 1)] for _p, k, v, _u, _c in pre]     # [날][slip][롱/인버스]

    def sim(i, j, W, step, stop, fi, fc, confirm, slip=1):
        p, k, v, _u, _c = pre[i]
        up, cr = pre[j][3], pre[j][4]                        # j != i 면 다른 날의 필터
        pos, ent, got, num, last, run, plus = 0, 0.0, 0.0, 0, 0, 0, [[], []]

        def px(side, t, sell):
            y = (k if side > 0 else v)[t]
            if not y:
                return 0.0
            tick = slip * (1 if y < 2000 else 5)
            return y - tick if sell else y + tick

        def close(t):
            nonlocal pos, got, num
            q = px(pos, t, True)
            if ent and q:
                r = q / ent - 1
                got += r
                plus[pos < 0].append(r)
                num += 1
            pos = 0

        sell = low[i][slip]
        for t in range(30, 361, step):
            if pos and stop and ent:
                # 직전 평가 뒤 어느 분이든 손절선에 닿았는가 = 그 구간의 가장 낮은 매도값이 닿았는가
                if min(sell[pos < 0][t - step + 1:t + 1]) / ent - 1 <= -stop:
                    close(t)
            d = p[t] - p[max(0, t - W)]
            tg = -1 if d > 0 else 1 if d < 0 else 0
            run, last = (run + 1 if tg == last else 1), tg
            if not tg or tg == pos or (confirm and run < 3):
                continue
            if fi and up[t] != tg:
                continue
            if pos:
                close(t + 1)
            if fc and cr[t]:
                continue
            pos, ent = tg, px(tg, t + 1, False)
        if pos:
            close(389)
        return got * 100.0, num, plus                        # 만원(설정당 100만원)

    grid = [(W, s, st) for W in (10, 20, 30, 40, 50, 60) for s in (5, 10, 15, 30) for st in (0, .005, .01)]
    kinds = (("필터 없음", False, False), ("지수 30분", True, False), ("상관 30분", False, True), ("둘 다", True, True))
    out = {}
    for confirm in (False, True):
        for name, fi, fc in kinds:
            daily, num, cfg, sides = [0.0] * n, 0, [], [[], []]
            for g in grid:
                tot = 0.0
                for i in range(n):
                    r, c, plus = sim(i, i, *g, fi, fc, confirm)
                    daily[i] += r / len(grid)
                    tot += r
                    num += c
                    sides[0] += plus[0]
                    sides[1] += plus[1]
                cfg.append(tot)
            free = sum(sim(i, i, *g, fi, fc, confirm, 0)[0] for g in grid for i in range(n)) / len(grid) if not confirm else None
            p = None
            if (fi or fc) and n > 2:
                shifts = range(1, n, max(1, n // 20))
                hit = sum(sum(sim(i, (i + s) % n, *g, fi, fc, confirm)[0] for g in grid[::4] for i in range(n)) / len(grid[::4])
                          >= mean(cfg[::4]) for s in shifts)
                p = hit / float(len(shifts))
            out[name, confirm] = dict(daily=daily, num=num / len(grid), cfg=cfg, free=free, p=p, sides=[mean(x) * 1e4 for x in sides])
    return out


# ------------------------------------------------------------------ 본문
def rank_make(path, data, other, px, amount, cond, src_path=None, cache_dir=None, progress=None, doc=None):
    say = progress or (lambda s: None)
    say("레포트 계산 중")
    market = data["market"]
    dates = [d["date"] for d in market]
    n = len(dates)
    if n < 24:
        raise ValueError("거래일이 24일 이상 필요합니다")
    ups = [bool(d["up"]) for d in market]
    now = "ON" if data.get("chase") else "OFF"
    states = {now: data}
    if other:
        states["OFF" if now == "ON" else "ON"] = dict(data, recs={d: other["recs"].get(d, {}) for d in dates}, capital=other["capital"])

    # 계열 = (전략, 추격금지). 손익이 같으면 하나
    S, info, seen = {}, {}, set()
    loaded = {f: load_series(d, amount / d["capital"]) for f, d in sorted(states.items(), reverse=True)}
    for flag, (series, names, _same) in loaded.items():
        for key, v in series.items():
            sig = tuple(round(x) for x in v)
            if sig in seen:
                continue
            seen.add(sig)
            twin = [s[key] for f, (s, _n, _m) in loaded.items() if f != flag and key in s]
            name = names[key] + ("(%s)" % flag if twin and any(abs(a - b) > .5 for a, b in zip(v, twin[0])) else "")
            S[name], info[name] = v, (key, flag)
    if not S:
        raise ValueError("계산할 전략이 없습니다")
    total = {m: sum(v) for m, v in S.items()}
    order = sorted(S, key=total.get, reverse=True)
    win = [m for m in order if total[m] > 0]
    if len(win) < 4:
        raise ValueError("흑자 전략이 4개 이상 필요합니다")

    cache = {}

    def trades(m):
        """날짜별 [(상품, 진입, 청산, 수량, 손익, 매수금액)]. 금액은 원."""
        if m not in cache:
            key, flag = info[m]
            d, k = states[flag], amount / states[flag]["capital"]
            src = key if any(((d["recs"].get(x, {}).get(key) or {}).get("tr")) for x in dates) else PROXY.get(key, key)
            out = []
            for day in dates:
                got = []
                for t in day_trades(d, px, src, day, amount, k):
                    p, price = px.get(day), 0
                    if p:
                        h = t[1].split(":")
                        i = max(bisect_right(p[0], int(h[0]) * 3600 + int(h[1]) * 60 + 59) - 1, 0)
                        price = (p[1] if t[0] == "L" else p[2])[i] or 0
                    got.append(t + (t[3] * price,))
                out.append(got)
            cache[m] = out
        return cache[m]

    has = lambda m: any(trades(m))
    night = lambda m: is_night(info[m][0])
    live = lambda m: "미지원" if night(m) else "합산형" if info[m][0] in COMBINED or "최적" in m else "가능"
    single = [m for m in win if live(m) == "가능" and not info[m][0].startswith("M:") and has(m)]
    if len(single) < 3:
        single = [m for m in win if not night(m)][:8]
    clash = lambda m, g: any(strategy_score.conflict(info[m][0], info[x][0]) for x in g)
    mix = lambda g: [mean(x) for x in zip(*(S[m] for m in g))]

    # 조합: 수익 상위 2 -> 손익/MDD 가 가장 좋아지는 전략을 하나씩 추가
    picks = []
    for m in single:
        if len(picks) < 2 and not clash(m, picks):
            picks.append(m)
    groups = [list(picks)]
    for _ in range(2):
        g = groups[-1]
        cand = [m for m in single[:40] if not clash(m, g)]
        if not cand:
            break
        groups.append(g + [max(cand, key=lambda m: rat(mix(g + [m])))])
    bal = groups[min(1, len(groups) - 1)]
    balv = mix(bal)

    def extra(m, bp_k, bp_i):
        """추가 왕복 비용을 뺀 일손익. 거래내역 없으면 None."""
        if not has(m):
            return None
        return [s - sum(t[5] * (bp_k if t[0] == "L" else bp_i) / 1e4 for t in day) for s, day in zip(S[m], trades(m))]

    def scen(g, bp_k, bp_i):
        vs = [extra(m, bp_k, bp_i) for m in g]
        return None if any(v is None for v in vs) else sum(sum(v) for v in vs) / len(vs)

    opt = lambda x: "-" if x is None else u(x)
    up_sum = lambda v: sum(x for x, q in zip(v, ups) if q)
    dn_sum = lambda v: sum(x for x, q in zip(v, ups) if not q)
    third = lambda v: [sum(v[n * p // 3:n * (p + 1) // 3]) for p in range(3)]
    month = dates[-1][:7]
    last_ix = [i for i, d in enumerate(dates) if d.startswith(month)]
    last_of = lambda v: sum(v[i] for i in last_ix)
    mlabel = "%d월" % int(month[5:])
    labels = [d[5:] for d in dates]
    lab = ["%s: %s" % (NAMES3[i], " + ".join(g)) for i, g in enumerate(groups)]

    say("통계 검정")
    white = statistics_tests(S, list(S), order[0])["white"]
    cost_all = {m: extra(m, 4, 11) or S[m] for m in S}
    white_c = statistics_tests(cost_all, list(S), order[0])["white"]

    say("조합 검증")
    cut = n * 2 // 3
    pool, got_keys = [], set()
    for m in single:
        if info[m][0] not in got_keys:
            got_keys.add(info[m][0])
            pool.append(m)
    found = []
    for a, b, c in combinations(pool, 3):
        v = [(x + y + z) / 3 for x, y, z in zip(S[a], S[b], S[c])]
        found.append((rat(v[:cut]), mean(v[:cut]), mean(v[cut:]), sum(v[cut:])))
    best50 = sorted(found, reverse=True)[:50]

    walk = []
    for look in (10, 20):
        for top in (1, 3, 5):
            for hold in (1, 5, 10):
                for f in (sum, rat):
                    got = []
                    for s in range(20, n, hold):
                        ms = sorted(win, key=lambda m: -f(S[m][s - look:s]))[:top]
                        got += mix(ms)[s:s + hold]
                    walk.append(sum(got))

    doc = Doc() if doc is None else doc
    fig = [0]

    def chart(xml, caption, h=2900000):
        fig[0] += 1
        doc.para(doc.drawing(xml, 6000000, h), ppr='<w:keepNext/>')
        doc.note("그림 %d. %s" % (fig[0], caption))

    T = lambda head, rows, widths, fills=None: doc.table(head, rows, widths, fills)
    combo_head = ["조합 (동일 비중)", "손익", "MDD", "상승일", "하락일", "보수 / 극단"]

    def combo_row(label, g):
        v = mix(g)
        return [label, u(sum(v)), u(mdd(v)), u(up_sum(v)), u(dn_sum(v)), "%s / %s" % (opt(scen(g, 4, 11)), opt(scen(g, 10, 20)))]

    W = [3600, 900, 900, 900, 900, 1800]
    doc.para(run("전략 랭킹 점검 레포트"), "Title")
    doc.note("%s · %s · 단위: 만원 (전략당 %d만원)" % (dates[-1], cond, amount // 10000))

    # ---------------- 결론
    doc.h("결론")
    top1 = order[0]
    doc.li("권장 조합은 %s" % NAMES3[min(1, len(groups) - 1)], "%s, 동일 비중. 손익 %s만, MDD %s만." % (" + ".join(bal), u(sum(balv)), u(mdd(balv))))
    doc.li("1위 %s" % top1, "%d개 계열 중 최고를 고른 효과를 감안한 p=%.3f입니다. 적자 전략이 빠진 만큼 낙관적인 값입니다." % (len(S), white))
    if best50:
        a0, a1 = mean([x[1] for x in best50]), mean([x[2] for x in best50])
        doc.li("미래 수익은 낮아질 수 있음", "앞 %d일로 고른 상위 조합의 일평균 손익은 뒤 %d일에 %s만에서 %s만으로 %s." % (
            cut, n - cut, "%.2f" % (a0 / 1e4), "%.2f" % (a1 / 1e4), "%.0f%% 줄었습니다" % (100 * (1 - a1 / a0)) if 0 < a1 < a0 or a1 <= 0 < a0 else "줄지 않았습니다"))
    doc.li("전략 교체", "교체 규칙 %d개의 뒤 %d일 중앙값은 %s만, 같은 기간 %s 고정은 %s만(사후 선택)입니다." % (
        len(walk), n - 20, u(median(walk)), NAMES3[min(1, len(groups) - 1)], u(sum(balv[20:]))))
    doc.li("증액", "60거래일 검증 뒤에 판단하십시오. 20거래일은 체결 점검용입니다.")
    T(combo_head, [combo_row(l, g) for l, g in zip(lab, groups)], W, {1: YELLOW} if len(groups) > 1 else None)
    cum = [(NAMES3[i], [sum(mix(g)[:j + 1]) / 1e4 for j in range(n)], COLORS[i]) for i, g in enumerate(groups)]
    chart(line_chart(labels, cum, "누적손익 (만원)"), "누적손익")
    down = [(nm, [x - max(0.0, max(v[:j + 1])) for j, x in enumerate(v)], c) for nm, v, c in cum]
    chart(line_chart(labels, down, "낙폭 (만원)"), "낙폭", 1700000)

    # ---------------- 전제
    doc.h("분석 전제와 검증")
    bad = sum(1 for m in win if has(m) and info[m][0] not in PROXY and abs(sum(t[4] for day in trades(m) for t in day) - total[m]) > 100)
    doc.li("자료 정합성", "흑자 %d개 전략의 일별 손익 합과 거래내역 합을 대조했습니다. 100원 넘는 차이 %d건." % (len(win), bad))
    doc.li("조건", "%s. 거래내역이 없는 전략의 비용·거래 항목은 '-'입니다." % cond)
    doc.li("상승일·하락일", "장 마감 후에만 알 수 있는 구분입니다(상승 %d, 하락 %d)." % (sum(ups), n - sum(ups)))
    count = lambda kk, ki: sum(1 for m in win if (scen([m], kk, ki) or 0) > 0)
    T(["시나리오", "원자료에 더한 왕복 비용", "흑자 전략 수 (%d개 중)" % len(win)],
      [["기준", "없음", len(win)], ["보수", "KODEX200 4bp · 인버스 11bp", count(4, 11)], ["극단", "KODEX200 10bp · 인버스 20bp", count(10, 20)]], [2000, 4600, 2600])

    # ---------------- 1
    doc.h("1. 실제 수익을 가장 많이 만드는 전략")
    top9 = order[:9]
    T(["전략", "기준", "보수", "극단", "MDD", "상위5일 제외", "실매매"],
      [[m, u(total[m]), opt(scen([m], 4, 11)), opt(scen([m], 10, 20)), u(mdd(S[m])), u(sum(sorted(S[m])[:-5])), live(m)] for m in top9],
      [2500, 900, 900, 900, 900, 1300, 1000])
    dots = [("흑자 전략", [(mdd(S[m]) / 1e4, total[m] / 1e4) for m in win[9:]] or [(0, 0)], "BFBFBF", 4)]
    dots += [(m, [(mdd(S[m]) / 1e4, total[m] / 1e4)], COLORS[i], 8) for i, m in enumerate(top9) if total[m] > 0]
    chart(scatter_chart(dots, "MDD (만원)", "총손익 (만원)"), "전략별 손익과 MDD. 오른쪽 위일수록 우수", 3600000)
    nights = [m for m in top9 if night(m)]
    if nights:
        doc.li("종가 매수", "%s: 실매매가 지원되지 않습니다." % ", ".join(nights))
    rows = []
    for m in groups[-1]:
        ts = [t for day in trades(m) for t in day]
        g = [t[4] for t in ts if t[4] > 0]
        l = [t[4] for t in ts if t[4] < 0]
        amt = sum(t[5] for t in ts)
        rows.append([m, len(ts), pc(len(g) / max(len(ts), 1)), "%.2f" % (sum(g) / -sum(l)) if l else "-",
                     "%.2f / %.2f" % (mean(g) / 1e4, mean(l) / 1e4), "%.0fbp" % (sum(t[4] for t in ts) / amt * 1e4) if amt else "-"])
    T(["전략", "거래", "승률", "손익비(PF)", "평균이익 / 손실", "거래당"], rows, [2800, 900, 900, 1200, 1900, 1000])

    # ---------------- 2
    doc.h("2. 손실과 MDD를 가장 적게 만드는 조합")
    safe = [(NAMES3[i], g) for i, g in reversed(list(enumerate(groups)))]
    trios = sorted((list(g) for g in combinations(win[:14], 3) if not any(clash(g[i], g[:i]) for i in (1, 2))), key=lambda g: -rat(mix(g)))[:3]
    T(combo_head, [combo_row("%s" % nm, g) for nm, g in safe] + [combo_row(" + ".join(g) + " ²", g) for g in trios], W)
    doc.note("² 상위 14개 전략의 3전략 조합을 사후에 탐색한 값이라 과최적화 위험이 큽니다.")

    # ---------------- 3
    doc.h("3. 상승일과 하락일에서 모두 작동하는가")
    items = [(m, S[m]) for m in order[:8]] + [(NAMES3[min(1, len(groups) - 1)], balv)]

    def side_verdict(v):
        a, b = up_sum(v), dn_sum(v)
        if a < 0 or b < 0:
            return "둘 다 손실" if a < 0 and b < 0 else "상승일 손실" if a < 0 else "하락일 손실"
        return "양방향" if min(a, b) >= .4 * max(a, b) else "%s 편중" % ("상승일" if a > b else "하락일")
    T(["전략 / 조합", "상승일", "하락일", "판정"], [[m, u(up_sum(v)), u(dn_sum(v)), side_verdict(v)] for m, v in items], [3800, 1600, 1600, 2200])
    months = sorted({d[:7] for d in dates})
    mcat = ["%d월" % int(x[5:]) for x in months] + ["상승일", "하락일"]
    chart(column_chart(mcat, [(NAMES3[i], [sum(x for x, d in zip(mix(g), dates) if d[:7] == mo) / 1e4 for mo in months] +
                                [up_sum(mix(g)) / 1e4, dn_sum(mix(g)) / 1e4], COLORS[i]) for i, g in enumerate(groups)], "만원"), "월별 손익과 장 방향별 손익")
    doc.text("상승·하락은 장이 끝나야 알 수 있으므로 전략을 켜고 끄는 기준으로 쓸 수 없고, 분산 용도로만 해석해야 합니다.")

    # ---------------- 4
    doc.h("4. 기간 안정성과 과최적화")
    T(["전략", "전반", "중반", "후반", mlabel], [[m] + [u(x) for x in third(v)] + [u(last_of(v))] for m, v in items], [3600, 1400, 1400, 1400, 1400])
    b1, b2 = n // 3, 2 * n // 3
    doc.note("구간: 전반 %s~%s, 중반 %s~%s, 후반 %s~%s" % (labels[0], labels[b1 - 1], labels[b1], labels[b2 - 1], labels[b2], labels[-1]))
    th = [third(S[m]) for m in win]
    doc.li("흑자 전략 %d개의 손익 중앙값" % len(win), "전반 %s만, 중반 %s만, 후반 %s만. 후반 적자 %d개, 세 구간 모두 흑자 %d개." % (
        u(median(x[0] for x in th)), u(median(x[1] for x in th)), u(median(x[2] for x in th)), sum(x[2] < 0 for x in th), sum(min(x) > 0 for x in th)))
    for m in groups[-1]:
        paths = boot_paths(S[m], 1000)
        low = sum(sum(p[:len(last_ix)]) <= last_of(S[m]) for p in paths) / 1000.0
        if low < .1:
            doc.li("%s %s 둔화" % (m, mlabel), "%d일 %s만. 전체 기간에서 재추출해 이만큼 낮을 확률은 %.1f%%입니다. 사후에 지목한 값이므로 경고 신호로만 보십시오." % (len(last_ix), u(last_of(S[m])), low * 100))
    if best50:
        doc.li("앞 %d일 → 뒤 %d일" % (cut, n - cut), "실매매 가능 단일 전략 %d개의 3전략 조합 %s개 중 손익/MDD 상위 %d개는 뒤 구간 흑자 비율 %s, 전체 조합 중앙값은 %s만입니다." % (
            len(pool), format(len(found), ","), len(best50), pc(mean([x[3] > 0 for x in best50])), u(median(x[3] for x in found))))
    doc.li("시장 국면", "후반은 상승일 %d일, 하락일 %d일, 그 앞은 %d / %d일입니다." % (sum(ups[b2:]), n - b2 - sum(ups[b2:]), sum(ups[:b2]), b2 - sum(ups[:b2])))
    doc.h("전략을 교체하며 매매하면 (전진분석)", 2)
    doc.text("직전 10·20일 성과로 상위 1·3·5개를 골라 1·5·10일 운용하는 규칙 %d개(선정 기준: 손익 또는 손익/MDD)를 뒤 %d거래일에 적용했습니다." % (len(walk), n - 20))
    lo, hi = min(walk), max(walk)
    step = (hi - lo) / 8 or 1.0
    hist = [0] * 8
    for x in walk:
        hist[min(7, int((x - lo) / step))] += 1
    chart(column_chart([u(lo + step * (i + .5)) for i in range(8)], [("규칙 수", hist, COLORS[0])], "개"), "교체 규칙의 뒤 %d일 손익 분포(만원)" % (n - 20), 2400000)
    doc.text("결과는 %s만~%s만, 중앙값 %s만입니다. 대상이 전체 기간 흑자 전략으로 제한되어 실제보다 좋게 나온 값입니다." % (u(lo), u(hi), u(median(walk))))

    # ---------------- 5
    doc.h("5. 통계 검정")
    ci_items = items
    ci = {m: boot_sum(v) for m, v in ci_items}
    chart(line_chart([m for m, _v in ci_items], [("하한 2.5%", [pct(ci[m], .025) / 1e4 for m, _ in ci_items], "A6A6A6"),
                     ("실제", [sum(v) / 1e4 for _m, v in ci_items], COLORS[0]), ("상한 97.5%", [pct(ci[m], .975) / 1e4 for m, _ in ci_items], "A6A6A6")],
                     "만원", True, True), "%d일 총손익의 95%% 신뢰구간 (5일 블록 부트스트랩)" % n, 3200000)
    verdict = lambda p: "우연일 가능성 낮음" if p < .05 else "우연과 구분되지 않음"
    rows = [["다중검정(Reality Check), 기준", "p=%.3f" % white, "%d개 중 최고(%s): %s" % (len(S), top1, verdict(white))],
            ["같은 검정, 보수 비용", "p=%.3f" % white_c, "비용을 더하면 %s" % verdict(white_c)]]
    if len(groups) > 1:
        diff = [a - b for a, b in zip(mix(groups[0]), balv)]
        b = boot_sum(diff)
        a_, b_ = pct(b, .025), pct(b, .975)
        rows.append(["수익형 − 균형형 손익 차 %s만" % u(sum(diff)), "95%%: %s~%s" % (u(a_), u(b_)), "구분 안 됨" if a_ <= 0 <= b_ else "차이 있음"])
    T(["검정", "결과", "해석"], rows, [3200, 2000, 4000])
    doc.text("신뢰구간과 p값은 앞으로도 이 %d일과 같은 분포라는 가정 위의 값입니다." % n)

    # ---------------- 6
    doc.h("6. 거래비용·체결·옵션 민감도")
    cost_items = [(NAMES3[i], g) for i, g in enumerate(groups)] + [(m, [m]) for m in groups[-1]]
    cost_items = [(nm, g) for nm, g in cost_items if scen(g, 0, 0) is not None]
    bps = list(range(0, 61, 10))
    if cost_items:
        chart(line_chart(["%dbp" % b for b in bps], [(nm, [scen(g, b, b) / 1e4 for b in bps], COLORS[i]) for i, (nm, g) in enumerate(cost_items)], "총손익 (만원)"),
              "추가 비용에 따른 총손익 (모든 상품에 같은 왕복 비용)", 3100000)
        even = []
        for nm, g in cost_items:
            lost = scen(g, 0, 0) - scen(g, 1, 1)
            if lost > 0:
                even.append("%s %.0fbp" % (nm, sum(total[m] for m in g) / len(g) / lost))
        doc.li("손익분기 추가 비용", ", ".join(even))
    from analysis import _filter, DEFAULT, LEGS

    def with_option(m, o):
        """옵션 적용 손익. 조합4개는 레그별로 적용해 1/4 씩 합치고, 합친 기록뿐인 SW 계열은 횟수·손익 누적 옵션을 '-' 로 둔다."""
        key, flag = info[m]
        d, k = states[flag], amount / states[flag]["capital"]
        if key == "s15" and all(leg in d["recs"].get(x, {}) for x in dates if "s15" in d["recs"].get(x, {}) for leg in LEGS):
            return u(sum(t[4] / 4 for leg in LEGS for x in dates
                         for t in _filter([y[:5] for y in day_trades(d, px, leg, x, amount, k)], o, amount)))
        if (key == "s15" or key.startswith("sw")) and o[3:] != DEFAULT[3:]:
            return "-"
        return u(sum(t[4] for day in trades(m) for t in _filter([x[:5] for x in day], o, amount)))

    opts = (("모든 옵션 ON", ("양방향", "10:00", "14:30", 1, 1.0, 2, 30)), ("10:00 이후 진입", ("양방향", "10:00") + DEFAULT[2:]),
            ("진입 마감 13:00", ("양방향", None, "13:00") + DEFAULT[3:]), ("진입 마감 11:00", ("양방향", None, "11:00") + DEFAULT[3:]))
    rows = []
    for m in groups[-1]:
        rows.append([m, u(total[m])] + [with_option(m, o) if has(m) else "-" for _n, o in opts])
    T(["전략", "현재"] + [x[0] for x in opts], rows, [2600, 900, 1400, 1400, 1400, 1400])
    doc.li("남은 체결 위험", "지연·슬리피지 설정이 실제보다 작으면 성과가 낮아집니다. 첫 진입 체결가를 우선 측정하십시오.")

    # ---------------- 7
    doc.h("7. 진입 시각과 상품")
    hours = list(range(9, 16))
    chart(column_chart(["%d시" % h for h in hours], [(m, [sum(t[4] for day in trades(m) for t in day if int(t[1][:2]) == h) / 1e4 for h in hours], COLORS[i])
                                                   for i, m in enumerate(groups[-1])], "만원"), "진입 시각별 손익", 2800000)
    rows = []
    for m in groups[-1]:
        row = [m]
        for side in "LI":
            x = [t[4] for day in trades(m) for t in day if t[0] == side]
            row.append("%s (%d건)" % (u(sum(x)), len(x)))
        am = [t[4] for day in trades(m) for t in day if t[1] < "12:00"]
        pm = [t[4] for day in trades(m) for t in day if t[1] >= "12:00"]
        rows.append(row + ["%s (%d건)" % (u(sum(am)), len(am)), "%s (%d건)" % (u(sum(pm)), len(pm))])
    T(["전략", "KODEX200 손익", "인버스 손익", "12시 전 진입", "12시 이후"], rows, [2800, 1600, 1600, 1600, 1600])

    # ---------------- 8
    doc.h("8. 분산 효과")
    mem = list(dict.fromkeys(groups[-1] + order[:8]))[:9]
    fills, rows = {}, []
    for i, a in enumerate(mem):
        row = [a]
        for j, b in enumerate(mem):
            r = corr(S[a], S[b])
            row.append("%.2f" % r)
            fills[i, j + 1] = SIG if r < .3 else YELLOW if r < .7 else NEG
        rows.append(row)
    T(["전략"] + [str(i + 1) for i in range(len(mem))], rows, [2400] + [750] * len(mem), fills)
    doc.note("일별 손익 상관계수. 열 번호는 행 순서입니다.")
    mins = lambda s: int(s[:2]) * 60 + int(s[3:5])
    opp = []
    for a, b in combinations(groups[-1], 2):
        both = diff = 0
        for x, y in zip(trades(a), trades(b)):
            for t in x:
                for s in y:
                    over = min(mins(t[2]), mins(s[2])) - max(mins(t[1]), mins(s[1]))
                    if over > 0:
                        both += over
                        diff += over if t[0] != s[0] else 0
        if both:
            opp.append("%s–%s %s" % (a, b, pc(diff / both)))
    if opp:
        doc.li("반대 포지션", "동시 보유 시간 중 방향이 반대인 비율: %s. 주문을 상계하면 비용과 자금을 아낄 수 있습니다." % ", ".join(opp))

    # ---------------- 9
    doc.h("9. 유지·개선·제외")
    rows, used = [["유지", m, "손익 %s만, 상관·손익/MDD 기준 선정" % u(total[m])] for m in groups[-1]], set(groups[-1])

    def put(kind, ms, why):
        ms = [m for m in ms if m not in used][:6]
        if ms:
            used.update(ms)
            rows.append([kind, ", ".join(ms), why])
    top20 = win[:20]
    put("가상 검증", [m for m in top20 if night(m)], "실매매 미지원")
    put("정리", [m for i, m in enumerate(top20) if any(corr(S[m], S[x]) > .98 for x in top20[:i])], "상위 전략과 거의 같은 손익")
    put("제외", [m for m in top20 if third(S[m])[2] <= 0], "후반 둔화(후반 적자)")
    put("개선", [m for m in top20 if min(up_sum(S[m]), dn_sum(S[m])) < 0], "한쪽 장에서 손실. 필터 검증")
    put("개선", [m for m in top20 if live(m) == "합산형"], "합산형이라 신호 중복. 상계 필요")
    T(["구분", "전략", "이유와 조치"], rows, [1500, 4200, 3500])
    doc.text("세금은 반영하지 않았습니다.")

    # ---------------- 10
    doc.h("10. 개인반대 필터 직접 검증")
    days = []
    if src_path:
        say("개인반대 필터 검증 (시간이 걸립니다)")
        days = [d for d in core.build_all(core.load_cached(src_path, cache_dir=cache_dir)) if d["date"] in set(dates)]
    if len(days) < 5:
        doc.text("분봉 원자료가 없어 계산하지 않았습니다.")
    else:
        st = filter_study(days)
        m_ = len(days)
        back = m_ - m_ * 2 // 3
        dmonth = [i for i, d in enumerate(days) if d["date"].startswith(month)]
        doc.text("통합 일별자료(%d일, 1분 자료)로 검증했습니다. 3.개반/수급 규칙 자체가 아닌 대용 모형입니다." % m_)
        doc.li("대용 모형", "직전 W분 개인 순매수가 감소하면 KODEX200, 증가하면 인버스. W 10~60분, 평가 5~30분, 손절 없음·0.5%·1%의 72개 설정 평균(설정당 100만원). 진입 09:30~15:00, 당일 청산, 1분 지연·편도 1틱.")
        doc.li("지수 필터", "직전 30분 지수 방향이 진입 방향과 같을 때만 진입·전환하고, 다르면 기존 포지션을 유지합니다.")
        doc.li("상관 필터", "직전 30분 개인 누적순매수와 지수 상관이 0보다 크면 신규 진입을 막고, 반대 신호는 청산만 합니다.")
        kinds = ("필터 없음", "지수 30분", "상관 30분", "둘 다")
        ptxt = lambda p: "-" if p is None else "%.2f" % p
        for confirm, title in ((False, "구분(72개 평균)"), (True, "저빈도(3회 연속 확인)")):
            rows = []
            for k_ in kinds:
                x = st[k_, confirm]
                v = x["daily"]
                row = [k_, "%.1f" % sum(v), "%.1f" % mdd(v), "%.1f" % sum(v[-back:]), "%.1f" % sum(v[i] for i in dmonth), "%.0f" % x["num"]]
                rows.append(row + ["-" if x["free"] is None else "%.1f" % x["free"], ptxt(x["p"])])
            T([title, "손익", "MDD", "뒤 %d일" % back, mlabel, "거래", "무비용", "시점 p"], rows, [2200, 1000, 1000, 1000, 1000, 900, 1000, 900])
        doc.note("시점 p: 다른 날짜의 필터를 대신 씌웠을 때 실제 이상의 손익이 나온 비율(일부 설정·날짜 이동 표본으로 추정).")
        dl = [d["date"][5:] for d in days]
        chart(line_chart(dl, [(k_, [sum(st[k_, False]["daily"][:j + 1]) for j in range(m_)], COLORS[i]) for i, k_ in enumerate(kinds)], "누적손익 (만원)"), "필터별 누적손익")
        base, filt = st["필터 없음", False], st["지수 30분", False]
        lim = (min(base["cfg"] + filt["cfg"]) / m_, max(base["cfg"] + filt["cfg"]) / m_)
        pts = [(a / m_, b / m_) for a, b in zip(base["cfg"], filt["cfg"])]
        chart(scatter_chart([("설정", pts, COLORS[0], 5), ("동일선", [(lim[0], lim[0]), (lim[1], lim[1])], "7F7F7F", 4)],
                            "필터 없음 (일평균, 만원)", "지수 30분 필터"), "설정별 손익 비교 (동일선 위: 필터가 개선)", 3200000)
        better = mean([b > a for a, b in zip(base["cfg"], filt["cfg"])])
        doc.li("지수 필터", "72개 설정의 %s에서 손익이 개선됐습니다. 평균 손익 %.1f만 → %.1f만. 건당 손익은 롱 %.1f→%.1fbp, 인버스 %.1f→%.1fbp." % (
            pc(better), sum(base["daily"]), sum(filt["daily"]), base["sides"][0], filt["sides"][0], base["sides"][1], filt["sides"][1]))
        ok = sum(filt["daily"]) > sum(base["daily"]) and filt["p"] is not None and filt["p"] < .05
        doc.li("판정", "지수 30분 필터는 %s 새 거래일 20일 이상에서 순손익·MDD가 기준 이상이고 롱·인버스 건당 손익이 모두 플러스일 때 다시 판단합니다." % (
            "우연 대비 우위가 있으나 가상 검증을 먼저 합니다." if ok else "우연과 구분되지 않아 가상 검증 후보로만 두고 규칙은 바꾸지 않습니다."))

    # ---------------- 운용안
    doc.h("운용안과 판정 기준")
    edge = mean(balv)
    cases = (("과거 성과 유지", balv), ("우위 1/4로 축소", [x - .75 * edge for x in balv]), ("우위 없음", [x - edge for x in balv]))
    paths = {nm: boot_paths((v * (60 // n + 1)), 2000) for nm, v in cases}
    lim = {d: pct(sorted(-mdd(p[:d]) for p in paths["과거 성과 유지"]), .98 if d == 20 else .99) for d in (20, 60)}
    stop = lim[60]
    for head, t in (("구성", "%d만원을 %d전략에 동일 비중으로 배분하고 반대 방향 주문은 상계합니다. 검증 중에는 설정을 바꾸지 않습니다." % (amount // 10000, len(bal))),
                    ("1단계 (20거래일, 가상·소액)", "신호 일치, 체결 지연 1분 이내, 미끄러짐 편도 평균 1틱 이내, 실제 수수료율을 확인합니다."),
                    ("2단계 (누적 60거래일)", "실비용 후 흑자이고 MDD %s만 이내이면 통과입니다." % u(stop)),
                    ("중단", "고점 대비 %s만 손실이면 전체를 멈추고 재점검합니다." % u(stop)),
                    ("감시", "%s의 최근 20일 합계가 0 이하이면 비중 축소를 검토합니다(표본 내 20일 최저 %s만)." % (
                        groups[0][0], u(min(sum(S[groups[0][0]][i:i + 20]) for i in range(n - 19))))),
                    ("재평가", "월 1회만 합니다.")):
        doc.li(head, t)
    rate = lambda nm, f: pc(mean([f(p) for p in paths[nm]]))
    T(["균형형, 부트스트랩 모의"] + [c[0] for c in cases],
      [["20일: 흑자 & MDD %s만 이내" % u(lim[20])] + [rate(c[0], lambda p: sum(p[:20]) > 0 and -mdd(p[:20]) <= lim[20]) for c in cases],
       ["60일: 흑자 & MDD %s만 이내" % u(stop)] + [rate(c[0], lambda p: sum(p[:60]) > 0 and -mdd(p[:60]) <= stop) for c in cases],
       ["60일 내 중단선 발동"] + [rate(c[0], lambda p: -mdd(p[:60]) >= stop) for c in cases]], [3600, 1900, 1900, 1800])

    # ---------------- 한계
    doc.h("한계")
    doc.li("표본이 짧습니다", "%d거래일이며 한 시기의 장세만 담고 있습니다." % n)
    doc.li("선택 편향", "%d개 계열 중 흑자 %d개를 중심으로 비교했고 조합은 사후 선택입니다." % (len(S), len(win)))
    doc.li("체결 가정", "지연·슬리피지·수수료는 백테스트 설정값입니다.")
    doc.li("추가로 필요한 자료", "실제 체결 기록, 이 기간 밖의 데이터.")
    doc.text("이 레포트는 과거 데이터 분석이며 투자 자문이 아닙니다. 앞으로의 수익을 보장하지 않습니다.")
    doc.save(path)


# ======================================================================
# 원본: detail_export.py
# 레포트 부록: 모든 전략 · 모든 랭킹 그룹의 상세분석 (옵션 ON/OFF).
# ======================================================================
TRADES = True      # False 면 거래 내역 생략(문서가 크게 줄어듦)
ALL_ON = ("양방향", "10:00", "14:30", 1, 1.0, 2, 30)     # '모든 옵션 ON' 에 쓰는 값
won = lambda x: format(round(x), ",")


def variants():
    yield "모든 옵션 OFF", op.DEFAULT
    for i, (name, _) in enumerate(op.GRID):
        for v in op.CHOICES[i]:
            if v != op.DEFAULT[i]:
                yield "%s=%s만 ON" % (name, v), op.DEFAULT[:i] + (v,) + op.DEFAULT[i + 1:]
    yield "모든 옵션 ON", ALL_ON


def daily(data, key, opt, k):
    """날짜별 (손익, 거래). 그 전략 기록이 하나도 없으면 None."""
    recs = [data["recs"].get(d["date"], {}).get(key) for d in data["market"]]
    if not any(recs):
        return None
    out = []
    for d, r in zip(data["market"], (x or {} for x in recs)):
        day = data["recs"].get(d["date"], {})
        t = r.get("tr", [])
        if opt != op.DEFAULT:
            t = op.filter_day(day, key, opt, data["capital"])
        pnl = r.get("pnl", 0.0) if opt == op.DEFAULT else sum(x[4] for x in t)
        out.append((pnl * k, t))
    return out


def stats(days, ups):
    if days is None:
        return ["-"] * 6
    v = [p for p, _ in days]
    total, mdd = tr._stat(v)
    up, dn = tr._sides(v, ups)
    act = [x for x in v if x]
    return [won(total), won(mdd), won(sum(up)), won(sum(dn)),
            "%.0f%%" % (100 * sum(x > 0 for x in act) / max(len(act), 1)), sum(len(t) for _, t in days)]


HEAD = ["총손익", "MDD", "상승일", "하락일", "일승률", "거래"]


def strategies(doc, data, states, k, trades=True, every=False):
    """every=True 면 적자·숨김 전략까지 전부."""
    dates = [d["date"] for d in data["market"]]
    ups = [bool(d["up"]) for d in data["market"]]
    months = sorted({d[:7] for d in dates})
    rows = {}
    for r in data["rows"] + data.get("night_rows", []) + (data.get("hidden_rows", []) if every else []):
        rows.setdefault(r["key"], r["name"])
    total = {key: sum(p for p, _ in daily(data, key, op.DEFAULT, k) or []) for key in rows}
    count = len(rows)
    rows = {key: rows[key] for key in sorted(rows, key=lambda x: -total[x]) if every or total[key] > 0}
    if every:                  # 엑셀 저장: 손익 상위 30개만(용량·시간 절약)
        rows = dict(list(rows.items())[:30])
    doc.h("부록 B. %s 전략 상세분석 (%d개 / 전체 %d개)" % ("상위" if every else "흑자", len(rows), count))
    doc.note("금액 단위 원. 모든 옵션 ON = %s. '-' 는 해당 재현 기록이 없음." %
             ", ".join("%s %s" % (n, v) for (n, _), v in zip(op.GRID, ALL_ON) if v != "양방향"))
    for key, name in rows.items():
        doc.h(name, 2)
        try:
            desc = "메인화면 전략" if key.startswith("M:") else op.describe(key)
            doc.text(desc)
            items, notes = op.setting_items(key)
            doc.table(["설정 항목", "적용값"], [[n, v or "없음"] for n, v in items], [3000, 6000])
            for line in notes:
                doc.note(line)
        except Exception as e:
            traceback.print_exc()
            doc.note("설명·설정 조회 실패: %s" % e)
        has_trades = any((data["recs"].get(d, {}).get(key) or {}).get("tr") for d in dates)
        opts = list(variants()) if has_trades else [("모든 옵션 OFF", op.DEFAULT)]
        if not has_trades:
            doc.note("거래 내역이 없어 매매옵션 ON 은 계산할 수 없습니다.")
        else:
            try:
                best = op.optimize(data, key)["opt"]
                opts.append(("최적화 옵션 ON: " + op.option_text(best).replace("\n", ", "), best))
            except Exception:
                traceback.print_exc()
        doc.table(["매매옵션", "OFF", "ON"],
                  [[n, "제한 없음", "제한 없음" if v == "양방향" else str(v)] for (n, _), v in zip(op.GRID, ALL_ON)],
                  [3000, 3000, 3000])
        monthly = []
        for chase, src in states:
            doc.text("추격금지 " + chase, bold=True, after=40)
            doc.table(["옵션"] + HEAD, [[label] + stats(daily(src, key, o, k), ups) for label, o in opts],
                      [3600, 1100, 1000, 1000, 1000, 700, 600])
            for label, o in (("OFF", op.DEFAULT), ("ON", ALL_ON)):
                if o == op.DEFAULT or has_trades:
                    monthly.append(("추격 %s·옵션 %s" % (chase, label), daily(src, key, o, k)))
        monthly = [(n, d) for n, d in monthly if d]
        if monthly:
            doc.text("월별 손익", bold=True, after=40)
            doc.table(["월"] + [n for n, _ in monthly],
                      [[m] + [won(sum(p for (p, _), d in zip(x, dates) if d.startswith(m))) for _, x in monthly] for m in months],
                      [1200] + [2000] * len(monthly))
        if monthly:
            doc.text("일별 손익", bold=True, after=40)
            doc.table(["날짜"] + [n for n, _ in monthly],
                      [[d] + [won(x[i][0]) for _, x in monthly] for i, d in enumerate(dates)],
                      [1200] + [2000] * len(monthly))
        if TRADES and has_trades:
            # 옵션 OFF 거래는 trades=False(기존 '거래내역' 시트가 있는 저장)면 뺀다.
            pairs = [(c, src, lb, o) for c, src in states for lb, o in (("OFF", op.DEFAULT), ("ON", ALL_ON))
                     if trades or o != op.DEFAULT]
            for chase, src, label, o in pairs:
                days = daily(src, key, o, k)
                items = [[d, "KODEX200" if t[0] == "L" else "인버스", t[1], t[2], won(t[4] * k)]
                         for d, (_, ts) in zip(dates, days or []) for t in ts]
                if items:
                    doc.text("거래 내역 (추격금지 %s, 옵션 %s)" % (chase, label), bold=True, after=40)
                    doc.table(["날짜", "상품", "진입", "청산", "손익"], items, [2000, 1600, 1500, 1500, 1500])


def groups(doc, res, states, amount):
    doc.h("부록 C. 랭킹 종류별 순위그룹 상세분석")
    doc.note("합의 ON = 같은 방향 전원 100%, 과반 1/3, 그 외 보유 금지. OFF = 균등분할. 구간 구성은 직전 구간 랭킹 기준.")
    for chase, src in states:
        dates, series = tr.series_of(src, amount / src["capital"])
        series, ups = tr._merge_twins(series), list(tr.UPS)
        doc.h("추격금지 %s · 전체 기간 순위" % chase, 2)
        for top in tr.TOPS:
            for mode in tr.MODES:
                order = sorted((n for n, v in series.items() if tr._good(mode, v, ups)),
                               key=lambda n: tr._score(mode, series[n], ups), reverse=True)[:top]
                doc.text("%s TOP %d" % (mode, top), bold=True, after=40)
                if not order:
                    doc.note("해당 전략 없음")
                    continue
                doc.table(["순위", "전략", "총손익", "MDD", "상승일", "하락일"],
                          [[i, n] + [won(x) for x in tr._stat(series[n]) + tuple(map(sum, tr._sides(series[n], ups)))]
                           for i, n in enumerate(order, 1)], [600, 3600, 1300, 1300, 1300, 1300])
        for top in tr.TOPS:
            result = cp.compare(src, dict(res, chase=chase == "ON"), amount, top, exclude=())
            names = cp.universe(src, series)
            doc.h("추격금지 %s · 구간 순위그룹 TOP %d (합의 ON/OFF)" % (chase, top), 2)
            doc.table(["간격", "기준", "ON손익", "ON MDD", "OFF손익", "OFF MDD", "진입"],
                      [["%d일" % r["size"], r["mode"], won(r["on"]), won(r["on_mdd"]), won(r["off"]), won(r["off_mdd"]), r["count"]]
                       for r in result], [700, 1500, 1500, 1300, 1500, 1300, 700])
            for r in result:
                ranked = tr.keep_analyze(dates, {n: series[n] for n in names}, r["size"], r["mode"], max(len(names), 1), exclude=())
                picks = [cp.choose(p, names, top) for p in ranked["picks"]]
                doc.text("%d일 · %s" % (r["size"], r["mode"]), bold=True, after=40)
                if r["blocks"]:
                    doc.table(["구간", "구성 전략", "합의 ON", "합의 OFF"],
                              [["%s~%s" % (a[5:], b[5:]), ", ".join(picks[i]), won(x), won(y)]
                               for i, (a, b, x, y, _n) in enumerate(r["blocks"])], [1500, 5200, 1500, 1500], left=(1,))
                doc.note("다음 구간 구성: " + (", ".join(r["next"]) or "없음"))


def append(doc, data, res, other, amount, k, trades=True, bot_only=True, every=False):
    """data = 현재 결과, other = 추격금지를 반대로 재현한 결과(실패하면 None)."""
    now = "ON" if res.get("chase") else "OFF"
    states = [(now, data)]
    if other:
        # 반대 재현에 없는 전략(메인 전략)은 현재 기록을 빼서 '-' 로 표시한다.
        alt = dict(data, recs={d["date"]: other["recs"].get(d["date"], {}) for d in data["market"]},
                   capital=other["capital"])
        states.append(("OFF" if now == "ON" else "ON", alt))
    else:
        doc.note("추격금지 반대 조건 재현에 실패해 %s 조건만 저장합니다." % now)
    states.sort(key=lambda s: s[0])
    strategies(doc, data, states, k, trades, every)
    if other and bot_only:      # 반대 조건에는 봇 재현 전략만 있다
        bot = lambda rs: [r for r in rs if not r["key"].startswith("M:")]
        states = [(c, s if s is data else dict(s, rows=bot(data["rows"]), hidden_rows=bot(data.get("hidden_rows", []))))
                  for c, s in states]
    groups(doc, res, states, amount)


class TextDoc:
    """append() 의 결과를 엑셀 저장용 (제목, 탭 구분 글) 로 모은다."""
    def __init__(self):
        self.sheets = {}
        self.lines = self.sheets.setdefault("전략옵션", [])

    def h(self, t, level=1):
        if level == 1:
            self.lines = self.sheets.setdefault("랭킹그룹" if "랭킹" in t else "전략옵션", [])
        self.lines += ["", "=== %s ===" % t]

    def text(self, t, *a, **k):
        self.lines.append(str(t).replace("\t", " "))

    note = text

    def table(self, head, rows, *a, **k):
        self.lines += ["\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in r) for r in [head] + list(rows)]
        self.lines.append("")


def excel_parts(results, amount):
    """results = {"ON": 전체전략 결과, "OFF": ...} (한쪽만 있어도 됨). 거래 내역은 기존 '거래내역' 시트에 있어 뺀다."""
    res = results.get("ON") or results["OFF"]
    data = res.get("all", res)
    other = results["OFF"].get("all", results["OFF"]) if len(results) == 2 else None
    doc = TextDoc()
    append(doc, data, res, other, amount, amount / data["capital"], trades=False, bot_only=False, every=True)
    return [(name, "\n".join(lines)) for name, lines in doc.sheets.items()]


class ReportDoc(TextDoc):
    """report_rank.make() 의 문서를 글로 받는다. 그래프는 뺀다."""
    def __init__(self):
        self.lines = []

    def h(self, t, level=1):
        self.lines += ["", "=== %s ===" % t]

    def text(self, t, *a, **k):
        if not str(t).startswith("그림 "):
            super().text(t)

    note = text

    def li(self, head, t):
        self.lines.append("%s\t%s" % (head, t))

    def para(self, *a, **k):
        pass

    def drawing(self, *a, **k):
        return ""

    def save(self, path):
        pass


def _sheet(wb, title, text, cell):
    ws = wb.create_sheet(title)
    _detail_fill(ws, title, text, cell)


def _detail_fill(ws, title, text, cell):
    """쓰기 전용 시트에 탭 구분 글을 한 줄씩 쓴다(행 수에 비례하는 시간)."""
    from openpyxl.cell import WriteOnlyCell
    wide = title.startswith(("지속구성", "레포트", "상세_"))
    ws.column_dimensions["A"].width = 24
    for letter in "BCDEFGHIJ":
        ws.column_dimensions[letter].width = 40 if wide and (letter == "B" or (letter == "E" and not title.startswith("상세_"))) else 14
    for line in text.split("\n"):
        row = []
        for s in line.split("\t"):
            value, fmt = cell(s)
            c = WriteOnlyCell(ws, value=value)
            if isinstance(value, str):
                c.data_type = "s"          # '=' 로 시작하는 제목이 수식이 되지 않게
            elif fmt:
                c.number_format = fmt
            row.append(c)
        ws.append(row)


# 필터 ON/OFF 비교: (열 이름, 켜는 필터)
FILTER_CASES = (("모두 OFF", ()), ("1.채널", ("CH",)), ("2.방향일치", ("DIR",)), ("3.동행", ("FLOW_SAME",)),
                ("4.다수결", ("VOTE",)), ("1~4 모두", ("CH", "DIR", "FLOW_SAME", "VOTE")),
                ("5.볼린저", ("BB",)), ("1~5 모두", ("CH", "DIR", "FLOW_SAME", "VOTE", "BB")))


def filter_sheets(runs, amount, start=None, end=None):
    """runs = {열 이름: trading_bridge.run_all 결과} -> [(시트 이름, 탭 구분 글)]."""
    import core
    base = runs[FILTER_CASES[0][0]]
    dates = [d["date"] for d in base["market"] if (not start or d["date"] >= start) and (not end or d["date"] <= end)]
    if not dates:
        raise ValueError("선택한 구간에 자료가 없습니다")
    half = len(dates) // 2
    num = lambda v: format(round(v), ",")
    labels = [c[0] for c in FILTER_CASES]
    summary = ["=== 필터별 총손익 (%s원 · %s ~ %s · %d일) ===" % (format(amount, ","), dates[0], dates[-1], len(dates)),
               "\t".join(["전략"] + labels)]
    detail = ["=== 필터별 상세 (개선 = 모두 OFF 보다 앞·뒤 절반이 모두 나음) ===",
              "\t".join(["전략", "필터", "손익", "OFF 대비", "거래", "승률", "MDD", "앞 절반", "뒤 절반", "앞·뒤 개선"])]
    for row in base["rows"]:
        key, cells, off = row["key"], [], None
        for label in labels:
            run = runs[label]
            k = amount / run["capital"]
            recs = [run["recs"].get(d, {}).get(key) for d in dates]
            if not any(recs):
                cells.append("-")
                continue
            v = [(r or {}).get("pnl", 0.0) * k for r in recs]
            n, w = (sum((r or {}).get(f, 0) for r in recs) for f in ("trades", "wins"))
            parts = (sum(v[:half]), sum(v[half:]))
            if label == labels[0]:
                off = (sum(v), parts)
            better = "-" if off is None or label == labels[0] or not half else (
                "예" if all(a > b for a, b in zip(parts, off[1])) else "아니오")
            cells.append(num(sum(v)))
            detail.append("\t".join([row["name"], label, num(sum(v)), num(sum(v) - off[0]) if off else "-", str(n),
                                     "%.0f%%" % (100.0 * w / n) if n else "-", num(core.mdd(v)),
                                     num(parts[0]), num(parts[1]), better]))
        summary.append("\t".join([row["name"]] + cells))
    return [("손익", "\n".join(summary)), ("상세", "\n".join(detail))]


def add_sheets(wb, data, res, other, amount, k, cell):
    """상세분석 시트를 덧붙인다(전 전략, 거래 내역 포함)."""
    doc = TextDoc()
    append(doc, data, res, other, amount, k, every=True)
    for name, lines in doc.sheets.items():
        _sheet(wb, "상세_" + name, "\n".join(lines), cell)


def workbook(data, res, other, amount, hidden, cell, cache_dir=None):
    """랭킹 점검 화면의 엑셀: 저장 조건 + 레포트 + 검토 자료(추격금지 ON/OFF) + 상세분석. -> (통합문서, 실패 목록)."""
    import openpyxl
    wb = openpyxl.Workbook(write_only=True)
    cover = wb.create_sheet("저장조건")          # 내용은 마지막에 쓴다
    k = amount / data["capital"]
    dates = [d["date"] for d in data["market"]]
    now = "ON" if res.get("chase") else "OFF"
    fails = []

    def report():
        cond = "%s ~ %s (%d거래일) · 지연 %s분 · 슬리피지 %s틱 · 수수료 %s · 손익: %s" % (
            dates[0], dates[-1][5:], len(dates), res.get("delay", "-"), res.get("slip", "-"),
            FEE_TEXT, res.get("source", "-"))
        doc = ReportDoc()
        full = dict(data, rows=data["rows"] + data.get("night_rows", []) + data.get("hidden_rows", []),
                    chase=bool(res.get("chase")))
        rank_make(None, full, other, res.get("px") or {}, amount, cond,
                         src_path=res.get("path"), cache_dir=cache_dir, doc=doc)
        return [("레포트", "\n".join(doc.lines))]

    states = [(now, data)]
    if other:       # 반대 조건에는 봇 재현 전략만 있다
        bot = lambda rs: [r for r in rs if not r["key"].startswith("M:")]
        states.append(("OFF" if now == "ON" else "ON",
                       dict(data, recs={d: other["recs"].get(d, {}) for d in dates}, capital=other["capital"],
                            rows=bot(data["rows"]), hidden_rows=bot(data.get("hidden_rows", [])))))
    jobs = [("레포트", report)]
    for flag, src in sorted(states, key=lambda s: s[0]):
        jobs.append(("검토 자료 " + flag, lambda flag=flag, src=src: [
            ("%s_%s" % (title, flag), text) for title, text in tr.review_parts(src, hidden, amount)]))
    for label, build in jobs:
        try:
            for title, text in build():
                _sheet(wb, title, text, cell)
        except Exception as e:
            traceback.print_exc()
            fails.append("%s(%s)" % (label, e))
    try:
        add_sheets(wb, data, res, other, amount, k, cell)
    except Exception as e:
        traceback.print_exc()
        fails.append("상세분석(%s)" % e)
    info = ["=== 저장 조건 ===", "현재 추격금지\t%s" % now,
            "구간\t%s ~ %s (%d일)" % (dates[0], dates[-1], len(dates)), "투자금\t%d" % amount,
            "지연(분)\t%s" % res.get("delay", "-"), "슬리피지(틱)\t%s" % res.get("slip", "-"),
            "실패\t%s" % (", ".join(fails) or "없음")]
    _detail_fill(cover, "저장조건", "\n".join(info), cell)
    return wb, fails


# ======================================================================
# 원본: export_extra.py
# 엑셀 저장에 더하는 검토 자료: 채택설정·옵션판정, 점검 레포트, 랭킹 전략 모음.
# ======================================================================
def _picks(data, amount):
    import ranking as rank_pick
    k = amount / data["capital"]
    out = []
    for top in tr.TOPS:
        a = rank_pick.pick_analyze(data, k, top)
        out += ["", "=== 랭킹 전략 모음 TOP %d ===" % top, "최고 전략\t" + rank_pick.conclusion(a),
                "\t".join(["전략", "점수"] + list(rank_pick.SHORT) + ["총손익", "MDD"])]
        for m in a["members"]:
            out.append("\t".join([m] + [str(a["ranks"][m].get(c, "-")) for c in ("점수",) + rank_pick.SHORT] +
                                 [rank_pick.won(x) for x in tr._stat(a["series"][m])]))
    return "\n".join(out)


def _report(res, data, other, amount, cache_dir):
    dates = [d["date"] for d in data["market"]]
    cond = "%s ~ %s (%d거래일) · 지연 %s분 · 슬리피지 %s틱 · 수수료 %s · 손익: %s" % (
        dates[0], dates[-1][5:], len(dates), res.get("delay", "-"), res.get("slip", "-"),
        FEE_TEXT, res.get("source", "-"))
    doc = ReportDoc()
    full = dict(data, rows=data["rows"] + data.get("night_rows", []) + data.get("hidden_rows", []), chase=bool(res.get("chase")))
    rank_make(None, full, other, res.get("px") or {}, amount, cond, src_path=res.get("path"), cache_dir=cache_dir, doc=doc)
    return "\n".join(doc.lines)


def parts(results, amount, cache_dir=None, full=None):
    """results = {"ON": 선택 구간 결과, "OFF": ...}, full = 전체 기간 결과(채택설정·옵션판정용). 반환 ([(시트 이름, 글)], 실패 목록)."""
    pick = lambda t: results[t].get("all", results[t]) if t in results else None
    on, off = pick("ON"), pick("OFF")
    out, fails = [], []

    def job(label, fn):
        try:
            out.extend(fn())
        except Exception as e:
            traceback.print_exc()
            fails.append("%s(%s)" % (label, e))

    whole = lambda t, part: full[t].get("all", full[t]) if full and t in full else part
    job("옵션판정", lambda: option_gate.sheets(whole("ON", on), whole("OFF", off), amount))
    for tag, data, other in (("ON", on, off), ("OFF", off, on)):
        if data is None:
            continue
        def report():
            try:
                return [("레포트_" + tag, _report(results[tag], data, other, amount, cache_dir))]
            except ValueError as e:          # 자료 부족: 빠진 이유를 시트에 남긴다
                return [("레포트_" + tag, "레포트를 만들지 못했습니다\t%s" % e)]
        job("레포트 " + tag, report)
        job("랭킹전략 " + tag, lambda: [("랭킹전략_" + tag, _picks(data, amount))])
    return out, fails
