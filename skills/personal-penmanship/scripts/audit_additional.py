#!/usr/bin/env python3
"""Create a labeled, visually reviewable PDF of the newly fitted contours."""

import argparse
import json
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject
from reportlab.pdfgen import canvas

import train_additional
from renderer import Hand


PAGE = (612, 792)


def label(ch):
    return ch.encode('ascii', 'backslashreplace').decode()


def draw_glyph(c, glyph, x, y, size=30, max_width=110):
    scale = min(size / glyph['referenceHeight'], max_width / glyph['width'])
    c.saveState()
    c.translate(x, y - glyph.get('baseline', 0) * scale)
    c.scale(scale, scale)
    path = c.beginPath()
    for subpath in glyph['paths']:
        for op, numbers in subpath:
            if op == 'm': path.moveTo(*numbers)
            elif op == 'l': path.lineTo(*numbers)
            elif op == 'c': path.curveTo(*numbers)
            elif op == 'h': path.close()
    c.drawPath(path, stroke=0, fill=1, fillMode=1)
    c.restoreState()


def header(c, title, page):
    c.setFillColorRGB(.10, .12, .15)
    c.setFont('Helvetica-Bold', 15)
    c.drawString(32, 755, title)
    c.setFont('Helvetica', 8)
    c.drawRightString(580, 757, f'{page}')
    c.setLineWidth(.5)
    c.line(32, 744, 580, 744)


def contact(c, added):
    entries = [(ch, glyph) for ch, variants in added.items() for glyph in variants]
    cols, rows = 4, 10
    for page_start in range(0, len(entries), cols * rows):
        if page_start: c.showPage()
        header(c, 'Cole S - Source contour audit', page_start // (cols * rows) + 1)
        for offset, (ch, glyph) in enumerate(entries[page_start:page_start + cols * rows]):
            row, col = divmod(offset, cols)
            x = 32 + col * 138
            y = 714 - row * 68
            c.setStrokeColorRGB(.82, .84, .87)
            c.rect(x, y - 52, 132, 62, stroke=1, fill=0)
            c.setFillColorRGB(.10, .12, .15)
            c.setFont('Helvetica-Bold', 9)
            c.drawString(x + 5, y, label(ch))
            c.setFont('Helvetica', 6)
            ids = ','.join(map(str, glyph['source']['subpathIds']))
            c.drawString(x + 5, y - 40, 'p1: ' + ids[:26])
            if len(ids) > 26: c.drawString(x + 5, y - 48, ids[26:52])
            if glyph.get('renderRecommended', True):
                c.setFillColorRGB(.03, .02, .30)
            else:
                c.setFillColorRGB(.55, .25, .12)
            draw_glyph(c, glyph, x + 37, y - 32)
    c.showPage()


def comparison(c, old, new):
    header(c, 'Cole S - Existing / candidate comparison', 3)
    c.setFont('Helvetica-Bold', 10)
    c.drawString(34, 718, 'Existing')
    c.drawString(315, 718, 'Candidate')
    chars = ['e', '0', '2', '4', '6', '8', '#', 'F', 'G', 'H', 'N', 'P', 'S', 'f', 'v', ';', 'ρ']
    for i, ch in enumerate(chars):
        y = 686 - i * 39
        c.setFillColorRGB(.1, .12, .15)
        c.setFont('Helvetica', 8)
        c.drawString(35, y, label(ch))
        c.drawString(315, y, label(ch))
        older = next(g for g in old.glyphs[ch] if g.get('renderRecommended', True))
        newer = next(
            (g for g in new.glyphs[ch]
             if (g.get('source') or {}).get('filename') == train_additional.SOURCE_NAME
             and g.get('renderRecommended', True)),
            next(g for g in new.glyphs[ch] if g.get('renderRecommended', True)),
        )
        c.setFillColorRGB(.22, .22, .22)
        draw_glyph(c, older, 92, y - 7, 27, 95)
        c.setFillColorRGB(.03, .02, .30)
        draw_glyph(c, newer, 370, y - 7, 27, 95)
        c.setStrokeColorRGB(.90, .90, .90)
        c.line(32, y - 16, 580, y - 16)
    c.showPage()


def sample_line(c, hand, text, x, y, width=252, size=15):
    nodes = hand.parse(text)
    actual = min(size, size * width / max(hand.width(nodes, size), .01))
    if actual < 10:
        raise ValueError(f'Sample too wide: {text!r}')
    hand.c = c
    hand.nodes(nodes, x, y, actual)


def demo(c, old, new, seed):
    header(c, 'Cole S - Readability at working size', 4)
    c.setFont('Helvetica', 8)
    c.drawString(34, 714, f'Fixed seed: {seed}')
    c.drawString(34, 695, 'Existing')
    c.drawString(315, 695, 'Candidate')
    samples = [
        'ES 10 EF 14 LS 10 LF 14',
        'TF 0 PS 12',
        'PV EV AC',
        '06 08 60 68 80 86 88',
        'e c o  e c o  e c o',
        'C D L R T U  F G H N P S',
        'f\'_c  A_s  M_u  ρ φ ε',
        '0.0068 + 28.99 = 29.0',
        'H # H #  1 I l  0 O',
    ]
    for i, item in enumerate(samples):
        y = 660 - i * 43
        c.setFont('Helvetica', 7)
        c.setFillColorRGB(.3, .3, .3)
        c.drawString(34, y + 20, item.encode('ascii', 'backslashreplace').decode())
        c.drawString(315, y + 20, item.encode('ascii', 'backslashreplace').decode())
        c.setFillColorRGB(.03, .02, .18)
        sample_line(c, old, item, 34, y)
        sample_line(c, new, item, 315, y)
    c.setFont('Helvetica', 7)
    c.setFillColorRGB(.3, .3, .3)
    c.drawString(34, 245, 'New symbol (no existing glyph):')
    c.drawString(315, 245, '$2,500')
    c.setFillColorRGB(.03, .02, .18)
    sample_line(c, new, '$2,500', 315, 225)

    c.setFont('Helvetica', 7)
    c.setFillColorRGB(.3, .3, .3)
    c.drawString(34, 184, 'The square-node, right-angle CPM drafting check is on the next page.')
    c.showPage()


def cpm_demo(c, hand):
    """PS/PF rhombuses, square activities, and a bridged crossing."""
    header(c, 'Cole S - CPM drafting check', 5)
    c.setFont('Helvetica', 9)
    c.setFillColorRGB(.18, .19, .21)
    c.drawString(36, 717, 'PS/PF rhombuses, square activities, and right-angle dependencies')
    c.setFont('Helvetica', 8)
    c.drawString(36, 700, 'Example geometry only; ES/EF and LS/LF are field labels. The bottom numeral is duration.')

    stroke = (.09, .10, .16)
    c.setStrokeColorRGB(*stroke)
    c.setLineWidth(1.4)
    size = 76
    nodes = [('B', 130, 393, 3), ('C', 130, 190, 2),
             ('D', 408, 393, 4), ('E', 408, 550, 2)]
    for ch, x, y, duration in nodes:
        c.rect(x, y, size, size, stroke=1, fill=0)
        c.line(x, y + 16, x + size, y + 16)
        c.line(x, y + 32, x + size, y + 32)
        c.line(x, y + 56, x + size, y + 56)
        c.line(x + size / 2, y + 16, x + size / 2, y + 32)
        c.line(x + size / 2, y + 56, x + size / 2, y + size)
        c.setFont('Helvetica', 7)
        c.setFillColorRGB(.25, .26, .28)
        c.drawString(x + 7, y + 63, 'ES')
        c.drawString(x + 45, y + 63, 'EF')
        c.drawString(x + 7, y + 21, 'LS')
        c.drawString(x + 45, y + 21, 'LF')
        c.setFillColorRGB(.03, .02, .18)
        sample_line(c, hand, ch, x + 28, y + 38, 26, 17)
        duration_text = str(duration)
        duration_width = hand.width(hand.parse(duration_text), 12)
        sample_line(c, hand, duration_text,
                    x + (size - duration_width) / 2, y + 2.5, 28, 12)

    # Only the project start and project finish use rhombuses.
    for ch, center_x, center_y in [('PS', 55, 330), ('PF', 560, 480)]:
        half = 28
        diamond = c.beginPath()
        diamond.moveTo(center_x, center_y + half)
        diamond.lineTo(center_x + half, center_y)
        diamond.lineTo(center_x, center_y - half)
        diamond.lineTo(center_x - half, center_y)
        diamond.close()
        c.setStrokeColorRGB(*stroke)
        c.setLineWidth(1.4)
        c.drawPath(diamond, stroke=1, fill=0)
        c.setFillColorRGB(.03, .02, .18)
        sample_line(c, hand, ch, center_x - 13, center_y - 5, 27, 11)

    def arrow_right(x, y):
        c.line(x, y, x - 8, y + 5)
        c.line(x, y, x - 8, y - 5)

    def arrow_down(x, y):
        c.line(x, y, x - 5, y + 8)
        c.line(x, y, x + 5, y + 8)

    # The PS fork is a real junction, shown with a dot. Every segment between
    # endpoint boxes is horizontal or vertical.
    c.setStrokeColorRGB(*stroke)
    c.setLineWidth(1.5)
    c.line(83, 330, 110, 330)
    c.line(110, 228, 110, 431)
    c.line(110, 431, 130, 431)
    c.line(110, 228, 130, 228)
    c.circle(110, 330, 2.1, stroke=0, fill=1)
    arrow_right(130, 431)
    arrow_right(130, 228)

    # C to E crosses B to D without a junction.
    c.line(206, 228, 300, 228)
    c.line(300, 228, 300, 588)
    c.line(300, 588, 408, 588)
    arrow_right(408, 588)

    # B to D: two horizontal legs joined by a raised bridge. A broad white
    # under-stroke knocks out the other dependency behind the bridge, so the
    # lines do not visually form a junction at the crossing.
    cx, cy, radius = 300, 431, 13
    bridge = c.beginPath()
    bridge.moveTo(cx - radius, cy)
    bridge.curveTo(cx - radius, cy + 19, cx + radius, cy + 19,
                   cx + radius, cy)
    c.setStrokeColorRGB(1, 1, 1)
    c.setLineWidth(9)
    c.drawPath(bridge, stroke=1, fill=0)
    c.setStrokeColorRGB(*stroke)
    c.setLineWidth(1.5)
    c.line(206, cy, cx - radius, cy)
    c.drawPath(bridge, stroke=1, fill=0)
    c.line(cx + radius, cy, 408, cy)
    arrow_right(408, cy)

    # D and E reach the project finish at different sides of its rhombus.
    c.line(484, 431, 510, 431)
    c.line(510, 431, 510, 480)
    c.line(510, 480, 532, 480)
    arrow_right(532, 480)
    c.line(484, 588, 560, 588)
    c.line(560, 588, 560, 508)
    arrow_down(560, 508)

    c.setFont('Helvetica-Bold', 9)
    c.setFillColorRGB(.10, .12, .15)
    c.drawString(36, 59, 'Bridge: crossing without a connection')
    c.setFont('Helvetica', 8)
    c.drawString(36, 43, 'The raised B-to-D line passes over C-to-E; the dot at PS is a true branch.')
    c.showPage()


def digit_variants(c, model):
    entries = [(ch, index, glyph)
               for ch in '02468e'
               for index, glyph in enumerate(model.glyphs[ch])]
    for page_start in range(0, len(entries), 40):
        if page_start: c.showPage()
        header(c, 'Cole S - Candidate variant audit', 6 + page_start // 40)
        for offset, (ch, index, glyph) in enumerate(entries[page_start:page_start + 40]):
            row, col = divmod(offset, 4)
            x, y = 32 + col * 138, 714 - row * 68
            c.setStrokeColorRGB(.82, .84, .87)
            c.rect(x, y - 52, 132, 62, stroke=1, fill=0)
            c.setFillColorRGB(.10, .12, .15)
            c.setFont('Helvetica-Bold', 9)
            c.drawString(x + 5, y, f'{ch} / v{index}')
            source = glyph.get('source') or {}
            ids = ','.join(map(str, source.get('subpathIds', [])))
            c.setFont('Helvetica', 6)
            c.drawString(x + 5, y - 42, f"p{source.get('page', '?')}: {ids[:27]}")
            c.setFillColorRGB(.55, .25, .12) if not glyph.get('renderRecommended', True) else c.setFillColorRGB(.22, .22, .22)
            draw_glyph(c, glyph, x + 37, y - 32)


def remove_metadata(source, destination):
    reader = PdfReader(source)
    writer = PdfWriter()
    for page in reader.pages:
        page.pop(NameObject('/Annots'), None)
        writer.add_page(page)
    writer._info = None
    writer._root_object.pop(NameObject('/Metadata'), None)
    writer._root_object.pop(NameObject('/AcroForm'), None)
    with open(destination, 'wb') as stream:
        writer.write(stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--old-model', type=Path, required=True)
    parser.add_argument('--new-model', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seed', type=int, default=414)
    args = parser.parse_args()
    _, added, _ = train_additional.candidate_model(args.new_model.parent / 'training')
    old, new = Hand(args.old_model, args.seed), Hand(args.new_model, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix('.draft.pdf')
    c = canvas.Canvas(str(temporary), pagesize=PAGE, pageCompression=1, invariant=1)
    contact(c, added)
    comparison(c, old, new)
    demo(c, old, new, args.seed)
    cpm_demo(c, new)
    digit_variants(c, new)
    c.save()
    remove_metadata(temporary, args.output)
    temporary.unlink()
    print(args.output)


if __name__ == '__main__':
    main()
