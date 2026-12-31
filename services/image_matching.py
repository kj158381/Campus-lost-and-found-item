from PIL import Image


def signature_for_upload(file_storage):
    """Build a compact perceptual hash and average colour from an uploaded image."""
    if not file_storage or not getattr(file_storage, "filename", ""):
        return ""
    stream = file_storage.stream
    try:
        position = stream.tell()
        image = Image.open(stream).convert("RGB")
        image.thumbnail((128, 128))
        gray = image.convert("L").resize((8, 8), Image.Resampling.LANCZOS)
        pixels = list(gray.getdata())
        average = sum(pixels) / max(1, len(pixels))
        bits = 0
        for pixel in pixels:
            bits = (bits << 1) | int(pixel >= average)
        red, green, blue = image.resize((1, 1)).getpixel((0, 0))
        stream.seek(position)
        return f"{bits:016x}:{red:02x}{green:02x}{blue:02x}"
    except Exception:
        try:
            stream.seek(0)
        except Exception:
            pass
        return ""


def visual_similarity(first, second):
    """Return a 0..1 similarity estimate from image hash and average colour."""
    try:
        hash_a, colour_a = first.split(":", 1)
        hash_b, colour_b = second.split(":", 1)
        bits_a, bits_b = int(hash_a, 16), int(hash_b, 16)
        hamming = (bits_a ^ bits_b).bit_count()
        hash_score = 1 - hamming / 64
        rgb_a = [int(colour_a[i:i + 2], 16) for i in (0, 2, 4)]
        rgb_b = [int(colour_b[i:i + 2], 16) for i in (0, 2, 4)]
        colour_distance = sum((a - b) ** 2 for a, b in zip(rgb_a, rgb_b)) ** 0.5
        colour_score = max(0, 1 - colour_distance / 441.7)
        return round(0.8 * hash_score + 0.2 * colour_score, 3)
    except (ValueError, TypeError, AttributeError):
        return 0.0
