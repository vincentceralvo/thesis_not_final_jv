"""Color recommendations: a fixed list of clothing colors, scored against the measured skin color.

score = 0.50 * temperature + 0.30 * contrast + 0.20 * intensity, each from 0 to 1:
  temperature  warm undertones favor yellow-based colors and cool undertones blue-based ones; neutral ones favor the middle
  contrast     the lightness difference between color and skin; best from 25 to 60, so the color neither blends in nor overpowers
  intensity    lighter skin favors softer colors, deeper skin richer ones
A color closer to the skin color than a CIEDE2000 difference of 12 loses half its score, because it would blend in.
Colors are then picked from the highest score down, skipping any that is too close to one already picked.
These are styling conventions turned into numbers. They describe harmony, not correctness.
"""
import math

from .colorspace import delta_e, hex_to_lab

VERSION = "palette-1.0"
RECOMMENDED, ALTERNATIVES = 8, 6
COLORS = {
    "Ivory": "#F3EBDD", "Cream": "#F5E6C8", "Camel": "#B98B5A", "Mustard": "#C9982B", "Marigold": "#E3A02D", "Peach": "#F2B591",
    "Coral": "#E8765C", "Terracotta": "#B5573A", "Rust": "#9A4A26", "Tomato Red": "#C93A2B", "Chocolate": "#5A3A28", "Olive": "#6E7042",
    "Moss": "#4F5A2C", "Forest Green": "#2F4F3A", "Deep Teal": "#2B7572", "Turquoise": "#3BA6A1", "Sage": "#9AA88A", "Taupe": "#A48374",
    "Soft White": "#F4F3F0", "Dusty Rose": "#C08A8E", "Mauve": "#96717F", "Jade": "#3E8E72", "Periwinkle": "#8A90C7", "True Red": "#B3202C",
    "Pure White": "#FFFFFF", "Icy Blue": "#CFE0EE", "Lavender": "#B9A7D3", "Raspberry": "#A82A58", "Burgundy": "#6B2335", "Plum": "#5D2E55",
    "Fuchsia": "#C2368B", "Royal Blue": "#2F4FA3", "Slate Blue": "#6D84A3", "Navy": "#26344F", "Emerald": "#0F7A5A", "Dove Gray": "#A9ABB0",
    "Charcoal": "#3B3A3C", "Black": "#1C1B1D",
}
WARM_AXIS, OFFSET = 80.0, 0.2  # the warmest hue (golden yellow), and a shift that puts pink-reds and emeralds near the middle


def warmth(lab):
    """-1 (cool) to 1 (warm). Grays sit near 0."""
    _, a, b = lab
    direction = math.cos(math.radians(math.degrees(math.atan2(b, a)) - WARM_AXIS)) - OFFSET
    return max(-1.0, direction / (1 - OFFSET)) * min(math.hypot(a, b) / 25, 1)


def _contrast(gap):
    if gap < 25:
        return gap / 25
    return 1.0 if gap <= 60 else max(0.0, 1 - (gap - 60) / 40)


def score(lab, skin, undertone):
    temperature = warmth(lab)
    fit = {"warm": (1 + temperature) / 2, "cool": (1 - temperature) / 2, "neutral": 1 - abs(temperature) * 0.8}[undertone]
    gap = abs(lab[0] - skin[0])
    chroma = math.hypot(lab[1], lab[2])
    wanted = 25 + 25 * min(max((75 - skin[0]) / 45, 0), 1)  # from soft on light skin to rich on deep skin
    intensity = max(0.0, 1 - abs(chroma - wanted) / 60)
    total = 0.5 * fit + 0.3 * _contrast(gap) + 0.2 * intensity
    return total * (0.5 if delta_e(lab, skin) < 12 else 1)


def explain(lab, skin, undertone):
    temperature, gap = warmth(lab), lab[0] - skin[0]
    base = "yellow-based" if temperature > 0.25 else "blue-based" if temperature < -0.25 else "balanced, neither clearly warm nor cool"
    if undertone == "neutral":
        why = f"It is {base}, and a neutral undertone can wear it" if abs(temperature) > 0.25 else f"It is {base}, like your undertone"
    elif (temperature > 0.25) == (undertone == "warm") and abs(temperature) > 0.25:
        why = f"It is {base}, which echoes your {undertone} undertone"
    elif abs(temperature) <= 0.25:
        why = f"It is {base}, so it sits easily beside a {undertone} undertone"
    else:
        why = f"It is {base}, so it works as an accent against your {undertone} undertone"
    side = "lighter" if gap > 0 else "darker"
    amount = "much" if abs(gap) > 40 else "clearly" if abs(gap) > 18 else "slightly"
    effect = {"much": "gives a strong, crisp contrast", "clearly": "makes your skin stand out", "slightly": "gives a soft, tonal look"}[amount]
    return f"{why}. It is {amount} {side} than your skin, which {effect}."


def recommend(skin_lab, undertone):
    """Ranked recommended and alternative colors for a skin color. The same input always gives the same list."""
    labs = {name: hex_to_lab(value) for name, value in COLORS.items()}
    ranked = sorted(COLORS, key=lambda n: (-score(labs[n], skin_lab, undertone), n))
    picked = []
    for name in ranked:
        if all(delta_e(labs[name], labs[other]) >= 10 for other in picked):
            picked.append(name)
    return [{"kind": "recommended" if i < RECOMMENDED else "alternative", "rank": i + 1 if i < RECOMMENDED else i + 1 - RECOMMENDED,
             "name": name, "hex": COLORS[name], "score": round(score(labs[name], skin_lab, undertone), 4),
             "explanation": explain(labs[name], skin_lab, undertone)} for i, name in enumerate(picked[:RECOMMENDED + ALTERNATIVES])]


MATCH_LIMIT = 10  # CIEDE2000. Above this, a garment no longer looks like the recommended color


def match(product_colors, recommendations):
    """Which catalog colors fit. product_colors: [(id, hex)]. Returns {id: (closest recommendation, difference)}."""
    found = {}
    for color_id, value in product_colors:
        lab = hex_to_lab(value)
        difference, best = min(((delta_e(lab, hex_to_lab(r["hex"])), i) for i, r in enumerate(recommendations)), default=(math.inf, None))
        if difference <= MATCH_LIMIT:
            found[color_id] = (recommendations[best], round(difference, 1))
    return found
