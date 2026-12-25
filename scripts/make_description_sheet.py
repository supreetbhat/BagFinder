"""Pick 20 random bags for the German description test and show them in one picture."""

import random

from PIL import Image, ImageDraw, ImageFont, ImageOps

from run_accuracy import DATA, FOLDERS, photos

names = sorted({p.parent.name for p in photos("white")})
chosen = random.Random(7).sample(names, 20)
folder = DATA / "german"
folder.mkdir(exist_ok=True)
(folder / "bags.txt").write_text("\n".join(chosen) + "\n")
SIZE, font = 330, ImageFont.load_default(34)
sheet = Image.new("RGB", (SIZE * 5, (SIZE + 45) * 4), "white")
draw = ImageDraw.Draw(sheet)
for n, name in enumerate(chosen):
    x, y = n % 5 * SIZE, n // 5 * (SIZE + 45)
    draw.text((x + 10, y + 2), f"{n + 1}", fill="black", font=font)
    sheet.paste(ImageOps.pad(Image.open(FOLDERS["normal"] / name / "1.jpg").convert("RGB"), (SIZE - 8, SIZE - 8), color="lightgray"), (x + 4, y + 45))
sheet.save(folder / "bags.jpg", quality=92)
print("20 bags saved")
