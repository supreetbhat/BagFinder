"""Turn photos into embeddings (lists of 768 numbers).

load_image and load_model are done. You write embed_image.
"""

from functools import lru_cache

import numpy as np
import torch
import unicodedata
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from transformers import AutoModel, AutoProcessor
register_heif_opener()  # lets us open iPhone .HEIC photos

MODEL_NAME = "google/siglip2-base-patch16-224"
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"


def load_image(path) -> Image.Image:
    """Open a photo the right way up, in normal RGB colours."""
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGBA")
        # Put a white page behind it, so a transparent background doesn't turn black.
        page = Image.new("RGBA", image.size, "white")
        return Image.alpha_composite(page, image).convert("RGB")


@lru_cache(maxsize=1)
def load_model():
    """Load the model once and reuse it, because loading is slow."""
    model = AutoModel.from_pretrained(MODEL_NAME).to(DEVICE).eval()
    processor = AutoProcessor.from_pretrained(MODEL_NAME)
    return model, processor


def embed_image(path) -> np.ndarray:
    """Return the embedding of one photo: 768 numbers, with length 1."""
    image = load_image(path)
    model, processor = load_model()
    inputs = processor(images=[image], return_tensors="pt").to(DEVICE)
    with torch.no_grad():
        output = model.get_image_features(**inputs) # creates embedings
    vector = output.pooler_output[0].cpu().numpy() #Take the first row and turn it into NumPy
    return vector / np.linalg.norm(vector)

def embed_text(text) -> np.ndarray:
    """Return the embedding of a description: 768 numbers, with length 1."""
    if not text.strip():
        raise ValueError("Please describe your bag")
    text = unicodedata.normalize("NFC", text).lower()  # one way to store ü, all lowercase
    model, processor = load_model()
    inputs = processor(text=[text], padding="max_length", max_length=64,
                       truncation=True, return_tensors="pt").to(DEVICE)
    with torch.no_grad():
        output = model.get_text_features(**inputs)
    vector = output.pooler_output[0].cpu().numpy()
    return vector / np.linalg.norm(vector)