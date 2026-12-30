"""Example reader. The host supplies Pillow."""
import json
import sys
from PIL import Image

def main():
    job = json.loads(sys.stdin.buffer.readline())
    with Image.open(job["path"], formats=["PNG", "JPEG", "WEBP"]) as image:
        return {"text": f"{image.format} | {image.width} × {image.height} px"}

if __name__ == "__main__":
    try:
        result = main()
    except Exception:
        result = {"error": "Unable to read this image."}
    print(json.dumps(result, ensure_ascii=True))
