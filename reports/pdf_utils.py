from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _pdf_safe_text(val):
    """ReportLab ke standard Helvetica font ke liye INR symbol ko Rs. me convert karta hai."""
    text = str(val if val is not None else '')
    return text.replace('₹', 'Rs. ')


def generate_report_pdf_buffer(report_title, subtitle, kpi_cards, headers, rows):
    """
    VIP E-BIKE Showroom ke liye dynamic A4 PDF Analytics Report banata hai.
    """
    buffer = BytesIO()
    use_landscape = len(headers) >= 7
    page_size = landscape(A4) if use_landscape else A4

    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=12 * mm,
        bottomMargin=14 * mm,
        title=report_title,
    )

    page_width = page_size[0] - (28 * mm)

    charcoal = colors.HexColor('#1D1D1F')
    titanium = colors.HexColor('#2C3136')
    vip_orange = colors.HexColor('#F26522')
    muted_gray = colors.HexColor('#5F6368')
    light_bg = colors.HexColor('#F5F5F7')
    border_gray = colors.HexColor('#DCDCE0')

    styles = getSampleStyleSheet()
    style_normal = ParagraphStyle(
        'RepNormal',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=charcoal,
    )
    style_bold = ParagraphStyle(
        'RepBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.8,
        leading=12,
        textColor=charcoal,
    )
    style_right = ParagraphStyle(
        'RepRight',
        parent=style_normal,
        alignment=2,
    )

    elements = []

    # 1. Header with Company Logo & Showroom Info
    logo_path = Path(settings.BASE_DIR) / 'static' / 'images' / 'vipebike.png'
    if logo_path.exists():
        img_reader = ImageReader(str(logo_path))
        iw, ih = img_reader.getSize()
        target_h = 14 * mm
        target_w = target_h * (iw / float(ih))
        if target_w > 56 * mm:
            target_w = 56 * mm
            target_h = target_w * (ih / float(iw))
        left_header = Image(str(logo_path), width=target_w, height=target_h)
    else:
        left_header = Paragraph(
            f"<font size='14' color='#F26522'><b>{settings.SHOWROOM_NAME}</b></font>",
            style_bold,
        )

    now_str = timezone.localtime(timezone.now()).strftime('%d %b %Y, %I:%M %p')
    right_header = Paragraph(
        f"<font size='10.5'><b>{settings.SHOWROOM_NAME}</b></font><br/>"
        f"<font size='8' color='#5F6368'>{settings.SHOWROOM_ADDRESS}</font><br/>"
        f"<font size='8' color='#5F6368'>Generated: {now_str}</font>",
        style_right,
    )

    header_table = Table([[left_header, right_header]], colWidths=[page_width * 0.4, page_width * 0.6])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(header_table)

    # Orange Accent Divider
    accent_bar = Table([['']], colWidths=[page_width], rowHeights=[2])
    accent_bar.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), vip_orange)]))
    elements.append(accent_bar)
    elements.append(Spacer(1, 10))

    # 2. Report Title & Date Filter Subtitle
    elements.append(Paragraph(f"<font size='13'><b>{_pdf_safe_text(report_title)}</b></font>", style_bold))
    elements.append(Spacer(1, 2))
    elements.append(Paragraph(f"<font size='8.5' color='#5F6368'>{_pdf_safe_text(subtitle)}</font>", style_normal))
    elements.append(Spacer(1, 10))

    # 3. Summary KPI Strip
    if kpi_cards:
        kpi_cells = []
        for card in kpi_cards:
            cell_html = (
                f"<font size='7.5' color='#5F6368'><b>{_pdf_safe_text(card['label']).upper()}</b></font><br/>"
                f"<font size='11' color='#1D1D1F'><b>{_pdf_safe_text(card['value'])}</b></font>"
            )
            kpi_cells.append(Paragraph(cell_html, style_normal))

        col_w = page_width / len(kpi_cells)
        kpi_table = Table([kpi_cells], colWidths=[col_w] * len(kpi_cells))
        kpi_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), light_bg),
            ('BOX', (0, 0), (-1, -1), 0.6, border_gray),
            ('INNERGRID', (0, 0), (-1, -1), 0.6, border_gray),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ]))
        elements.append(kpi_table)
        elements.append(Spacer(1, 12))

    # 4. Data Table
    if rows:
        table_data = [[
            Paragraph(f"<font color='white'><b>{_pdf_safe_text(h)}</b></font>", style_bold)
            for h in headers
        ]]
        for row in rows:
            table_data.append([
                Paragraph(_pdf_safe_text(cell), style_normal)
                for cell in row
            ])

        num_cols = len(headers)
        col_widths = [page_width / num_cols] * num_cols
        data_table = Table(table_data, colWidths=col_widths, repeatRows=1)
        data_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), titanium),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.45, border_gray),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#FAFAFC')]),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        elements.append(data_table)
    else:
        elements.append(Paragraph("No database records found for the selected report and date range.", style_normal))

    doc.build(elements)
    buffer.seek(0)
    return buffer