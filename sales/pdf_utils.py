from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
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


def _fmt_inr(amount):
    val = Decimal(amount or 0).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return f"Rs. {val:,.2f}"


def generate_invoice_pdf_buffer(sale):
    """
    VIP E-BIKE Showroom ke liye commercial A4 GST Tax Invoice PDF generate karta hai.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=12 * mm,
        bottomMargin=14 * mm,
        title=f"Invoice {sale.invoice.invoice_number if hasattr(sale, 'invoice') else sale.id}",
    )

    page_width = A4[0] - (28 * mm)

    # Brand Colors (VIP E-BIKE Charcoal & Electric Orange)
    charcoal = colors.HexColor('#1D1D1F')
    titanium = colors.HexColor('#2C3136')
    vip_orange = colors.HexColor('#F26522')
    muted_gray = colors.HexColor('#5F6368')
    light_bg = colors.HexColor('#F5F5F7')
    border_gray = colors.HexColor('#DCDCE0')
    success_green = colors.HexColor('#137333')
    danger_red = colors.HexColor('#C5221F')

    styles = getSampleStyleSheet()
    style_normal = ParagraphStyle(
        'VIPNormal',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=charcoal,
    )
    style_muted = ParagraphStyle(
        'VIPMuted',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.2,
        leading=11.5,
        textColor=muted_gray,
    )
    style_bold = ParagraphStyle(
        'VIPBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9.2,
        leading=13,
        textColor=charcoal,
    )
    style_section = ParagraphStyle(
        'VIPSection',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        textColor=vip_orange,
    )
    style_right = ParagraphStyle(
        'VIPRight',
        parent=style_normal,
        alignment=2,  # RIGHT
    )
    style_right_bold = ParagraphStyle(
        'VIPRightBold',
        parent=style_bold,
        alignment=2,
    )

    elements = []

    # ==================== 1. HEADER: LOGO & SHOWROOM INFO ====================
    logo_path = Path(settings.BASE_DIR) / 'static' / 'images' / 'vipebike.png'
    if logo_path.exists():
        img_reader = ImageReader(str(logo_path))
        iw, ih = img_reader.getSize()
        target_h = 16 * mm
        target_w = target_h * (iw / float(ih))
        if target_w > 62 * mm:
            target_w = 62 * mm
            target_h = target_w * (ih / float(iw))
        left_header = Image(str(logo_path), width=target_w, height=target_h)
    else:
        left_header = Paragraph(
            f"<font size='16' color='#F26522'><b>{settings.SHOWROOM_NAME}</b></font><br/>"
            f"<font size='8' color='#5F6368'>{settings.SHOWROOM_TAGLINE}</font>",
            style_normal,
        )

    right_header = Paragraph(
        f"<font size='11'><b>{settings.SHOWROOM_NAME}</b></font><br/>"
        f"{settings.SHOWROOM_ADDRESS}<br/>"
        f"Phone: {settings.SHOWROOM_PHONE} | Email: {settings.SHOWROOM_EMAIL}<br/>"
        f"<b>GSTIN:</b> {settings.SHOWROOM_GSTIN}",
        style_right,
    )

    header_table = Table(
        [[left_header, right_header]],
        colWidths=[page_width * 0.42, page_width * 0.58],
    )
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(header_table)

    # Orange Accent Divider Bar
    accent_bar = Table([['']], colWidths=[page_width], rowHeights=[2.2])
    accent_bar.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), vip_orange),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(accent_bar)
    elements.append(Spacer(1, 10))

    # ==================== 2. TITLE & INVOICE METADATA ====================
    inv_no = sale.invoice.invoice_number if hasattr(sale, 'invoice') else f"VIP-{sale.id:05d}"
    local_sale_dt = timezone.localtime(sale.sale_date)
    status_color = '#137333' if sale.payment_status == 'PAID' else ('#B45309' if sale.payment_status == 'PARTIAL' else '#C5221F')

    title_table = Table(
        [[
            Paragraph("<font size='14'><b>TAX INVOICE</b></font>", style_bold),
            Paragraph(
                f"<b>Invoice No:</b> <font color='#F26522'>{inv_no}</font> &nbsp;|&nbsp; "
                f"<b>Date:</b> {local_sale_dt.strftime('%d %b %Y, %I:%M %p')}",
                style_right,
            ),
        ]],
        colWidths=[page_width * 0.35, page_width * 0.65],
    )
    title_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(title_table)

    # ==================== 3. BILLED TO & ORDER DETAILS BOX ====================
    cust = sale.customer
    cust_block = Paragraph(
        f"<font color='#F26522' size='7.5'><b>BILLED TO (CUSTOMER DETAILS)</b></font><br/>"
        f"<font size='10'><b>{cust.full_name}</b></font><br/>"
        f"Phone: {cust.phone_number}<br/>"
        f"Email: {cust.email or 'N/A'}<br/>"
        f"Address: {cust.address}, {cust.city}",
        style_normal,
    )

    sold_by_name = (
        sale.sold_by.get_full_name() or sale.sold_by.username
        if sale.sold_by else "Showroom Desk"
    )
    order_block = Paragraph(
        f"<font color='#F26522' size='7.5'><b>BILLING &amp; PAYMENT SUMMARY</b></font><br/>"
        f"<b>Order ID:</b> #ORD-{sale.id:05d}<br/>"
        f"<b>Payment Mode:</b> {sale.get_payment_method_display()}<br/>"
        f"<b>Payment Status:</b> <font color='{status_color}'><b>{sale.get_payment_status_display().upper()}</b></font><br/>"
        f"<b>Sales Executive:</b> {sold_by_name}",
        style_normal,
    )

    info_box = Table(
        [[cust_block, order_block]],
        colWidths=[page_width * 0.54, page_width * 0.46],
    )
    info_box.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), light_bg),
        ('BOX', (0, 0), (-1, -1), 0.6, border_gray),
        ('INNERGRID', (0, 0), (-1, -1), 0.6, border_gray),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(info_box)
    elements.append(Spacer(1, 14))

    # ==================== 4. VEHICLE LINE ITEMS TABLE ====================
    item_rows = [[
        Paragraph("<font color='white'><b>#</b></font>", style_bold),
        Paragraph("<font color='white'><b>E-Bike Model &amp; Specifications</b></font>", style_bold),
        Paragraph("<font color='white'><b>Chassis Number</b></font>", style_bold),
        Paragraph("<font color='white'><b>Qty</b></font>", style_right_bold),
        Paragraph("<font color='white'><b>Unit Price</b></font>", style_right_bold),
        Paragraph("<font color='white'><b>Amount</b></font>", style_right_bold),
    ]]

    for idx, item in enumerate(sale.items.all(), start=1):
        bike = item.ebike
        desc_html = (
            f"<b>{bike.brand.name} {bike.model_name}</b> ({bike.model_number})<br/>"
            f"<font size='8' color='#5F6368'>Color: {bike.color} | Battery: {bike.battery_capacity} | "
            f"Range: {bike.range_km} km | Motor: {bike.motor_power}</font>"
        )
        item_rows.append([
            Paragraph(str(idx), style_normal),
            Paragraph(desc_html, style_normal),
            Paragraph(f"<font face='Courier'><b>{bike.chassis_number}</b></font>", style_normal),
            Paragraph(str(item.quantity), style_right),
            Paragraph(_fmt_inr(item.unit_price), style_right),
            Paragraph(f"<b>{_fmt_inr(item.total_price)}</b>", style_right),
        ])

    items_table = Table(
        item_rows,
        colWidths=[
            page_width * 0.05,
            page_width * 0.41,
            page_width * 0.19,
            page_width * 0.07,
            page_width * 0.14,
            page_width * 0.14,
        ],
        repeatRows=1,
    )
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), titanium),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, border_gray),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#FAFAFC')]),
        ('LEFTPADDING', (0, 0), (-1, -1), 7),
        ('RIGHTPADDING', (0, 0), (-1, -1), 7),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    elements.append(items_table)
    elements.append(Spacer(1, 14))

    # ==================== 5. GST & GRAND TOTAL SUMMARY ====================
    taxable_val = max(sale.subtotal - sale.discount, Decimal('0.00'))
    half_gst_rate = (sale.gst_rate / Decimal('2')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    cgst_amt = (sale.gst_amount / Decimal('2')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    sgst_amt = sale.gst_amount - cgst_amt

    total_paid = sale.total_paid
    balance_due = sale.balance_due

    notes_text = sale.notes.strip() if sale.notes else "Standard manufacturer battery & motor warranty applies."
    left_notes = Paragraph(
        f"<font color='#F26522' size='8'><b>NOTES &amp; WARRANTY TERMS</b></font><br/>"
        f"{notes_text}<br/><br/>"
        f"<font size='7.8' color='#5F6368'>"
        f"1. Goods once sold will be serviced under official brand warranty terms.<br/>"
        f"2. Please retain this invoice and chassis number for RTO/insurance &amp; periodic service.<br/>"
        f"3. Subject to local jurisdiction."
        f"</font>",
        style_normal,
    )

    totals_data = [
        [Paragraph("Subtotal:", style_muted), Paragraph(_fmt_inr(sale.subtotal), style_right)],
        [Paragraph("Showroom Discount:", style_muted), Paragraph(f"- {_fmt_inr(sale.discount)}", style_right)],
        [Paragraph("Taxable Value:", style_bold), Paragraph(_fmt_inr(taxable_val), style_right_bold)],
        [Paragraph(f"CGST ({half_gst_rate}%):", style_muted), Paragraph(_fmt_inr(cgst_amt), style_right)],
        [Paragraph(f"SGST ({half_gst_rate}%):", style_muted), Paragraph(_fmt_inr(sgst_amt), style_right)],
        [
            Paragraph("<font color='white'><b>GRAND TOTAL</b></font>", style_bold),
            Paragraph(f"<font color='white'><b>{_fmt_inr(sale.final_amount)}</b></font>", style_right_bold),
        ],
        [
            Paragraph("Amount Paid:", style_bold),
            Paragraph(f"<font color='#137333'><b>{_fmt_inr(total_paid)}</b></font>", style_right_bold),
        ],
        [
            Paragraph("Balance Due:", style_bold),
            Paragraph(
                f"<font color='{'#C5221F' if balance_due > 0 else '#1D1D1F'}'><b>{_fmt_inr(balance_due)}</b></font>",
                style_right_bold,
            ),
        ],
    ]

    totals_table = Table(
        totals_data,
        colWidths=[page_width * 0.23, page_width * 0.19],
    )
    totals_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.6, border_gray),
        ('LINEABOVE', (0, 2), (-1, 2), 0.5, border_gray),
        ('BACKGROUND', (0, 5), (-1, 5), charcoal),
        ('BACKGROUND', (0, 6), (-1, 7), light_bg),
        ('LINEABOVE', (0, 7), (-1, 7), 0.5, border_gray),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))

    bottom_split = Table(
        [[left_notes, totals_table]],
        colWidths=[page_width * 0.56, page_width * 0.44],
    )
    bottom_split.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(bottom_split)

    # ==================== 6. PAYMENT RECEIPT LOG (IF ANY) ====================
    payments = list(sale.payments.all())
    if payments:
        elements.append(Spacer(1, 14))
        elements.append(Paragraph("PAYMENT RECEIPT HISTORY", style_section))
        elements.append(Spacer(1, 4))

        pay_rows = [[
            Paragraph("<b>Receipt Date</b>", style_bold),
            Paragraph("<b>Payment Mode</b>", style_bold),
            Paragraph("<b>Reference / UTR</b>", style_bold),
            Paragraph("<b>Amount Received</b>", style_right_bold),
        ]]
        for p in payments:
            p_dt = timezone.localtime(p.payment_date).strftime('%d %b %Y, %I:%M %p')
            pay_rows.append([
                Paragraph(p_dt, style_normal),
                Paragraph(p.get_payment_method_display(), style_normal),
                Paragraph(p.transaction_reference or '-', style_normal),
                Paragraph(f"<b>{_fmt_inr(p.amount_paid)}</b>", style_right),
            ])

        pay_table = Table(
            pay_rows,
            colWidths=[page_width * 0.28, page_width * 0.22, page_width * 0.28, page_width * 0.22],
        )
        pay_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), light_bg),
            ('GRID', (0, 0), (-1, -1), 0.5, border_gray),
            ('LEFTPADDING', (0, 0), (-1, -1), 7),
            ('RIGHTPADDING', (0, 0), (-1, -1), 7),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        elements.append(pay_table)

    # ==================== 7. SIGNATORY FOOTER ====================
    elements.append(Spacer(1, 24))
    sign_table = Table(
        [[
            Paragraph("<font size='8' color='#5F6368'>Customer Signature</font>", style_normal),
            Paragraph(
                f"<font size='8' color='#5F6368'>For <b>{settings.SHOWROOM_NAME}</b><br/><br/>Authorized Signatory</font>",
                style_right,
            ),
        ]],
        colWidths=[page_width * 0.5, page_width * 0.5],
    )
    sign_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(sign_table)

    doc.build(elements)
    buffer.seek(0)
    return buffer