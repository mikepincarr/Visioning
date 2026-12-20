from PIL import Image
import os

img = Image.open("assets/visioning.png").convert("RGBA")
icon_sizes = [(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)]
img.save("assets/visioning.ico", format="ICO", sizes=icon_sizes)
sz = os.path.getsize("assets/visioning.ico")
print(f"ICO saved: {sz} bytes with {len(icon_sizes)} resolution layers")
