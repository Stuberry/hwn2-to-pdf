"""将掌阅单画布 HWN2 手写笔迹重绘为变线宽矢量 PDF。"""

import os
import tempfile
from contextlib import closing
from math import ceil, floor, hypot, sqrt

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, NameObject

from hwn2_reader import load_strokes, open_notebook


def xy(x, y):
    return f'{x:.2f} {y:.2f}'


def simplify(samples, tolerance=.25):
    # 坐标和半径一起简化，保留原地运笔时的线宽变化。
    if len(samples) <= 2:
        return samples
    keep = {0, len(samples) - 1}
    pending = [(0, len(samples) - 1)]
    while pending:
        i, j = pending.pop()
        x, y, r = samples[i]
        u, v, s = samples[j]
        dx, dy, dr = u - x, v - y, s - r
        norm = dx * dx + dy * dy + dr * dr
        limit, split = tolerance * tolerance, None
        for k in range(i + 1, j):
            u, v, s = samples[k]
            a, b, c = u - x, v - y, s - r
            t = min(1., max(0., (a * dx + b * dy + c * dr) / norm)) if norm else 0.
            dist = (a - t * dx)**2 + (b - t * dy)**2 + (c - t * dr)**2
            if dist > limit:
                limit, split = dist, k
        if split is not None:
            keep.add(split)
            pending.extend(((i, split), (split, j)))
    return [samples[k] for k in sorted(keep)]


def stroke_outline(points, width):
    # 根据每个采样点的压力设置圆形截面。实际设备的笔刷曲线未知。
    samples = simplify([(x, y, width * (.15 + .85 * min(1., max(0., p))) / 2)
                        for x, y, p in points])
    for (x, y, r), (u, v, s) in zip(samples, samples[1:]):
        d = hypot(u - x, v - y)
        if d <= abs(r - s):
            continue
        # 两个圆的公切线与点圆组合成连续的笔画轮廓。
        dx, dy = (u - x) / d, (v - y) / d
        a = (r - s) / d
        b = sqrt(max(0., 1. - a * a))
        lx, ly = a * dx + b * dy, a * dy - b * dx
        rx, ry = a * dx - b * dy, a * dy + b * dx
        yield (f'{xy(x+r*lx,y+r*ly)} m {xy(u+s*lx,v+s*ly)} l '
               f'{xy(u+s*rx,v+s*ry)} l {xy(x+r*rx,y+r*ry)} l h\n')
    for x, y, r in samples:
        q = r * .5522847498307936
        yield (f'{xy(x+r,y)} m {xy(x+r,y+q)} {xy(x+q,y+r)} {xy(x,y+r)} c '
               f'{xy(x-q,y+r)} {xy(x-r,y+q)} {xy(x-r,y)} c '
               f'{xy(x-r,y-q)} {xy(x-q,y-r)} {xy(x,y-r)} c '
               f'{xy(x+q,y-r)} {xy(x+r,y-q)} {xy(x+r,y)} c h\n')
    yield 'f\n'


def render(source, dest):
    with closing(open_notebook(source)) as db:
        strokes = list(load_strokes(db))
    if not strokes:
        raise ValueError('没有可导出的笔迹')
    xmin, ymin, xmax, ymax = float('inf'), float('inf'), -float('inf'), -float('inf')
    for points, width, _ in strokes:
        radius = width / 2
        for x, y, _ in points:
            xmin, ymin = min(xmin, x - radius), min(ymin, y - radius)
            xmax, ymax = max(xmax, x + radius), max(ymax, y + radius)
    left, top = floor(xmin) - 24, floor(ymin) - 24
    right, bottom = ceil(xmax) + 24, ceil(ymax) + 24
    scale = min(1., 3600 / max(right - left, bottom - top))
    w, h = scale * (right - left), scale * (bottom - top)
    content = bytearray(f'q {scale:.9f} 0 0 {-scale:.9f} {-left*scale:.6f} {bottom*scale:.6f} cm\n'.encode())
    pdf = PdfWriter()
    page = pdf.add_blank_page(width=w, height=h)
    streams = ArrayObject()

    def flush():
        stream = DecodedStreamObject()
        stream.set_data(bytes(content))
        streams.append(pdf._add_object(stream.flate_encode(level=6)))
        content.clear()

    last = None
    for points, width, color in strokes:
        if last != color:
            rgb = [(color >> shift & 255) / 255 for shift in (16, 8, 0)]
            content.extend((' '.join(f'{v:.5f}' for v in rgb) + ' rg\n').encode())
            last = color
        for line in stroke_outline(points, width):
            content.extend(line.encode())
        if len(content) >= 4_000_000:
            flush()
    content.extend(b'Q\n')
    flush()
    page[NameObject('/Contents')] = streams
    pdf.add_metadata({'/Title': source.stem, '/Creator': 'HWN2 to PDF'})
    fd, tmp = tempfile.mkstemp(prefix='.hwn2-', suffix='.tmp', dir=dest.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            pdf.write(out)
        if os.name == 'nt':
            os.rename(tmp, dest)
        else:
            os.link(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return len(strokes)
