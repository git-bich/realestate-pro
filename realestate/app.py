import os
import re
import uuid
import sqlite3
import io
import csv
from functools import wraps
from datetime import datetime, date
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, jsonify, session, send_file
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
from database import get_db, init_db, seed_default_roles, seed_sample_properties_only, reset_db_clean

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'realestate_pro_secret_token_uz_2026')
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10 MB upload limit
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'uploads', 'properties')
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOW_DEMO_LOGIN = os.environ.get('ALLOW_DEMO_LOGIN', '1') == '1'
SITE_DOMAIN = os.environ.get('SITE_DOMAIN', 'realestate-pro.uz')
DEFAULT_PROPERTY_IMAGE = 'https://images.unsplash.com/photo-1560518883-ce09059eeffa?auto=format&fit=crop&w=700&q=80'


# ----------------- HELPERS & DECORATORS ----------------- #

def _parse_float(val, default=None):
    if val is None or str(val).strip() == '':
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _parse_int(val, default=None):
    if val is None or str(val).strip() == '':
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def _allowed_image(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def _save_uploaded_images(files):
    saved_urls = []
    for f in files:
        if f and f.filename and _allowed_image(f.filename):
            safe_name = secure_filename(f.filename)
            unique_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
            save_path = os.path.join(UPLOAD_FOLDER, unique_name)
            f.save(save_path)
            saved_urls.append(f"/static/uploads/properties/{unique_name}")
    return saved_urls


def _role_display(role):
    return {
        'admin': 'Administrator',
        'manager': 'Savdo Menejeri',
        'agent': 'Rieltor'
    }.get(role, role)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Avtorizatsiya talab qilinadi'}), 401
            flash("Davom etish uchun tizimga kiring.", "warning")
            return redirect(url_for('login', next=request.path))
        return f(*args, **kwargs)
    return decorated


def roles_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user' not in session:
                flash("Davom etish uchun tizimga kiring.", "warning")
                return redirect(url_for('login', next=request.path))
            if session['user'].get('role') not in roles:
                flash("Ushbu amalni bajarish uchun sizda yetarli huquq yo‘q (RBAC).", "danger")
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated
    return decorator


@app.context_processor
def inject_globals():
    new_inq = 0
    if 'user' in session:
        try:
            conn = get_db()
            new_inq = conn.execute("SELECT COUNT(*) FROM inquiries WHERE status = 'new'").fetchone()[0]
            conn.close()
        except Exception:
            new_inq = 0
    return {
        'site_domain': SITE_DOMAIN,
        'allow_demo_login': ALLOW_DEMO_LOGIN,
        'new_inquiries_count': new_inq
    }


# Custom Jinja filters
@app.template_filter('format_currency')
def format_currency(value):
    try:
        return "{:,.0f}".format(float(value)).replace(",", " ")
    except (ValueError, TypeError):
        return value


@app.template_filter('date_format')
def date_format(value):
    if not value:
        return ""
    try:
        dt = datetime.strptime(str(value)[:10], "%Y-%m-%d")
        return dt.strftime("%d.%m.%Y")
    except Exception:
        return value


# ----------------- HEALTH CHECK (HOSTING) ----------------- #

@app.route('/health')
def health():
    try:
        conn = get_db()
        conn.execute("SELECT 1").fetchone()
        conn.close()
        return jsonify({'status': 'ok', 'database': 'connected', 'domain': SITE_DOMAIN}), 200
    except Exception as exc:
        return jsonify({'status': 'error', 'detail': str(exc)}), 500


# ----------------- PUBLIC PORTAL ----------------- #

@app.route('/')
def index():
    conn = get_db()
    search = request.args.get('search', '').strip()
    type_id = _parse_int(request.args.get('type_id'))
    district = request.args.get('district', '').strip()
    rooms = request.args.get('rooms', '').strip()
    min_price = _parse_float(request.args.get('min_price'))
    max_price = _parse_float(request.args.get('max_price'))
    sort = request.args.get('sort', 'newest')

    query = """
        SELECT p.*, pt.name as type_name, pt.icon as type_icon
        FROM properties p
        JOIN property_types pt ON p.type_id = pt.id
        WHERE p.status = 'available'
    """
    params = []

    if search:
        query += " AND (p.title LIKE ? OR p.address LIKE ? OR p.district LIKE ? OR p.code LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term, term])
    if type_id is not None:
        query += " AND p.type_id = ?"
        params.append(type_id)
    if district:
        query += " AND p.district = ?"
        params.append(district)
    if rooms:
        if rooms == '4+':
            query += " AND p.rooms >= 4"
        else:
            r_int = _parse_int(rooms)
            if r_int is not None:
                query += " AND p.rooms = ?"
                params.append(r_int)
    if min_price is not None:
        query += " AND p.price_usd >= ?"
        params.append(min_price)
    if max_price is not None:
        query += " AND p.price_usd <= ?"
        params.append(max_price)

    order_map = {
        'price_asc': 'p.price_usd ASC',
        'price_desc': 'p.price_usd DESC',
        'area_desc': 'p.area_sqm DESC',
        'newest': 'p.id DESC'
    }
    query += f" ORDER BY {order_map.get(sort, 'p.id DESC')}"

    props = [dict(r) for r in conn.execute(query, params).fetchall()]
    for prop in props:
        imgs = [r['image_url'] for r in conn.execute(
            "SELECT image_url FROM property_images WHERE property_id = ? ORDER BY is_primary DESC, id ASC",
            (prop['id'],)
        ).fetchall()]
        if not imgs and prop.get('image_url'):
            imgs = [prop['image_url']]
        prop['images'] = imgs

    types = [dict(r) for r in conn.execute("SELECT * FROM property_types").fetchall()]
    districts = [r[0] for r in conn.execute("SELECT DISTINCT district FROM properties WHERE status = 'available' ORDER BY district").fetchall()]
    conn.close()

    inquiry_receipt = session.pop('inquiry_receipt', None)
    return render_template(
        'index.html',
        properties=props,
        types=types,
        districts=districts,
        filters=request.args,
        inquiry_receipt=inquiry_receipt
    )


@app.route('/inquiry', methods=['POST'])
def submit_inquiry():
    name = (request.form.get('client_name') or '').strip()
    phone = (request.form.get('phone') or '').strip()
    prop_type = (request.form.get('property_type') or '').strip()
    message = (request.form.get('message') or '').strip()
    property_id = _parse_int(request.form.get('property_id'))

    if not name or not phone:
        flash("Iltimos, ismingiz va telefon raqamingizni kiriting.", "warning")
        return redirect(url_for('index') + "#contactSection")

    combined_msg = f"Qiziqqan turi: {prop_type}. Xabar: {message}" if prop_type else message

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO inquiries (client_name, phone, property_id, message)
    VALUES (?, ?, ?, ?)
    """, (name, phone, property_id, combined_msg))
    inq_id = cursor.lastrowid
    cursor.execute(
        "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('NEW_INQUIRY', 'inquiries', ?, ?)",
        (inq_id, f"Saytdan yangi ariza #{inq_id}: {name} ({phone})")
    )
    conn.commit()
    conn.close()

    session['inquiry_receipt'] = {'id': inq_id, 'name': name, 'phone': phone}
    flash(f"Rahmat, {name}! #{inq_id}-sonli so‘rovingiz muvaffaqiyatli qabul qilindi. Tez orada mutaxassisimiz siz bilan bog‘lanadi.", "success")
    return redirect(url_for('index') + "#contactSection")


# ----------------- AUTHENTICATION & REGISTRATION ----------------- #

def _set_user_session(conn, user, demo_mode=False):
    agent_id = None
    if user['role'] == 'agent':
        ag = conn.execute("SELECT id FROM agents WHERE user_id = ?", (user['id'],)).fetchone()
        agent_id = ag['id'] if ag else None

    session['user'] = {
        'id': user['id'],
        'username': user['username'],
        'full_name': user['full_name'],
        'role': user['role'],
        'agent_id': agent_id
    }
    session['demo_mode'] = demo_mode


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if not user or not check_password_hash(user['password_hash'], password):
            conn.close()
            flash("Login yoki parol noto‘g‘ri! Iltimos, qayta tekshirib kiriting.", "danger")
            return render_template('login.html'), 401

        if not user['is_active']:
            conn.close()
            flash("Ushbu hisob bloklangan. Administratorga murojaat qiling.", "danger")
            return render_template('login.html'), 403

        _set_user_session(conn, user, demo_mode=(username in ('admin', 'manager', 'agent')))
        conn.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('LOGIN', 'users', ?, ?)",
            (user['id'], f"Tizimga kirish: {user['username']} ({_role_display(user['role'])})")
        )
        conn.commit()
        conn.close()

        flash(f"Tizimga muvaffaqiyatli kirildi: [{_role_display(user['role'])}].", "success")
        next_url = request.args.get('next')
        if next_url and next_url.startswith('/') and not next_url.startswith('//'):
            return redirect(next_url)
        return redirect(url_for('dashboard'))

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip().lower()
        full_name = (request.form.get('full_name') or '').strip()
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password') or ''
        email = (request.form.get('email') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        role = request.form.get('role', 'agent')

        # Public registration only permits agent or manager roles (never self-assigned admin)
        if role not in ('agent', 'manager'):
            role = 'agent'

        if not re.match(r'^[a-z0-9_]{3,30}$', username):
            flash("Login kamida 3 ta lotin harfi, raqam yoki '_' belgisidan iborat bo‘lishi kerak.", "danger")
            return render_template('register.html'), 400

        if len(password) < 6:
            flash("Parol kamida 6 ta belgidan iborat bo‘lishi kerak.", "danger")
            return render_template('register.html'), 400

        if password != confirm_password:
            flash("Parollar o‘zaro mos kelmadi.", "danger")
            return render_template('register.html'), 400

        if not full_name:
            full_name = _role_display(role)

        conn = get_db()
        try:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if existing:
                conn.rollback()
                conn.close()
                flash("Bu login allaqachon band! Boshqa login tanlang.", "warning")
                return render_template('register.html'), 409

            pw_hash = generate_password_hash(password, method='pbkdf2:sha256')
            cur = conn.execute("""
                INSERT INTO users (username, password_hash, full_name, role, email, phone, is_active)
                VALUES (?, ?, ?, ?, ?, ?, 1)
            """, (username, pw_hash, full_name, role, email, phone))
            new_user_id = cur.lastrowid

            if role == 'agent':
                conn.execute("""
                    INSERT INTO agents (user_id, commission_rate, hire_date, phone)
                    VALUES (?, 2.0, ?, ?)
                """, (new_user_id, date.today().strftime('%Y-%m-%d'), phone))

            conn.execute(
                "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('REGISTER_USER', 'users', ?, ?)",
                (new_user_id, f"Yangi foydalanuvchi ro‘yxatdan o‘tdi: {username} ({_role_display(role)})")
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            conn.close()
            flash(f"Ro‘yxatdan o‘tishda xatolik: {exc}", "danger")
            return render_template('register.html'), 500

        user = conn.execute("SELECT * FROM users WHERE id = ?", (new_user_id,)).fetchone()
        _set_user_session(conn, user, demo_mode=False)
        conn.close()

        flash(f"Ro‘yxatdan o‘tish muvaffaqiyatli yakunlandi! Siz [{_role_display(role)}] sifatida tizimga kirdingiz.", "success")
        return redirect(url_for('dashboard'))

    return render_template('register.html')


@app.route('/logout')
def logout():
    session.clear()
    flash("Tizimdan muvaffaqiyatli chiqildi.", "info")
    return redirect(url_for('login'))


@app.route('/demo-login/<role>')
def demo_login(role):
    if not ALLOW_DEMO_LOGIN or role not in ('admin', 'manager', 'agent'):
        flash("Demo kirish o‘chirilgan yoki noto‘g‘ri rol.", "danger")
        return redirect(url_for('login'))

    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE role = ? AND is_active = 1 LIMIT 1", (role,)).fetchone()
    if user:
        _set_user_session(conn, user, demo_mode=True)
        conn.close()
        flash(f"Demo rejimda kirildi: [{_role_display(role)}].", "success")
        return redirect(url_for('dashboard'))
    conn.close()
    flash("Tanlangan rol topilmadi.", "warning")
    return redirect(url_for('login'))


@app.route('/switch-role/<role>')
@login_required
def switch_role(role):
    # Only allow role switching for admin or demo_mode evaluation accounts (prevents RBAC privilege escalation)
    if session['user'].get('role') != 'admin' and not session.get('demo_mode'):
        flash("Foydalanuvchi rolini o‘zgartirishga ruxsat yo‘q (RBAC himoyasi).", "danger")
        return redirect(url_for('dashboard'))

    if role not in ('admin', 'manager', 'agent'):
        return redirect(url_for('dashboard'))

    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE role = ? AND is_active = 1 LIMIT 1", (role,)).fetchone()
    if user:
        _set_user_session(conn, user, demo_mode=True)
        conn.close()
        flash(f"Rol almashtirildi: [{_role_display(role)}]. Interfeys va huquqlar ushbu rolga moslashtirildi.", "success")
    else:
        conn.close()
    return redirect(request.referrer or url_for('dashboard'))


# ----------------- 1. CRM DASHBOARD ----------------- #

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    current_role = session['user'].get('role', 'agent')
    agent_id = session['user'].get('agent_id')

    total_properties = conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0]
    available_properties = conn.execute("SELECT COUNT(*) FROM properties WHERE status = 'available'").fetchone()[0]
    reserved_properties = conn.execute("SELECT COUNT(*) FROM properties WHERE status = 'reserved'").fetchone()[0]
    sold_properties = conn.execute("SELECT COUNT(*) FROM properties WHERE status = 'sold'").fetchone()[0]
    total_clients = conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
    new_inquiries_count = conn.execute("SELECT COUNT(*) FROM inquiries WHERE status = 'new'").fetchone()[0]

    type_stats = conn.execute("""
        SELECT pt.name, COUNT(p.id) as count
        FROM property_types pt
        LEFT JOIN properties p ON pt.id = p.type_id
        GROUP BY pt.id
    """).fetchall()

    status_stats = {
        'available': available_properties,
        'reserved': reserved_properties,
        'sold': sold_properties
    }

    if current_role == 'agent' and agent_id:
        agent_info = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
        comm_rate = agent_info['commission_rate'] if agent_info else 2.0

        c_stats = conn.execute("""
            SELECT COUNT(*), COALESCE(SUM(total_amount), 0), COALESCE(SUM(remaining_amount), 0)
            FROM contracts WHERE agent_id = ? AND status != 'cancelled'
        """, (agent_id,)).fetchone()
        agent_contracts_count = c_stats[0]
        agent_volume = c_stats[1]
        agent_remaining = c_stats[2]
        agent_commission = agent_volume * comm_rate / 100.0

        agent_collected = conn.execute("""
            SELECT COALESCE(SUM(py.amount), 0)
            FROM payments py
            JOIN contracts c ON py.contract_id = c.id
            WHERE c.agent_id = ?
        """, (agent_id,)).fetchone()[0]

        recent_contracts = conn.execute("""
            SELECT c.*, p.title as property_title, p.code as property_code, cl.full_name as client_name, u.full_name as agent_name
            FROM contracts c
            JOIN properties p ON c.property_id = p.id
            JOIN clients cl ON c.client_id = cl.id
            JOIN agents a ON c.agent_id = a.id
            JOIN users u ON a.user_id = u.id
            WHERE c.agent_id = ?
            ORDER BY c.id DESC LIMIT 5
        """, (agent_id,)).fetchall()

        recent_payments = conn.execute("""
            SELECT py.*, c.contract_number, cl.full_name as client_name
            FROM payments py
            JOIN contracts c ON py.contract_id = c.id
            JOIN clients cl ON c.client_id = cl.id
            WHERE c.agent_id = ?
            ORDER BY py.id DESC LIMIT 5
        """, (agent_id,)).fetchall()

        monthly_sales_rows = conn.execute("""
            SELECT strftime('%Y-%m', contract_date) as month, COALESCE(SUM(total_amount), 0) as total
            FROM contracts
            WHERE status != 'cancelled' AND agent_id = ?
            GROUP BY month
            ORDER BY month ASC
        """, (agent_id,)).fetchall()

        monthly_paid_rows = conn.execute("""
            SELECT strftime('%Y-%m', py.payment_date) as month, COALESCE(SUM(py.amount), 0) as total
            FROM payments py
            JOIN contracts c ON py.contract_id = c.id
            WHERE c.agent_id = ?
            GROUP BY month
            ORDER BY month ASC
        """, (agent_id,)).fetchall()

        sales_map = {r['month']: r['total'] for r in monthly_sales_rows if r['month']}
        paid_map = {r['month']: r['total'] for r in monthly_paid_rows if r['month']}
        all_months = sorted(set(sales_map.keys()) | set(paid_map.keys()))

        conn.close()

        return render_template(
            'dashboard.html',
            is_agent=True,
            agent_contracts_count=agent_contracts_count,
            agent_volume=agent_volume,
            agent_remaining=agent_remaining,
            agent_commission=agent_commission,
            agent_collected=agent_collected,
            comm_rate=comm_rate,
            total_properties=total_properties,
            available_properties=available_properties,
            reserved_properties=reserved_properties,
            sold_properties=sold_properties,
            total_clients=total_clients,
            new_inquiries_count=new_inquiries_count,
            recent_contracts=recent_contracts,
            recent_payments=recent_payments,
            type_stats=type_stats,
            status_stats=status_stats,
            chart_months=all_months,
            chart_sales=[sales_map.get(m, 0) for m in all_months],
            chart_collected=[paid_map.get(m, 0) for m in all_months]
        )
    else:
        total_contracts = conn.execute("SELECT COUNT(*) FROM contracts WHERE status != 'cancelled'").fetchone()[0]
        revenue_res = conn.execute("SELECT COALESCE(SUM(total_amount), 0), COALESCE(SUM(remaining_amount), 0) FROM contracts WHERE status != 'cancelled'").fetchone()
        total_revenue = revenue_res[0]
        total_remaining = revenue_res[1]
        total_collected = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM payments").fetchone()[0]

        recent_contracts = conn.execute("""
            SELECT c.*, p.title as property_title, p.code as property_code, cl.full_name as client_name, u.full_name as agent_name
            FROM contracts c
            JOIN properties p ON c.property_id = p.id
            JOIN clients cl ON c.client_id = cl.id
            JOIN agents a ON c.agent_id = a.id
            JOIN users u ON a.user_id = u.id
            ORDER BY c.id DESC LIMIT 5
        """).fetchall()

        recent_payments = conn.execute("""
            SELECT py.*, c.contract_number, cl.full_name as client_name
            FROM payments py
            JOIN contracts c ON py.contract_id = c.id
            JOIN clients cl ON c.client_id = cl.id
            ORDER BY py.id DESC LIMIT 5
        """).fetchall()

        monthly_sales_rows = conn.execute("""
            SELECT strftime('%Y-%m', contract_date) as month, COALESCE(SUM(total_amount), 0) as total
            FROM contracts
            WHERE status != 'cancelled'
            GROUP BY month
            ORDER BY month ASC
        """).fetchall()

        monthly_paid_rows = conn.execute("""
            SELECT strftime('%Y-%m', payment_date) as month, COALESCE(SUM(amount), 0) as total
            FROM payments
            GROUP BY month
            ORDER BY month ASC
        """).fetchall()

        sales_map = {r['month']: r['total'] for r in monthly_sales_rows if r['month']}
        paid_map = {r['month']: r['total'] for r in monthly_paid_rows if r['month']}
        all_months = sorted(set(sales_map.keys()) | set(paid_map.keys()))

        conn.close()

        return render_template(
            'dashboard.html',
            is_agent=False,
            total_properties=total_properties,
            available_properties=available_properties,
            reserved_properties=reserved_properties,
            sold_properties=sold_properties,
            total_clients=total_clients,
            new_inquiries_count=new_inquiries_count,
            total_contracts=total_contracts,
            total_revenue=total_revenue,
            total_remaining=total_remaining,
            total_collected=total_collected,
            recent_contracts=recent_contracts,
            recent_payments=recent_payments,
            type_stats=type_stats,
            status_stats=status_stats,
            chart_months=all_months,
            chart_sales=[sales_map.get(m, 0) for m in all_months],
            chart_collected=[paid_map.get(m, 0) for m in all_months]
        )


# ----------------- 2. PROPERTIES (KO'CHMAS MULKLAR) ----------------- #

@app.route('/properties')
@login_required
def properties():
    conn = get_db()

    search = request.args.get('search', '').strip()
    type_id = _parse_int(request.args.get('type_id'))
    district = request.args.get('district', '').strip()
    status = request.args.get('status', '').strip()
    rooms = request.args.get('rooms', '').strip()
    min_price = _parse_float(request.args.get('min_price'))
    max_price = _parse_float(request.args.get('max_price'))
    min_area = _parse_float(request.args.get('min_area'))
    max_area = _parse_float(request.args.get('max_area'))
    sort = request.args.get('sort', 'newest')

    query = """
        SELECT p.*, pt.name as type_name, pt.icon as type_icon
        FROM properties p
        JOIN property_types pt ON p.type_id = pt.id
        WHERE 1=1
    """
    params = []

    if search:
        query += " AND (p.title LIKE ? OR p.address LIKE ? OR p.cadastre_number LIKE ? OR p.code LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term, term])
    if type_id is not None:
        query += " AND p.type_id = ?"
        params.append(type_id)
    if district:
        query += " AND p.district = ?"
        params.append(district)
    if status in ('available', 'reserved', 'sold'):
        query += " AND p.status = ?"
        params.append(status)
    if rooms:
        if rooms == '4+':
            query += " AND p.rooms >= 4"
        else:
            r_int = _parse_int(rooms)
            if r_int is not None:
                query += " AND p.rooms = ?"
                params.append(r_int)
    if min_price is not None:
        query += " AND p.price_usd >= ?"
        params.append(min_price)
    if max_price is not None:
        query += " AND p.price_usd <= ?"
        params.append(max_price)
    if min_area is not None:
        query += " AND p.area_sqm >= ?"
        params.append(min_area)
    if max_area is not None:
        query += " AND p.area_sqm <= ?"
        params.append(max_area)

    order_map = {
        'price_asc': 'p.price_usd ASC',
        'price_desc': 'p.price_usd DESC',
        'area_desc': 'p.area_sqm DESC',
        'newest': 'p.id DESC'
    }
    query += f" ORDER BY {order_map.get(sort, 'p.id DESC')}"

    props = [dict(r) for r in conn.execute(query, params).fetchall()]
    for prop in props:
        imgs = conn.execute(
            "SELECT id, image_url, is_primary FROM property_images WHERE property_id = ? ORDER BY is_primary DESC, id ASC",
            (prop['id'],)
        ).fetchall()
        prop['images_count'] = len(imgs)

    types = [dict(r) for r in conn.execute("SELECT * FROM property_types").fetchall()]
    districts = [r[0] for r in conn.execute("SELECT DISTINCT district FROM properties ORDER BY district").fetchall()]
    conn.close()

    return render_template(
        'properties.html',
        properties=props,
        types=types,
        districts=districts,
        filters=request.args
    )


@app.route('/properties/add', methods=['POST'])
@login_required
def add_property():
    conn = get_db()
    cursor = conn.cursor()

    try:
        conn.execute("BEGIN IMMEDIATE")
        last_id = cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM properties").fetchone()[0]
        code = f"PROP-{100 + last_id}"

        title = request.form['title'].strip()
        type_id = int(request.form['type_id'])
        address = request.form['address'].strip()
        city = request.form.get('city', 'Toshkent').strip()
        district = request.form['district'].strip()
        rooms = int(request.form.get('rooms', 1))
        area_sqm = float(request.form.get('area_sqm', 50))
        floor = _parse_int(request.form.get('floor'))
        total_floors = _parse_int(request.form.get('total_floors'))
        price_usd = float(request.form['price_usd'])
        price_uzs = price_usd * 12800
        cadastre_number = (request.form.get('cadastre_number') or '').strip() or f"10:01:00:00:00:{1000 + last_id}"
        description = request.form.get('description', '').strip()

        uploaded_urls = _save_uploaded_images(request.files.getlist('image_files'))
        form_url = (request.form.get('image_url') or '').strip()

        all_images = list(uploaded_urls)
        if form_url:
            all_images.append(form_url)

        primary_image = all_images[0] if all_images else DEFAULT_PROPERTY_IMAGE

        cursor.execute("""
        INSERT INTO properties (code, title, type_id, address, city, district, rooms, area_sqm, floor, total_floors, price_usd, price_uzs, status, cadastre_number, description, image_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'available', ?, ?, ?)
        """, (code, title, type_id, address, city, district, rooms, area_sqm, floor, total_floors, price_usd, price_uzs, cadastre_number, description, primary_image))

        prop_id = cursor.lastrowid
        for idx, img_u in enumerate(all_images):
            cursor.execute(
                "INSERT INTO property_images (property_id, image_url, is_primary) VALUES (?, ?, ?)",
                (prop_id, img_u, 1 if idx == 0 else 0)
            )

        cursor.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('ADD_PROPERTY', 'properties', ?, ?)",
            (prop_id, f"Yangi mulk qo'shildi: {title} ({code}), rasmlar: {len(all_images)} ta")
        )
        conn.commit()
        flash(f"Yangi ko'chmas mulk muvaffaqiyatli qo'shildi ({code})!", "success")
    except sqlite3.IntegrityError:
        conn.rollback()
        flash("Kadastr raqami yoki obyekt kodi allaqachon bazada mavjud!", "danger")
    except Exception as exc:
        conn.rollback()
        flash(f"Mulk qo'shishda xatolik: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for('properties'))


@app.route('/properties/edit/<int:prop_id>', methods=['POST'])
@login_required
def edit_property(prop_id):
    conn = get_db()
    cursor = conn.cursor()

    try:
        conn.execute("BEGIN IMMEDIATE")
        title = request.form['title'].strip()
        type_id = int(request.form['type_id'])
        address = request.form['address'].strip()
        district = request.form['district'].strip()
        rooms = int(request.form.get('rooms', 1))
        area_sqm = float(request.form.get('area_sqm', 50))
        floor = _parse_int(request.form.get('floor'))
        total_floors = _parse_int(request.form.get('total_floors'))
        price_usd = float(request.form['price_usd'])
        price_uzs = price_usd * 12800
        status = request.form.get('status', 'available')
        cadastre_number = (request.form.get('cadastre_number') or '').strip()
        description = request.form.get('description', '').strip()

        uploaded_urls = _save_uploaded_images(request.files.getlist('image_files'))
        form_url = (request.form.get('image_url') or '').strip()
        new_images = list(uploaded_urls)
        if form_url:
            new_images.append(form_url)

        primary_update = uploaded_urls[0] if uploaded_urls else form_url

        cursor.execute("""
        UPDATE properties
        SET title=?, type_id=?, address=?, district=?, rooms=?, area_sqm=?, floor=?, total_floors=?, price_usd=?, price_uzs=?, status=?, cadastre_number=?, description=?, image_url=COALESCE(NULLIF(?, ''), image_url)
        WHERE id=?
        """, (title, type_id, address, district, rooms, area_sqm, floor, total_floors, price_usd, price_uzs, status, cadastre_number, description, primary_update, prop_id))

        for img_u in uploaded_urls:
            cursor.execute(
                "INSERT INTO property_images (property_id, image_url, is_primary) VALUES (?, ?, 0)",
                (prop_id, img_u)
            )
        if form_url:
            exists_url = cursor.execute(
                "SELECT id FROM property_images WHERE property_id = ? AND image_url = ?",
                (prop_id, form_url)
            ).fetchone()
            if not exists_url:
                cursor.execute(
                    "INSERT INTO property_images (property_id, image_url, is_primary) VALUES (?, ?, 0)",
                    (prop_id, form_url)
                )

        cursor.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('EDIT_PROPERTY', 'properties', ?, ?)",
            (prop_id, f"Mulk ma'lumotlari yangilandi: {title}")
        )
        conn.commit()
        flash("Ko'chmas mulk ma'lumotlari muvaffaqiyatli saqlandi!", "success")
    except Exception as exc:
        conn.rollback()
        flash(f"Tahrirlashda xatolik: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for('properties'))


@app.route('/properties/delete/<int:prop_id>', methods=['POST'])
@login_required
@roles_required('admin')
def delete_property(prop_id):
    conn = get_db()
    cursor = conn.cursor()

    try:
        conn.execute("BEGIN IMMEDIATE")
        imgs = cursor.execute("SELECT image_url FROM property_images WHERE property_id = ?", (prop_id,)).fetchall()
        cursor.execute("DELETE FROM properties WHERE id = ?", (prop_id,))
        cursor.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('DELETE_PROPERTY', 'properties', ?, ?)",
            (prop_id, f"Mulk o'chirildi: ID #{prop_id}")
        )
        conn.commit()

        # Remove local uploaded files if any
        for img in imgs:
            url_val = img['image_url'] or ''
            if url_val.startswith('/static/uploads/properties/'):
                fname = os.path.basename(url_val)
                fpath = os.path.join(UPLOAD_FOLDER, fname)
                if os.path.exists(fpath):
                    try:
                        os.remove(fpath)
                    except OSError:
                        pass

        flash("Ko'chmas mulk ro'yxatdan muvaffaqiyatli o'chirildi.", "info")
    except sqlite3.IntegrityError:
        conn.rollback()
        flash("Ushbu mulk bo'yicha shartnoma mavjud bo'lganligi sababli uni o'chirib bo'lmaydi (Referential Integrity)!", "danger")
    finally:
        conn.close()

    return redirect(url_for('properties'))


# ----------------- 3. CLIENTS (MIJOZLAR CRM) ----------------- #

@app.route('/clients')
@login_required
def clients():
    conn = get_db()
    search = request.args.get('search', '').strip()

    if search:
        query = """
        SELECT c.*, 
               (SELECT COUNT(*) FROM contracts WHERE client_id = c.id) as contracts_count,
               (SELECT COALESCE(SUM(total_amount), 0) FROM contracts WHERE client_id = c.id AND status != 'cancelled') as total_spent
        FROM clients c
        WHERE c.full_name LIKE ? OR c.phone LIKE ? OR c.passport_serial LIKE ? OR c.pinfl LIKE ?
        ORDER BY c.id DESC
        """
        term = f"%{search}%"
        client_list = [dict(r) for r in conn.execute(query, [term, term, term, term]).fetchall()]
    else:
        query = """
        SELECT c.*, 
               (SELECT COUNT(*) FROM contracts WHERE client_id = c.id) as contracts_count,
               (SELECT COALESCE(SUM(total_amount), 0) FROM contracts WHERE client_id = c.id AND status != 'cancelled') as total_spent
        FROM clients c
        ORDER BY c.id DESC
        """
        client_list = [dict(r) for r in conn.execute(query).fetchall()]

    conn.close()
    return render_template('clients.html', clients=client_list, search=search)


@app.route('/clients/add', methods=['POST'])
@login_required
def add_client():
    conn = get_db()
    cursor = conn.cursor()

    full_name = request.form['full_name'].strip()
    phone = request.form['phone'].strip()
    email = request.form.get('email', '').strip()
    passport_serial = request.form.get('passport_serial', '').strip()
    pinfl = request.form.get('pinfl', '').strip()
    address = request.form.get('address', '').strip()
    client_type = request.form.get('client_type', 'buyer')
    notes = request.form.get('notes', '').strip()

    cursor.execute("""
    INSERT INTO clients (full_name, phone, email, passport_serial, pinfl, address, client_type, notes)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (full_name, phone, email, passport_serial, pinfl, address, client_type, notes))

    cursor.execute(
        "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('ADD_CLIENT', 'clients', ?, ?)",
        (cursor.lastrowid, f"Yangi mijoz qo'shildi: {full_name}")
    )
    conn.commit()
    conn.close()

    flash(f"Mijoz {full_name} muvaffaqiyatli ro'yxatga olindi!", "success")
    return redirect(url_for('clients'))


@app.route('/clients/edit/<int:client_id>', methods=['POST'])
@login_required
def edit_client(client_id):
    conn = get_db()
    cursor = conn.cursor()

    full_name = request.form['full_name'].strip()
    phone = request.form['phone'].strip()
    email = request.form.get('email', '').strip()
    passport_serial = request.form.get('passport_serial', '').strip()
    pinfl = request.form.get('pinfl', '').strip()
    address = request.form.get('address', '').strip()
    client_type = request.form.get('client_type', 'buyer')
    notes = request.form.get('notes', '').strip()

    cursor.execute("""
    UPDATE clients
    SET full_name=?, phone=?, email=?, passport_serial=?, pinfl=?, address=?, client_type=?, notes=?
    WHERE id=?
    """, (full_name, phone, email, passport_serial, pinfl, address, client_type, notes, client_id))

    cursor.execute(
        "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('EDIT_CLIENT', 'clients', ?, ?)",
        (client_id, f"Mijoz ma'lumotlari yangilandi: {full_name}")
    )
    conn.commit()
    conn.close()

    flash("Mijoz ma'lumotlari muvaffaqiyatli yangilandi!", "success")
    return redirect(url_for('clients'))


@app.route('/clients/delete/<int:client_id>', methods=['POST'])
@login_required
@roles_required('admin')
def delete_client(client_id):
    conn = get_db()
    cursor = conn.cursor()

    try:
        conn.execute("BEGIN IMMEDIATE")
        cursor.execute("DELETE FROM clients WHERE id = ?", (client_id,))
        cursor.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('DELETE_CLIENT', 'clients', ?, ?)",
            (client_id, f"Mijoz o'chirildi: ID #{client_id}")
        )
        conn.commit()
        flash("Mijoz ro'yxatdan muvaffaqiyatli o'chirildi.", "info")
    except sqlite3.IntegrityError:
        conn.rollback()
        flash("Ushbu mijoz nomida shartnomalar mavjud! Avval tegishli shartnomalarni ko'rib chiqing (Referential Integrity).", "danger")
    finally:
        conn.close()

    return redirect(url_for('clients'))


# ----------------- 3b. INQUIRIES (SAYT ARIZALARI) ----------------- #

@app.route('/inquiries')
@login_required
def inquiries():
    conn = get_db()
    items = conn.execute("""
        SELECT i.*, p.code as property_code, p.title as property_title
        FROM inquiries i
        LEFT JOIN properties p ON i.property_id = p.id
        ORDER BY i.id DESC
    """).fetchall()
    conn.close()
    return render_template('inquiries.html', inquiries=items)


@app.route('/inquiries/<int:inq_id>/status', methods=['POST'])
@login_required
def update_inquiry_status(inq_id):
    new_status = request.form.get('status', 'contacted')
    if new_status not in ('new', 'contacted', 'closed'):
        new_status = 'contacted'
    conn = get_db()
    conn.execute("UPDATE inquiries SET status = ? WHERE id = ?", (new_status, inq_id))
    conn.commit()
    conn.close()
    flash("Ariza holati yangilandi.", "success")
    return redirect(url_for('inquiries'))


@app.route('/inquiries/<int:inq_id>/to-client', methods=['POST'])
@login_required
def inquiry_to_client(inq_id):
    conn = get_db()
    cursor = conn.cursor()
    inq = cursor.execute("SELECT * FROM inquiries WHERE id = ?", (inq_id,)).fetchone()
    if not inq:
        conn.close()
        flash("Ariza topilmadi.", "danger")
        return redirect(url_for('inquiries'))

    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = cursor.execute("SELECT id FROM clients WHERE phone = ?", (inq['phone'],)).fetchone()
        if not existing:
            cursor.execute("""
                INSERT INTO clients (full_name, phone, client_type, notes)
                VALUES (?, ?, 'buyer', ?)
            """, (inq['client_name'], inq['phone'], f"Sayt arizasi #{inq['id']}: {inq['message'] or ''}"))
            client_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('INQUIRY_TO_CLIENT', 'clients', ?, ?)",
                (client_id, f"Ariza #{inq['id']} mijozlar bazasiga qo‘shildi: {inq['client_name']}")
            )
            flash(f"{inq['client_name']} mijozlar bazasiga muvaffaqiyatli qo‘shildi!", "success")
        else:
            flash(f"{inq['client_name']} ({inq['phone']}) allaqachon mijozlar bazasida mavjud.", "info")

        cursor.execute("UPDATE inquiries SET status = 'contacted' WHERE id = ?", (inq_id,))
        conn.commit()
    except Exception as exc:
        conn.rollback()
        flash(f"Xatolik: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for('inquiries'))


# ----------------- 4. CONTRACTS (SAVDO SHARTNOMALARI) ----------------- #

@app.route('/contracts')
@login_required
def contracts():
    conn = get_db()
    current_role = session['user'].get('role', 'agent')
    agent_id = session['user'].get('agent_id')

    base_query = """
        SELECT c.*, 
               p.title as property_title, p.code as property_code, p.address as property_address,
               cl.full_name as client_name, cl.phone as client_phone,
               u.full_name as agent_name,
               (SELECT COALESCE(SUM(amount), 0) FROM payments WHERE contract_id = c.id) as total_paid
        FROM contracts c
        JOIN properties p ON c.property_id = p.id
        JOIN clients cl ON c.client_id = cl.id
        JOIN agents a ON c.agent_id = a.id
        JOIN users u ON a.user_id = u.id
    """

    if current_role == 'agent' and agent_id:
        contract_list = conn.execute(base_query + " WHERE c.agent_id = ? ORDER BY c.id DESC", (agent_id,)).fetchall()
    else:
        contract_list = conn.execute(base_query + " ORDER BY c.id DESC").fetchall()

    avail_properties = conn.execute("SELECT * FROM properties WHERE status = 'available' ORDER BY title").fetchall()
    client_choices = conn.execute("SELECT id, full_name, phone FROM clients ORDER BY full_name").fetchall()
    agent_choices = conn.execute("""
        SELECT a.id, u.full_name, a.commission_rate
        FROM agents a
        JOIN users u ON a.user_id = u.id
        ORDER BY u.full_name
    """).fetchall()

    conn.close()

    return render_template(
        'contracts.html',
        contracts=contract_list,
        available_properties=avail_properties,
        clients=client_choices,
        agents=agent_choices,
        current_role=current_role,
        current_agent_id=agent_id
    )


@app.route('/contracts/add', methods=['POST'])
@login_required
def add_contract():
    conn = get_db()
    cursor = conn.cursor()

    try:
        property_id = int(request.form['property_id'])
        client_id = int(request.form['client_id'])
        agent_id = int(request.form['agent_id'])
        if session['user'].get('role') == 'agent' and session['user'].get('agent_id'):
            agent_id = session['user']['agent_id']

        contract_date = request.form.get('contract_date') or date.today().strftime('%Y-%m-%d')
        total_amount = float(request.form['total_amount'])
        payment_type = request.form['payment_type']
        initial_payment = float(request.form.get('initial_payment') or 0)
        notes = request.form.get('notes', '').strip()

        if total_amount <= 0 or initial_payment < 0 or initial_payment > total_amount:
            conn.close()
            flash("Shartnoma summasi va boshlang‘ich to‘lov noto‘g‘ri kiritilgan!", "danger")
            return redirect(url_for('contracts'))

        conn.execute("BEGIN IMMEDIATE")

        # ACID check: Property must be currently available
        prop = cursor.execute("SELECT id, status, title FROM properties WHERE id = ?", (property_id,)).fetchone()
        if not prop or prop['status'] != 'available':
            conn.rollback()
            conn.close()
            flash("Tanlangan ko‘chmas mulk allaqachon sotilgan yoki band qilingan!", "danger")
            return redirect(url_for('contracts'))

        remaining_amount = round(max(0.0, total_amount - initial_payment), 2)
        status = 'completed' if remaining_amount == 0 else 'active'

        year = datetime.now().year
        next_num = cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM contracts").fetchone()[0]
        contract_number = f"SHN-{year}-{next_num:03d}"

        cursor.execute("""
        INSERT INTO contracts (contract_number, property_id, client_id, agent_id, contract_date, total_amount, currency, payment_type, initial_payment, remaining_amount, status, notes)
        VALUES (?, ?, ?, ?, ?, ?, 'USD', ?, ?, ?, ?, ?)
        """, (contract_number, property_id, client_id, agent_id, contract_date, total_amount, payment_type, initial_payment, remaining_amount, status, notes))

        contract_id = cursor.lastrowid

        # Automatic property status transition: 'sold' if 100% paid, else 'reserved'
        new_prop_status = 'sold' if remaining_amount == 0 else 'reserved'
        cursor.execute("UPDATE properties SET status = ? WHERE id = ?", (new_prop_status, property_id))

        if initial_payment > 0:
            pay_next = cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM payments").fetchone()[0]
            receipt_number = f"KV-{year}-{pay_next:04d}"
            cursor.execute("""
            INSERT INTO payments (receipt_number, contract_id, payment_date, amount, payment_method, notes)
            VALUES (?, ?, ?, ?, 'bank', ?)
            """, (receipt_number, contract_id, contract_date, initial_payment, f"{contract_number} shartnoma bo'yicha boshlang'ich to'lov"))

        cursor.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('NEW_CONTRACT', 'contracts', ?, ?)",
            (contract_id, f"Yangi shartnoma: {contract_number} ({total_amount}$), mulk holati -> {new_prop_status}")
        )

        conn.commit()
        flash(f"Yangi savdo shartnomasi muvaffaqiyatli tuzildi: {contract_number}!", "success")
    except Exception as exc:
        conn.rollback()
        flash(f"Shartnoma tuzishda xatolik (Tranzaksiya bekor qilindi): {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for('contracts'))


@app.route('/contracts/<int:contract_id>/print')
@login_required
def print_contract(contract_id):
    conn = get_db()
    contract = conn.execute("""
        SELECT c.*, 
               p.title as property_title, p.code as property_code, p.address as property_address, p.district as property_district,
               p.rooms as property_rooms, p.area_sqm as property_area, p.floor as property_floor, p.cadastre_number,
               cl.full_name as client_name, cl.phone as client_phone, cl.passport_serial as client_passport, cl.pinfl as client_pinfl, cl.address as client_address,
               u.full_name as agent_name, u.phone as agent_phone
        FROM contracts c
        JOIN properties p ON c.property_id = p.id
        JOIN clients cl ON c.client_id = cl.id
        JOIN agents a ON c.agent_id = a.id
        JOIN users u ON a.user_id = u.id
        WHERE c.id = ?
    """, (contract_id,)).fetchone()

    if not contract:
        conn.close()
        flash("Shartnoma topilmadi!", "danger")
        return redirect(url_for('contracts'))

    if session['user'].get('role') == 'agent' and contract['agent_id'] != session['user'].get('agent_id'):
        conn.close()
        flash("Siz faqat o‘z shartnomalaringizni chop eta olasiz!", "danger")
        return redirect(url_for('contracts'))

    payments = conn.execute("SELECT * FROM payments WHERE contract_id = ? ORDER BY id ASC", (contract_id,)).fetchall()
    conn.close()

    return render_template('contract_print.html', c=contract, payments=payments)


@app.route('/contracts/<int:contract_id>/cancel', methods=['POST'])
@login_required
def cancel_contract(contract_id):
    conn = get_db()
    cursor = conn.cursor()

    try:
        conn.execute("BEGIN IMMEDIATE")
        contract = cursor.execute("SELECT property_id, contract_number, agent_id, status FROM contracts WHERE id = ?", (contract_id,)).fetchone()
        if not contract:
            conn.rollback()
            flash("Shartnoma topilmadi.", "danger")
        elif session['user'].get('role') == 'agent' and contract['agent_id'] != session['user'].get('agent_id'):
            conn.rollback()
            flash("Boshqa rieltorning shartnomasini bekor qilib bo‘lmaydi!", "danger")
        elif contract['status'] == 'cancelled':
            conn.rollback()
            flash("Bu shartnoma allaqachon bekor qilingan.", "info")
        else:
            cursor.execute("UPDATE properties SET status = 'available' WHERE id = ?", (contract['property_id'],))
            cursor.execute("UPDATE contracts SET status = 'cancelled' WHERE id = ?", (contract_id,))
            cursor.execute(
                "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('CANCEL_CONTRACT', 'contracts', ?, ?)",
                (contract_id, f"Shartnoma bekor qilindi: {contract['contract_number']}, mulk sotuvga qaytarildi")
            )
            conn.commit()
            flash(f"{contract['contract_number']} shartnomasi bekor qilindi va mulk sotuvga qaytarildi.", "warning")
    except Exception as exc:
        conn.rollback()
        flash(f"Bekor qilishda xatolik: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for('contracts'))


# ----------------- 5. PAYMENTS (TO'LOVLAR HISOBI) ----------------- #

@app.route('/payments')
@login_required
def payments():
    conn = get_db()
    current_role = session['user'].get('role', 'agent')
    agent_id = session['user'].get('agent_id')

    base_query = """
        SELECT py.*, c.contract_number, c.total_amount, c.remaining_amount,
               cl.full_name as client_name, p.title as property_title
        FROM payments py
        JOIN contracts c ON py.contract_id = c.id
        JOIN clients cl ON c.client_id = cl.id
        JOIN properties p ON c.property_id = p.id
    """

    contract_query = """
        SELECT c.id, c.contract_number, c.remaining_amount, c.total_amount, cl.full_name as client_name
        FROM contracts c
        JOIN clients cl ON c.client_id = cl.id
        WHERE c.status != 'cancelled' AND c.remaining_amount > 0
    """

    if current_role == 'agent' and agent_id:
        pay_list = conn.execute(base_query + " WHERE c.agent_id = ? ORDER BY py.id DESC", (agent_id,)).fetchall()
        active_contracts = conn.execute(contract_query + " AND c.agent_id = ? ORDER BY c.id DESC", (agent_id,)).fetchall()
    else:
        pay_list = conn.execute(base_query + " ORDER BY py.id DESC").fetchall()
        active_contracts = conn.execute(contract_query + " ORDER BY c.id DESC").fetchall()

    conn.close()
    return render_template('payments.html', payments=pay_list, active_contracts=active_contracts, current_role=current_role)


@app.route('/payments/add', methods=['POST'])
@login_required
def add_payment():
    conn = get_db()
    cursor = conn.cursor()

    try:
        contract_id = int(request.form['contract_id'])
        amount = float(request.form['amount'])
        payment_method = request.form['payment_method']
        payment_date = request.form.get('payment_date') or date.today().strftime('%Y-%m-%d')
        notes = request.form.get('notes', '').strip()

        if amount <= 0:
            conn.close()
            flash("To‘lov summasi 0 dan katta bo‘lishi kerak!", "danger")
            return redirect(url_for('payments'))

        conn.execute("BEGIN IMMEDIATE")

        contract = cursor.execute("SELECT * FROM contracts WHERE id = ?", (contract_id,)).fetchone()
        if not contract:
            conn.rollback()
            conn.close()
            flash("Shartnoma topilmadi!", "danger")
            return redirect(url_for('payments'))

        if contract['status'] == 'cancelled':
            conn.rollback()
            conn.close()
            flash("Bekor qilingan shartnomaga to‘lov qabul qilib bo‘lmaydi!", "danger")
            return redirect(url_for('payments'))

        if amount > contract['remaining_amount'] + 0.01:
            conn.rollback()
            conn.close()
            flash(f"To‘lov summasi qoldiq qarzdorlikdan (${contract['remaining_amount']:,.0f}) oshib ketmasligi kerak!", "warning")
            return redirect(url_for('payments'))

        year = datetime.now().year
        pay_next = cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM payments").fetchone()[0]
        receipt_number = f"KV-{year}-{pay_next:04d}"

        cursor.execute("""
        INSERT INTO payments (receipt_number, contract_id, payment_date, amount, payment_method, notes)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (receipt_number, contract_id, payment_date, amount, payment_method, notes))

        new_remaining = round(max(0.0, contract['remaining_amount'] - amount), 2)
        new_status = 'completed' if new_remaining == 0 else contract['status']

        cursor.execute("""
        UPDATE contracts
        SET remaining_amount = ?, status = ?
        WHERE id = ?
        """, (new_remaining, new_status, contract_id))

        if new_status == 'completed':
            cursor.execute("UPDATE properties SET status = 'sold' WHERE id = ?", (contract['property_id'],))

        cursor.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('ADD_PAYMENT', 'payments', ?, ?)",
            (cursor.lastrowid, f"To'lov qabul qilindi: {receipt_number} ({amount}$) - {contract['contract_number']}, yangi qoldiq: {new_remaining}$")
        )

        conn.commit()
        flash(f"To'lov muvaffaqiyatli qabul qilindi! Kvitansiya № {receipt_number}. Qolgan qoldiq: ${new_remaining:,.0f}", "success")
    except Exception as exc:
        conn.rollback()
        flash(f"To‘lov qabul qilishda xatolik: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for('payments'))


@app.route('/payments/<int:pay_id>/receipt')
@login_required
def print_receipt(pay_id):
    conn = get_db()
    payment = conn.execute("""
        SELECT py.*, c.contract_number, c.contract_date, c.total_amount, c.remaining_amount, c.agent_id,
               cl.full_name as client_name, cl.phone as client_phone, cl.passport_serial as client_passport,
               p.title as property_title, p.address as property_address, p.code as property_code,
               u.full_name as agent_name
        FROM payments py
        JOIN contracts c ON py.contract_id = c.id
        JOIN clients cl ON c.client_id = cl.id
        JOIN properties p ON c.property_id = p.id
        JOIN agents a ON c.agent_id = a.id
        JOIN users u ON a.user_id = u.id
        WHERE py.id = ?
    """, (pay_id,)).fetchone()
    conn.close()

    if not payment:
        flash("To'lov kvitansiyasi topilmadi!", "danger")
        return redirect(url_for('payments'))

    if session['user'].get('role') == 'agent' and payment['agent_id'] != session['user'].get('agent_id'):
        flash("Siz faqat o‘z mijozlaringizning kvitansiyasini ko‘ra olasiz!", "danger")
        return redirect(url_for('payments'))

    return render_template('receipt_print.html', p=payment)


# ----------------- 6. ANALYTICS & REPORTS ----------------- #

@app.route('/analytics')
@login_required
@roles_required('admin', 'manager')
def analytics():
    conn = get_db()

    agents_perf = conn.execute("""
        SELECT u.full_name, a.commission_rate,
               COUNT(c.id) as deals_count,
               COALESCE(SUM(c.total_amount), 0) as total_volume,
               COALESCE(SUM(c.total_amount * a.commission_rate / 100.0), 0) as total_commission
        FROM agents a
        JOIN users u ON a.user_id = u.id
        LEFT JOIN contracts c ON a.id = c.agent_id AND c.status != 'cancelled'
        GROUP BY a.id
        ORDER BY total_volume DESC
    """).fetchall()

    district_stats = conn.execute("""
        SELECT p.district, COUNT(p.id) as properties_count,
               COUNT(CASE WHEN p.status = 'sold' THEN 1 END) as sold_count,
               COALESCE(SUM(CASE WHEN p.status = 'sold' THEN p.price_usd ELSE 0 END), 0) as total_sales
        FROM properties p
        GROUP BY p.district
        ORDER BY total_sales DESC
    """).fetchall()

    type_performance = conn.execute("""
        SELECT pt.name, COUNT(p.id) as total_count,
               COUNT(CASE WHEN p.status = 'sold' THEN 1 END) as sold_count,
               COALESCE(SUM(CASE WHEN p.status = 'sold' THEN p.price_usd ELSE 0 END), 0) as revenue
        FROM property_types pt
        LEFT JOIN properties p ON pt.id = p.type_id
        GROUP BY pt.id
    """).fetchall()

    metrics = {
        'total_revenue': conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM contracts WHERE status != 'cancelled'").fetchone()[0],
        'total_deals': conn.execute("SELECT COUNT(*) FROM contracts WHERE status != 'cancelled'").fetchone()[0],
        'total_collected': conn.execute("SELECT COALESCE(SUM(amount), 0) FROM payments").fetchone()[0],
        'total_debt': conn.execute("SELECT COALESCE(SUM(remaining_amount), 0) FROM contracts WHERE status != 'cancelled'").fetchone()[0],
    }

    conn.close()
    return render_template('analytics.html', agents=agents_perf, districts=district_stats, types=type_performance, metrics=metrics)


@app.route('/export/contracts-csv')
@login_required
@roles_required('admin', 'manager')
def export_contracts_csv():
    conn = get_db()
    contracts_rows = conn.execute("""
        SELECT c.contract_number, c.contract_date, p.title as property, cl.full_name as client,
               c.total_amount, c.payment_type, c.initial_payment, c.remaining_amount, c.status
        FROM contracts c
        JOIN properties p ON c.property_id = p.id
        JOIN clients cl ON c.client_id = cl.id
        ORDER BY c.id DESC
    """).fetchall()
    conn.close()

    si = io.StringIO()
    cw = csv.writer(si)
    cw.writerow(['Shartnoma №', 'Sana', "Ko'chmas mulk", 'Xaridor', 'Jami summa ($)', "To'lov turi", "Boshlang'ich ($)", 'Qoldiq ($)', 'Holati'])
    for c in contracts_rows:
        cw.writerow([c['contract_number'], c['contract_date'], c['property'], c['client'], c['total_amount'], c['payment_type'], c['initial_payment'], c['remaining_amount'], c['status']])

    output = io.BytesIO(si.getvalue().encode('utf-8-sig'))
    return send_file(output, mimetype='text/csv', as_attachment=True, download_name=f'Shartnomalar_Hisoboti_{datetime.now().strftime("%Y%m%d")}.csv')


# ----------------- 7. USERS MANAGEMENT (ADMIN ONLY) ----------------- #

@app.route('/users')
@login_required
@roles_required('admin')
def users():
    conn = get_db()
    user_list = conn.execute("""
        SELECT u.*, a.commission_rate
        FROM users u
        LEFT JOIN agents a ON u.id = a.user_id
        ORDER BY u.id ASC
    """).fetchall()
    conn.close()
    return render_template('users.html', users=user_list)


@app.route('/users/add', methods=['POST'])
@login_required
@roles_required('admin')
def add_user():
    username = (request.form.get('username') or '').strip().lower()
    full_name = (request.form.get('full_name') or '').strip()
    password = request.form.get('password') or ''
    role = request.form.get('role', 'agent')
    email = (request.form.get('email') or '').strip()
    phone = (request.form.get('phone') or '').strip()
    commission_rate = _parse_float(request.form.get('commission_rate'), 2.0)

    if role not in ('admin', 'manager', 'agent') or len(password) < 6 or not username:
        flash("Ma'lumotlar to'liq emas yoki parol 6 belgidan qisqa.", "danger")
        return redirect(url_for('users'))

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        pw_hash = generate_password_hash(password, method='pbkdf2:sha256')
        cur = conn.execute("""
            INSERT INTO users (username, password_hash, full_name, role, email, phone, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 1)
        """, (username, pw_hash, full_name or _role_display(role), role, email, phone))
        uid = cur.lastrowid

        if role == 'agent':
            conn.execute("""
                INSERT INTO agents (user_id, commission_rate, hire_date, phone)
                VALUES (?, ?, ?, ?)
            """, (uid, commission_rate, date.today().strftime('%Y-%m-%d'), phone))

        conn.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('ADD_USER', 'users', ?, ?)",
            (uid, f"Admin yangi foydalanuvchi qo'shdi: {username} ({_role_display(role)})")
        )
        conn.commit()
        flash(f"Foydalanuvchi '{username}' muvaffaqiyatli yaratildi.", "success")
    except sqlite3.IntegrityError:
        conn.rollback()
        flash("Bu login allaqachon mavjud!", "warning")
    finally:
        conn.close()

    return redirect(url_for('users'))


@app.route('/users/<int:user_id>/toggle', methods=['POST'])
@login_required
@roles_required('admin')
def toggle_user_active(user_id):
    if user_id == session['user']['id']:
        flash("O'zingizning hisobingizni bloklay olmaysiz!", "warning")
        return redirect(url_for('users'))

    conn = get_db()
    u = conn.execute("SELECT is_active, username FROM users WHERE id = ?", (user_id,)).fetchone()
    if u:
        new_state = 0 if u['is_active'] else 1
        conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_state, user_id))
        conn.execute(
            "INSERT INTO audit_logs (action, entity_name, entity_id, details) VALUES ('TOGGLE_USER', 'users', ?, ?)",
            (user_id, f"Foydalanuvchi {u['username']} holati -> {'Faol' if new_state else 'Bloklangan'}")
        )
        conn.commit()
        flash(f"Foydalanuvchi '{u['username']}' holati yangilandi.", "info")
    conn.close()
    return redirect(url_for('users'))


# ----------------- 8. DATABASE SCHEMA & ADMIN MAINTENANCE ----------------- #

@app.route('/database-schema')
@login_required
@roles_required('admin')
def database_schema():
    conn = get_db()

    tables_info = {}
    table_names = ['users', 'property_types', 'properties', 'property_images', 'clients', 'agents', 'contracts', 'payments', 'inquiries', 'audit_logs']

    for t in table_names:
        cols = conn.execute(f"PRAGMA table_info({t})").fetchall()
        count = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        tables_info[t] = {
            'columns': cols,
            'count': count
        }

    audit_logs = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 15").fetchall()
    conn.close()

    return render_template('db_schema.html', tables=tables_info, logs=audit_logs)


@app.route('/admin/reset-database', methods=['POST'])
@login_required
@roles_required('admin')
def admin_reset_database():
    reset_db_clean()
    flash("Ma’lumotlar bazasi to‘liq tozalandi (0 holatiga keltirildi). Barcha statistika toza va real ma’lumotlarni kiritishga tayyor!", "success")
    return redirect(url_for('dashboard'))


@app.route('/admin/seed-demo', methods=['POST'])
@login_required
@roles_required('admin')
def admin_seed_demo():
    seed_sample_properties_only()
    flash("Namunaviy ko‘chmas mulk obyektlari katalogga muvaffaqiyatli yuklandi.", "info")
    return redirect(url_for('dashboard'))


# ----------------- 9. API ENDPOINTS ----------------- #

@app.route('/api/properties/<int:prop_id>')
@login_required
def api_property(prop_id):
    conn = get_db()
    prop = conn.execute("""
        SELECT p.*, pt.name as type_name
        FROM properties p
        JOIN property_types pt ON p.type_id = pt.id
        WHERE p.id = ?
    """, (prop_id,)).fetchone()
    if prop:
        data = dict(prop)
        imgs = [r['image_url'] for r in conn.execute(
            "SELECT image_url FROM property_images WHERE property_id = ? ORDER BY is_primary DESC, id ASC",
            (prop_id,)
        ).fetchall()]
        if not imgs and data.get('image_url'):
            imgs = [data['image_url']]
        data['images'] = imgs
        conn.close()
        return jsonify(data)
    conn.close()
    return jsonify({'error': 'Not found'}), 404


# Ensure DB tables and default roles exist even when imported by WSGI (Gunicorn / Waitress)
init_db()
seed_default_roles()

if __name__ == '__main__':
    seed_sample_properties_only()
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', '0') == '1'
    print("==================================================================")
    print(" RealEstate Pro - Ko'chmas Mulk Savdosi Axborot Tizimi ishga tushdi")
    print(f" Manzil: http://{host}:{port}")
    print("==================================================================")
    app.run(host=host, port=port, debug=debug)
