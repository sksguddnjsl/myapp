# -*- coding: utf-8 -*-
"""구성전략 분석 보고서(Word) 생성. 표준 라이브러리만 사용.
서식·목차는 'KOSPI200 구성전략 분석 보고서 v2' 기준. 전략 이름은 화면 표시 이름을 쓴다. 문장 속 숫자와 판정은 저장 시점의 자료로 계산한다."""
import random, zipfile
from bisect import bisect_left, bisect_right
from itertools import accumulate, combinations
from math import e, sqrt
from operator import add, itemgetter, mul, sub
from statistics import NormalDist, median, pstdev
from xml.sax.saxutils import escape

import strategy_score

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


def _fill(color):
    return '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>' % color


def _name(t):
    return "<c:tx><c:v>%s</c:v></c:tx>" % escape(t)


def _axis(tag, aid, cross, pos, title="", grid=False, delete=False, extra="", crosses="autoZero", fmt="General"):
    return ('<c:%s><c:axId val="%d"/><c:scaling><c:orientation val="%s"/></c:scaling><c:delete val="%d"/><c:axPos val="%s"/>%s%s'
            '<c:numFmt formatCode="%s" sourceLinked="0"/><c:majorTickMark val="out"/><c:minorTickMark val="none"/><c:tickLblPos val="%s"/>%s<c:crossAx val="%d"/><c:crosses val="%s"/>%s</c:%s>') % (
                tag, aid, "maxMin" if extra == "reverse" else "minMax", delete, pos,
                '<c:majorGridlines><c:spPr><a:ln w="3175">%s</a:ln></c:spPr></c:majorGridlines>' % _fill("E0E0E0") if grid else "",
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
            i, i, _name(n), width, _fill(color), '<a:prstDash val="sysDot"/>' if dash else "", _cat(labels), _val(v))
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
    points = "".join('<c:dPt><c:idx val="%d"/><c:invertIfNegative val="0"/><c:bubble3D val="0"/><c:spPr>%s</c:spPr></c:dPt>' % (i, _fill(c)) for i, c in enumerate(colors))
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


def make(path, a, data, px, amount, cond, k, extra=None):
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
