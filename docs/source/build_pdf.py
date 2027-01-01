"""Builds the PDFs in docs/pdf from the Markdown and HTML sources.

Needs: pip install markdown playwright, Chrome, and mmdc (mermaid-cli) for the diagrams.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright

SRC = Path(__file__).resolve().parent
DOCS = SRC.parent
CSS = """<link rel="stylesheet" href="%s/brand.css"><style>@page{size:A4;margin:18mm 17mm 19mm}body{font-size:10.3pt;line-height:1.5}
h1{font-size:25pt;margin:0 0 5mm;color:#0f3a42;break-before:page}h1:first-of-type{break-before:auto}h2{font-size:15.5pt;margin:8mm 0 2.5mm;color:#0b6b76;break-after:avoid}h3{font-size:12.5pt;margin:5mm 0 2mm;break-after:avoid}p,ul,ol{margin:0 0 3mm}
table{border-collapse:collapse;width:100%%;margin:0 0 4mm;font-size:9.1pt;line-height:1.38}th{text-align:left;background:#e9eef0}td,th{border:.2mm solid #c6d1d6;padding:1.5mm 2mm;vertical-align:top}tr{break-inside:avoid}
code{font-size:8.8pt;background:#eef2f4;padding:0 .8mm;overflow-wrap:anywhere}pre{background:#eef2f4;padding:3mm;white-space:pre-wrap;font-size:8.4pt;line-height:1.42;break-inside:avoid}pre code{background:none;padding:0;font-size:inherit}img{max-width:100%%;max-height:120mm;display:block;margin:2mm auto 4mm}a{color:#0b6b76}
.cover{height:245mm;display:flex;flex-direction:column;justify-content:space-between;break-after:page}.cover .t{font:600 46pt/1.05 BC;color:#0f3a42}.cover p{font-size:14pt}</style>""" % SRC.as_uri()


def html(files, title, cover, tmp, chrome):
    body = f'<div class="cover"><p>CT Electronics, a division of Codexus Technologies</p><div><div class="t">{title}</div><p style="margin-top:6mm">{cover}</p></div><img src="{(DOCS.parent / "media/node-3d.png").as_uri()}"><p>Version 1.0, 1 January 2027</p></div>' if cover else ""
    for n, f in enumerate(files):
        text = (DOCS / f).read_text()

        def diagram(m, k=[0]):
            k[0] += 1
            (tmp / "d.mmd").write_text(m.group(1))
            (tmp / "p.json").write_text('{"args":["--no-sandbox"],"executablePath":"%s"}' % chrome)
            (tmp / "c.json").write_text('{"theme":"neutral","themeVariables":{"fontSize":"15px"}}')
            out = tmp / f"d{n}-{k[0]}.png"
            subprocess.run(["mmdc", "-q", "-i", tmp / "d.mmd", "-o", out, "-s", "3", "-p", tmp / "p.json", "-c", tmp / "c.json"], check=True)
            return f"![diagram]({out.as_uri()})"

        text = re.sub(r"```mermaid\n(.*?)```", diagram, text, flags=re.S)
        text = re.sub(r"\]\((\.\./[^)#]+)\)", lambda m: f"]({(DOCS / m.group(1)).resolve().as_uri()})", text)
        body += re.sub(r'<a href="(?!http)[^"]*">(.*?)</a>', r"\1", markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"]))
    return f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>{CSS}{body}</html>'


def main(chrome="/usr/bin/google-chrome"):
    out = DOCS / "pdf"
    out.mkdir(exist_ok=True)
    foot = '<div style="font:8px Arial;color:#4b616b;width:100%;padding:0 17mm;display:flex;justify-content:space-between"><span>StockSense</span><span class="pageNumber"></span></div>'
    with sync_playwright() as p, tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox", "--allow-file-access-from-files"])
        pg = b.new_page()
        for name in ("datasheet", "poster"):
            pg.goto((SRC / f"{name}.html").as_uri())
            pg.pdf(path=out / f"StockSense-{name}.pdf", prefer_css_page_size=True, print_background=True)
        package = [x.name for x in sorted(DOCS.glob("[01]*.md"))]
        for name, files, title, cover in (("user-manual", ["user-manual.md"], "StockSense user manual", "Set-up, daily use and help"), ("design-package", package + ["deployment.md"], "StockSense design package", "Market, requirements, architecture, hardware, firmware, analytics, risks and tests")):
            (tmp / "x.html").write_text(html(files, title, cover, tmp, chrome))
            pg.goto((tmp / "x.html").as_uri())
            pg.pdf(path=out / f"StockSense-{name}.pdf", prefer_css_page_size=True, print_background=True, display_header_footer=True, header_template="<span></span>", footer_template=foot)
        b.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
