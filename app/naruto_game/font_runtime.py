from __future__ import annotations

from functools import lru_cache
from importlib.metadata import entry_points
from pathlib import Path
from PIL import ImageFont

SYSTEM_ROOTS = (Path('/usr/share/fonts'), Path('/usr/local/share/fonts'), Path('/system/fonts'))

def _supports_cyrillic(path: Path, size: int = 24) -> bool:
    try:
        font = ImageFont.truetype(str(path), size)
        masks = []
        for ch in ('Ж','Б','Я','ю'):
            m = font.getmask(ch)
            masks.append((m.size, bytes(m)))
        return len(set(masks)) >= 3
    except Exception:
        return False

@lru_cache(maxsize=2)
def cyrillic_font_path(bold: bool = False) -> Path | None:
    preferred = ('Roboto-Bold.ttf','DejaVuSans-Bold.ttf','NotoSans-Bold.ttf','LiberationSans-Bold.ttf') if bold else ('Roboto-Regular.ttf','DejaVuSans.ttf','NotoSans-Regular.ttf','LiberationSans-Regular.ttf')
    candidates: list[Path] = []
    try:
        eps = entry_points(group='fonts_ttf')
        for ep in eps:
            try:
                value = ep.load()
            except Exception:
                continue
            vals = value if isinstance(value, (list, tuple, set)) else (value,)
            for item in vals:
                p = Path(str(item))
                if p.exists(): candidates.append(p)
    except Exception:
        pass
    for root in SYSTEM_ROOTS:
        if root.exists():
            for name in preferred:
                candidates.extend(root.rglob(name))
    ranked=[]
    for p in candidates:
        n=p.name.casefold()
        score=0
        if 'roboto' in n: score+=50
        if 'dejavu' in n: score+=40
        if bold and 'bold' in n: score+=20
        if not bold and 'bold' not in n: score+=20
        ranked.append((score,p))
    for _,p in sorted(ranked,key=lambda x:-x[0]):
        if _supports_cyrillic(p): return p
    return None

def ui_font(size: int, *, bold: bool=False):
    path=cyrillic_font_path(bold)
    if path is not None:
        return ImageFont.truetype(str(path), size)
    # Последний fallback. В production Docker устанавливает DejaVu, а pip-зависимость — Roboto.
    return ImageFont.load_default()
