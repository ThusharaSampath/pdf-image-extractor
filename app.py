#!/usr/bin/env python3
"""
PDF Image Extractor Web App

Upload a PDF, navigate pages, draw freehand selections around image groups,
and download the selected region as a square image with white background.
"""

import io
import os
import tempfile
from pathlib import Path

import fitz  # PyMuPDF
from flask import Flask, render_template, request, jsonify, send_file, session
from PIL import Image

app = Flask(__name__)
app.secret_key = os.urandom(24)

# Store uploaded PDFs temporarily
UPLOAD_FOLDER = tempfile.mkdtemp()
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB max

# Render scales: preview (for display) vs extract (for download)
PREVIEW_SCALE = 2  # Lower for fast page loading
EXTRACT_SCALE = 6  # Higher for max quality extraction (300 DPI equivalent)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_pdf():
    if 'pdf' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['pdf']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    if not file.filename.lower().endswith('.pdf'):
        return jsonify({'error': 'File must be a PDF'}), 400

    # Save the file
    filename = 'uploaded.pdf'
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    # Get page count
    doc = fitz.open(filepath)
    page_count = len(doc)
    doc.close()

    session['pdf_path'] = filepath

    return jsonify({
        'success': True,
        'pageCount': page_count,
        'filename': file.filename
    })


@app.route('/page/<int:page_num>')
def get_page(page_num):
    """Render a PDF page as an image."""
    pdf_path = session.get('pdf_path')
    if not pdf_path or not os.path.exists(pdf_path):
        return jsonify({'error': 'No PDF uploaded'}), 400

    doc = fitz.open(pdf_path)

    if page_num < 1 or page_num > len(doc):
        doc.close()
        return jsonify({'error': 'Invalid page number'}), 400

    page = doc[page_num - 1]

    # Render at preview scale for display
    mat = fitz.Matrix(PREVIEW_SCALE, PREVIEW_SCALE)
    pix = page.get_pixmap(matrix=mat)

    # Convert to PNG
    img_data = pix.tobytes("png")

    doc.close()

    return send_file(
        io.BytesIO(img_data),
        mimetype='image/png',
        as_attachment=False
    )


@app.route('/extract', methods=['POST'])
def extract_selection():
    """Extract the selected region from the page."""
    from PIL import ImageDraw

    data = request.json

    page_num = data.get('pageNum')
    points = data.get('points', [])  # List of {x, y} points defining the selection
    scale = data.get('scale', 1)  # Canvas scale factor
    filename = data.get('filename', 'extracted')
    quality = data.get('quality', 'high')  # 'medium', 'high', 'max'

    # Quality presets (extract scale)
    quality_scales = {
        'medium': 4,   # ~200 DPI
        'high': 6,     # ~300 DPI
        'max': 10      # ~500 DPI
    }
    extract_scale = quality_scales.get(quality, EXTRACT_SCALE)

    if not points or len(points) < 3:
        return jsonify({'error': 'Invalid selection - need at least 3 points'}), 400

    pdf_path = session.get('pdf_path')
    if not pdf_path or not os.path.exists(pdf_path):
        return jsonify({'error': 'No PDF uploaded'}), 400

    doc = fitz.open(pdf_path)
    page = doc[page_num - 1]

    # Render page at HIGH resolution for extraction
    mat = fitz.Matrix(extract_scale, extract_scale)
    pix = page.get_pixmap(matrix=mat)

    # Convert to PIL Image
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()

    # Adjust points: canvas coords -> high-res image coords
    # Frontend uses PREVIEW_SCALE image, we extract at extract_scale
    # canvas_coord / frontend_scale gives position in PREVIEW_SCALE image
    # Then multiply by (extract_scale / PREVIEW_SCALE) to get position in high-res image
    scale_factor = extract_scale / PREVIEW_SCALE
    adjusted_points = []
    for p in points:
        x = (p['x'] / scale) * scale_factor
        y = (p['y'] / scale) * scale_factor
        # Clamp to image bounds
        x = max(0, min(x, img.width - 1))
        y = max(0, min(y, img.height - 1))
        adjusted_points.append((x, y))

    # Find bounding box of the selection
    all_x = [p[0] for p in adjusted_points]
    all_y = [p[1] for p in adjusted_points]

    min_x = min(all_x)
    max_x = max(all_x)
    min_y = min(all_y)
    max_y = max(all_y)

    # Ensure valid bounding box
    if max_x <= min_x or max_y <= min_y:
        return jsonify({'error': 'Invalid selection area - please draw a larger shape'}), 400

    # Add padding
    padding = 20
    min_x = max(0, min_x - padding)
    min_y = max(0, min_y - padding)
    max_x = min(img.width, max_x + padding)
    max_y = min(img.height, max_y + padding)

    # Ensure we have a valid crop region
    if max_x <= min_x or max_y <= min_y:
        return jsonify({'error': 'Selection too small'}), 400

    # Create mask from freehand selection
    mask = Image.new('L', img.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon(adjusted_points, fill=255)

    # Create output image with white background
    output = Image.new('RGB', img.size, (255, 255, 255))
    output.paste(img, mask=mask)

    # Crop to bounding box
    crop_box = (int(min_x), int(min_y), int(max_x), int(max_y))
    cropped = output.crop(crop_box)

    # Make it square with white background
    width, height = cropped.size

    if width == 0 or height == 0:
        return jsonify({'error': 'Cropped area is empty'}), 400

    size = max(width, height)

    square_img = Image.new('RGB', (size, size), (255, 255, 255))
    x_offset = (size - width) // 2
    y_offset = (size - height) // 2
    square_img.paste(cropped, (x_offset, y_offset))

    # Save to bytes
    img_io = io.BytesIO()
    square_img.save(img_io, 'JPEG', quality=95)
    img_io.seek(0)

    return send_file(
        img_io,
        mimetype='image/jpeg',
        as_attachment=True,
        download_name=f'{filename}.jpg'
    )


if __name__ == '__main__':
    # Create templates folder if needed
    templates_dir = Path(__file__).parent / 'templates'
    templates_dir.mkdir(exist_ok=True)

    app.run(debug=True, port=5000)
