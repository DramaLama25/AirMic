"""Regenerate the Windows icon at build time."""
from PIL import Image, ImageDraw

im = Image.new("RGBA", (256, 256))
pen = ImageDraw.Draw(im)
pen.rounded_rectangle((0, 0, 255, 255), radius=62, fill="#61E5BC")
for i, h in enumerate([52, 110, 178, 98, 56]):
    x = 128 + (i - 2) * 36
    pen.rounded_rectangle((x-11, 128-h//2, x+11, 128+h//2), radius=11, fill="#101825")
im.save("AirMic.ico")
im.save("logo.png")
