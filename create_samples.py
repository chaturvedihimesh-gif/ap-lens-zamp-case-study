from pathlib import Path
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples"
SAMPLES.mkdir(exist_ok=True)


def make_pdf(filename, content, scanned=False):
    if not scanned:
        buffer = BytesIO()
        c = canvas.Canvas(buffer, pagesize=A4)
        w, h = A4
        c.setFillColor(colors.HexColor('#172554'))
        c.rect(0, h-95, w, 95, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont('Helvetica-Bold', 22)
        c.drawString(48, h-57, 'TAX INVOICE')
        c.setFont('Helvetica', 9)
        c.drawRightString(w-48, h-57, 'SAMPLE DOCUMENT · NOT FOR PAYMENT')
        y = h-135
        c.setFillColor(colors.HexColor('#111827'))
        for line in content:
            if line == '':
                y -= 12
                continue
            if line.startswith('ITEMS:'):
                c.setFont('Helvetica-Bold', 10)
            elif line.startswith('---'):
                c.setStrokeColor(colors.HexColor('#cbd5e1'))
                c.line(48, y+7, w-48, y+7)
                y -= 8
                continue
            else:
                c.setFont('Helvetica', 10)
            c.drawString(52, y, line)
            y -= 22
        c.setFillColor(colors.HexColor('#64748b'))
        c.setFont('Helvetica-Oblique', 8)
        c.drawString(52, 46, 'Generated test input for AP Lens invoice-processing case study.')
        c.save()
        (SAMPLES / filename).write_bytes(buffer.getvalue())
    else:
        # Raster-only PDF to verify OCR fallback, not a text-layer PDF.
        width, height = 1654, 2339
        img = Image.new('RGB', (width, height), 'white')
        draw = ImageDraw.Draw(img)
        font_path = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
        bold_path = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
        regular = ImageFont.truetype(font_path, 38)
        bold = ImageFont.truetype(bold_path, 48)
        small = ImageFont.truetype(font_path, 28)
        draw.rectangle((0, 0, width, 210), fill='#172554')
        draw.text((110, 75), 'TAX INVOICE', font=bold, fill='white')
        y = 300
        for line in content:
            if line == '':
                y += 28
                continue
            draw.text((120, y), line, font=regular, fill='#111827')
            y += 76
        draw.text((120, height-130), 'Generated raster-only OCR test input.', font=small, fill='#64748b')
        img.save(SAMPLES / '_scanned_source.png')
        buf = BytesIO()
        img.save(buf, format='JPEG', quality=92)
        c = canvas.Canvas(str(SAMPLES / filename), pagesize=A4)
        c.drawImage(ImageReader(BytesIO(buf.getvalue())), 0, 0, width=A4[0], height=A4[1])
        c.save()
        (SAMPLES / '_scanned_source.png').unlink(missing_ok=True)

happy = [
    'Vendor: Apex Office Supplies Pvt Ltd',
    'Invoice Number: APEX-2026-041',
    'Invoice Date: 18/12/2026',
    'PO Number: PO-1001',
    '',
    'Bill To: Demo Operations Company',
    'ITEMS: Office stationery and printer supplies',
    'Quantity: 1  |  Unit Price: INR 100,000.00',
    '---',
    'Subtotal: INR 100,000.00',
    'GST (18%): INR 18,000.00',
    'Grand Total: INR 118,000.00',
    '',
    'Payment Terms: Net 30',
]
make_pdf('happy_path.pdf', happy)

# Invoice amount is intentionally above PO-1002's INR 236,000 amount.
overbilling = [
    'Vendor: BlueSky Consulting Pvt Ltd',
    'Invoice Number: BSC-2026-118',
    'Invoice Date: 19/12/2026',
    'PO Number: PO-1002',
    '',
    'Bill To: Demo Operations Company',
    'ITEMS: Implementation consulting milestone',
    'Quantity: 1  |  Unit Price: INR 211,864.41',
    '---',
    'Subtotal: INR 211,864.41',
    'GST (18%): INR 38,135.59',
    'Grand Total: INR 250,000.00',
    '',
    'Payment Terms: Net 30',
]
make_pdf('overbilling.pdf', overbilling)

# Vendor differs from the approved supplier on PO-1001.
mismatch = [
    'Vendor: Metro IT Services Pvt Ltd',
    'Invoice Number: MIT-2026-077',
    'Invoice Date: 20/12/2026',
    'PO Number: PO-1001',
    '',
    'Bill To: Demo Operations Company',
    'ITEMS: Annual IT support',
    'Quantity: 1  |  Unit Price: INR 50,000.00',
    '---',
    'Subtotal: INR 50,000.00',
    'GST (18%): INR 9,000.00',
    'Grand Total: INR 59,000.00',
]
make_pdf('vendor_mismatch.pdf', mismatch)

# No PO reference: expected PENDING, not an invented match.
missing_po = [
    'Vendor: Apex Office Supplies Pvt Ltd',
    'Invoice Number: APEX-2026-052',
    'Invoice Date: 21/12/2026',
    '',
    'Bill To: Demo Operations Company',
    'ITEMS: Printer cartridges',
    'Quantity: 1  |  Unit Price: INR 46,610.17',
    '---',
    'Subtotal: INR 46,610.17',
    'GST (18%): INR 8,389.83',
    'Grand Total: INR 55,000.00',
]
make_pdf('missing_po.pdf', missing_po)

# Two valid partial invoices against the same PO-1003, demonstrating a split PO.
split_one = [
    'Vendor: Metro IT Services Pvt Ltd',
    'Invoice Number: MIT-2026-081A',
    'Invoice Date: 22/12/2026',
    'PO Number: PO-1003',
    '',
    'ITEMS: IT support service - phase 1',
    'Quantity: 1  |  Unit Price: INR 33,898.31',
    '---',
    'Subtotal: INR 33,898.31',
    'GST (18%): INR 6,101.69',
    'Grand Total: INR 40,000.00',
]
make_pdf('split_invoice_1.pdf', split_one)

split_two = [
    'Vendor: Metro IT Services Pvt Ltd',
    'Invoice Number: MIT-2026-081B',
    'Invoice Date: 27/12/2026',
    'PO Number: PO-1003',
    '',
    'ITEMS: IT support service - phase 2',
    'Quantity: 1  |  Unit Price: INR 50,847.46',
    '---',
    'Subtotal: INR 50,847.46',
    'GST (18%): INR 9,152.54',
    'Grand Total: INR 60,000.00',
]
make_pdf('split_invoice_2.pdf', split_two)

make_pdf('scanned_invoice.pdf', happy, scanned=True)
print('Sample PDFs generated:', ', '.join(p.name for p in SAMPLES.glob('*.pdf')))
