# Algorithms and AI

Three separate parts. CatVTON alone makes images. The skin-tone analysis and the color recommendations are fixed calculations in Python. OpenAI is optional and only writes text.

## 1. Virtual try-on with CatVTON

CatVTON (Chong et al., *CatVTON: Concatenation Is All You Need for Virtual Try-On with Diffusion Models*, 2024) places the person image and the garment image side by side and lets a diffusion model fill in the masked clothing area. This project uses the authors' code at a fixed revision with their "mix" weights, unchanged and not retrained.

1. Django checks the customer's consent, daily limit and photo, stores the photo privately, picks the catalog photo in the chosen color and sends both to the GPU service.
2. The service resizes both to 768 × 1024. DensePose and SCHP find the body and clothing and make the mask for `upper`, `lower` or `overall`.
3. The model runs 50 steps at guidance 2.5 with a recorded seed. The same input and seed can be repeated.
4. The service refuses results that are blank, the wrong size, or flagged by the safety checker.
5. Django stores the result privately and tells the service to delete its copy.

The page shows real progress reported by the model. If the service fails or is missing, the customer sees an error and the attempt isn't counted. No code path draws, overlays or pastes a garment.

**Limits to state in the thesis.** The result is a visual preview. It does not measure fit, size, drape or exact color. Quality drops with side poses, crossed arms, loose clothing, busy backgrounds, and garment photos worn by a model.

## 2. Skin-tone analysis (`skin-1.0`)

Code: `backend/color_recommendations/skin.py`. The same photo always gives the same numbers.

1. **Find the face** with MediaPipe Face Landmarker. Exactly one face, at least 140 pixels wide, looking at the camera.
2. **Cut out bare skin**: both cheeks and the center of the forehead, along the landmarks. Hair, eyes, lips and background are never sampled.
3. **Keep skin-colored pixels**: 133 ≤ Cr ≤ 173 and 77 ≤ Cb ≤ 127 in YCrCb (Chai and Ngan, 1999).
4. **Remove shadow and shine**: clipped pixels, then the darkest and brightest 20%.
5. **Measure** the median CIELAB color of each area, then the median over the areas.
6. **Depth** from the individual typology angle, ITA = atan((L\* − 50) / b\*): very light above 55°, light above 41°, intermediate above 28°, tan above 10°, brown above −30°, otherwise deep.
7. **Undertone** from the hue angle h = atan2(b\*, a\*): cool below 52°, warm above 60°, neutral between.
8. **Confidence**, from 0 to 1, falls when the hue is near a limit, when the areas differ, or when much of the skin was unusable. Photos in colored or extreme light are refused with advice.

**Limits to state in the thesis.** The undertone limits are a working rule chosen for this project, not a published standard, and have not been validated on a group of people. Phone cameras change colors automatically and makeup changes the reading, which is why the customer can correct the undertone. The result is styling information, not a medical or racial classification.

**To validate it**, photograph volunteers of varied skin tones in the same daylight with their consent, have two or more trained people label the undertone without seeing the app's answer, and report the agreement (Cohen's kappa) and the results per depth group.

## 3. Color recommendations (`palette-1.0`)

Code: `backend/color_recommendations/palette.py`. It scores 38 named clothing colors against the measured skin color:

score = 0.50 × temperature + 0.30 × contrast + 0.20 × intensity

- **Temperature**: warm undertones favor yellow-based colors, cool ones blue-based colors, neutral ones the middle.
- **Contrast**: best when the lightness differs from the skin by 25 to 60.
- **Intensity**: softer colors for lighter skin, richer ones for deeper skin.
- A color closer to the skin than a CIEDE2000 difference of 12 loses half its score.

The best 8 are recommended and the next 6 are alternatives, skipping colors that look alike (difference under 10). Each has a sentence that explains its score. A product matches when one of its available colors is within a CIEDE2000 difference of 10 of a recommended one. The weights are styling conventions, not measured preferences.

## 4. OpenAI (optional)

When a customer presses the button for styling advice, the API sends the undertone, the depth, the color names and the names of matching products, and asks for short text. It never sends a photo, name or email, and asks OpenAI not to store the request. Without a key, the button answers that the advice is not set up, and everything else works.
