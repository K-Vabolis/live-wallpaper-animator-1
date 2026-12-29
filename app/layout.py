"""Arranging the monitors: snapping boxes together and telling Windows where each screen sits."""
import ctypes, os


class DevMode(ctypes.Structure):  # Windows DEVMODEW
    _fields_ = ([("device", ctypes.c_uint16 * 32)] +
                [(n, ctypes.c_uint16) for n in ("spec", "driver", "size", "extra")] +
                [("fields", ctypes.c_uint32), ("x", ctypes.c_int32), ("y", ctypes.c_int32),
                 ("orientation", ctypes.c_uint32), ("output", ctypes.c_uint32)] +
                [(n, ctypes.c_int16) for n in ("color", "duplex", "yres", "tt", "collate")] +
                [("form", ctypes.c_uint16 * 32), ("logpixels", ctypes.c_uint16)] +
                [(n, ctypes.c_uint32) for n in ("bits", "width", "height", "flags", "frequency", "icm", "intent",
                                                "media", "dither", "r1", "r2", "panw", "panh")])


def snap(rects, n, x, y):
    """Where monitor n lands when dropped at (x, y): touching another one, never overlapping."""
    w, h = rects[n][2:]
    others = [r for i, r in enumerate(rects) if i != n]
    if not others:
        return rects[n][:2]
    near = max(w, h) // 12  # close enough to line the edges up
    options = []
    for ox, oy, ow, oh in others:
        def line_up(value, start, length, mine):
            value = max(start - mine + 100, min(start + length - 100, value))  # keep a shared edge
            for spot in (start, start + length - mine, start + (length - mine) // 2):
                if abs(value - spot) < near:
                    return spot
            return value

        options += [(ox - w, line_up(y, oy, oh, h)), (ox + ow, line_up(y, oy, oh, h)),
                    (line_up(x, ox, ow, w), oy - h), (line_up(x, ox, ow, w), oy + oh)]
    free = [(a, b) for a, b in options
            if not any(a < ox + ow and ox < a + w and b < oy + oh and oy < b + h for ox, oy, ow, oh in others)]
    return min(free, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2) if free else rects[n][:2]


def apply_positions(devices, rects):
    """Move the real screens. devices[i] is the Windows name of the screen at rects[i]."""
    if os.name != "nt":
        raise OSError("Changing the screen layout only works on Windows.")
    user = ctypes.windll.user32
    # Windows requires the main screen to stay at (0, 0), so shift everything around it
    main = next((r for d, r in zip(devices, rects) if is_primary(d)), rects[0])
    for device, (x, y, _w, _h) in zip(devices, rects):
        mode = DevMode()
        mode.size = ctypes.sizeof(DevMode)
        if not user.EnumDisplaySettingsW(device, -1, ctypes.byref(mode)):
            raise OSError(f"Windows did not describe {device}.")
        mode.fields = 0x20  # only the position changes
        mode.x, mode.y = x - main[0], y - main[1]
        result = user.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 0x10000001, None)
        if result:
            raise OSError(f"Windows refused that layout (code {result}).")
    result = user.ChangeDisplaySettingsExW(None, None, None, 0, None)
    if result:
        raise OSError(f"Windows could not apply the layout (code {result}).")


def is_primary(device):
    mode = DevMode()
    mode.size = ctypes.sizeof(DevMode)
    ctypes.windll.user32.EnumDisplaySettingsW(device, -1, ctypes.byref(mode))
    return mode.x == 0 and mode.y == 0


def arrange(rects, order, stacked, level):
    """Line the monitors up in this order. level: 0 = tops/left edges, 0.5 = middles, 1 = bottoms/right edges."""
    across = 1 if stacked else 0  # which of width/height runs along the row
    other = 1 - across
    biggest = max(r[2 + other] for r in rects)
    placed, at = list(rects), 0
    for n in order:
        w, h = rects[n][2:]
        spot = [0, 0]
        spot[across] = at
        spot[other] = round((biggest - (w, h)[other]) * level)
        placed[n] = (*spot, w, h)
        at += (w, h)[across]
    return placed
