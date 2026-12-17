"""Minimal DirectWrite Factory2 binding for grayscale glyph rasterization."""

import ctypes as C
import uuid
import numpy as np

P, INT, F, W = C.c_void_p, C.c_int, C.c_float, C.c_ushort


def call(obj, slot, types=(), args=(), ret=INT):
    ptr = C.cast(obj, C.POINTER(C.POINTER(P)))[0][slot]
    v = C.WINFUNCTYPE(ret, P, *types)(ptr)(obj, *args)
    if ret == INT and v < 0:
        raise OSError(slot, hex(v & 0xFFFFFFFF))
    return v


def get(obj, slot, types=(), args=()):
    result = P()
    call(obj, slot, (*types, P), (*args, C.byref(result)))
    return result


class Run(C.Structure):
    _fields_ = [
        ("face", P),
        ("size", F),
        ("count", INT),
        ("index", P),
        ("adv", P),
        ("off", P),
        ("side", INT),
        ("level", INT),
    ]


class DWrite:
    def __init__(self, path, index=0):
        self.factory = P()
        iid = uuid.UUID("0439fc60-ca44-4994-8dee-3a9af7b732ec").bytes_le
        C.oledll.dwrite.DWriteCreateFactory(0, iid, C.byref(self.factory))
        file = get(self.factory, 7, (C.c_wchar_p, P), (str(path), None))
        self.face = get(
            self.factory, 9, (INT, INT, P, INT, INT), (2, 1, C.byref(file), index, 0)
        )
        call(file, 2)

    def close(self):
        for obj in (self.face, self.factory):
            if obj:
                call(obj, 2)
                obj.value = None

    def index(self, char):
        idx = W()
        call(self.face, 11, (P, INT, P), (C.byref(INT(ord(char))), 1, C.byref(idx)))
        if not idx.value:
            raise ValueError(char)
        return idx

    def advance(self, char, size):
        # IDWriteFontFace GetMetrics / GetDesignGlyphMetrics, in design units.
        idx = self.index(char)
        metrics = (W * 10)()
        glyph = (INT * 7)()
        call(self.face, 8, (P,), (metrics,), ret=None)
        call(self.face, 10, (P, INT, P, INT), (C.byref(idx), 1, glyph, 0))
        return size * glyph[1] / metrics[0]

    def glyph(self, char, size, mode=5, grid=0, x=0, y=0):
        idx = self.index(char)
        run = Run(self.face, size, 1, C.addressof(idx), None, None, 0, 0)
        a = get(
            self.factory,
            30,
            (P, P, INT, INT, INT, INT, F, F),
            (C.byref(run), None, mode, 0, grid, 1, x, y),
        )
        try:
            rect = (INT * 4)(-4, -34, 36, 6)
            arr = np.empty((40, 40), dtype="uint8")
            call(a, 4, (INT, P, P, INT), (0, rect, arr.ctypes.data, arr.size))
            return arr
        finally:
            call(a, 2)
