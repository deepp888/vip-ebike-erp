# VIP E-BIKE — Showroom Management System (Enterprise ERP)

**VIP E-BIKE ERP** is a production-grade Electric Vehicle Dealership & Showroom Management System built with **Python, Django, MySQL, Chart.js, and ReportLab**. Designed with a clean, responsive Apple-inspired Bento interface, it streamlines vehicle inventory, customer CRM, GST billing, PDF tax invoicing, workshop service tracking, and executive business intelligence.

---

## Key Features

- **Role-Based Access Control (RBAC):** Four distinct staff roles (**Admin, Manager, Sales Executive, Service Staff**) with strict backend route protection, profile management, and password hashing.
- **Executive Live Dashboard:** Real-time KPI cards (Revenue, Sales, Fleet Stock, Customers, Pending Services, Low Stock Alerts), interactive Chart.js revenue & payment analytics, top-selling E-Bike rankings, and recent activity feeds.
- **E-Bike Inventory Management:** Complete technical specification catalog (Battery, Range, Motor, Top Speed, Color), unique chassis number enforcement, product image uploads, multi-filter search, archive/restore, and an immutable stock movement audit ledger.
- **Customer CRM:** Buyer directory with duplicate phone protection, city filters, and 360-degree customer profiles displaying complete purchase and service histories.
- **Sales & GST Billing:** Live invoice calculator (Subtotal, Showroom Discount, CGST/SGST split), atomic database transactions (`select_for_update`) for automatic stock deduction, overselling prevention, unique invoice numbering (`VIP-YYYYMMDD-XXXX`), and partial/due payment tracking.
- **Commercial PDF Invoices:** Automated A4 GST tax invoices generated via **ReportLab** featuring the VIP E-BIKE company letterhead, chassis numbers, tax breakdown, and payment receipt history.
- **Service & Maintenance Workshop:** Job card booking, auto-filled chassis lookup, labor + parts charge estimator, technician assignment, 4-stage workflow (`Requested -> In Progress -> Completed -> Delivered`), and next-service reminders.
- **Reports & Analytics:** 9 date-filterable reports (Daily, Weekly, Monthly, Yearly Sales, Revenue & Margin, Inventory Valuation, Customer, Service, and Most Sold E-Bikes) with Chart.js visualizations and one-click **CSV & PDF exports**.

---

## Technology Stack

- **Backend:** Python 3.11+, Django 5.1, Django ORM, Django Auth
- **Database:** MySQL 8.0+ (`PyMySQL`)
- **Frontend:** HTML5, Custom CSS3 Design System, Vanilla JavaScript, Chart.js 4, Font Awesome 6
- **PDF Engine:** ReportLab 4.2
- **Static Serving:** WhiteNoise

---

## Installation & Local Setup

### 1. Clone the Repository
```bash
git clone [https://github.com/your-username/vip-ebike-erp.git](https://github.com/your-username/vip-ebike-erp.git)
cd vip-ebike-erp