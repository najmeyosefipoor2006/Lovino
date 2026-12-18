"""Editable image slots for each makeup style.

The shared AI demo uses a 5x4 contact sheet. To use an individual image, put
it under static/face_makeup/images/, change src for that slot and set atlas to
False. Each style's tuple can be replaced independently.
"""
ATLAS = "face_makeup/images/style-demo-grid.png"
DEMO_GALLERY = tuple({"number": i + 1, "src": ATLAS, "atlas": True,
                      "col": i % 5, "row": i // 5} for i in range(20))
STYLE_GALLERIES = {
    key: tuple(dict(image) for image in DEMO_GALLERY)
    for key in ("iranian", "russian", "arabic", "gulf", "light",
                "korean", "glam", "smokey", "nude", "bridal")
}
