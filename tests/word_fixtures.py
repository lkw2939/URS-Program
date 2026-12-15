"""Synthetic Word source with a table and a colored image."""
import io
from docx import Document
from docx.shared import Inches
from PIL import Image


def word_document():
    doc = Document()
    doc.add_heading('Synthetic URS', 0)
    doc.add_paragraph('Acceptance time: 2 hours. Model ABC-7.')
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = 'Width'
    table.cell(0, 1).text = '120 mm'
    table.cell(1, 0).text = 'Count'
    table.cell(1, 1).text = '5 pieces'
    image = io.BytesIO()
    Image.new('RGB', (200, 120), 'red').save(image, format='PNG')
    image.seek(0)
    doc.add_picture(image, width=Inches(2))
    doc.add_paragraph('Photo A')
    result = io.BytesIO()
    doc.save(result)
    return result.getvalue()
