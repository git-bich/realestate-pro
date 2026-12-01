import sqlite3
import os
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get('DATABASE_PATH', os.path.join(BASE_DIR, 'real_estate.db'))


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    conn = get_db()
    cursor = conn.cursor()

    # 1. Users table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin', 'manager', 'agent')),
        email TEXT,
        phone TEXT,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Safe migration if existing users table lacks is_active
    cols = [r['name'] for r in cursor.execute("PRAGMA table_info(users)").fetchall()]
    if 'is_active' not in cols:
        cursor.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

    # 2. Property types table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS property_types (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        icon TEXT DEFAULT 'fa-building',
        description TEXT
    )
    """)

    # 3. Properties table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS properties (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        title TEXT NOT NULL,
        type_id INTEGER NOT NULL,
        address TEXT NOT NULL,
        city TEXT DEFAULT 'Toshkent',
        district TEXT NOT NULL,
        rooms INTEGER NOT NULL,
        area_sqm REAL NOT NULL,
        floor INTEGER,
        total_floors INTEGER,
        price_usd REAL NOT NULL,
        price_uzs REAL,
        status TEXT DEFAULT 'available' CHECK(status IN ('available', 'reserved', 'sold')),
        cadastre_number TEXT UNIQUE,
        description TEXT,
        image_url TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (type_id) REFERENCES property_types(id) ON DELETE RESTRICT
    )
    """)

    # 3b. Property Images table (Cascade delete when property is deleted)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS property_images (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        property_id INTEGER NOT NULL,
        image_url TEXT NOT NULL,
        is_primary INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
    )
    """)

    # 4. Clients table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        phone TEXT NOT NULL,
        email TEXT,
        passport_serial TEXT,
        pinfl TEXT,
        address TEXT,
        client_type TEXT DEFAULT 'buyer' CHECK(client_type IN ('buyer', 'seller', 'investor')),
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 5. Agents table (Cascade delete when user is deleted)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS agents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        commission_rate REAL DEFAULT 2.0,
        hire_date DATE,
        phone TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """)

    # 6. Contracts table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS contracts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        contract_number TEXT UNIQUE NOT NULL,
        property_id INTEGER NOT NULL,
        client_id INTEGER NOT NULL,
        agent_id INTEGER NOT NULL,
        contract_date DATE NOT NULL,
        total_amount REAL NOT NULL,
        currency TEXT DEFAULT 'USD',
        payment_type TEXT NOT NULL CHECK(payment_type IN ('full', 'installment', 'mortgage')),
        initial_payment REAL NOT NULL DEFAULT 0,
        remaining_amount REAL NOT NULL DEFAULT 0,
        status TEXT DEFAULT 'active' CHECK(status IN ('active', 'completed', 'cancelled')),
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE RESTRICT,
        FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE RESTRICT,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE RESTRICT
    )
    """)

    # 7. Payments table (Cascade delete if contract row is deleted)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        receipt_number TEXT UNIQUE NOT NULL,
        contract_id INTEGER NOT NULL,
        payment_date DATE NOT NULL,
        amount REAL NOT NULL,
        payment_method TEXT NOT NULL CHECK(payment_method IN ('cash', 'bank', 'card')),
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (contract_id) REFERENCES contracts(id) ON DELETE CASCADE
    )
    """)

    # 8. Inquiries / Client Requests from public website
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS inquiries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_name TEXT NOT NULL,
        phone TEXT NOT NULL,
        property_id INTEGER,
        message TEXT,
        status TEXT DEFAULT 'new' CHECK(status IN ('new', 'contacted', 'closed')),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE SET NULL
    )
    """)

    # 9. Audit logs table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT NOT NULL,
        entity_name TEXT NOT NULL,
        entity_id INTEGER,
        details TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Upgrade any legacy plaintext password_hash values to PBKDF2-SHA256
    existing_users = cursor.execute("SELECT id, password_hash FROM users").fetchall()
    for u in existing_users:
        pw = u['password_hash'] or ''
        if not (pw.startswith('scrypt:') or pw.startswith('pbkdf2:')):
            cursor.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(pw, method='pbkdf2:sha256'), u['id'])
            )

    conn.commit()
    conn.close()


def seed_default_roles():
    """Initializes clean system roles (hashed passwords, no fake personal names) and property types."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        users_data = [
            ('admin', generate_password_hash('admin123', method='pbkdf2:sha256'), 'Administrator', 'admin', 'admin@mulksavdo.uz', '+998 71 200-00-01', 1),
            ('manager', generate_password_hash('manager123', method='pbkdf2:sha256'), 'Savdo Menejeri', 'manager', 'manager@mulksavdo.uz', '+998 71 200-00-02', 1),
            ('agent', generate_password_hash('agent123', method='pbkdf2:sha256'), 'Rieltor', 'agent', 'rieltor@mulksavdo.uz', '+998 71 200-00-03', 1),
        ]
        cursor.executemany("""
        INSERT INTO users (username, password_hash, full_name, role, email, phone, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, users_data)

        cursor.execute("SELECT id FROM users WHERE role = 'agent' LIMIT 1")
        agent_user_id = cursor.fetchone()[0]

        cursor.execute("""
        INSERT INTO agents (user_id, commission_rate, hire_date, phone)
        VALUES (?, 2.0, '2026-01-01', '+998 71 200-00-03')
        """, (agent_user_id,))

    cursor.execute("SELECT COUNT(*) FROM property_types")
    if cursor.fetchone()[0] == 0:
        types_data = [
            ('apartment', 'Kvartira (Ko‘p qavatli uy)', 'fa-building', 'Zamonaviy yangi va ikkilamchi turar-joy majmualaridagi xonadonlar'),
            ('house', 'Hovli va Kottej', 'fa-house-chimney', 'Shahar ichidagi va shahar atrofidagi xususiy hovlilar va hashamatli kottejlar'),
            ('commercial', 'Noturar joy va Ofis', 'fa-briefcase', 'Savdo do‘konlari, ofislar, ishlab chiqarish va omborxona binolari'),
            ('land', 'Yer uchastkasi', 'fa-vector-square', 'Turar joy qurilishi va biznes obyektlari uchun ajratilgan yer maydonlari')
        ]
        cursor.executemany("""
        INSERT INTO property_types (code, name, icon, description)
        VALUES (?, ?, ?, ?)
        """, types_data)

    conn.commit()
    conn.close()


def reset_db_clean():
    """Drops and recreates tables with clean auto-increment IDs (0 contracts, $0 stats) ready for real input."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = OFF")
    tables = ['payments', 'contracts', 'inquiries', 'property_images', 'clients', 'properties', 'audit_logs', 'agents', 'users', 'property_types']
    for t in tables:
        cursor.execute(f"DROP TABLE IF EXISTS {t}")
    cursor.execute("PRAGMA foreign_keys = ON")
    conn.commit()
    conn.close()

    init_db()
    seed_default_roles()
    print("Database reset to clean state (0 data, ready for real usage).")


def seed_sample_properties_only():
    """Seeds only available properties for the catalog without fake contracts or fake personal transactions."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM properties")
    if cursor.fetchone()[0] == 0:
        type_ids = {
            row['code']: row['id']
            for row in cursor.execute("SELECT code, id FROM property_types").fetchall()
        }

        apt_id = type_ids.get('apartment', 1)
        house_id = type_ids.get('house', 2)
        comm_id = type_ids.get('commercial', 3)
        land_id = type_ids.get('land', 4)

        properties_data = [
            ('PROP-101', '3 xonali shinam xonadon, Mirzo Ulug‘bek', apt_id, 'Buyuk Ipak Yo‘li ko‘chasi, 45-uy', 'Toshkent', 'Mirzo Ulug‘bek', 3, 85.5, 5, 9, 78000, 998400000, 'available', '10:01:05:01:02:0045', 'Yevro ta’mirlangan, barcha qulayliklari bilan jihozlangan. Metroga 5 daqiqalik masofa.', 'https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?auto=format&fit=crop&w=700&q=80'),
            ('PROP-102', '2 xonali yangi bino (Novostroyka), Yunusobod', apt_id, 'Amir Temur shoh ko‘chasi, 112', 'Toshkent', 'Yunusobod', 2, 62.0, 3, 12, 59000, 755200000, 'available', '10:04:02:03:01:0112', 'Yangi topshirilgan zamonaviy turar joy majmuasida toza ta’mirlangan shinam xonadon.', 'https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?auto=format&fit=crop&w=700&q=80'),
            ('PROP-103', '4 xonali premium xonadon, Yakkasaroy', apt_id, 'Bobur ko‘chasi, 88-uy', 'Toshkent', 'Yakkasaroy', 4, 135.0, 7, 16, 145000, 1856000000, 'available', '10:08:04:02:05:0088', 'Panoramali derazalar, 2 ta sanuzel, keng oshxona va yerosti avtoturargohi mavjud.', 'https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=700&q=80'),
            ('PROP-104', '6 xonali hashamatli kottej, Chilonzor', house_id, 'Katta Xirmontepa ko‘chasi, 24', 'Toshkent', 'Chilonzor', 6, 280.0, 2, 2, 220000, 2816000000, 'available', '10:05:06:01:04:0024', '6 sotixli hovli, qishki basseyn, sauna, mevali daraxtlar va 2 ta mashina uchun garaj.', 'https://images.unsplash.com/photo-1580587771525-78b9dba3b914?auto=format&fit=crop&w=700&q=80'),
            ('PROP-105', 'Tayyor biznes uchun qulay ofis maydoni', comm_id, 'Navoiy ko‘chasi, 15-bino', 'Toshkent', 'Shayxontohur', 5, 110.0, 1, 4, 125000, 1600000000, 'available', '10:06:01:02:03:0015', 'Birinchi qavatda alohida kirish eshigi bilan, qatnov gavjum joyda joylashgan, ofis yoki dorixona uchun mos.', 'https://images.unsplash.com/photo-1497366216548-37526070297c?auto=format&fit=crop&w=700&q=80'),
            ('PROP-106', '1 xonali ixcham studiya xonadon', apt_id, 'Qatortol ko‘chasi, 19', 'Toshkent', 'Chilonzor', 1, 42.0, 4, 9, 39000, 499200000, 'available', '10:05:03:01:02:0019', 'Yosh oilalar yoki ijaraga berish uchun juda qulay investitsion variant.', 'https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?auto=format&fit=crop&w=700&q=80'),
            ('PROP-107', '8 sotixli yer uchastkasi, Mirobod tumani', land_id, 'Saraqo‘l ko‘chasi, 72', 'Toshkent', 'Mirobod', 0, 800.0, 0, 0, 195000, 2496000000, 'available', '10:07:02:04:01:0072', 'Gaz, elektr energiyasi, suv va markaziy kanalizatsiya mavjud, kottejlar qurishga tayyor tekis yer.', 'https://images.unsplash.com/photo-1500382017468-9049fed747ef?auto=format&fit=crop&w=700&q=80'),
            ('PROP-108', '3 xonali shinam xonadon, Shayxontohur', apt_id, 'Labzak ko‘chasi, 31', 'Toshkent', 'Shayxontohur', 3, 92.0, 6, 10, 95000, 1216000000, 'available', '10:06:04:02:01:0031', 'Anhor bo‘yida, ajoyib ko‘rinishga ega, keng zallari va yorug‘ bolalar xonasi mavjud.', 'https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?auto=format&fit=crop&w=700&q=80'),
        ]
        cursor.executemany("""
        INSERT INTO properties (code, title, type_id, address, city, district, rooms, area_sqm, floor, total_floors, price_usd, price_uzs, status, cadastre_number, description, image_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, properties_data)

    conn.commit()
    conn.close()


def seed_sample_data():
    seed_default_roles()
    seed_sample_properties_only()


if __name__ == '__main__':
    init_db()
    seed_default_roles()
    seed_sample_properties_only()
    print("Database check completed.")
