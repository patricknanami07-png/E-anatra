"""Génération du certificat PDF (reportlab). Module indépendant de Django pour rester simple à tester."""
from io import BytesIO

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

DEFAULT_FOOTER = (
    "Certificat interne délivré par l'académie. Il atteste de la réussite à une formation de l'académie "
    "et ne constitue pas une accréditation officielle externe."
)


def _safe(text):
    """Helvetica gère le latin (accents compris) ; les autres caractères deviennent « ? » au lieu de carrés."""
    return (text or "").encode("cp1252", "replace").decode("cp1252")


def _fit(text, font, size, max_width, minimum=12):
    while size > minimum and stringWidth(text, font, size) > max_width:
        size -= 1
    return size


def render_certificate_pdf(data):
    """data : academy_name, title, subtitle, student_name, course_title, issued_at, identifier, verify_url,
    signer_name, signer_title, footer, color, score_percent (facultatif), logo_bytes (facultatif)."""
    buffer = BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(buffer, pagesize=(width, height))
    color = HexColor(data.get("color") or "#1d4ed8")
    dark = HexColor("#0f172a")
    grey = HexColor("#475569")
    pdf.setTitle(_safe(f"{data['title']} - {data['student_name']}"))
    pdf.setAuthor(_safe(data["academy_name"]))

    # Cadre
    pdf.setStrokeColor(color)
    pdf.setLineWidth(6)
    pdf.rect(22, 22, width - 44, height - 44)
    pdf.setLineWidth(1)
    pdf.rect(34, 34, width - 68, height - 68)

    # En-tête : logo ou nom de l'académie
    y = height - 90
    logo = data.get("logo_bytes")
    drew_logo = False
    if logo:
        try:
            image = ImageReader(BytesIO(logo))
            iw, ih = image.getSize()
            scale = min(160 / iw, 60 / ih)
            pdf.drawImage(image, (width - iw * scale) / 2, y - 20, iw * scale, ih * scale, mask="auto")
            drew_logo = True
        except Exception:
            drew_logo = False
    if not drew_logo:
        name = _safe(data["academy_name"])
        pdf.setFillColor(color)
        pdf.setFont("Helvetica-Bold", 20)
        pdf.drawCentredString(width / 2, y, name)

    # Titre
    pdf.setFillColor(dark)
    title = _safe(data["title"]).upper()
    pdf.setFont("Helvetica-Bold", _fit(title, "Helvetica-Bold", 34, width - 160))
    pdf.drawCentredString(width / 2, height - 165, title)
    pdf.setFillColor(grey)
    pdf.setFont("Helvetica", 14)
    pdf.drawCentredString(width / 2, height - 195, _safe(data["subtitle"]))

    # Nom de l'étudiant
    pdf.setFillColor(color)
    name = _safe(data["student_name"])
    pdf.setFont("Helvetica-Bold", _fit(name, "Helvetica-Bold", 38, width - 160, 18))
    pdf.drawCentredString(width / 2, height - 250, name)
    pdf.setStrokeColor(color)
    pdf.setLineWidth(1)
    pdf.line(width / 2 - 170, height - 262, width / 2 + 170, height - 262)

    # Formation
    pdf.setFillColor(grey)
    pdf.setFont("Helvetica", 14)
    pdf.drawCentredString(width / 2, height - 292, "pour avoir suivi avec succès la formation")
    pdf.setFillColor(dark)
    lines = simpleSplit(_safe(data["course_title"]), "Helvetica-Bold", 22, width - 200)[:3]
    cy = height - 325
    pdf.setFont("Helvetica-Bold", 22)
    for line in lines:
        pdf.drawCentredString(width / 2, cy, line)
        cy -= 28

    # Date et note
    pdf.setFillColor(grey)
    pdf.setFont("Helvetica", 12)
    detail = f"Délivré le {data['issued_at']}"
    if data.get("score_percent") is not None:
        detail += f"  -  Résultat moyen : {data['score_percent']} %"
    pdf.drawCentredString(width / 2, cy - 8, _safe(detail))

    # Bas de page : signature, identifiant, QR code
    base = 95
    pdf.setStrokeColor(grey)
    pdf.line(70, base + 18, 270, base + 18)
    pdf.setFillColor(dark)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(70, base + 4, _safe(data.get("signer_name") or data["academy_name"]))
    pdf.setFillColor(grey)
    pdf.setFont("Helvetica", 10)
    if data.get("signer_title"):
        pdf.drawString(70, base - 10, _safe(data["signer_title"]))

    pdf.setFillColor(dark)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawCentredString(width / 2, base + 14, _safe(f"Identifiant : {data['identifier']}"))
    pdf.setFillColor(grey)
    pdf.setFont("Helvetica", 9)
    for i, line in enumerate(simpleSplit(_safe(f"Vérifier : {data['verify_url']}"), "Helvetica", 9, 330)[:2]):
        pdf.drawCentredString(width / 2, base - 1 - 11 * i, line)

    size = 84
    widget = QrCodeWidget(data["verify_url"])
    x1, y1, x2, y2 = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, pdf, width - 70 - size, base - 18)

    # Mention interne
    pdf.setFillColor(grey)
    pdf.setFont("Helvetica-Oblique", 8)
    for i, line in enumerate(simpleSplit(_safe(data.get("footer") or DEFAULT_FOOTER), "Helvetica-Oblique", 8, width - 160)[:3]):
        pdf.drawCentredString(width / 2, 62 - 10 * i, line)

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
