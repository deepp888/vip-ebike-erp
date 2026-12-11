from decimal import Decimal
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import User
from customers.models import Customer
from inventory.models import Brand, EBike, InventoryTransaction
from sales.models import Invoice, Sale
from service.models import ServiceRequest


class VIPEBikeERPTestSuite(TestCase):
    def setUp(self):
        self.client = Client()

        self.admin = User.objects.create_user(username='t_admin', password='Password123', role=User.Role.ADMIN, is_staff=True)
        self.manager = User.objects.create_user(username='t_manager', password='Password123', role=User.Role.MANAGER)
        self.sales_user = User.objects.create_user(username='t_sales', password='Password123', role=User.Role.SALES)
        self.service_user = User.objects.create_user(username='t_service', password='Password123', role=User.Role.SERVICE)

        self.brand = Brand.objects.create(name='VIP Test Brand', is_active=True)
        self.ebike = EBike.objects.create(
            brand=self.brand,
            model_name='Falcon X',
            model_number='FX-01',
            chassis_number='CHASSIS-TEST-101',
            battery_capacity='3.5 kWh',
            range_km=140,
            motor_power='3000W',
            max_speed=85,
            color='Orange',
            purchase_price=Decimal('80000.00'),
            selling_price=Decimal('100000.00'),
            stock_quantity=5,
        )

        self.customer = Customer.objects.create(
            full_name='Test Buyer',
            phone_number='9876543210',
            email='buyer@test.com',
            address='123 EV Street',
            city='Ahmedabad',
        )

    def test_role_based_access_control(self):
        self.client.login(username='t_service', password='Password123')
        resp_reports = self.client.get(reverse('reports:index'))
        self.assertEqual(resp_reports.status_code, 403)

        resp_staff = self.client.get(reverse('accounts:staff_list'))
        self.assertEqual(resp_staff.status_code, 403)

        resp_service = self.client.get(reverse('service:list'))
        self.assertEqual(resp_service.status_code, 200)

    def test_duplicate_chassis_prevented(self):
        self.client.login(username='t_admin', password='Password123')
        response = self.client.post(reverse('inventory:create'), {
            'brand': self.brand.id,
            'model_name': 'Falcon Duplicate',
            'model_number': 'FX-02',
            'chassis_number': 'chassis-test-101',
            'battery_capacity': '3.0 kWh',
            'range_km': 120,
            'motor_power': '2500W',
            'max_speed': 75,
            'color': 'Black',
            'purchase_price': '75000.00',
            'selling_price': '95000.00',
            'stock_quantity': 3,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(EBike.objects.count(), 1)

    def test_sale_creation_deducts_stock_and_generates_pdf(self):
        self.client.login(username='t_sales', password='Password123')

        bad_resp = self.client.post(reverse('sales:create'), {
            'customer': self.customer.id,
            'ebike': self.ebike.id,
            'quantity': 10,
            'discount': '0.00',
            'gst_rate': '5.00',
            'payment_method': Sale.PaymentMethod.UPI,
            'payment_status': Sale.PaymentStatus.PAID,
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.ebike.refresh_from_db()
        self.assertEqual(self.ebike.stock_quantity, 5)

        ok_resp = self.client.post(reverse('sales:create'), {
            'customer': self.customer.id,
            'ebike': self.ebike.id,
            'quantity': 2,
            'discount': '5000.00',
            'gst_rate': '5.00',
            'payment_method': Sale.PaymentMethod.UPI,
            'payment_status': Sale.PaymentStatus.PAID,
            'transaction_reference': 'UPI-998877',
        })
        self.assertEqual(ok_resp.status_code, 302)

        self.ebike.refresh_from_db()
        self.assertEqual(self.ebike.stock_quantity, 3)

        sale = Sale.objects.first()
        self.assertEqual(sale.final_amount, Decimal('204750.00'))
        self.assertTrue(Invoice.objects.filter(sale=sale).exists())
        self.assertTrue(InventoryTransaction.objects.filter(ebike=self.ebike, quantity_change=-2).exists())

        pdf_resp = self.client.get(reverse('sales:invoice_pdf', args=[sale.pk]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_resp.content.startswith(b'%PDF'))

    def test_service_workflow_and_reports_exports(self):
        self.client.login(username='t_admin', password='Password123')

        srv_resp = self.client.post(reverse('service:create'), {
            'customer': self.customer.id,
            'ebike': self.ebike.id,
            'chassis_number': self.ebike.chassis_number,
            'service_date': '2026-12-11',
            'assigned_technician': self.service_user.id,
            'status': ServiceRequest.Status.REQUESTED,
            'service_charges': '750.00',
            'problem_description': 'Routine brake and battery check.',
        })
        self.assertEqual(srv_resp.status_code, 302)
        self.assertEqual(ServiceRequest.objects.count(), 1)

        csv_resp = self.client.get(reverse('reports:export_csv') + '?type=inventory')
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('text/csv', csv_resp['Content-Type'])

        pdf_resp = self.client.get(reverse('reports:export_pdf') + '?type=inventory')
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_resp.content.startswith(b'%PDF'))