import io
import os
import sqlite3
import tempfile
import time
import unittest

# Use an isolated temporary database for tests so real_estate.db stays clean
TEST_DB_FD, TEST_DB_PATH = tempfile.mkstemp(prefix='test_realestate_', suffix='.db')
os.close(TEST_DB_FD)
os.environ['DATABASE_PATH'] = TEST_DB_PATH

from app import app, UPLOAD_FOLDER
from database import init_db, reset_db_clean, seed_sample_properties_only, get_db


class RealEstateAppTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        if os.path.exists(TEST_DB_PATH):
            try:
                os.remove(TEST_DB_PATH)
            except OSError:
                pass

    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()
        reset_db_clean()
        seed_sample_properties_only()

    def login_as(self, username, password):
        return self.client.post('/login', data={
            'username': username,
            'password': password
        }, follow_redirects=True)

    # 1. Public portal & Health check (Hosting readiness)
    def test_public_portal_and_health(self):
        res_health = self.client.get('/health')
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.get_json()['status'], 'ok')

        res_home = self.client.get('/')
        self.assertEqual(res_home.status_code, 200)
        self.assertIn(b"RealEstate Pro", res_home.data)
        self.assertIn(b"PROP-101", res_home.data)
        self.assertIn(b"PUBLIC_PROPS_MAP", res_home.data)
        self.assertNotIn(b'onclick="openPublicDetail({', res_home.data)

        res_inq = self.client.post('/inquiry', data={
            'client_name': 'Mijozbek',
            'phone': '+998 90 111-22-33',
            'property_type': 'Kvartira',
            'message': '3 xonali kerak'
        }, follow_redirects=True)
        self.assertEqual(res_inq.status_code, 200)
        self.assertIn(b"Arizangiz muvaffaqiyatli qabul qilindi", res_inq.data)

        # Admin sees the inquiry and converts it to a client
        self.login_as('admin', 'admin123')
        res_inqs = self.client.get('/inquiries')
        self.assertIn(b"Mijozbek", res_inqs.data)
        conn = get_db()
        inq_id = conn.execute("SELECT id FROM inquiries ORDER BY id DESC LIMIT 1").fetchone()['id']
        conn.close()
        res_conv = self.client.post(f'/inquiries/{inq_id}/to-client', follow_redirects=True)
        self.assertIn(b"mijozlar bazasiga", res_conv.data)

    # 2. Requirement 9.1: Registration, Login Security & RBAC
    def test_auth_registration_and_rbac_security(self):
        # Unauthenticated CRM access must redirect to login
        res_unauth = self.client.get('/dashboard')
        self.assertEqual(res_unauth.status_code, 302)
        self.assertIn('/login', res_unauth.headers['Location'])

        # Wrong password must be rejected
        res_bad = self.client.post('/login', data={'username': 'admin', 'password': 'wrongpassword'})
        self.assertEqual(res_bad.status_code, 401)

        # Register new agent
        uname = f"agent_{int(time.time() * 1000) % 100000}"
        res_reg = self.client.post('/register', data={
            'username': uname,
            'full_name': 'Yangi Rieltor',
            'password': 'secret123',
            'confirm_password': 'secret123',
            'role': 'agent',
            'phone': '+998 90 555-44-33',
            'email': 'agent@test.uz'
        }, follow_redirects=True)
        self.assertEqual(res_reg.status_code, 200)
        self.assertIn(b"Rieltor Shaxsiy Kabineti", res_reg.data)

        # Registered agent CANNOT access admin/manager routes or escalate via switch-role
        res_analytics = self.client.get('/analytics', follow_redirects=True)
        self.assertIn(b"yetarli huquq", res_analytics.data)
        res_schema = self.client.get('/database-schema', follow_redirects=True)
        self.assertIn(b"yetarli huquq", res_schema.data)
        res_esc = self.client.get('/switch-role/admin', follow_redirects=True)
        self.assertIn(b"ruxsat yo", res_esc.data)

        # Admin logs in and blocks the new user
        self.client.get('/logout')
        res_admin = self.login_as('admin', 'admin123')
        self.assertEqual(res_admin.status_code, 200)
        self.assertIn(b"Administrator Rejimi", res_admin.data)

        res_users = self.client.get('/users')
        self.assertEqual(res_users.status_code, 200)
        self.assertIn(uname.encode('utf-8'), res_users.data)

        conn = get_db()
        uid = conn.execute("SELECT id FROM users WHERE username = ?", (uname,)).fetchone()['id']
        conn.close()

        self.client.post(f'/users/{uid}/toggle', follow_redirects=True)
        self.client.get('/logout')
        res_blocked = self.client.post('/login', data={'username': uname, 'password': 'secret123'})
        self.assertEqual(res_blocked.status_code, 403)

    # 3. Requirement 9.2: Property CRUD + File Photo Upload
    def test_property_crud_and_photo_upload(self):
        self.login_as('admin', 'admin123')

        fake_png = (io.BytesIO(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'), 'test_house.png')
        cadastre = f"10:09:00:00:00:{int(time.time() * 1000) % 100000}"

        res_add = self.client.post('/properties/add', data={
            'title': 'Foto Yuklangan Kvartira',
            'type_id': '1',
            'address': 'Mustaqillik ko‘chasi, 7',
            'district': 'Mirzo Ulug‘bek',
            'rooms': '3',
            'area_sqm': '90',
            'floor': '4',
            'total_floors': '9',
            'price_usd': '85000',
            'cadastre_number': cadastre,
            'description': 'Rasm biriktirilgan obyekt',
            'image_files': [fake_png]
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(res_add.status_code, 200)
        self.assertIn(b"Foto Yuklangan Kvartira", res_add.data)

        conn = get_db()
        prop = conn.execute("SELECT id, image_url FROM properties WHERE cadastre_number = ?", (cadastre,)).fetchone()
        imgs = conn.execute("SELECT image_url FROM property_images WHERE property_id = ?", (prop['id'],)).fetchall()
        conn.close()

        self.assertTrue(prop['image_url'].startswith('/static/uploads/properties/'))
        self.assertEqual(len(imgs), 1)
        saved_file = os.path.join(UPLOAD_FOLDER, os.path.basename(prop['image_url']))
        self.assertTrue(os.path.exists(saved_file))

        # Edit property
        res_edit = self.client.post(f"/properties/edit/{prop['id']}", data={
            'title': 'Yangilangan Kvartira',
            'type_id': '1',
            'address': 'Mustaqillik ko‘chasi, 7A',
            'district': 'Mirzo Ulug‘bek',
            'status': 'available',
            'rooms': '3',
            'area_sqm': '92',
            'floor': '4',
            'total_floors': '9',
            'price_usd': '88000',
            'cadastre_number': cadastre,
            'description': 'Yangilandi'
        }, follow_redirects=True)
        self.assertIn(b"Yangilangan Kvartira", res_edit.data)

        # Delete property and ensure uploaded file is cleaned up
        res_del = self.client.post(f"/properties/delete/{prop['id']}", follow_redirects=True)
        self.assertIn(b"muvaffaqiyatli", res_del.data)
        self.assertFalse(os.path.exists(saved_file))

    # 4. Requirement 9.3: Multi-parameter Filtering & Search
    def test_multiparameter_filtering(self):
        # Public filter with rooms, district, min/max price
        res_pub = self.client.get('/?district=Yunusobod&rooms=2&min_price=40000&max_price=80000')
        self.assertEqual(res_pub.status_code, 200)
        self.assertIn(b"PROP-102", res_pub.data)
        self.assertNotIn(b"PROP-104", res_pub.data)

        # Malformed numeric params shouldn't crash
        res_bad_param = self.client.get('/?min_price=abc&max_price=xyz')
        self.assertEqual(res_bad_param.status_code, 200)

        # CRM multi-parameter filter (area + rooms + sort)
        self.login_as('admin', 'admin123')
        res_crm = self.client.get('/properties?rooms=4%2B&min_area=120&sort=price_desc')
        self.assertEqual(res_crm.status_code, 200)
        self.assertIn(b"PROP-104", res_crm.data)
        self.assertNotIn(b"PROP-106", res_crm.data)

    # 5. Requirements 9.4, 9.5, 9.6: Contracts, Automatic Status, Payments & Printing
    def test_contracts_auto_status_payments_and_printing(self):
        self.login_as('admin', 'admin123')

        # Add client
        self.client.post('/clients/add', data={
            'full_name': 'Xaridor Test',
            'phone': '+998 90 123-45-67',
            'passport_serial': 'AA 1122334',
            'pinfl': '30101901122334',
            'client_type': 'buyer'
        }, follow_redirects=True)

        conn = get_db()
        prop = conn.execute("SELECT id, price_usd FROM properties WHERE code = 'PROP-104'").fetchone()
        client_row = conn.execute("SELECT id FROM clients LIMIT 1").fetchone()
        agent_row = conn.execute("SELECT id FROM agents LIMIT 1").fetchone()
        conn.close()

        # Create installment contract -> property MUST become 'reserved'
        res_c = self.client.post('/contracts/add', data={
            'property_id': prop['id'],
            'client_id': client_row['id'],
            'agent_id': agent_row['id'],
            'contract_date': '2026-03-01',
            'total_amount': '220000',
            'payment_type': 'installment',
            'initial_payment': '100000',
            'notes': 'Bo‘lib to‘lash'
        }, follow_redirects=True)
        self.assertEqual(res_c.status_code, 200)

        conn = get_db()
        p_after = conn.execute("SELECT status FROM properties WHERE id = ?", (prop['id'],)).fetchone()
        c_row = conn.execute("SELECT id, remaining_amount, status FROM contracts ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()
        self.assertEqual(p_after['status'], 'reserved')
        self.assertEqual(c_row['remaining_amount'], 120000.0)
        self.assertEqual(c_row['status'], 'active')

        # Attempting to sell same reserved property again MUST fail
        res_dup = self.client.post('/contracts/add', data={
            'property_id': prop['id'],
            'client_id': client_row['id'],
            'agent_id': agent_row['id'],
            'contract_date': '2026-03-02',
            'total_amount': '220000',
            'payment_type': 'full',
            'initial_payment': '220000'
        }, follow_redirects=True)
        self.assertIn(b"allaqachon sotilgan yoki band", res_dup.data)

        # Overpayment MUST be rejected
        res_over = self.client.post('/payments/add', data={
            'contract_id': c_row['id'],
            'amount': '150000',
            'payment_method': 'bank',
            'payment_date': '2026-03-05'
        }, follow_redirects=True)
        self.assertIn(b"oshib ketmasligi", res_over.data)

        # Final exact payment -> remaining becomes 0, contract 'completed', property 'sold'
        res_pay = self.client.post('/payments/add', data={
            'contract_id': c_row['id'],
            'amount': '120000',
            'payment_method': 'cash',
            'payment_date': '2026-03-10',
            'notes': 'Yakuniy to‘lov'
        }, follow_redirects=True)
        self.assertIn(b"muvaffaqiyatli qabul qilindi", res_pay.data)

        conn = get_db()
        p_final = conn.execute("SELECT status FROM properties WHERE id = ?", (prop['id'],)).fetchone()
        c_final = conn.execute("SELECT remaining_amount, status FROM contracts WHERE id = ?", (c_row['id'],)).fetchone()
        py_row = conn.execute("SELECT id FROM payments ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()

        self.assertEqual(c_final['remaining_amount'], 0.0)
        self.assertEqual(c_final['status'], 'completed')
        self.assertEqual(p_final['status'], 'sold')

        # Print Contract & Print Receipt views
        res_print_c = self.client.get(f"/contracts/{c_row['id']}/print")
        self.assertEqual(res_print_c.status_code, 200)
        self.assertIn(b"OLDI-SOTDI SHARTNOMASI", res_print_c.data)
        self.assertIn(b"size: A4", res_print_c.data)

        res_print_p = self.client.get(f"/payments/{py_row['id']}/receipt")
        self.assertEqual(res_print_p.status_code, 200)
        self.assertIn(b"TO\xe2\x80\x98LOV KVITANSIYASI", res_print_p.data)

    # 6. Requirement 9.7: ACID Transactions & Referential/Cascade Integrity
    def test_acid_and_foreign_key_cascade_integrity(self):
        self.login_as('admin', 'admin123')
        self.client.post('/clients/add', data={
            'full_name': 'ACID Mijoz',
            'phone': '+998 90 000-00-01',
            'client_type': 'buyer'
        })

        conn = get_db()
        prop_id = conn.execute("SELECT id FROM properties WHERE code = 'PROP-101'").fetchone()['id']
        client_id = conn.execute("SELECT id FROM clients LIMIT 1").fetchone()['id']
        agent_id = conn.execute("SELECT id FROM agents LIMIT 1").fetchone()['id']
        conn.close()

        # Full payment contract
        self.client.post('/contracts/add', data={
            'property_id': prop_id,
            'client_id': client_id,
            'agent_id': agent_id,
            'contract_date': '2026-03-15',
            'total_amount': '78000',
            'payment_type': 'full',
            'initial_payment': '78000'
        })

        # ON DELETE RESTRICT: deleting property or client with contract must be prevented
        res_del_prop = self.client.post(f'/properties/delete/{prop_id}', follow_redirects=True)
        self.assertIn(b"Referential Integrity", res_del_prop.data)
        res_del_client = self.client.post(f'/clients/delete/{client_id}', follow_redirects=True)
        self.assertIn(b"Referential Integrity", res_del_client.data)

        # ON DELETE CASCADE: deleting a property without contract removes its property_images
        conn = get_db()
        prop2_id = conn.execute("SELECT id FROM properties WHERE code = 'PROP-102'").fetchone()['id']
        conn.execute("INSERT INTO property_images (property_id, image_url, is_primary) VALUES (?, '/static/x.png', 1)", (prop2_id,))
        conn.commit()
        conn.execute("DELETE FROM properties WHERE id = ?", (prop2_id,))
        conn.commit()
        rem_imgs = conn.execute("SELECT COUNT(*) FROM property_images WHERE property_id = ?", (prop2_id,)).fetchone()[0]
        conn.close()
        self.assertEqual(rem_imgs, 0)

    # 7. Requirement 9.8: Responsive CSS & Cross-browser compatibility checks
    def test_responsive_and_cross_browser_assets(self):
        with open('static/css/custom.css', 'r', encoding='utf-8') as f:
            css = f.read()
        self.assertIn('@media (max-width: 991.98px)', css)
        self.assertIn('-webkit-backdrop-filter', css)
        self.assertIn('overflow-y: auto;', css)

        self.login_as('admin', 'admin123')
        res_dash = self.client.get('/dashboard')
        self.assertIn(b'name="viewport"', res_dash.data)
        self.assertIn(b'id="sidebarToggle"', res_dash.data)

        # WSGI entry point import check
        import wsgi
        self.assertIsNotNone(wsgi.application)


if __name__ == '__main__':
    unittest.main()
