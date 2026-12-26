"""Writes the logo files in static/brand and static/favicon.svg.

    python scripts/build_logo.py     (needs fonttools and brotli)

The mark is a records folder cut into a C. The highlighted line in it makes an
E, for Clinical Evidence. The name is League Gothic turned into outlines, so
the files need no font.
"""
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / 'static' / 'brand'
INK, DEEP, PAPER, YELLOW = '#17212B', '#1E4A5C', '#FBFBF6', '#FFD93B'

# 32 unit grid, every edge on an even number so it lands on whole pixels at 16.
FOLDER = ('M2 6.500A2.500 2.500 0 0 1 4.500 4H10.200A2.500 2.500 0 0 1 12.200 5L14.500 8H25A1 1 0 0 1 26 9V13A1 1 0 0 1 25 14H8V22H25'
          'A1 1 0 0 1 26 23V27A1 1 0 0 1 25 28H4.500A2.500 2.500 0 0 1 2 25.500Z').replace('.500', '.5').replace('.200', '.2')
LINE = 'M10 16H30L28.6 20H10Z'          # ends like a marker stroke
LID = 'M7 13H26V23H7Z'                  # closes the folder in the motion version
# The same shapes redrawn for a 16 pixel tab icon, on its own ground.
ICON = 'M6 7A1 1 0 0 1 7 6H11.500L13.500 10H24V14H10V22H24V26H7A1 1 0 0 1 6 25Z'.replace('.500', '.5')
ICON_LINE = 'M12 16H28V20H12Z'


def outlines(text, size, x, baseline):
    font = TTFont(ROOT / 'static' / 'fonts' / 'LeagueGothic.woff2')
    glyphs, names, scale = font.getGlyphSet(), font.getBestCmap(), size / font['head'].unitsPerEm
    pen = SVGPathPen(glyphs, ntos=lambda v: f'{v:.2f}'.rstrip('0').rstrip('.'))
    for letter in text:
        glyph = glyphs[names[ord(letter)]]
        glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x, baseline)))
        x += glyph.width * scale + size * .012
    return pen.getCommands(), x


def svg(width, body, title='Clinical Evidence Assistant', height=32, extra=''):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height}" role="img" aria-label="{title}">{extra}'
            f'{body}</svg>\n')


def mark(folder, line):
    return f'<path fill="{folder}" d="{FOLDER}"/><path fill="{line}" d="{LINE}"/>'


def moving_mark(folder):
    return (f'<path fill="{folder}" d="{FOLDER}"/><path class="lid" opacity="0" fill="{folder}" d="{LID}"/>'
            f'<path class="line" fill="{YELLOW}" d="{LINE}"/>')


# Without its styles, which a strict site policy blocks, this is the still logo.
MOTION = '''<style>
.lid{transform-origin:7px 0;animation:lid .55s .35s cubic-bezier(.65,0,.35,1) backwards}
.line{transform-origin:10px 0;animation:line .7s .68s cubic-bezier(.2,1.25,.4,1) backwards}
.name{animation:name .6s .95s cubic-bezier(.16,1,.3,1) backwards}
@keyframes lid{from{opacity:1}to{opacity:1;transform:scaleX(0)}}
@keyframes line{from{transform:scaleX(0)}}
@keyframes name{from{opacity:0;transform:translateX(-5px)}}
@media (prefers-reduced-motion:reduce){.lid,.line,.name{animation:none}}
</style>'''


def main():
    name, end = outlines('Clinical Evidence Assistant', 26, 38, 25.4)
    width = round(end + 1)
    files = {
        'records-mark.svg': svg(32, mark(DEEP, YELLOW)),
        'records-mark-on-dark.svg': svg(32, mark(PAPER, YELLOW)),
        'records-mark-one-colour.svg': svg(32, mark(INK, INK)),
        'records-logo.svg': svg(width, mark(DEEP, YELLOW) + f'<path fill="{INK}" d="{name}"/>'),
        'records-logo-on-dark.svg': svg(width, mark(PAPER, YELLOW) + f'<path fill="{PAPER}" d="{name}"/>'),
        'records-logo-motion.svg': svg(width, moving_mark(DEEP) + f'<path class="name" fill="{INK}" d="{name}"/>', extra=MOTION),
        'records-mark-motion.svg': svg(32, moving_mark(DEEP), extra=MOTION),
        'records-mark-motion-on-dark.svg': svg(32, moving_mark(PAPER), extra=MOTION),
        '../favicon.svg': svg(32, f'<rect width="32" height="32" rx="6" fill="{DEEP}"/><path fill="{PAPER}" d="{ICON}"/>'
                              f'<path fill="{YELLOW}" d="{ICON_LINE}"/>'),
    }
    for filename, content in files.items():
        (BRAND / filename).write_text(content, encoding='utf-8', newline='\n')
        print(filename, len(content))


if __name__ == '__main__':
    main()
