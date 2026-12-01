# RealEstate Pro — Ko‘chmas Mulk Savdosi Axborot Tizimi va Rasmiy Web-Sayti

Ushbu loyiha ko‘chmas mulk savdosini avtomatlashtirilgan hisobga olish, ko‘chmas mulk obyektlarini qidirish va boshqarish, mijozlar bazasi, savdo shartnomalari hamda to‘lovlar monitoringiga mo‘ljallangan to‘liq ishchi tizimdir.

---

## 🌐 Tizim Tarkibi va Asosiy Imkoniyatlar

1. **Rasmiy Ommaviy Veb-Sayt (`/`)**:
   - Sayt manziliga kirganda ochiladigan asosiy sahifa.
   - Ko‘p parametrli qidiruv (so‘z, toifa, tuman, xonalar soni, narx diapazoni).
   - Sotuvdagi obyektlar vitrinasi, ko‘p rasmli galereya va mijoz arizalarini qabul qilish (`/inquiry`).

2. **Xavfsiz Autentifikatsiya va Rollar Boshqaruvi (`/login`, `/register`, `/users`)**:
   - PBKDF2-SHA256 xeshlangan parollar, ro‘yxatdan o‘tish (`/register`) va sessiya himoyasi.
   - **Administrator**: Barcha modullar, foydalanuvchilarni boshqarish (`/users`), o‘chirish huquqi, MB arxitekturasi va Audit jurnali.
   - **Savdo Menejeri**: Savdo analitikasi (`/analytics`), barcha agentlar shartnomalari va CSV eksport.
   - **Rieltor**: Shaxsiy savdo kabineti, faqat o‘z shartnomalari, to‘lovlari va komissiyasi.

3. **Ko‘chmas Mulklar, Shartnomalar va To‘lovlar**:
   - Mulk qo‘shish va tahrirlashda fayl orqali bir nechta foto-material yuklash (`static/uploads/properties/`).
   - ACID tranzaksiyalari bilan himoyalangan shartnoma rasmiylashtirish (`available` → `reserved` / `sold`).
   - To‘lov qabul qilishda qoldiq summani real vaqt rejimida qayta hisoblash.
   - A4 formatda shartnoma (`/contracts/<id>/print`) va kvitansiya (`/payments/<id>/receipt`) chop etish.
   - Kompyuter, planshet va mobil ekranlar uchun to‘liq moslashuvchan (responsive) interfeys.

---

## 🚀 Ishga Tushirish

### Lokal (Windows):
**`run.bat`** faylini ikki marta bosing (`waitress` WSGI serveri `http://127.0.0.1:5000` manzilda ishga tushadi).

### Hosting va Domen Ulash:
Batafsil qadamlar [HOSTING_VA_DOMEN_QOLANMA.md](HOSTING_VA_DOMEN_QOLANMA.md) faylida keltirilgan:
- `wsgi.py`, `Procfile`, `render.yaml`, `Dockerfile`, `.env.example`
- `deploy/Caddyfile.example` va `deploy/nginx_domain.conf.example`
- `/health` endpointi

---

## 🧪 Testlash
```bash
python test_app.py -v
```
