"""Animated station-to-station example. One track is a *pair* of rails."""
from functools import lru_cache

from PIL import Image, ImageDraw

from studio import graphics

# The photo, scene marker above and dialogue below remain visible.
_BOX = (68, 294)
_W, _H = 830, 408
_LEFT, _RIGHT = 85, 745
_INK, _PAPER = '#09222d', '#fafffc'
_EAST, _WEST = '#6cead9', '#ffcb75'
_HEADINGS = {
    'question': ('복선이 되면', '2배?'),
    'single': ('단선', '10 km'),
    'double': ('복선', '몇 km?'),
    'total': ('선로 합계', '20 km'),
    'route': ('노선', '10 km'),
}


def _label(d, x, y, text, size, fill, align='m'):
    # Center on ink, including for mixed Hangul and Latin station names.
    face = graphics.font(size, 'Black')
    l, t, r, b = d.textbbox((0, 0), text, font=face)
    x -= {'l': l, 'm': (l+r)//2, 'r': r}[align]
    d.text((x, y-(t+b)//2), text, font=face, fill=fill)


@lru_cache(maxsize=5)
def _board(phase):
    board = Image.new('RGBA', (_W, _H))
    d = ImageDraw.Draw(board)
    d.rounded_rectangle((0, 0, _W-1, _H-1), 32, (6, 27, 39, 240), '#779199', 2)
    title, value = _HEADINGS[phase]
    _label(d, 37, 60, title, 53, _PAPER, 'l')
    if phase != 'question':
        end = 50 + round(graphics.font(53, 'Black').getlength(title))
        d.rounded_rectangle((end, 35, end+92, 86), 13, '#254552')
        _label(d, end+46, 61, '예시', 32, '#dcf0f2')
    accent = _EAST if phase in ('single', 'route') else _WEST
    _label(d, _W-38, 60, value, 62 if phase == 'question' else 72, accent, 'r')
    d.line((35, 116, _W-35, 116), fill='#37535d', width=2)
    for x, name in ((_LEFT, 'A역'), (_RIGHT, 'B역')):
        _label(d, x, 161, name, 43, _PAPER)
    if phase == 'total':
        _label(d, _W//2, 161, '10 km + 10 km', 42, _WEST)
    return board


@lru_cache(maxsize=2)
def _train(east):
    """Top view. The cab, lights and the two chevrons always face the lead end."""
    # Supersample the tiny curved details once, not the whole video frame.
    train = Image.new('RGBA', (440, 116))
    d = ImageDraw.Draw(train)
    color = _EAST if east else _WEST
    dark = '#12796f' if east else '#b66321'
    d.rounded_rectangle((7, 16, 372, 115), 48, (0, 12, 22, 146))
    d.rectangle((99, 31, 239, 78), fill='#84969c')
    for a, b, rad in ((0, 109, 19), (117, 223, 15), (231, 369, 47)):
        d.rounded_rectangle((a, 7, b, 104), rad, dark)
        d.rounded_rectangle((a, 4, b, 97), rad, color)
        d.rounded_rectangle((a+4, 9, b-5, 92), rad-4, _PAPER)
        d.rounded_rectangle((a+8, 22, b-11, 82), 16, '#d1e9e8')
        for mid in range(a+21, min(b-8, 310), 26):
            for y in (8, 83):
                d.rounded_rectangle((mid-9, y, mid+9, y+10), 4, '#164054')
        for x in range(a+22, min(b-16, 289), 10):
            d.line((x, 37, x, 65), fill='#8baab0', width=4)
    d.rounded_rectangle((276, 6, 367, 95), 43, color)
    d.pieslice((266, 13, 346, 89), -90, 90, fill='#092b3d')
    d.arc((276, 20, 338, 82), -68, 5, fill='#789dab', width=5)
    for y in (31, 71):
        d.ellipse((347, y-6, 359, y+6), fill='white')
    for x in (384, 412):
        d.line([(x, 30), (x+19, 51), (x, 72)], fill=color, width=9, joint='curve')
    train = train.resize((220, 58), Image.Resampling.LANCZOS)
    return train if east else train.transpose(Image.Transpose.FLIP_LEFT_RIGHT)


def _track(board, y, progress, east):
    """Clip a train at the station gates so a cut never teleports it mid-track."""
    d = ImageDraw.Draw(board)
    for x in range(_LEFT, _RIGHT, 20):
        d.rounded_rectangle((x-4, y-21, x+4, y+21), 2, '#58737c')
    for dy in (-12, 12):
        d.line((_LEFT, y+dy, _RIGHT, y+dy), '#a9c3c8', 6)
        d.line((_LEFT, y+dy-2, _RIGHT, y+dy-2), '#e7f3f4', 2)
    train = _train(east)
    width = train.width
    distance = round((_RIGHT-_LEFT+width)*progress)
    x = _LEFT-width+distance if east else _RIGHT-distance
    start, stop = max(_LEFT, x), min(_RIGHT, x+width)
    if start < stop:
        board.alpha_composite(train, (start, y-26), (start-x, 0, stop-x, train.height))


def _ruler(d, y, progress, east):
    color = _EAST if east else _WEST
    start, end = (_LEFT, _RIGHT) if east else (_RIGHT, _LEFT)
    reach = round((end-start)*progress)
    d.line((start, y, end, y), '#50707a', 3)
    d.line((start, y, start+reach, y), color, 5)
    for i in range(11):
        x = start + i*(end-start)//10
        h = 10 if i % 5 == 0 else 6
        d.line((x, y-h, x, y+h), color if progress*10 >= i else '#77949b', 4)
    x = start + reach
    d.ellipse((x-7, y-7, x+7, y+7), fill=_PAPER)


def draw(im, phase: str, p: float):
    """Paint one normalized beat in place, leaving the source photo elsewhere."""
    p = min(1., max(0., p))
    loop = phase == 'loop'
    if loop:
        phase = 'question'
    board = _board(phase).copy()
    d = ImageDraw.Draw(board)
    ease = graphics.ease
    split = {'single': 0., 'question': ease((p-.06)/.32),
             'double': ease(p/.30)}.get(phase, 1.)
    if loop:
        split = 1.-ease((p-.61)/.32)
    offset = round(41*split)
    top, bottom = 286-offset, 286+offset
    # One station-to-station ruler for the route. Only the total measures
    # both tracks, each once, irrespective of the two rails in each track.
    if phase != 'total':
        length = ease((1-p if loop else p)*1.35)
        _ruler(d, 200, length, True)
    else:
        _ruler(d, 200, ease(p*1.95), True)
        _ruler(d, 375, ease((p-.43)*1.95), False)

    # Begin opposing service only after the full train bodies can pass.
    moving = min(p/.61, 1.) if loop else p
    _track(board, top, moving, True)
    if offset:
        start = .3 if phase in ('question', 'double') and not loop else 0.
        opposing = max(0., (moving-start)/(1.-start))
        if split < 1.:
            layer = Image.new('RGBA', board.size)
            _track(layer, bottom, opposing, False)
            layer.putalpha(layer.getchannel('A').point(lambda a: round(a*split)))
            board.alpha_composite(layer)
        else:
            _track(board, bottom, opposing, False)

    for x in (_LEFT, _RIGHT):
        d.rounded_rectangle((x-18, top-18, x+18, bottom+18), 18, _PAPER)
        for y in (top, bottom):
            d.ellipse((x-12, y-12, x+12, y+12), fill=_INK)
            d.ellipse((x-6, y-6, x+6, y+6), fill=_EAST if y == top else _WEST)
    im.paste(board, _BOX, board)
