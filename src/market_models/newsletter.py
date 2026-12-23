"""Private editorial briefs -> consistent newsletter HTML and paginated PDF.

No market-data fetching, email transport, scheduling, or investment orders.
"""
import argparse
import html
import json
import shutil
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

SECTIONS = (
    ("summary", "Resumen ejecutivo"),
    ("market", "01 / Panorama y cambios"),
    ("flows", "02 / Flujos y posicionamiento"),
    ("sectors", "03 / ETF y rotación sectorial"),
    ("stocks", "04 / Acciones en seguimiento"),
    ("simulations", "05 / Simulaciones de modelo"),
    ("crypto", "06 / Criptoactivos y custodia"),
    ("agenda", "07 / Agenda y riesgos"),
    ("news", "08 / Noticias relevantes"),
    ("earnings", "09 / Resultados publicados y próximos 14 días"),
)
STATUSES = {"confirmed": "Confirmada", "provisional": "Provisional",
            "published": "Publicada"}


def parse_date(value):
    if not isinstance(value, str):
        raise ValueError("Dates must be YYYY-MM-DD strings")
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("Dates must use YYYY-MM-DD")
    return result


def earnings_window(monday):
    """Fourteen calendar days, including the anchor Monday and next Sunday."""
    start = parse_date(monday)
    if start.weekday() != 0:
        raise ValueError("The earnings anchor must be a Monday")
    return start, start + timedelta(days=13)


def text(value, maximum=16000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError("Expected bounded, nonempty editorial text")
    return value


def source_url(value):
    parsed = urlsplit(text(value, 2048))
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username
            or parsed.password or any(c.isspace() for c in value)):
        raise ValueError("Sources must be HTTPS URLs without credentials")
    return value


def chart_path(value, base):
    root = Path(base).resolve()
    candidate = (root / text(value, 500)).resolve(strict=True)
    if (not candidate.is_relative_to(root) or not candidate.is_file()
            or candidate.suffix.lower() not in {".png", ".jpg", ".jpeg"}):
        raise ValueError("Charts must be local PNG/JPEG files inside the brief directory")
    return candidate


def cell_text(value):
    if isinstance(value, dict) and set(value) <= {"text", "url"}:
        result = text(value.get("text"), 2000)
        if "url" in value:
            source_url(value["url"])
        return result
    return text(value, 2000)


def validate_brief(brief, base):
    if not isinstance(brief, dict):
        raise ValueError("The brief must be an object")
    asof = parse_date(brief.get("edition_date"))
    start, end = earnings_window(brief.get("calendar_anchor"))
    current = asof - timedelta(days=asof.weekday())
    preview = asof.weekday() >= 5 and start == current + timedelta(days=7)
    if start != current and not preview:
        raise ValueError("Anchor must be this week's Monday, or next Monday for weekend previews")
    text(brief.get("title"), 180)
    text(brief.get("cutoff_note"), 1000)
    sections = brief.get("sections")
    if not isinstance(sections, dict) or set(sections) != {k for k, _ in SECTIONS}:
        raise ValueError("All ten fixed section keys are required")
    breaks = brief.get("pdf_break_before", [])
    if not isinstance(breaks, list) or not all(isinstance(k, str) and k in sections and k != "summary" for k in breaks):
        raise ValueError("Invalid section for a PDF page break")
    for key, blocks in sections.items():
        if not isinstance(blocks, list) or len(blocks) > 100:
            raise ValueError("Each section must contain a bounded block list")
        if key not in {"news","earnings"} and not any(
            isinstance(b, dict) and b.get("type") != "subheading" and not b.get("pdf_only")
            for b in blocks
        ):
            raise ValueError("Provide shared content or explain missing coverage: " + key)
        for block in blocks:
            if not isinstance(block, dict) or block.get("type") not in {
                    "paragraph", "subheading", "table", "chart"}:
                raise ValueError("Unknown editorial block")
            if not isinstance(block.get("pdf_only", False), bool):
                raise ValueError("pdf_only must be boolean")
            kind = block["type"]
            if "lead" in block:
                if kind != "paragraph":
                    raise ValueError("Only paragraphs may use a lead")
                text(block["lead"], 120)
            if kind in {"paragraph", "subheading"}:
                text(block.get("text"))
                if "source_url" in block:
                    source_url(block["source_url"])
            elif kind == "chart":
                chart_path(block.get("path"), base)
                text(block.get("caption"), 2000)
            else:
                rows = block.get("rows")
                if (not isinstance(rows, list) or not 2 <= len(rows) <= 101
                        or not isinstance(rows[0], list) or not 1 <= len(rows[0]) <= 8):
                    raise ValueError("Tables need a header and 1..100 data rows, with 1..8 columns")
                highlights = block.get("highlight_rows", [])
                if not isinstance(highlights, list) or not all(
                        type(i) is int and 1 <= i < len(rows) for i in highlights):
                    raise ValueError("Highlight indices start at the first data row (1)")
                for row in rows:
                    if not isinstance(row, list) or len(row) != len(rows[0]):
                        raise ValueError("Tables must be rectangular")
                    for value in row:
                        cell_text(value)
    news = brief.get("news", [])
    if not isinstance(news, list) or len(news) > 100:
        raise ValueError("News must be a bounded list")
    if not news and not any(not b.get("pdf_only") and b["type"] != "subheading" for b in sections["news"]):
        raise ValueError("Include verified news or a shared coverage note")
    for item in news:
        if not isinstance(item, dict):
            raise ValueError("Each news item must be an object")
        if parse_date(item.get("date")) > asof:
            raise ValueError("News cannot describe future events as published facts")
        for key in ("title", "summary", "reading"):
            text(item.get(key))
        source_url(item.get("source_url"))
    events_seen = set()
    for key in ("earnings", "recent_earnings"):
        items = brief.get(key, [])
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError("Earnings must be a bounded list")
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Each earnings item must be an object")
            event_date = parse_date(item.get("date"))
            if key == "earnings" and not start <= event_date <= end:
                raise ValueError("Earnings date outside the 14-day horizon")
            if key == "recent_earnings" and not start - timedelta(days=14) <= event_date < start:
                raise ValueError("Recent results must precede the anchor, within 14 days")
            if item.get("status") not in STATUSES:
                raise ValueError("Unrecognized earnings status")
            if item["status"] == "published" and event_date > asof:
                raise ValueError("Future results cannot be labelled published")
            if key == "recent_earnings" and item["status"] != "published":
                raise ValueError("Recent results require published status")
            for field in ("company", "period", "focus"):
                text(item.get(field), 2000)
            source_url(item["source_url"])
            signature = tuple(item[k].strip().casefold() for k in ("date", "company", "period"))
            if signature in events_seen:
                raise ValueError("Duplicate date, company and fiscal period in earnings")
            events_seen.add(signature)
    return brief


def calendar_rows(items):
    rows = [["Fecha", "Empresa", "Periodo fiscal", "Estado", "Qué observar"]]
    for item in sorted(items, key=lambda r: (r["date"], r["company"])):
        rows.append([item["date"],
                     {"text": item["company"], "url": item["source_url"]},
                     item["period"], STATUSES[item["status"]], item["focus"]])
    return rows


def edition_blocks(brief):
    start, end = earnings_window(brief["calendar_anchor"])
    yield {"type": "title", "text": brief["title"]}
    yield {"type": "cutoff", "text": brief["cutoff_note"]}
    for key, heading in SECTIONS:
        yield {"type": "section", "text": heading, "section": key}
        for block in brief["sections"][key]:
            yield dict(block, section=key)
        if key == "news":
            for item in brief.get("news", []):
                yield {"type": "subheading", "text": item["date"] + " | " + item["title"],
                       "source_url": item["source_url"]}
                yield {"type": "paragraph", "text": item["summary"]}
                yield {"type": "paragraph", "lead": "Lectura para el inversor.", "text": item["reading"]}
        if key == "earnings":
            yield {"type": "paragraph", "text": (
                f"El calendario abarca del {start:%d/%m/%Y} al {end:%d/%m/%Y}. "
                "Las fechas provisionales pueden cambiar.")}
            recent = brief.get("recent_earnings", [])
            if recent:
                yield {"type": "subheading", "text": "Resultados ya publicados"}
                yield {"type": "table", "rows": calendar_rows(recent)}
            for offset in (0, 7):
                first = start + timedelta(days=offset)
                last = first + timedelta(days=6)
                yield {"type": "subheading", "text": f"Semana {first} a {last}"}
                items = [r for r in brief.get("earnings", [])
                         if first <= parse_date(r["date"]) <= last]
                if items:
                    yield {"type": "table", "rows": calendar_rows(items)}
                else:
                    yield {"type": "paragraph", "text": (
                        "Esta edición no incluye anuncios verificados para esa semana. "
                        "Puede haber otras publicaciones.")}


def markup_cell(value):
    value_text = html.escape(cell_text(value))
    if isinstance(value, dict) and "url" in value:
        return f'<a href="{html.escape(value["url"], quote=True)}">{value_text}</a>'
    return value_text


def numeric_columns(rows):
    """Align monetary amounts, percentages and scores without treating dates as numbers."""
    number = re.compile(r"[+−-]?[\d.,\s]+(?:%|€|EUR|pp|pb|/100)?")
    return {i for i in range(1, len(rows[0]))
            if any(number.fullmatch(cell_text(row[i])) for row in rows[1:])
            and all(cell_text(row[i]) in ("—", "n/d", "s/d") or number.fullmatch(cell_text(row[i]))
                    for row in rows[1:])}


def html_table(rows, highlights=()):
    right = numeric_columns(rows)
    wide = len(rows[0]) >= 5
    css_class = "wide" if wide else "data"
    parts = [f'<div style="overflow-x:auto;margin:12px 0 18px"><table class="{css_class}" '
             'style="width:100%;border-collapse:collapse;font:14px/1.45 Georgia,serif;color:#404040">']
    for i, row in enumerate(rows):
        if i == 0:
            parts.append("<thead>")
        elif i == 1:
            parts.append("</thead><tbody>")
        parts.append("<tr>")
        for j, c in enumerate(row):
            align = "right" if j in right else "left"
            tag = "th" if not i or not j else "td"
            scope = ' scope="col"' if not i else ' scope="row"' if not j else ""
            bg = "#404040" if not i else "#FFFFFF" if i % 2 else "#F3F3F3"
            if i in highlights:
                bg = "#FFE7D8"
            color = "#FFFFFF" if not i else "#404040"
            label = ""
            if wide and i and j:
                name = html.escape(cell_text(rows[0][j]))
                label = f'<span class="key" style="display:none">{name} </span>'
            link_color = "#AD4004" if i else "#FFFFFF"
            value = markup_cell(c).replace("<a ", f'<a style="color:{link_color}" ')
            parts.append(f'<{tag}{scope} style="padding:8px 6px;text-align:{align};vertical-align:top;'
                         f'background:{bg};color:{color};border-bottom:1px solid #E1E1E1;'
                         f'font-weight:{"bold" if not i or not j else "normal"}">{label}{value}</{tag}>')
        parts.append("</tr>")
    return "".join(parts) + "</tbody></table></div>"


def render_html(brief, assets):
    pieces = ['<!doctype html><html lang="es"><head><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width,initial-scale=1">'
              '<style>@media only screen and (max-width:620px){'
              '.sheet{padding:16px!important}.wide thead{display:none!important}'
              '.wide,.wide tbody,.wide tr,.wide td,.wide th{display:block!important}'
              '.wide tr{margin-bottom:14px}.wide th{background:#404040!important;color:#fff!important}'
              '.wide th a{color:white!important}.wide td{text-align:right!important;padding:5px!important}'
              '.wide .key{display:inline-block!important;float:left;width:36%;text-align:left;color:#595959}'
              '.wide td:after{content:"";display:block;clear:both}h1{font-size:26px!important}'
              '}</style></head><body style="margin:0;background:#F3F3F3">'
              '<div class="sheet" style="max-width:720px;margin:auto;padding:26px;background:#fff;'
              'font:16px/1.55 Georgia,serif;color:#404040;border-top:5px solid #D04A02">',
              '<div style="font:700 12px/1.6 Arial,sans-serif;letter-spacing:1.2px;color:#AD4004">'
              'PERSPECTIVAS DE MERCADO &nbsp; / &nbsp; ' + brief["edition_date"] + '</div>']
    chart = 0
    styles = {
        "title": "font-size:31px;line-height:1.16;color:#292929;margin:14px 0",
        "section": "font-size:21px;line-height:1.3;color:#B64302;border-top:1px solid #DADADA;padding-top:14px;margin:26px 0 12px",
        "subheading": "font-size:17px;line-height:1.35;margin:19px 0 6px",
        "cutoff": "font-size:14px;line-height:1.45;color:#5E6063;margin:10px 0",
        "paragraph": "margin:0 0 12px",
    }
    for block in edition_blocks(brief):
        if block.get("pdf_only"):
            continue
        kind = block["type"]
        if kind == "table":
            pieces.append(html_table(block["rows"], block.get("highlight_rows", [])))
        elif kind == "chart":
            asset = assets[chart]
            chart += 1
            pieces.append(f'<img src="cid:{asset["content_id"]}" alt="{html.escape(block["caption"], quote=True)}" '
                          'style="width:100%;height:auto;display:block;margin:12px 0 6px">')
            pieces.append('<p style="font-size:14px;color:#606266;margin:0 0 18px">' +
                          html.escape(block["caption"]) + "</p>")
        else:
            tag = {"title": "h1", "section": "h2", "subheading": "h3"}.get(kind, "p")
            value = html.escape(block["text"]).replace("\n", "<br>")
            if "source_url" in block:
                url = html.escape(block["source_url"], quote=True)
                value = f'<a href="{url}" style="color:#A63E03">{value}</a>'
            if "lead" in block:
                value = "<strong>" + html.escape(block["lead"]) + "</strong> " + value
            style = styles[kind]
            if kind == "paragraph" and block.get("section") == "summary":
                style += ";background:#F7F6F4;border-left:3px solid #EB8C00;padding:12px 16px;margin:0 0 5px"
            pieces.append(f'<{tag} style="{style}">{value}</{tag}>')
    return "".join(pieces) + "</div></body></html>"


def render_pdf(brief, base, target, fonts):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                   Spacer, Table, TableStyle)
    for label, path in zip(("ReportBody", "ReportBold", "ReportItalic"), fonts):
        pdfmetrics.registerFont(TTFont(label, str(path)))
    pdfmetrics.registerFontFamily("ReportBody", normal="ReportBody",
                                  bold="ReportBold", italic="ReportItalic")
    styles = {}
    for name, size, leading, font, color in (
        ("paragraph", 11.5, 15.5, "ReportBody", "#404040"),
        ("title", 23, 27, "ReportBold", "#292929"),
        ("cutoff", 10.5, 14, "ReportBody", "#5D6064"),
        ("summary", 11.5, 16, "ReportBody", "#303030"),
        ("section", 15, 19, "ReportBold", "#D04A02"),
        ("subheading", 12.5, 16, "ReportBold", "#404040"),
        ("caption", 9.5, 12, "ReportItalic", "#6D6E71"),
        ("cell", 10, 13, "ReportBody", "#404040"),
        ("head", 10, 13, "ReportBold", "#FFFFFF"),
    ):
        styles[name] = ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                                      textColor=colors.HexColor(color), spaceAfter=8,
                                      spaceBefore=8 if name in {"section", "subheading"} else 0,
                                      allowOrphans=0, allowWidows=0,
                                      keepWithNext=name in {"title", "section", "subheading"})
    for key in ("head", "cell"):
        styles[key+"_right"] = ParagraphStyle(key+"_right", parent=styles[key], alignment=TA_RIGHT)
    styles["summary"].backColor = colors.HexColor("#F6F5F3")
    styles["summary"].borderPadding = (5, 9, 5, 9)
    styles["summary"].leftIndent = styles["summary"].rightIndent = 9
    styles["summary"].spaceBefore = 6
    styles["summary"].spaceAfter = 9
    flow = []
    blocks = [dict(b, _keep_next=False) for b in edition_blocks(brief)]
    for pos, block in enumerate(blocks):
        kind = block["type"]
        if kind == "section" and block["section"] in brief.get("pdf_break_before", []):
            flow.append(PageBreak())
        if kind == "table":
            numeric = numeric_columns(block["rows"])
            rows = []
            for i, row in enumerate(block["rows"]):
                cells = []
                for j, c in enumerate(row):
                    key = ("head" if i == 0 else "cell") + ("_right" if j in numeric else "")
                    value = markup_cell(c)
                    if i:
                        value = value.replace("<a href=", '<a color="#AC4004" href=')
                    cells.append(Paragraph(value, styles[key]))
                rows.append(cells)
            count = len(rows[0])
            # A4 frame width is 511 pt after the internal frame padding.
            weights = {3: [145, 118, 248], 4: [159, 110, 110, 132],
                       5: [147, 94, 89, 92, 89], 6: [131, 76, 76, 76, 76, 76],
                       7: [181, 55, 55, 55, 55, 55, 55],
                       8: [140, 53, 53, 53, 53, 53, 53, 53]}.get(count, [511/count]*count)
            if count == 5 and cell_text(block["rows"][0][0]) == "Fecha":
                weights = [72, 103, 77, 73, 186]
            table = Table(rows, colWidths=weights, repeatRows=1, splitByRow=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#404040")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F3F3")]),
                *(("BACKGROUND", (0, row), (-1, row), colors.HexColor("#FFE7D8"))
                  for row in block.get("highlight_rows", [])),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -1), .25, colors.HexColor("#DDDDDD")),
            ]))
            flow.append(table)
            flow.append(Spacer(1, 8))
        elif kind == "chart":
            path = chart_path(block["path"], base)
            width, height = ImageReader(str(path)).getSize()
            scale = min(511/width, 330/height)
            flow.append(KeepTogether([Image(str(path), width*scale, height*scale),
                                      Paragraph(html.escape(block["caption"]), styles["caption"])]))
        else:
            value = html.escape(block["text"]).replace("\n", "<br/>")
            if "source_url" in block:
                value = f'<link href="{html.escape(block["source_url"], quote=True)}" color="#B64302">{value}</link>'
            if "lead" in block:
                value = "<b>" + html.escape(block["lead"]) + "</b> " + value
            summary = kind == "paragraph" and block.get("section") == "summary"
            para = Paragraph(value, styles["summary" if summary else kind])
            # Keep compact asset notes and the news reading together when they fit.
            if kind == "subheading":
                end = pos + 1
                while end < len(blocks) and blocks[end]["type"] == "paragraph":
                    end += 1
                if sum(len(b["text"]) for b in blocks[pos:end]) <= 1250:
                    for part in blocks[pos+1:end-1]:
                        part["_keep_next"] = True
            if block["_keep_next"]:
                para.keepWithNext = 1
            flow.append(para)
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#AD4004"))
        canvas.setFont("ReportBold", 9)
        canvas.drawString(42, 810, "PERSPECTIVAS DE MERCADO")
        canvas.drawRightString(553, 810, brief["edition_date"])
        canvas.setStrokeColor(colors.HexColor("#D04A02"))
        canvas.setLineWidth(1.6)
        canvas.line(42, 802, 553, 802)
        canvas.setLineWidth(.5)
        canvas.setStrokeColor(colors.HexColor("#C4C4C4"))
        canvas.line(42, 37, 553, 37)
        canvas.setFont("ReportBody", 8.5)
        canvas.setFillColor(colors.HexColor("#606266"))
        canvas.drawString(42, 23, "Investigación independiente   /   Edición privada")
        canvas.drawRightString(553, 23, f"{doc.page:02d}")
        canvas.restoreState()
    doc = SimpleDocTemplate(str(target), pagesize=(595.28, 841.89),
                            leftMargin=36, rightMargin=36, topMargin=48, bottomMargin=43,
                            title=brief["title"], author="Investigación independiente")
    doc.build(flow, onFirstPage=footer, onLaterPages=footer)


def write_newsletter(brief, base, output_root, fonts=None):
    validate_brief(brief, base)
    if fonts is not None:
        if len(fonts) != 3 or not all(Path(p).is_file() for p in fonts):
            raise ValueError("Supply regular, bold and italic local font files")
    output = Path(output_root) / ("newsletter_" + uuid4().hex)
    output.mkdir(parents=True, exist_ok=False)
    assets = []
    for block in edition_blocks(brief):
        if block["type"] != "chart" or block.get("pdf_only"):
            continue
        source = chart_path(block["path"], base)
        name = f"figure-{len(assets)+1}"
        destination = output / "assets" / (name + source.suffix.lower())
        destination.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, destination)
        assets.append({"file": destination.relative_to(output).as_posix(),
                       "content_id": name,
                       "mime_type": "image/png" if source.suffix.lower() == ".png" else "image/jpeg"})
    (output / "newsletter.html").write_text(render_html(brief, assets), encoding="utf-8")
    if fonts is not None:
        render_pdf(brief, base, output / "newsletter.pdf", fonts)
    manifest = {"edition_date": brief["edition_date"], "html": "newsletter.html",
                "pdf": "newsletter.pdf" if fonts is not None else None, "inline": assets}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", required=True, help="Private editorial JSON")
    parser.add_argument("--output", default="outputs")
    parser.add_argument("--font-regular")
    parser.add_argument("--font-bold")
    parser.add_argument("--font-italic")
    args = parser.parse_args()
    fonts = (args.font_regular, args.font_bold, args.font_italic)
    if any(fonts) and not all(fonts):
        parser.error("Supply all three local font files, or none for HTML only")
    path = Path(args.brief)
    brief = json.loads(path.read_text(encoding="utf-8-sig"))
    print(write_newsletter(brief, path.parent, args.output, fonts if all(fonts) else None))


if __name__ == "__main__":
    main()
