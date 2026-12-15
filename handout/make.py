"""card.html 을 두 단짜리 A4 PDF 로 만든다.

쓰는 법:
    uv run --with pymupdf python make.py [--font 글꼴.ttf] [--html card.html] [--out card.pdf]

한글 글꼴 파일(.ttf)이 있어야 한다. --font 를 주지 않으면 macOS 의 AppleGothic 을 찾는다.
만든 뒤 쪽마다 PNG 로도 내보낸다. 눈으로 보고 넘치거나 잘린 곳이 없는지 확인한다.
"""
import argparse
from pathlib import Path

import pymupdf

ap = argparse.ArgumentParser()
ap.add_argument("--font", default="/System/Library/Fonts/Supplemental/AppleGothic.ttf")
ap.add_argument("--html", default="card.html")
ap.add_argument("--out", default="card.pdf")
a = ap.parse_args()

here = Path(__file__).parent
font = Path(a.font)
if not font.exists():
    raise SystemExit(f"글꼴 파일이 없습니다: {font}  (--font 로 한글 .ttf 를 알려 주세요)")
html = (here / a.html).read_text(encoding="utf-8")
css = (here / "card.css").read_text(encoding="utf-8").replace("AppleGothic.ttf", font.name)
story = pymupdf.Story(html=html, user_css=css, archive=pymupdf.Archive(str(font.parent)))

W, H = pymupdf.paper_size("a4")
M, G = 28, 16
cw = (W - 2 * M - G) / 2
rects = [pymupdf.Rect(M, M, M + cw, H - M), pymupdf.Rect(M + cw + G, M, W - M, H - M)]
writer = pymupdf.DocumentWriter(str(here / a.out))
more, pages = 1, 0
while more:
    dev = writer.begin_page(pymupdf.Rect(0, 0, W, H))
    pages += 1
    for r in rects:
        more, _ = story.place(r)
        story.draw(dev)
        if not more:
            break
    writer.end_page()
writer.close()
doc = pymupdf.open(str(here / a.out))
for i, page in enumerate(doc):
    out_pdf = here / a.out
    page.get_pixmap(dpi=110).save(str(out_pdf.with_name(f"{out_pdf.stem}-{i + 1}.png")))
print(f"{a.out}: {pages}쪽" + ("" if pages == 1 else "  ← 한 장을 넘었습니다. 줄이세요."))
