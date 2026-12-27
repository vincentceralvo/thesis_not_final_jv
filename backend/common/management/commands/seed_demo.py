"""Demo catalog for local work and presentations. The pictures are drawings: replace them with real garment photos."""
# ruff: noqa: E501
import io
import uuid

from django.core.management.base import BaseCommand
from django.db import transaction
from PIL import Image, ImageDraw, ImageFilter

from accounts.models import Profile, Role
from common import storage
from inventory.services import move_stock
from products.models import Category, Color, Product, ProductImage, Size, Variant

COLORS = {"Ivory": "#F3EBDD", "Charcoal": "#3B3A3C", "Terracotta": "#B5573A", "Olive": "#6E7042", "Navy": "#26344F", "Dusty Rose": "#C08A8E",
          "Camel": "#B98B5A", "Sage": "#9AA88A", "Burgundy": "#6B2335", "Slate Blue": "#6D84A3"}
SIZES = ["XS", "S", "M", "L", "XL"]
PRODUCTS = [
    # name, category, shape, colors, price, cost, ready-made, try-on, featured, description
    ("Relaxed Linen Shirt", "Tops", "shirt", ["Ivory", "Sage", "Slate Blue"], 1290, 520, True, "upper", True,
     "Breathable linen with a loose cut, a soft collar and long sleeves."),
    ("Everyday Cotton Tee", "Tops", "tee", ["Ivory", "Charcoal", "Terracotta", "Olive"], 590, 210, True, "upper", False,
     "Mid-weight cotton with a clean neckline that keeps its shape."),
    ("Ribbed Knit Top", "Tops", "tee", ["Dusty Rose", "Burgundy", "Camel"], 850, 330, True, "upper", True, "Close-fitting rib knit with short sleeves."),
    ("Wide-Leg Trousers", "Bottoms", "trousers", ["Charcoal", "Camel", "Navy"], 1590, 640, True, "lower", True,
     "High-waisted trousers that fall straight from the hip."),
    ("Pleated Midi Skirt", "Bottoms", "skirt", ["Terracotta", "Navy", "Sage"], 1390, 560, True, "lower", False, "Soft pleats with an elastic back waist."),
    ("Wrap Midi Dress", "Dresses", "dress", ["Burgundy", "Olive", "Dusty Rose"], 2290, 920, True, "overall", True,
     "A wrap front with a tie waist and a skirt that moves."),
    ("Tailored Blazer", "Made to order", "shirt", ["Charcoal", "Camel", "Navy"], 4800, 2100, False, "upper", True,
     "Cut and sewn to your measurements, with a structured shoulder and full lining."),
    ("Occasion Gown", "Made to order", "dress", ["Ivory", "Burgundy", "Slate Blue"], 7500, 3200, False, "overall", False,
     "A floor-length gown made for your event, with a fitting before it is finished."),
]
SHAPES = {
    "tee": [(330, 250), (420, 215), (500, 250), (580, 215), (670, 250), (850, 430), (740, 530), (680, 470), (690, 1000), (310, 1000), (320, 470), (260, 530), (150, 430)],
    "shirt": [(340, 240), (430, 200), (500, 240), (570, 200), (660, 240), (790, 360), (880, 900), (780, 925), (690, 560), (700, 1060), (300, 1060), (310, 560),
              (220, 925), (120, 900), (210, 360)],
    "trousers": [(330, 200), (670, 200), (700, 420), (760, 1150), (550, 1150), (500, 520), (450, 1150), (240, 1150), (300, 420)],
    "skirt": [(370, 260), (630, 260), (820, 1050), (500, 1085), (180, 1050)],
    "dress": [(370, 170), (430, 160), (500, 260), (570, 160), (630, 170), (690, 330), (620, 390), (610, 560), (800, 1130), (500, 1165), (200, 1130), (390, 560),
              (380, 390), (310, 330)],
}


def draw(shape, hex_color):
    """A flat garment drawing with soft folds, on a plain background."""
    size, base = (1000, 1300), tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).polygon(SHAPES[shape], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(14)).point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.GaussianBlur(1.2))
    folds = Image.new("L", size, 128)
    pen = ImageDraw.Draw(folds)
    for i, x in enumerate(range(200, 820, 62)):
        pen.line([(500 + (x - 500) * 0.55, 300), (x, 1200)], fill=92 if i % 2 else 164, width=20)
    folds = folds.filter(ImageFilter.GaussianBlur(16))
    dark, light = (tuple(int(c * 0.72) for c in base), tuple(int(c + (255 - c) * 0.22) for c in base))
    cloth = Image.composite(Image.new("RGB", size, light), Image.new("RGB", size, dark), folds)
    page = Image.new("RGB", size, "#EDE6DF")
    shadow = Image.new("L", size)
    shadow.paste(mask, (0, 22))
    page.paste("#CFC4B9", mask=shadow.filter(ImageFilter.GaussianBlur(24)))
    page.paste(cloth, mask=mask)
    buffer = io.BytesIO()
    page.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


class Command(BaseCommand):
    help = "Add a demo catalog with stock. Needs an administrator. Does nothing if products already exist."

    @transaction.atomic
    def handle(self, **options):
        admin = Profile.objects.filter(role__key=Role.ADMINISTRATOR).first()
        if not admin:
            self.stderr.write("Create an administrator first: manage.py make_admin you@example.com")
            return
        if Product.objects.exists():
            self.stdout.write("Products already exist. Nothing was added.")
            return
        colors = {n: Color.objects.get_or_create(name=n, defaults={"hex": h})[0] for n, h in COLORS.items()}
        sizes = [Size.objects.get_or_create(name=n, defaults={"sort_order": i})[0] for i, n in enumerate(SIZES)]
        for i, name in enumerate(("Tops", "Bottoms", "Dresses", "Made to order")):
            Category.objects.get_or_create(name=name, defaults={"slug": name.lower().replace(" ", "-"), "sort_order": i})
        for n, (name, category, shape, palette, price, cost, ready, tryon, featured, text) in enumerate(PRODUCTS):
            product = Product.objects.create(
                name=name, slug=name.lower().replace(" ", "-"), category=Category.objects.get(name=category), description=text, price=price,
                cost_price=cost, product_type="ready_made" if ready else "made_to_order", production_days=None if ready else 14, status="active",
                tryon_type=tryon, is_featured=featured, created_by=admin)
            for i, color in enumerate(palette):
                path = storage.upload(storage.PRODUCT_IMAGES, f"{product.id}/{uuid.uuid4()}.jpg", draw(shape, COLORS[color]))
                ProductImage.objects.create(product=product, color=colors[color], storage_path=path, alt_text=f"{name} in {color}", is_primary=i == 0,
                                            is_garment=True, width=1000, height=1300, sort_order=i)
                for j, size in enumerate(sizes):
                    variant = Variant.objects.create(product=product, color=colors[color], size=size, sku=f"{shape[:3]}{n}-{color[:3]}-{size.name}".upper())
                    if ready and (quantity := (n * 5 + i * 7 + j * 3) % 17):
                        move_stock(variant.id, quantity, "stock_in", "Opening stock", admin.id)
        self.stdout.write(self.style.SUCCESS(f"Added {len(PRODUCTS)} products."))
