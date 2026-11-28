from dataclasses import dataclass


class UnknownColor(ValueError):
    pass


@dataclass(frozen=True)
class Palette:
    colors: tuple[str, ...]


def build_palette(text: str) -> Palette:
    colors = tuple(value.strip() for value in text.split(","))
    if any(not color for color in colors):
        raise ValueError("色卡需要以逗号分隔的非空色号")
    if len(set(colors)) != len(colors):
        raise ValueError("色卡包含重复色号")
    return Palette(colors)


def require_color(palette: Palette, color: str) -> str:
    if color not in palette.colors:
        raise UnknownColor(f"色号 {color} 不在此纹稿的色卡中")
    return color
