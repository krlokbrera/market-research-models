"""Figures and an optional quantitative appendix. Local files only."""
from pathlib import Path
from xml.sax.saxutils import escape


def render_charts(table, prices, config, output, georgia_dir=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    import numpy as np

    output = Path(output)
    benchmark = config["benchmark"]
    sectors = config["sectors"]
    style = {"font.size": 10, "text.color": "#404040", "axes.labelcolor": "#404040",
             "xtick.color": "#555555", "ytick.color": "#404040"}
    if georgia_dir:
        font = str(Path(georgia_dir)/"georgia.ttf")
        font_manager.fontManager.addfont(font)
        style["font.family"] = font_manager.FontProperties(fname=font).get_name()
    ordered = table.sort_index().sort_values("score", ascending=False, kind="stable")
    candidates = ordered.index[ordered.selected].tolist()
    with plt.rc_context(style):
        fig, ax = plt.subplots(figsize=(9, max(3.2, .30*len(ordered)+1.15)), layout="constrained")
        labels = []
        for t, row in ordered.iterrows():
            marks = (" *" if sectors[t].get("baseline") else "") + (" [C]" if row.selected else "")
            labels.append(sectors[t]["name"] + marks)
        values = ordered.relative_3m.to_numpy() * 100
        span = max(.5, max(0., values.max()) - min(0., values.min()))
        bars = ax.barh(range(len(values)), values, height=.59,
                       color=["#D04A02" if v else "#79828B" for v in ordered.selected])
        ax.set_yticks(range(len(labels)), labels)
        ax.invert_yaxis()
        ax.set_xlim(min(0., values.min()) - span*.16, max(0., values.max()) + span*.16)
        ax.axvline(0, color="#404040", linewidth=.9)
        ax.bar_label(bars, labels=[f"{v:+.1f}".replace(".", ",") for v in values],
                     fontsize=9.5, padding=4)
        ax.set_xlabel(f"Diferencia frente a {benchmark} en 63 intervalos (puntos porcentuales)")
        ax.xaxis.set_major_locator(MaxNLocator(6))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}".replace(".", ",")))
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#E4E4E4", linewidth=.6)
        ax.tick_params(length=0, pad=5)
        ax.spines[:].set_visible(False)
        fig.savefig(output/"relative_strength.png", dpi=180)
        plt.close(fig)

        base = prices[candidates+[benchmark]].tail(127)
        base = base/base.iloc[0]*100
        fig, ax = plt.subplots(figsize=(9, 4.1), layout="constrained")
        for i, ticker in enumerate(base):
            ref = ticker == benchmark
            name = sectors.get(ticker, {}).get("name", ticker)
            final = f"{base[ticker].iloc[-1]:.1f}".replace(".", ",")
            ax.plot(base.index, base[ticker], label=f"{name}  {final}",
                    color="#404040" if ref else ("#D04A02", "#1A6B72", "#88609A")[i],
                    linestyle="--" if ref else ("-", "-.", ":")[i], linewidth=2)
        ax.set_ylabel("Evolución en EUR (base 100)")
        ticks = base.index[np.linspace(0, len(base)-1, 6, dtype=int)]
        ax.set_xticks(ticks, [d.strftime("%d/%m") for d in ticks])
        ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y:g}".replace(".", ",")))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#E4E4E4", linewidth=.7)
        ax.axhline(100, color="#969696", linewidth=.7, zorder=-1)
        ax.legend(ncol=2 if candidates else 1, frameon=False, loc="lower left",
                  bbox_to_anchor=(0, 1.01, 1, .2), mode="expand", borderaxespad=0)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        fig.savefig(output/"candidate_history.png", dpi=180)
        plt.close(fig)


def render_report(table, prices, config, output, georgia_dir=None, metadata=None):
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, Table, TableStyle
    from reportlab.lib.styles import ParagraphStyle

    output = Path(output)
    render_charts(table, prices, config, output, georgia_dir)
    font = "Times-Roman"
    if georgia_dir:
        pdfmetrics.registerFont(TTFont("Georgia", str(Path(georgia_dir)/"georgia.ttf")))
        font = "Georgia"
    pdf = canvas.Canvas(str(output/"sector_report.pdf"), pagesize=(595, 842))
    pdf.setTitle("Radar sectorial de ETF")
    style = ParagraphStyle("body", fontName=font, fontSize=10.5, leading=14,
                           textColor=HexColor("#404040"))

    def text(value, y, size=10.5):
        p = Paragraph(escape(value), ParagraphStyle("p", parent=style, fontSize=size,
                                                   leading=max(14, size*1.25)))
        _, height = p.wrap(507, 800)
        if y-height < 42:
            raise ValueError("Report text exceeds page")
        p.drawOn(pdf, 44, y-height)
        return y-height-9

    def header(page):
        pdf.setFillColor(HexColor("#D04A02"))
        pdf.rect(44, 790, 507, 4, fill=1, stroke=0)
        text("Radar sectorial de ETF", 774, 20)
        text(f"Cierre del {prices.index[-1]:%d/%m/%Y}   |   EUR   |   {page}/2", 738)
        pdf.setFillColor(HexColor("#404040"))
        pdf.setFont(font, 8)
        pdf.drawString(44, 28, "Investigación independiente   /   Anexo cuantitativo")

    header(1)
    pdf.drawImage(str(output/"relative_strength.png"), 44, 433, width=507, height=280,
                  preserveAspectRatio=True)
    y = text("Orden por puntuación global. [C] indica seguimiento semanal y * observación permanente.", 424)
    rows = [["ETF", "3 meses", "6 meses", "Vol. anual", "Caída máx.", "Puntos"]]
    highlights = []
    for ticker, row in table.head(13).iterrows():
        if row.selected:
            highlights.append(len(rows))
        label = ticker + (" [C]" if row.selected else "")
        rows.append([label] + [v.replace(".", ",") for v in
                     [f"{row.return_3m:+.1%}", f"{row.return_6m:+.1%}", f"{row.volatility:.1%}",
                      f"{row.drawdown_1y:.1%}", f"{row.score:.1f}"]])
    grid = Table(rows, colWidths=[120, 74, 74, 84, 84, 71], rowHeights=20)
    grid.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#404040")),
        ("TEXTCOLOR", (0, 0), (-1, 0), HexColor("#FFFFFF")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [HexColor("#FFFFFF"), HexColor("#F3F3F3")]),
        *(("BACKGROUND", (0, i), (-1, i), HexColor("#FFE7D8")) for i in highlights)
    ]))
    _, height = grid.wrap(507, 350)
    y -= height
    grid.drawOn(pdf, 44, y)
    y -= 11
    text(f"Tabla de {min(13, len(table))} de {len(table)} ETF disponibles. Plazos de 63 y 126 "
         "intervalos. Volatilidad de 63 retornos anualizada con 252. Caída máxima de 252 intervalos.", y)
    pdf.showPage()
    header(2)
    pdf.drawImage(str(output/"candidate_history.png"), 44, 453, width=507, height=250,
                  preserveAspectRatio=True)
    y = text("Seguimiento semanal", 438, 15)
    candidates = table.index[table.selected].tolist()
    y = text(", ".join(config["sectors"][t]["name"] for t in candidates)
             if candidates else "Sin candidatos con datos comparables en este corte.", y)
    if metadata and not metadata["rotation_allowed"]:
        y = text("Sin nueva decisión. Se conserva el estado anterior si está disponible.", y)
        if metadata["unpriced_previous"]:
            y = text("Sin cobertura actual para " + ", ".join(metadata["unpriced_previous"]), y)
    y = text(f"Entre el {prices.index[-127]:%d/%m/%Y} y el {prices.index[-1]:%d/%m/%Y} "
             "se comparan 127 cierres comunes en EUR. La leyenda muestra los valores finales. "
             "La evolución de los candidatos actuales no corresponde a una cartera histórica.", y)
    y = text("La puntuación combina fuerza relativa a 63 y 126 intervalos (35 % y 25 %), "
             "menor volatilidad (20 %) y menor caída (20 %). Es un rango dentro de la muestra. "
             "No mide valoración ni probabilidad de beneficio.", y)
    rotation = config.get("rotation", {})
    y = text(f"Para entrar se exigen {rotation.get('entry', 60)} puntos y para seguir, "
             f"{rotation.get('exit_score', 40)}. En ambos casos se exige rentabilidad positiva "
             "a 63 intervalos y superior a la referencia, con cierre sobre la media de 200 sesiones.", y)
    text("Los datos ausentes limitan la cobertura. Los precios ajustados reflejan los gastos "
         "del fondo. La comparación excluye costes de negociación, cambio e impuestos.", y)
    pdf.save()
