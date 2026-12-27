"""Skin-tone analysis and color recommendations: the numbers, the photo checks, privacy and catalog matching."""
import io
from pathlib import Path

import httpx
import numpy as np
import pytest
from PIL import Image, ImageEnhance

from color_recommendations import advice, palette, skin
from color_recommendations.colorspace import delta_e, hex_to_lab, lab_to_rgb, rgb_to_lab
from color_recommendations.models import SkinToneAnalysis
from inventory.services import move_stock
from products.models import Color, Variant

from .conftest import image_file

FACE = Path(__file__).parent / "fixtures/face.jpg"
URL = "/api/v1/skin-tone"


# ---------- color science ----------
@pytest.mark.parametrize("lab1, lab2, expected", [  # published test pairs: Sharma, Wu and Dalal (2005), table 1
    ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, -1.3802, -84.2814), (50, 0, -82.7485), 1.0000),
    ((50, 0, 0), (50, -1, 2), 2.3669), ((50, 2.49, -0.001), (50, -2.49, 0.0009), 7.1792), ((50, 2.5, 0), (73, 25, -18), 27.1492),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644), ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082)])
def test_ciede2000_reference_values(lab1, lab2, expected):
    assert delta_e(lab1, lab2) == pytest.approx(expected, abs=1e-4)
    assert delta_e(lab2, lab1) == pytest.approx(expected, abs=1e-4)


def test_lab_reference_values():
    assert hex_to_lab("#FFFFFF") == pytest.approx((100, 0, 0), abs=0.02)
    assert hex_to_lab("#FF0000") == pytest.approx((53.24, 80.09, 67.20), abs=0.05)
    assert hex_to_lab("#0000FF") == pytest.approx((32.30, 79.19, -107.86), abs=0.05)
    assert tuple(lab_to_rgb(rgb_to_lab((190, 140, 110)))) == (190, 140, 110)


# ---------- measuring, on drawn faces with known color ----------
def face(skin_lab=(65, 11, 17), background=(120, 160, 200), shade=None):
    """A flat 'face' in a known color, with the landmarks the algorithm needs."""
    rgb = np.full((600, 500, 3), background, dtype=np.uint8)
    rgb[80:520, 100:400] = lab_to_rgb(skin_lab)
    if shade:
        rgb[80:520, 100:250] = lab_to_rgb((skin_lab[0] - shade, *skin_lab[1:]))
    points = np.zeros((478, 2))

    def box(names, x, y):
        for i, n in enumerate(names):
            angle = 2 * np.pi * i / len(names)
            points[n] = (x + 35 * np.cos(angle), y + 35 * np.sin(angle))
    box(skin.REGIONS["right_cheek"], 170, 330)
    box(skin.REGIONS["left_cheek"], 330, 330)
    box(skin.REGIONS["forehead"], 250, 150)
    return rgb, points


@pytest.mark.parametrize("lab, undertone", [((65, 14, 13), "cool"), ((65, 11, 16), "neutral"), ((65, 9, 20), "warm"), ((38, 14, 14), "cool"),
                                            ((38, 10, 22), "warm")])
def test_known_colors_are_measured(lab, undertone):
    tone = skin.measure(*face(lab))
    assert delta_e((tone.lab_l, tone.lab_a, tone.lab_b), lab) < 1
    assert tone.undertone == undertone


def test_background_has_no_effect():
    first, second = skin.measure(*face(background=(255, 0, 0))), skin.measure(*face(background=(0, 40, 0)))
    assert first == second


def test_highlights_and_shadows_are_dropped():
    clean = skin.measure(*face())
    rgb, points = face()
    rgb[300:312, 100:400] = 255  # shine
    rgb[340:350, 100:400] = (60, 40, 32)  # shadow
    spotted = skin.measure(rgb, points)
    assert delta_e((clean.lab_l, clean.lab_a, clean.lab_b), (spotted.lab_l, spotted.lab_a, spotted.lab_b)) < 1


def test_uneven_light_lowers_confidence_and_warns():
    even, uneven = skin.measure(*face()), skin.measure(*face(shade=22))
    assert uneven.confidence < even.confidence
    assert uneven.metrics["warnings"] and not even.metrics["warnings"]


@pytest.mark.parametrize("fill, code", [((255, 255, 255), "bad_light"), ((5, 5, 5), "bad_light"), ((70, 110, 200), "skin_not_visible")])
def test_unusable_light_is_refused(fill, code):
    rgb, points = face()
    rgb[:] = fill
    with pytest.raises(skin.PhotoProblem) as error:
        skin.measure(rgb, points)
    assert error.value.code == code


def test_limits():
    assert [skin.undertone_of(h) for h in (51.9, 52, 60, 60.1)] == ["cool", "neutral", "neutral", "warm"]
    assert [skin.depth_of(i) for i in (56, 50, 30, 15, 0, -40)] == ["very light", "light", "intermediate", "tan", "brown", "deep"]


# ---------- the real face model on a real photo ----------
def test_real_photo_is_reproducible_and_stable():
    image = Image.open(FACE)
    first = skin.analyze(image)
    assert skin.analyze(image) == first
    for factor in (0.75, 0.9):
        other = skin.analyze(ImageEnhance.Brightness(image).enhance(factor))
        assert abs(other.hue_angle - first.hue_angle) < 6


def test_photos_without_one_clear_face():
    image = Image.open(FACE)
    two = Image.new("RGB", (1800, 900))
    two.paste(image, (0, 0))
    two.paste(image, (900, 0))
    small = Image.new("RGB", (1200, 1200), "white")
    small.paste(image.resize((200, 200)), (500, 500))
    for photo, codes in [(Image.new("RGB", (600, 600), "gray"), {"no_face"}), (two, {"several_faces"}), (small, {"face_too_small", "no_face"})]:
        with pytest.raises(skin.PhotoProblem) as error:
            skin.analyze(photo)
        assert error.value.code in codes


# ---------- recommendations ----------
@pytest.mark.parametrize("undertone, expected, unexpected", [("warm", "Rust", "Royal Blue"), ("cool", "Royal Blue", "Mustard")])
def test_recommendations_follow_the_undertone(undertone, expected, unexpected):
    rows = palette.recommend((65, 11, 16), undertone)
    names = [r["name"] for r in rows if r["kind"] == "recommended"]
    assert len(names) == palette.RECOMMENDED and len(rows) == palette.RECOMMENDED + palette.ALTERNATIVES
    assert expected in names and unexpected not in names
    assert rows == palette.recommend((65, 11, 16), undertone)
    assert all(len(r["explanation"]) > 40 for r in rows)
    scores = [r["score"] for r in rows]
    assert scores == sorted(scores, reverse=True)


def test_every_depth_and_undertone_gets_distinct_colors():
    for lightness in (25, 40, 55, 70, 85):
        for undertone in ("warm", "cool", "neutral"):
            rows = palette.recommend((lightness, 11, 16), undertone)
            assert len({r["hex"] for r in rows}) == palette.RECOMMENDED + palette.ALTERNATIVES
            assert all(0 <= r["score"] <= 1 for r in rows)


def test_matching_uses_visible_difference():
    rust = [{"name": "Rust", "hex": "#9A4A26"}]
    assert palette.match([(1, "#9A4A26"), (2, "#A04C2A"), (3, "#26344F")], rust).keys() == {1, 2}


# ---------- API ----------
@pytest.fixture
def person(make_user, as_user):
    profile = make_user()
    client = as_user(profile)
    client.profile = profile
    client.post("/api/v1/me/consents", {"purpose": "skin_tone_analysis"})
    return client


def analyze(client, photo=None):
    return client.post(URL, {"photo": photo or open(FACE, "rb")}, format="multipart")


def data(response, code=200):
    assert response.status_code == code, response.json()
    return response.json()["data"]


def test_analysis_needs_consent(client_for):
    assert analyze(client_for()).json()["error"]["code"] == "consent_required"
    assert not SkinToneAnalysis.objects.exists()


def test_analysis_correct_save_delete(person):
    row = data(analyze(person), 201)
    assert (len(row["recommended"]), len(row["alternatives"])) == (8, 6)
    assert row["undertone"] == row["estimated_undertone"] == "warm"

    fixed = data(person.patch(f"{URL}/{row['id']}", {"undertone_override": "cool", "is_saved": True}))
    assert (fixed["undertone"], fixed["estimated_undertone"], fixed["is_saved"]) == ("cool", "warm", True)
    assert fixed["recommended"] != row["recommended"]
    assert data(analyze(person), 201)["undertone"] == "cool"  # remembered for the next photo
    assert len(data(person.get(URL))) == 2
    assert len(data(person.get(f"{URL}?saved=true"))) == 1

    back = data(person.patch(f"{URL}/{row['id']}", {"undertone_override": None}))
    assert back["recommended"] == row["recommended"]
    assert person.patch(f"{URL}/{row['id']}", {"undertone_override": "purple"}).status_code == 400

    assert data(person.post("/api/v1/palettes", {"analysis_id": row["id"], "name": "Autumn"}), 201)["undertone"] == "warm"
    assert person.post("/api/v1/palettes", {"analysis_id": row["id"], "name": "Autumn"}).status_code == 400
    assert person.delete(f"{URL}/{row['id']}").status_code == 204
    assert len(data(person.get("/api/v1/palettes"))[0]["colors"]) == 8


def test_bad_photos_get_a_reason(person):
    response = analyze(person, image_file())
    assert (response.status_code, response.json()["error"]["code"]) == (422, "no_face")
    assert analyze(person, io.BytesIO(b"x")).status_code == 400


def test_matching_products(person, shop, make_user):
    row = data(analyze(person), 201)
    assert data(person.get(f"{URL}/{row['id']}/products")) == []  # white and black do not match a warm result
    rust = Color.objects.create(name="Rust", hex="#9A4A26")
    out_of_stock = Variant.objects.create(product=shop.shirt, color=rust, size=shop.medium, sku="RUST")
    assert data(person.get(f"{URL}/{row['id']}/products")) == []
    move_stock(out_of_stock.id, 2, "stock_in", "New", make_user("inventory_staff").id)
    found = data(person.get(f"{URL}/{row['id']}/products"))
    assert [p["name"] for p in found] == ["Linen Shirt"]
    assert found[0]["matches"] == [{"color_id": str(rust.id), "color": "Rust", "hex": "#9A4A26", "recommended": "Rust", "difference": 0.0}]
    assert [c["id"] for c in data(person.get(f"{URL}/{row['id']}/catalog-colors"))] == [str(rust.id)]


def test_analyses_are_private(person, make_user, as_user, client_for, anon, rls):
    row = data(analyze(person), 201)
    person.post("/api/v1/palettes", {"analysis_id": row["id"], "name": "Mine"})
    other = make_user()
    for method, path in [("get", ""), ("patch", ""), ("delete", ""), ("get", "/products"), ("get", "/catalog-colors"), ("post", "/advice")]:
        url = f"{URL}/{row['id']}{path}"
        assert getattr(as_user(other), method)(url).status_code == 404
        assert getattr(client_for("manager"), method)(url).status_code == 403
        assert getattr(anon, method)(url).status_code == 401
    assert as_user(other).post("/api/v1/palettes", {"analysis_id": row["id"], "name": "Stolen"}).status_code == 400
    for table in ("skin_tone_analyses", "color_recommendations", "saved_color_palettes"):
        assert rls(person.profile, f"select count(*) from {table}")[0][0] > 0
        assert rls(other, f"select count(*) from {table}") == [(0,)]


# ---------- OpenAI text ----------
def test_advice_without_openai_says_so(person, settings):
    settings.OPENAI_API_KEY = ""
    row = data(analyze(person), 201)
    response = person.post(f"{URL}/{row['id']}/advice")
    assert (response.status_code, response.json()["error"]["code"]) == (503, "advice_unavailable")


def test_advice_sends_no_personal_data_and_is_kept(person, settings, monkeypatch):
    settings.OPENAI_API_KEY, settings.OPENAI_MODEL = "sk-test", "test-model"
    sent = []

    def post(url, **kwargs):
        sent.append(kwargs["json"])
        body = {"output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": "Wear rust with cream."}]}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(advice.httpx, "post", post)
    row = data(analyze(person), 201)
    url = f"{URL}/{row['id']}/advice"
    assert data(person.post(url))["styling_advice"]["text"] == "Wear rust with cream."
    person.post(url)
    assert len(sent) == 1  # the stored text is reused
    assert person.profile.email not in str(sent) and person.profile.full_name not in str(sent) and row["skin_hex"] not in str(sent)
    data(person.patch(f"{URL}/{row['id']}", {"undertone_override": "cool"}))
    assert SkinToneAnalysis.objects.get().styling_advice is None


def test_advice_failure_is_clean(person, settings, monkeypatch):
    settings.OPENAI_API_KEY, settings.OPENAI_MODEL = "sk-test", "test-model"
    monkeypatch.setattr(advice.httpx, "post", lambda url, **k: httpx.Response(429, text="sk-test", request=httpx.Request("POST", url)))
    row = data(analyze(person), 201)
    response = person.post(f"{URL}/{row['id']}/advice")
    assert response.status_code == 502 and "sk-test" not in response.content.decode()
