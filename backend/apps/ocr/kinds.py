"""What sort of product a label or an item is about, from fixed word lists (ADR 0070).

Only the keys of ``KINDS`` leave this module, never words from a photo.
"""

import re
from collections.abc import Iterable

# Kind: words that name it, then words that only hint at it.
KINDS: dict[str, tuple[str, str]] = {
    "carpet": ("carpet carpets twist-pile saxony berber", "pile tog yarn tufted wool backing"),
    "underlay": ("underlay underlays", ""),
    "rug": ("rug rugs runner", ""),
    "flooring": (
        "flooring floor floors laminate vinyl lvt parquet herringbone plank planks",
        "oak walnut ash click groove",
    ),
    "tiles": ("tile tiles porcelain mosaic splashback", "ceramic grout"),
    "paint": ("paint paints emulsion primer undercoat varnish woodstain", "satin eggshell litre"),
    "wallpaper": ("wallpaper wallpapers", ""),
    "bed": ("bed beds bedframe headboard divan bedstead", ""),
    "mattress": ("mattress mattresses", "pocket sprung memory foam orthopaedic"),
    "sofa": ("sofa sofas couch settee chaise", "seater recliner footstool"),
    "armchair": ("armchair armchairs", ""),
    "chair": ("chair chairs stool stools", ""),
    "table": ("table tables", ""),
    "desk": ("desk desks", ""),
    "wardrobe": ("wardrobe wardrobes", ""),
    "drawers": ("drawer drawers dresser tallboy", "chest"),
    "bedside": ("bedside nightstand", ""),
    "sideboard": ("sideboard sideboards cabinet cabinets console", ""),
    "shelving": ("shelf shelves shelving bookcase bookshelf", ""),
    "lighting": ("lamp lamps light lights lighting pendant chandelier downlight", "lumen led bulb"),
    "curtains": ("curtain curtains blind blinds shutter shutters", "voile"),
    "bath": ("bath baths bathtub", ""),
    "shower": ("shower showers", ""),
    "toilet": ("toilet toilets wc cistern", ""),
    "basin": ("basin basins washbasin vanity", ""),
    "tap": ("tap taps faucet mixer", ""),
    "sink": ("sink sinks", ""),
    "kitchen units": ("kitchen units cupboard cupboards", ""),
    "worktop": ("worktop worktops countertop quartz", "granite"),
    "oven": ("oven ovens hob hobs cooker", ""),
    "fridge": ("fridge fridges freezer freezers refrigerator", ""),
    "dishwasher": ("dishwasher dishwashers", ""),
    "washing machine": ("washing dryer washer", ""),
    "extractor": ("extractor", ""),
    "door": ("door doors", ""),
    "handles": ("handle handles knob knobs ironmongery hinge hinges", ""),
    "window": ("window windows glazing", ""),
    "radiator": ("radiator radiators", "btu"),
    "stairs": ("stairs staircase banister balustrade", ""),
    "skirting": ("skirting architrave", ""),
    "insulation": ("insulation", ""),
    "mirror": ("mirror mirrors", ""),
    "fireplace": ("fireplace stove", ""),
    "decking": ("decking paving patio", ""),
    "sockets": ("socket sockets switch switches", ""),
}
# Kinds that can answer the same need, such as a carpet for "Bedroom floor".
_FAMILIES = (
    {"carpet", "flooring", "tiles", "rug"},
    {"sofa", "armchair", "chair"},
    {"drawers", "sideboard", "bedside", "shelving"},
    {"bed", "mattress"},
    {"sink", "basin", "tap"},
    {"paint", "wallpaper"},
)
_WORD = re.compile(r"[a-z]+")
_NAMED = {word: kind for kind, (words, _) in KINDS.items() for word in words.split()}
_HINTED = {word: kind for kind, (_, words) in KINDS.items() for word in words.split()}


def kinds_in(texts: Iterable[str], limit: int = 2) -> list[str]:
    """Most mentioned first. Hints count only when no kind is named."""
    lines = [_WORD.findall(text.lower()) for text in texts]
    # "Carpets, beds, floors & more" is a slogan, not a label.
    words = [
        word
        for line in lines
        if len({_NAMED[word] for word in line if word in _NAMED}) < 3
        for word in line
    ]
    for known in (_NAMED, _HINTED):
        found = [known[word] for word in words if word in known]
        if found:
            return sorted(dict.fromkeys(found), key=lambda kind: -found.count(kind))[:limit]
    return []


def related(one: str, other: str) -> bool:
    return any({one, other} <= family for family in _FAMILIES)
