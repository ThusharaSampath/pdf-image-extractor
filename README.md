# PDF Image Extractor

A web application to extract images from PDF files using freehand selection.

## Features

- Upload PDF files and navigate through pages
- Draw freehand selections around images
- Auto-close selection shapes
- Export selected regions as square JPG images with white background
- Adjustable quality settings (Medium/High/Max)
- Keyboard shortcuts for navigation

## Installation

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

### Controls

- **Click and drag** on the canvas to draw a selection
- **Previous/Next** buttons or **Arrow keys** to navigate pages
- **Quality** dropdown to select export resolution
- **Download** button or **Enter** to save the selection
- **Clear** button or **Escape** to clear selection

### Quality Settings

- **Medium**: ~200 DPI
- **High**: ~300 DPI (default)
- **Max**: ~500 DPI

## Requirements

- Python 3.8+
- PyMuPDF (fitz)
- Pillow
- Flask
