import os
import base64
from pathlib import Path
import pdfplumber
import requests
from dotenv import load_dotenv

# 1. Load your GROQ_API_KEY as a plain string (no Groq SDK needed)
load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")

sample_pdf = Path("Sample Documents/MedDocs-Synth/dataset/documents/digital/lab_report/P001_LAB.pdf")
img_out = Path("storage/visuals/P001_chart0.png")
img_out.parent.mkdir(parents=True, exist_ok=True)

# 2. Crop ONLY the embedded chart image from Page 1
with pdfplumber.open(sample_pdf) as pdf:
    page = pdf.pages[0]
    img = page.images[0]

    # Expand top by 25px so the chart title is included
    bbox = (img["x0"], max(0, img["top"] - 25), img["x1"], img["bottom"])
    page.crop(bbox).to_image(resolution=300).save(img_out)

# 3. Encode the cropped PNG to base64
b64_image = base64.b64encode(img_out.read_bytes()).decode("utf-8")

# 4. Call Groq Vision REST API directly
response = requests.post(
    "https://api.groq.com/openai/v1/chat/completions",
    headers={
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    },
    json={
                "model": "qwen/qwen3.8-27b",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Extract the title and all data points from this medical chart into a clean Markdown table, followed by a 1-sentence trend summary."
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64_image}"}
                    }
                ]
            }
        ],
        "temperature": 0
    }
)

print("HTTP Status Code:", response.status_code)

if response.status_code != 200:
    print("Error Response:", response.text[:500])
    exit()

data = response.json()
print(data["choices"][0]["message"]["content"])
