"""Colours of the figures of the AI-Bot tile. BG is the colour of the tile in the selected scheme, tiles_bot.py sets it."""
ORDER = ("robot", "woman", "man", "anime_woman", "anime_man", "cat")
# skin, hair, clothes, iris; of the cat: belly, fur, collar, iris
FIGURES = {
    "woman": (0xF3C8A6, 0x7A4526, 0x2F8F8B, 0x5B8C5A),
    "man": (0xE5B28C, 0x4A3427, 0x3F5F8A, 0x4F86B8),
    "anime_woman": (0xFFE2D3, 0x8C78F0, 0x2F3A66, 0x4FA8FF),
    "anime_man": (0xFBD9C2, 0x3F78D8, 0x2B2E3D, 0xE8923A),
    "cat": (0xFFF0DE, 0xF09A4A, 0xD9485F, 0x6CC86A),
}


def mix(a, b, k):
    """k 0: a, 1: b"""
    out = 0
    for shift in (16, 8, 0):
        x, y = a >> shift & 255, b >> shift & 255
        out |= int(x + (y - x) * k) << shift
    return out


class C:
    BG = 0x1A1C20
    SHELL = 0xE6E1D6
    SHADE, SHINE = mix(SHELL, 0, 0.24), mix(SHELL, 0xFFFFFF, 0.72)
    CHEEK = mix(0x0E121B, 0xFF7A8C, 0.32)
    MOOD = {"eyes": 0xF2C063, "listen": 0x4FD8C4, "think": 0x7FAAFF, "error": 0xFF7A5C}


def figure(name):
    return FIGURES[name]
