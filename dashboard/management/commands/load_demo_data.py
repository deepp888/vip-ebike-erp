from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from customers.models import Customer
from inventory.models import Brand, EBike, InventoryTransaction
from sales.models import Invoice, Payment, Sale, SaleItem
from service.models import ServiceRequest

DEMO_MARKER = '[DEMO]'


class Command(BaseCommand):
    help = 'Loads realistic demo data for VIP E-BIKE ERP without mixing with actual business records.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Remove all previously loaded demo records cleanly.',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Allow loading demo data even if live showroom records exist.',
        )

    def handle(self, *args, **options):
        if options['clear']:
            self._clear_demo_data()
            return

        has_live_customers = Customer.objects.exclude(address__startswith=DEMO_MARKER).exists()
        has_live_bikes = EBike.objects.exclude(chassis_number__startswith='DEMO-').exists()
        has_live_sales = Sale.objects.exclude(notes__startswith=DEMO_MARKER).exists()

        if (has_live_customers or has_live_bikes or has_live_sales) and not options['force']:
            raise CommandError(
                "Actual showroom business records already exist in the database! "
                "To avoid mixing fake demo data with live records, aborting. "
                "Use '--force' only if you intentionally want to seed demo data alongside live records."
            )

        if EBike.objects.filter(chassis_number__startswith='DEMO-').exists():
            self.stdout.write(self.style.WARNING("Demo data is already loaded. Run with '--clear' first to reset."))
            return

        with transaction.atomic():
            staff = self._create_demo_staff()
            brands = self._create_demo_brands()
            bikes = self._create_demo_ebikes(brands, staff['admin'])
            customers = self._create_demo_customers()
            self._create_demo_sales(customers, bikes, staff)
            self._create_demo_services(customers, bikes, staff)

        self.stdout.write(self.style.SUCCESS("VIP E-BIKE demo dataset loaded successfully!"))
        self.stdout.write("Demo Login Accounts (Password for all: Demo@1234):")
        self.stdout.write("  - Admin:           demo_admin")
        self.stdout.write("  - Manager:         demo_manager")
        self.stdout.write("  - Sales Executive: demo_sales")
        self.stdout.write("  - Service Staff:   demo_service")

    def _clear_demo_data(self):
        with transaction.atomic():
            srv_del, _ = ServiceRequest.objects.filter(problem_description__startswith=DEMO_MARKER).delete()
            demo_sales = Sale.objects.filter(notes__startswith=DEMO_MARKER)
            sales_count = demo_sales.count()
            demo_sales.delete()
            demo_bikes = EBike.objects.filter(chassis_number__startswith='DEMO-')
            bikes_count = demo_bikes.count()
            demo_bikes.delete()
            Brand.objects.filter(description__startswith=DEMO_MARKER).delete()
            cust_del, _ = Customer.objects.filter(address__startswith=DEMO_MARKER).delete()
            user_del, _ = User.objects.filter(username__startswith='demo_').delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Cleared demo records: {sales_count} sales, {srv_del} services, "
                f"{bikes_count} E-Bikes, {cust_del} customers, {user_del} demo staff."
            )
        )

    def _create_demo_staff(self):
        staff_specs = [
            ('demo_admin', 'Vikram', 'Mehta', 'admin@vipebike.com', '+91 98250 11001', User.Role.ADMIN, True),
            ('demo_manager', 'Neha', 'Desai', 'manager@vipebike.com', '+91 98250 11002', User.Role.MANAGER, False),
            ('demo_sales', 'Rohan', 'Patel', 'sales@vipebike.com', '+91 98250 11003', User.Role.SALES, False),
            ('demo_service', 'Karan', 'Solanki', 'service@vipebike.com', '+91 98250 11004', User.Role.SERVICE, False),
        ]
        created = {}
        for uname, fname, lname, email, phone, role, is_staff in staff_specs:
            user, was_created = User.objects.get_or_create(
                username=uname,
                defaults={
                    'first_name': fname,
                    'last_name': lname,
                    'email': email,
                    'phone': phone,
                    'role': role,
                    'is_staff': is_staff,
                },
            )
            if was_created:
                user.set_password('Demo@1234')
                user.save()
            created[role.lower()] = user
        return created

    def _create_demo_brands(self):
        brand_names = [
            ('VIP Electric', f'{DEMO_MARKER} Flagship urban & performance electric scooters'),
            ('Ather Energy', f'{DEMO_MARKER} Smart performance electric two-wheelers'),
            ('TVS iQube', f'{DEMO_MARKER} Family & commuter electric mobility'),
            ('Bajaj Chetak', f'{DEMO_MARKER} Classic metal-body electric scooters'),
            ('Revolt Motors', f'{DEMO_MARKER} AI-enabled electric motorcycles'),
        ]
        brands = {}
        for name, desc in brand_names:
            brand, _ = Brand.objects.get_or_create(
                name=name,
                defaults={'description': desc, 'is_active': True},
            )
            brands[name] = brand
        return brands

    def _create_demo_ebikes(self, brands, admin_user):
        catalog = [
            ('VIP Electric', 'VIP Falcon Pro', 'VIP-FP-26', 'DEMO-VIP-001', '3.5 kWh Li-Ion', 140, '3000W BLDC Hub', 85, 'Electric Orange', '88000.00', '114999.00', 8),
            ('VIP Electric', 'VIP Urban Lite', 'VIP-UL-26', 'DEMO-VIP-002', '2.4 kWh LFP', 105, '1800W BLDC', 62, 'Titanium Grey', '62000.00', '82999.00', 2),
            ('Ather Energy', 'Ather 450X Gen 3', 'ATH-450X', 'DEMO-ATH-003', '3.7 kWh Li-Ion', 150, '6400W PMSM', 90, 'Stealth Black', '118000.00', '146999.00', 5),
            ('TVS iQube', 'iQube ST 3.4', 'TVS-IQ34', 'DEMO-TVS-004', '3.4 kWh Li-Ion', 135, '4400W Hub Motor', 78, 'Pearl White', '104000.00', '132500.00', 6),
            ('Bajaj Chetak', 'Chetak 3201 Special', 'BAJ-CH32', 'DEMO-BAJ-005', '3.2 kWh Li-Ion', 127, '4200W IP67 Motor', 73, 'Brooklyn Black', '99000.00', '126999.00', 3),
            ('Revolt Motors', 'RV400 BRZ', 'REV-400B', 'DEMO-REV-006', '3.24 kWh Li-Ion', 150, '3000W Mid-Drive', 85, 'Rebel Red', '112000.00', '139999.00', 1),
        ]
        bikes = []
        for b_name, m_name, m_num, chassis, bat, rng, motor, spd, color, p_price, s_price, stock in catalog:
            bike = EBike.objects.create(
                brand=brands[b_name],
                model_name=m_name,
                model_number=m_num,
                chassis_number=chassis,
                battery_capacity=bat,
                range_km=rng,
                motor_power=motor,
                max_speed=spd,
                color=color,
                purchase_price=Decimal(p_price),
                selling_price=Decimal(s_price),
                stock_quantity=stock,
                description=f"{DEMO_MARKER} Includes fast home charger, 3-year battery warranty & smart app connectivity.",
            )
            InventoryTransaction.objects.create(
                ebike=bike,
                transaction_type=InventoryTransaction.TransactionType.STOCK_IN,
                quantity_change=stock,
                previous_stock=0,
                new_stock=stock,
                note=f"{DEMO_MARKER} Initial showroom floor stock",
                performed_by=admin_user,
            )
            bikes.append(bike)
        return bikes

    def _create_demo_customers(self):
        customer_rows = [
            ('Aarav Patel', '9825100001', 'aarav.patel@example.com', f'{DEMO_MARKER} 14 Shivalik Enclave, SG Highway', 'Ahmedabad'),
            ('Priya Shah', '9825100002', 'priya.shah@example.com', f'{DEMO_MARKER} 22 Radhanpur Road, Near Nagalpur', 'Mehsana'),
            ('Devansh Joshi', '9825100003', 'devansh.j@example.com', f'{DEMO_MARKER} 8 Green City Society, Sector 21', 'Gandhinagar'),
            ('Ananya Trivedi', '9825100004', 'ananya.t@example.com', f'{DEMO_MARKER} 45 Alkapuri Society, RC Dutt Road', 'Vadodara'),
            ('Meet Prajapati', '9825100005', 'meet.p@example.com', f'{DEMO_MARKER} 102 Gokul Residency, Modhera Road', 'Mehsana'),
            ('Kavya Nair', '9825100006', 'kavya.nair@example.com', f'{DEMO_MARKER} 7B Vesu Main Road', 'Surat'),
        ]
        customers = []
        for name, phone, email, addr, city in customer_rows:
            cust = Customer.objects.create(
                full_name=name,
                phone_number=phone,
                email=email,
                address=addr,
                city=city,
            )
            customers.append(cust)
        return customers

    def _create_demo_sales(self, customers, bikes, staff):
        now = timezone.now()
        order_specs = [
            (customers[0], bikes[0], 1, Decimal('2000.00'), Sale.PaymentMethod.UPI, Sale.PaymentStatus.PAID, 125),
            (customers[1], bikes[2], 1, Decimal('3000.00'), Sale.PaymentMethod.BANK_TRANSFER, Sale.PaymentStatus.PAID, 95),
            (customers[2], bikes[3], 1, Decimal('1500.00'), Sale.PaymentMethod.CARD, Sale.PaymentStatus.PAID, 65),
            (customers[3], bikes[1], 1, Decimal('1000.00'), Sale.PaymentMethod.CASH, Sale.PaymentStatus.PAID, 38),
            (customers[4], bikes[0], 1, Decimal('2500.00'), Sale.PaymentMethod.UPI, Sale.PaymentStatus.PARTIAL, 14),
            (customers[5], bikes[4], 1, Decimal('0.00'), Sale.PaymentMethod.BANK_TRANSFER, Sale.PaymentStatus.PAID, 3),
        ]

        gst_rate = Decimal('5.00')
        for idx, (cust, bike, qty, discount, method, status, days_ago) in enumerate(order_specs, start=1):
            sale_dt = now - timedelta(days=days_ago)
            subtotal = (bike.selling_price * qty).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            taxable = subtotal - discount
            gst_amt = (taxable * gst_rate / Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            final_amt = (taxable + gst_amt).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

            sale = Sale.objects.create(
                customer=cust,
                sold_by=staff['sales'],
                sale_date=sale_dt,
                subtotal=subtotal,
                discount=discount,
                gst_rate=gst_rate,
                gst_amount=gst_amt,
                final_amount=final_amt,
                payment_method=method,
                payment_status=status,
                notes=f"{DEMO_MARKER} Showroom delivery with helmet & fast charger kit.",
            )

            SaleItem.objects.create(
                sale=sale,
                ebike=bike,
                quantity=qty,
                unit_price=bike.selling_price,
                total_price=subtotal,
            )

            inv_num = f"VIP-{sale_dt.strftime('%Y%m%d')}-{9000 + idx}"
            Invoice.objects.create(sale=sale, invoice_number=inv_num)

            if status == Sale.PaymentStatus.PAID:
                paid_amt = final_amt
            elif status == Sale.PaymentStatus.PARTIAL:
                paid_amt = (final_amt * Decimal('0.60')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            else:
                paid_amt = Decimal('0.00')

            if paid_amt > Decimal('0.00'):
                Payment.objects.create(
                    sale=sale,
                    amount_paid=paid_amt,
                    payment_method=method,
                    transaction_reference=f"UTR-DEMO-{10000 + idx}",
                    payment_date=sale_dt,
                    received_by=staff['sales'],
                )

    def _create_demo_services(self, customers, bikes, staff):
        today = timezone.localdate()
        service_rows = [
            (
                customers[0],
                bikes[0],
                today - timedelta(days=20),
                today + timedelta(days=70),
                f"{DEMO_MARKER} First periodic 1,000 km inspection, brake pad alignment & firmware update.",
                Decimal('450.00'),
                ServiceRequest.Status.DELIVERED,
            ),
            (
                customers[1],
                bikes[2],
                today - timedelta(days=5),
                today + timedelta(days=85),
                f"{DEMO_MARKER} Rear disc brake bleeding and belt tension calibration.",
                Decimal('850.00'),
                ServiceRequest.Status.COMPLETED,
            ),
            (
                customers[2],
                bikes[3],
                today - timedelta(days=1),
                today + timedelta(days=90),
                f"{DEMO_MARKER} Charging port diagnostic check and front suspension lubrication.",
                Decimal('600.00'),
                ServiceRequest.Status.IN_PROGRESS,
            ),
            (
                customers[4],
                bikes[0],
                today,
                today + timedelta(days=90),
                f"{DEMO_MARKER} General 3,000 km scheduled service and battery health report.",
                Decimal('500.00'),
                ServiceRequest.Status.REQUESTED,
            ),
        ]

        for cust, bike, s_date, next_date, desc, charges, status in service_rows:
            ServiceRequest.objects.create(
                customer=cust,
                ebike=bike,
                chassis_number=bike.chassis_number,
                service_date=s_date,
                next_service_date=next_date,
                problem_description=desc,
                service_charges=charges,
                assigned_technician=staff['service'],
                status=status,
            )