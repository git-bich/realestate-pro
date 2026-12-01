# 🌐 Saytni Hosting Qilish va Domen Ulash Qo‘llanmasi

Ushbu loyiha **WSGI (`wsgi.py`)**, **`ProxyFix`**, **`Procfile`**, **`render.yaml`**, **`Dockerfile`** va **`/health`** endpointi bilan to‘liq hosting va domen ulashga tayyor holatga keltirilgan.

---

## 1-variant: Bepul Bulutli Hosting (Render.com) + Domen Ulash

1. Loyiha fayllarini GitHub repozitoriyangizga yuklang.
2. [Render.com](https://render.com) saytida **New → Blueprint** (yoki **Web Service**) ni tanlang (`render.yaml` avtomatik o‘qiladi):
   - **Build Command:** `pip install -r requirements.txt && python database.py`
   - **Start Command:** `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 wsgi:application`
   - **Health Check Path:** `/health`
3. Sayt ishga tushgach, sizga `https://realestate-pro-uz.onrender.com` kabi tayyor havola beriladi.
4. **O‘z domeningizni (`.uz` / `.com`) ulash:**
   - Render → **Settings → Custom Domains → Add Custom Domain** bo‘limiga domeningizni yozing (masalan: `mulksavdo.uz`).
   - Domen registratoringiz (masalan: `ahost.uz`, `eskiz.uz`, `namecheap`, `cloudflare`) DNS panelida:
     - `CNAME` yozuvini qo‘shing: `www` → `realestate-pro-uz.onrender.com`
     - `A` yozuvini qo‘shing (yoki Cloudflare CNAME flattening): `@` → Render bergan IP manzilga.
   - HTTPS SSL sertifikati avtomatik ulanadi.

---

## 2-variant: PythonAnywhere Hosting (Git shart emas, ZIP orqali)

1. [PythonAnywhere.com](https://www.pythonanywhere.com) da bepul hisob oching.
2. **Files** bo‘limidan loyihani yuklang va Bash konsolda:
   ```bash
   pip install --user flask werkzeug waitress python-docx
   python database.py
   ```
3. **Web → Add a new web app → Manual configuration → Python 3.12** ni tanlang.
4. WSGI faylida loyiha papkasini ko‘rsating va `from wsgi import application` deb ulang.
5. **Static files** qismiga `/static/` → `/home/username/loyiha/static` qo‘shing.

---

## 3-variant: VPS Server (Ubuntu) + Nginx / Caddy + Domen (`.uz`)

1. Serverga fayllarni yuklang (`/var/www/realestate-pro`), so‘ng:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   python database.py
   gunicorn --bind 127.0.0.1:5000 --workers 2 --threads 4 wsgi:application
   ```
2. `deploy/Caddyfile.example` yoki `deploy/nginx_domain.conf.example` namunasidan foydalanib domeningizni ulang.
3. Domen DNS sozlamalarida `A` yozuvini server IP manziliga yo‘naltiring:
   - `@` → `SERVER_IP`
   - `www` → `SERVER_IP`
4. Certbot bilan bepul SSL oling:
   ```bash
   sudo certbot --nginx -d sizning-domeningiz.uz -d www.sizning-domeningiz.uz
   ```

---

## 4-variant: To‘g‘ridan-to‘g‘ri Windows Kompyuteringizdan Domen Ulash (Cloudflare Tunnel)

1. `run.bat` orqali saytni ishga tushiring (`waitress` server `0.0.0.0:5000` portda ishlaydi).
2. `cloudflared` dasturini o‘rnating va Cloudflare hisobingizdagi domenni bog‘lang:
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:5000
   ```
   Yoki doimiy domen uchun: `cloudflared tunnel route dns my-tunnel sizning-domeningiz.uz`.
