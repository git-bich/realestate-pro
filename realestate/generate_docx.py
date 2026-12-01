import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn
import os

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Set cell padding in twips."""
    tcPr = cell._element.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{m}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)

def set_cell_shading(cell, color_hex):
    """Set cell background color."""
    shading_xml = f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>'
    cell._element.get_or_add_tcPr().append(parse_xml(shading_xml))

def set_table_borders(table, color="CCCCCC", sz="4", val="single"):
    """Set subtle modern borders for table."""
    tblPr = table._element.xpath('w:tblPr')
    if tblPr:
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>\n'
            f'  <w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>\n'
            f'  <w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>\n'
            f'  <w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>\n'
            f'  <w:left w:val="none"/>\n'
            f'  <w:right w:val="none"/>\n'
            f'  <w:insideV w:val="none"/>\n'
            f'</w:tblBorders>'
        )
        tblPr[0].append(borders)

def format_table_headers(table, col_widths, headers, bg_color="1E3A8A"):
    """Format table header row with custom styling."""
    hdr_cells = table.rows[0].cells
    for i, title in enumerate(headers):
        hdr_cells[i].text = title
        hdr_cells[i].width = col_widths[i]
        set_cell_shading(hdr_cells[i], bg_color)
        set_cell_margins(hdr_cells[i], top=120, bottom=120, left=140, right=140)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in p.runs:
            run.font.bold = True
            run.font.name = 'Arial'
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(255, 255, 255)

def style_data_row(row, col_widths, align_center_first=True, is_even=False):
    """Style data rows with clean padding and zebra striping."""
    bg_color = "F8FAFC" if is_even else "FFFFFF"
    for i, cell in enumerate(row.cells):
        cell.width = col_widths[i]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(cell, top=90, bottom=90, left=140, right=140)
        if bg_color != "FFFFFF":
            set_cell_shading(cell, bg_color)
        p = cell.paragraphs[0]
        if align_center_first and i == 0:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in p.runs:
            run.font.name = 'Arial'
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(30, 41, 59)

def generate_technical_specification():
    doc = docx.Document()

    # Set page margins (standard 2 cm / 0.79 inch)
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # Document Header / Title
    p_title_pre = doc.add_paragraph()
    p_title_pre.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_pre = p_title_pre.add_run("DASTURIY TA’MINOTNI ISHLAB CHIQISH UCHUN\n")
    r_pre.font.name = 'Arial'
    r_pre.font.size = Pt(13)
    r_pre.font.bold = True
    r_pre.font.color.rgb = RGBColor(30, 58, 138)

    r_title = p_title_pre.add_run("TEXNIK TOPSHIRIQ")
    r_title.font.name = 'Arial'
    r_title.font.size = Pt(16)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(15, 23, 42)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run("Loyiha: Interfeysli ko'chmas mulk savdosini avtomatlashtirilgan hisobga olish uchun ma'lumotlar bazasini loyihalash va ishlab chiqish")
    r_sub.font.name = 'Arial'
    r_sub.font.size = Pt(11)
    r_sub.font.italic = True
    r_sub.font.bold = True
    r_sub.font.color.rgb = RGBColor(71, 85, 105)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    def add_section_header(num_text, title_text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run_num = p.add_run(num_text + " ")
        run_num.font.name = 'Arial'
        run_num.font.size = Pt(12)
        run_num.font.bold = True
        run_num.font.color.rgb = RGBColor(30, 58, 138)

        run_title = p.add_run(title_text)
        run_title.font.name = 'Arial'
        run_title.font.size = Pt(12)
        run_title.font.bold = True
        run_title.font.color.rgb = RGBColor(15, 23, 42)
        return p

    def add_subsection_header(num_text, title_text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(f"{num_text}. {title_text}")
        run.font.name = 'Arial'
        run.font.size = Pt(10.5)
        run.font.bold = True
        run.font.color.rgb = RGBColor(30, 41, 59)
        return p

    def add_body_p(text, bold_prefix=None):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            rb = p.add_run(bold_prefix)
            rb.font.name = 'Arial'
            rb.font.size = Pt(10)
            rb.font.bold = True
            rb.font.color.rgb = RGBColor(15, 23, 42)
        r = p.add_run(text)
        r.font.name = 'Arial'
        r.font.size = Pt(10)
        r.font.color.rgb = RGBColor(51, 65, 85)
        return p

    def add_bullet_p(text, bold_prefix=None):
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.15
        if bold_prefix:
            rb = p.add_run(bold_prefix)
            rb.font.name = 'Arial'
            rb.font.size = Pt(10)
            rb.font.bold = True
            rb.font.color.rgb = RGBColor(15, 23, 42)
        r = p.add_run(text)
        r.font.name = 'Arial'
        r.font.size = Pt(10)
        r.font.color.rgb = RGBColor(51, 65, 85)
        return p

    # 1. UMUMIY MA'LUMOTLAR
    add_section_header("1.", "Umumiy ma’lumotlar")
    
    add_subsection_header("1.1", "Dasturiy ta’minot nomi")
    add_body_p(
        "“RealEstate Pro” — Ko'chmas mulk savdosini avtomatlashtirilgan hisobga olish, ko'chmas mulk obyektlari, "
        "mijozlar, oldi-sotdi shartnomalari hamda to'lovlar monitoringini yuritishga mo‘ljallangan zamonaviy axborot tizimi."
    )

    add_subsection_header("1.2", "Dasturni ishlab chiqish maqsadi")
    add_body_p("Dasturiy ta’minotni ishlab chiqishdan asosiy maqsad:")
    add_bullet_p("Ko'chmas mulk obyektlari (turar-joy, noturar-joy, kottejlar, yer uchastkalari) haqidagi ma'lumotlarni markazlashtirilgan relyatsion ma'lumotlar bazasida yuritish.")
    add_bullet_p("Ko'chmas mulk obyektlarining savdo holatlarini (Sotuvda, Band qilingan, Sotilgan) avtomatlashtirilgan tarzda nazorat qilish.")
    add_bullet_p("Xaridorlar va sotuvchilar (mijozlar) ma'lumotlar bazasini tizimlashtirish va aloqalar tarixini yuritish.")
    add_bullet_p("Oldi-sotdi shartnomalari, to'lov shartlari (100% to'lov, bo'lib to'lash, ipoteka) va qarzdorliklar hisobini avtomatlashtirish.")
    add_bullet_p("Rieltorlar (savdo agentlari) faoliyatini, savdo samaradorligini va hisoblangan komissiyalarni monitoring qilish.")
    add_bullet_p("Ko'chmas mulk obyektlarini maydoni, narxi, xonalar soni, manzili va turi bo'yicha ko'p parametrli tezkor qidirish va filtrlash imkoniyatini yaratish.")
    add_bullet_p("Savdo dinamikasi, moliyaviy tushumlar va qarzdorliklar bo'yicha tahliliy va statistik hisobotlarni avtomatik shakllantirish.")
    add_bullet_p("Inson omili sababli yuzaga keladigan xatoliklarni bartaraf etish hamda qog'ozbozlik sarf-xarajatlarini minimallashtirish.")

    add_subsection_header("1.3", "Dasturdan foydalanuvchilar")
    add_bullet_p(" tizim konfiguratsiyasi, foydalanuvchilar hisob yozuvlari, rollar, ma'lumotlar bazasining xavfsizligi va zaxira nusxalarini to'liq boshqaradi.", "Administrator —")
    add_bullet_p(" savdo jarayonlari, tuzilgan shartnomalar, moliyaviy oqimlar, rieltorlar ko'rsatkichlari va umumiy tahliliy hisobotlarni nazorat qiladi.", "Savdo bo‘limi boshlig‘i (Menejer) —")
    add_bullet_p(" yangi obyektlar va mijozlar ma'lumotlarini kiritadi, savdo shartnomalarini rasmiylashtiradi, to'lov kvitansiyalarini ro'yxatga oladi.", "Rieltor (Savdo agenti) —")
    add_bullet_p(" shartnomalar bo'yicha kelib tushgan to'lovlarni tasdiqlaydi, qoldiq to'lovlar va qarzdorliklar monitoringini amalga oshiradi.", "Hisobchi (Kassir) —")
    add_bullet_p(" tizim interfeysi orqali sotuvdagi erkin mulklar katalogini ko'rish, narxlar va qulayliklar bilan tanishish imkoniyatiga ega.", "Mijoz (Mehmon) —")

    # 2. FUNKSIONAL TALABLAR
    add_section_header("2.", "Dasturiy ta’minotga qo‘yiladigan funksional talablar")
    add_body_p("Dasturiy ta’minot o'z faoliyati davomida quyidagi asosiy funksional vazifalarni to'liq bajarishi lozim:")

    tbl2 = doc.add_table(rows=1, cols=3)
    tbl2.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl2)
    col_w2 = [Inches(0.6), Inches(2.2), Inches(4.0)]
    format_table_headers(tbl2, col_w2, ["№", "Funksional talab", "Tavsifi"])

    f_reqs = [
        ("1", "Foydalanuvchilarni autentifikatsiya qilish", "Xodimlarni login va xeshlangan parol orqali tizimga xavfsiz kiritish hamda sessiyani boshqarish"),
        ("2", "Rolli ruxsat tizimi (RBAC)", "Foydalanuvchi roliga (Admin, Menejer, Rieltor, Hisobchi) qarab ma'lumotlarni ko'rish va o'zgartirish huquqlarini cheklash"),
        ("3", "Ko'chmas mulklar hisobi (CRUD)", "Yangi mulk obyektlarini (turi, xonalar soni, maydoni, qavati, manzili, narxi, kadastr raqami) qo'shish, tahrirlash va o'chirish"),
        ("4", "Statuslarni avtomatik boshqarish", "Mulk holatlarini avtomatik o'zgartirish: 'Sotuvda', 'Band qilingan', 'Sotilgan'"),
        ("5", "Mijozlar bazasini yuritish (CRM)", "Xaridorlar va mulk egalarining pasport ma'lumotlari, JSHSHIR, aloqa vositalari va so'rovlar tarixini qayd etish"),
        ("6", "Savdo shartnomalarini rasmiylashtirish", "Oldi-sotdi bitimlarini shakllantirish, mulk, mijoz va rieltorni o'zaro bog'lash, to'lov turini belgilash"),
        ("7", "To'lovlar hisobi va monitoring", "Boshlang'ich va bo'lib to'lanadigan to'lovlarni qabul qilish, shartnoma qoldig'ini avtomatik qayta hisoblash"),
        ("8", "Ko'p parametrli qidiruv va filtrlash", "Mulk turi, tuman, narx diapazoni, xonalar soni va statusi bo'yicha lahzali filtrlash"),
        ("9", "Hujjatlar generatori (Chop etish)", "Shartnoma dalolatnomasi, to'lov kvitansiyasi va qabul qilish aktlarini avtomatik chop etishga tayyorlash"),
        ("10", "Analitik va statistik hisobotlar", "Oylik tushumlar dinamikasi, mulk turlari bo'yicha taqsimot, rieltorlar reytingi diagrammalarini shakllantirish"),
        ("11", "Tizim harakatlari jurnali (Audit Log)", "Muhim o'zgarishlar (shartnoma bekor qilinishi, narx o'zgarishi, to'lov qabul qilinishi) tarixini xavfsiz saqlash")
    ]
    for idx, (n, name, desc) in enumerate(f_reqs):
        row = tbl2.add_row()
        row.cells[0].text = n
        row.cells[1].text = name
        row.cells[2].text = desc
        style_data_row(row, col_w2, is_even=(idx % 2 == 1))

    # 3. TEXNIK TALABLAR
    add_section_header("3.", "Texnik talablar")
    add_body_p("Dasturiy ta’minotni ishlab chiqishda zamonaviy, xavfsiz va kengaytirish imkoniyati yuqori bo'lgan quyidagi texnologiyalar stekidan foydalaniladi:")

    tbl3 = doc.add_table(rows=1, cols=3)
    tbl3.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl3)
    col_w3 = [Inches(1.8), Inches(2.2), Inches(2.8)]
    format_table_headers(tbl3, col_w3, ["Komponent", "Texnologiya", "Xususiyatlari va vazifasi"])

    tech_reqs = [
        ("Frontend qismi", "HTML5, CSS3, JavaScript (ES6+)", "Standartlarga mos, zamonaviy veb-interfeys tuzilmasi va mantiq"),
        ("Interfeys kutubxonasi", "Bootstrap 5.3, FontAwesome 6", "Moslashuvchan (Responsive) dizayn, zamonaviy UI komponentlar va piktogrammalar"),
        ("Grafik va vizualizatsiya", "Chart.js", "Savdo dinamikasi va analitik diagrammalarni interaktiv aks ettirish"),
        ("Backend dasturlash tili", "Python 3.10+", "Yuqori unumdorlik, barqarorlik va algoritmlar xavfsizligi"),
        ("Backend veb-freymvork", "Flask (WSGI / REST API)", "Yengil, moslashuvchan arxitektura, marshrutlash va API integratsiyasi"),
        ("Ma’lumotlar bazasi (MB)", "SQLite3 / PostgreSQL", "Relyatsion tuzilma, ACID talablariga muvofiqlik, tezkor indeksatsiya"),
        ("Ma'lumotlar xavfsizligi", "Werkzeug Security / Hashing", "Parollarni xavfsiz tuzli xeshlash (PBKDF2/SHA-256)"),
        ("Brauzerlar muvofiqligi", "Chrome, Firefox, Edge, Safari", "Cross-browser va cross-platform to'liq moslik"),
        ("Operatsion tizim", "Windows 10/11, Linux, macOS", "Turli operatsion muhitlarda mustaqil ishlay olish")
    ]
    for idx, (comp, tech, feat) in enumerate(tech_reqs):
        row = tbl3.add_row()
        row.cells[0].text = comp
        row.cells[1].text = tech
        row.cells[2].text = feat
        style_data_row(row, col_w3, align_center_first=False, is_even=(idx % 2 == 1))

    # 4. MA'LUMOTLAR BAZASIGA QO'YILADIGAN TALABLAR
    add_section_header("4.", "Ma’lumotlar bazasiga qo‘yiladigan talablar")
    add_body_p(
        "Ma'lumotlar bazasi 3-normal shakl (3NF) talablariga to'liq javob berishi, ma'lumotlar ortiqchaligi (redundancy) "
        "va anomaliyalardan holi bo'lishi lozim. Tizimda quyidagi asosiy jadvallar va relyatsion bog'lanishlar yaratiladi:"
    )

    tbl4 = doc.add_table(rows=1, cols=3)
    tbl4.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl4)
    col_w4 = [Inches(1.5), Inches(3.2), Inches(2.1)]
    format_table_headers(tbl4, col_w4, ["Jadval nomi", "Asosiy maydonlar (Atributlar)", "Vazifasi / Bog'lanishlar"])

    db_tables = [
        ("users", "user_id (PK), username, password_hash, full_name, role, email, phone, created_at, is_active", "Tizim foydalanuvchilari va ularning rollari"),
        ("property_types", "type_id (PK), type_name, type_code, description", "Ko'chmas mulk toifalari (Kvartira, Hovli, Noturar joy)"),
        ("properties", "property_id (PK), title, type_id (FK), address, city, district, rooms, area_sqm, floor, total_floors, price, currency, status, cadastre_number, description, image_url, created_at", "Ko'chmas mulk obyektlari reestri (1:N bog'lanish property_types bilan)"),
        ("clients", "client_id (PK), full_name, phone, email, passport_serial, pinfl, address, client_type, notes, created_at", "Mijozlar (xaridorlar va sotuvchilar) ro'yxati"),
        ("agents", "agent_id (PK), user_id (FK), commission_rate, hire_date, total_deals", "Rieltorlar ma'lumotlari va shaxsiy komissiya foizlari"),
        ("contracts", "contract_id (PK), contract_number, property_id (FK), client_id (FK), agent_id (FK), contract_date, total_amount, payment_type, initial_payment, remaining_amount, status, notes", "Oldi-sotdi savdo shartnomalari (Bog'lanish: properties, clients, agents)"),
        ("payments", "payment_id (PK), contract_id (FK), payment_date, amount, payment_method, receipt_number, notes, created_by", "Shartnomalar bo'yicha to'lovlar monitoringi"),
        ("audit_logs", "log_id (PK), user_id (FK), action_type, entity_name, entity_id, timestamp, details", "Tizim xavfsizligi va amallar tarixi")
    ]
    for idx, (tname, fields, purpose) in enumerate(db_tables):
        row = tbl4.add_row()
        row.cells[0].text = tname
        row.cells[1].text = fields
        row.cells[2].text = purpose
        style_data_row(row, col_w4, align_center_first=False, is_even=(idx % 2 == 1))

    add_body_p(
        "Jadvallar o‘rtasida Primary Key (PK) va Foreign Key (FK) orqali mantiqiy yaxlitlik (Referential Integrity) "
        "va kaskadli nazorat (ON DELETE RESTRICT / CASCADE) qat'iy o‘rnatilishi ta'minlanadi."
    )

    # 5. FOYDALANUVCHI INTERFEYSIGA QO'YILADIGAN TALABLAR
    add_section_header("5.", "Foydalanuvchi interfeysiga qo‘yiladigan talablar")
    add_body_p("Dastur interfeysi zamonaviy UX/UI tamoyillari asosida ishlab chiqilib, intuitiv tushunarli, tez yuklanuvchi va quyidagi sahifalardan tashkil topadi:")
    add_bullet_p(" Foydalanuvchining shaxsiy kabinetiga xavfsiz kirish oynasi.", "Tizimga kirish oynasi (Login) —")
    add_bullet_p(" Jami ko'chmas mulklar, faol shartnomalar, umumiy tushum, qarzdorliklar, oylik dinamika grafigi va so'nggi bitimlar vitrinasi.", "Boshqaruv paneli (Dashboard) —")
    add_bullet_p(" Obyektlarni karta va jadval shaklida ko'rish, ko'p parametrli filtrlar (narx, tuman, xona, maydon) hamda tezkor qidiruv.", "Ko'chmas mulklar katalogi —")
    add_bullet_p(" Yangi obyektning texnik parametrlari, kadastr ma'lumotlari va rasmlarini yuklash modali.", "Obyekt qo'shish va tahrirlash oynasi —")
    add_bullet_p(" Xaridorlar ro'yxati, ularning shartnomalar tarixi va yangi mijoz qo'shish formasi.", "Mijozlar bazasi (CRM) —")
    add_bullet_p(" Yangi shartnoma tuzish, to'lov turi (bo'lib to'lash/naqd), dastlabki to'lov va qoldiq hisobini yuritish oynasi.", "Savdo shartnomalari sahifasi —")
    add_bullet_p(" Rasmiy blankada muhr va imzolar bilan tayyorlangan shartnoma hujjati va to'lov kvitansiyasini qog'ozga chiqarish / PDF shakliga o'tkazish.", "Shartnoma va to'lov kvitansiyasini chop etish oynasi —")
    add_bullet_p(" Barcha tranzaksiyalar, to'lov turlari bo'yicha saralash va yangi to'lov qabul qilish.", "To'lovlar hisobi va monitoringi —")
    add_bullet_p(" Savdo hajmi, oylik o'sish, agentlar reytingi va kutilayotgan tushumlar bo'yicha tahliliy hisobotlar.", "Hisobotlar va analitika sahifasi —")
    add_bullet_p(" Tizimning relyatsion tuzilishi, jadvallar aloqalari va tushuntirishlari aks etgan arxitektura oynasi.", "Ma'lumotlar bazasi arxitekturasi va ER-diagrammasi —")
    add_bullet_p(" Tizim xodimlari ro'yxati, ularning rollari va faollik holatini sozlash.", "Foydalanuvchilarni boshqarish sahifasi —")

    # 6. XAVFSIZLIK TALABLARI
    add_section_header("6.", "Xavfsizlik talablari")
    add_bullet_p("Foydalanuvchilar tizimga kirishda takrorlanmas login va murakkab parol orqali autentifikatsiyadan o‘tishi shart.")
    add_bullet_p("Rolli boshqaruv: har bir foydalanuvchi faqat o‘z vakolati doirasidagi ma’lumotlarni ko‘rishi va tahrirlashi mumkin (RBAC).")
    add_bullet_p("Barcha foydalanuvchilar parollari ma'lumotlar bazasida ochiq holda saqlanmaydi, balki Werkzeug xavfsiz kriptografik xesh algoritmi (PBKDF2-HMAC-SHA256) asosida saqlanadi.")
    add_bullet_p("SQL Injection xurujlarining oldini olish maqsadida barcha MB so‘rovlari parametrlashtirilgan (Parameterized Queries / Prepared Statements) usulida bajariladi.")
    add_bullet_p("XSS (Cross-Site Scripting) va CSRF hujumlariga qarshi HTML-kodlarni avtomatik ekranlashtirish (escaping) va CSRF-tokenlardan foydalaniladi.")
    add_bullet_p("Ma’lumotlar bazasining kunlik va haftalik avtomatlashtirilgan zaxira nusxalari (backup) yaratilishi kafolatlanadi.")

    # 7. NOFUNKSIONAL TALABLAR
    add_section_header("7.", "Nofunksional talablar")
    tbl7 = doc.add_table(rows=1, cols=3)
    tbl7.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl7)
    col_w7 = [Inches(0.6), Inches(2.0), Inches(4.2)]
    format_table_headers(tbl7, col_w7, ["№", "Talab nomi", "Tavsifi"])

    non_func = [
        ("1", "Ishonchlilik (Reliability)", "Tizim yiliga 99.5% uzluksiz ishlash ko'rsatkichiga ega bo'lishi va nosozliklarga bardoshliligi"),
        ("2", "Samaradorlik va Tezkorlik", "Oddiy ma'lumotlar so'roviga javob qaytarish vaqti 1.0 soniyadan oshmasligi kerak"),
        ("3", "Xavfsizlik (Security)", "Ruxsatsiz kirishlardan himoyalanish va tranzaksiyalarning yaxlitligini ta'minlash"),
        ("4", "Qulaylik (Usability / UX)", "Interfeys intuitiv, zamonaviy, ranglar balansi professional va o'rganish uchun oson bo'lishi"),
        ("5", "Kengaytirish imkoniyati", "Kelajakda qo'shimcha modullar (masalan, SMS-xabarnoma, to'lov tizimlari) oson integratsiya qilinishi"),
        ("6", "Moslashuvchanlik (Responsiveness)", "Katta monitorlar, noutbuklar, planshetlar va smartfonlar ekranlariga to'liq moslashish"),
        ("7", "Ma'lumotlarni tiklash (Recovery)", "Dasturiy yoki texnik nosozlik sodir bo'lganda so'nggi zaxira nusxadan 15 daqiqa ichida tiklanishi")
    ]
    for idx, (n, name, desc) in enumerate(non_func):
        row = tbl7.add_row()
        row.cells[0].text = n
        row.cells[1].text = name
        row.cells[2].text = desc
        style_data_row(row, col_w7, is_even=(idx % 2 == 1))

    # 8. ISHLAB CHIQISH BOSQICHLARI
    add_section_header("8.", "Dasturiy ta’minotni ishlab chiqish bosqichlari")
    tbl8 = doc.add_table(rows=1, cols=3)
    tbl8.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl8)
    col_w8 = [Inches(0.6), Inches(2.4), Inches(3.8)]
    format_table_headers(tbl8, col_w8, ["№", "Bosqichlar", "Bajariladigan ishlar"])

    phases = [
        ("1", "Talablarni tahlil qilish", "Ko'chmas mulk agentligi biznes-jarayonlari, xaridorlar va hisob-kitob talablarini chuqur o'rganish"),
        ("2", "MB va tizim arxitekturasini loyihalash", "Konseptual, mantiqiy va fizik relyatsion MB sxemasini ishlab chiqish, ER-diagramma yaratish"),
        ("3", "UI/UX dizaynini ishlab chiqish", "Foydalanuvchi interfeysi maketlari, komponentlar va responsiv adaptatsiyani shakllantirish"),
        ("4", "Backend va Frontend dasturlash", "Python Flask server qismi, SQLite/PostgreSQL MB va JavaScript interaktiv funksiyalarini yaratish"),
        ("5", "Modulli va kompleks testlash", "Funksional, xavfsizlik, yuklama va turli qurilmalardagi moslik testlarini o'tkazish"),
        ("6", "Joriy etish va ma'lumotlar bilan to'ldirish", "Dasturni ishchi serverga o'rnatish, boshlang'ich obyektlar va ma'lumotlar bilan to'ldirish"),
        ("7", "Hujjatlashtirish va topshirish", "Texnik topshiriq, ma'lumotlar bazasi pasporti va foydalanuvchi yo'riqnomasini tayyorlash")
    ]
    for idx, (n, name, desc) in enumerate(phases):
        row = tbl8.add_row()
        row.cells[0].text = n
        row.cells[1].text = name
        row.cells[2].text = desc
        style_data_row(row, col_w8, is_even=(idx % 2 == 1))

    # 9. TESTLASHGA QO'YILADIGAN TALABLAR
    add_section_header("9.", "Testlashga qo‘yiladigan talablar")
    add_body_p("Dasturiy ta’minot buyurtmachiga topshirilishi va ishga tushirilishidan oldin quyidagi sinovlardan to'liq o‘tkazilishi shart:")
    add_bullet_p("Foydalanuvchilarni ro‘yxatdan o‘tkazish va turli rollar (Admin, Rieltor, Menejer) bilan tizimga kirish xavfsizligini tekshirish.")
    add_bullet_p("Ko'chmas mulk obyektlarini qo‘shish, tahrirlash, o‘chirish va foto-materiallarni biriktirishni sinash.")
    add_bullet_p("Ko'p parametrli filtrlash va tezkor qidiruv mexanizmlarining aniqligini tekshirish.")
    add_bullet_p("Oldi-sotdi shartnomasini tuzishda mulk statusining avtomatik 'Sotilgan' yoki 'Band' holatiga o'tishini tekshirish.")
    add_bullet_p("To'lovlarni qabul qilish va shartnoma bo'yicha qoldiq summaning real vaqt rejimida qayta hisoblanishini sinash.")
    add_bullet_p("Bosib chiqarishga mo'ljallangan hujjatlar (shartnoma va to'lov kvitansiyalari) formatini tekshirish.")
    add_bullet_p("Ma’lumotlar bazasining tranzaksiyaviy yaxlitligi (ACID) va kaskadli yaxlitlik qoidalarini tekshirish.")
    add_bullet_p("Tizimning turli brauzerlar (Chrome, Edge, Firefox, Safari) va ekran o'lchamlari bo'yicha responsivligini tekshirish.")

    # 10. QABUL QILISH MEZONLARI
    add_section_header("10.", "Dasturiy ta’minotni qabul qilish mezonlari")
    add_body_p("Dasturiy ta’minot quyidagi talab va shartlar to'liq bajarilgandan so‘ng foydalanishga qabul qilinadi:")
    add_bullet_p("Texnik topshiriqda ko'rsatilgan barcha funksional va texnik talablar 100% amaliyotga tatbiq etilgan bo'lishi.")
    add_bullet_p("Ma’lumotlar bazasi normalizatsiya talablariga mos kelishi va relyatsion munosabatlar to'g'ri ishlashi.")
    add_bullet_p("Foydalanuvchi interfeysi zamonaviy, tezkor, o'zbek tilida sifatli va qulay (user-friendly) bo'lishi.")
    add_bullet_p("Xavfsizlik talablari, foydalanuvchilar rollari va ma'lumotlar yaxlitligi to'liq ta'minlangan bo'lishi.")
    add_bullet_p("Barcha test sinovlari ijobiy natijalar bilan yakunlangan bo'lishi.")
    add_bullet_p("Barcha zaruriy texnik hujjatlar, ko'rsatmalar va ma'lumotlar bazasi sxemalari taqdim etilgan bo'lishi.")

    # 11. TOPSHIRILADIGAN HUJJATLAR
    add_section_header("11.", "Topshiriladigan hujjatlar")
    add_body_p("Ishlab chiquvchi tomonidan buyurtmachiga quyidagi materiallar to'liq hajmda taqdim etiladi:")
    add_bullet_p("Dasturiy ta’minotning ishchi versiyasi va to'liq ochiq dasturiy kodi.")
    add_bullet_p("Ma’lumotlar bazasi fizik sxemasi, jadvallar tavsifi va ER-diagrammasi.")
    add_bullet_p("Dasturiy ta'minotni ishlab chiqish bo'yicha Texnik topshiriq (ushbu .docx hujjat).")
    add_bullet_p("Dasturni o‘rnatish, ishga tushirish va sozlash bo‘yicha texnik qo‘llanma.")
    add_bullet_p("Administrator va rieltorlar uchun batafsil foydalanuvchi yo‘riqnomasi.")
    add_bullet_p("Dasturiy sinov va testlash natijalari to'g'risidagi dalolatnoma.")

    # 12. AMALGA OSHIRISH MUDDATLARI
    add_section_header("12.", "Loyihani amalga oshirish muddatlari")
    tbl12 = doc.add_table(rows=1, cols=3)
    tbl12.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl12)
    col_w12 = [Inches(0.6), Inches(4.2), Inches(2.0)]
    format_table_headers(tbl12, col_w12, ["№", "Bajariladigan ish turi", "Rejalashtirilgan muddat"])

    time_schedule = [
        ("1", "Ko'chmas mulk savdosi talablarini o‘rganish va tahlil qilish", "3 kun"),
        ("2", "Ma'lumotlar bazasi relyatsion arxitekturasini loyihalash", "5 kun"),
        ("3", "Foydalanuvchi interfeysi (UI/UX) dizaynini yaratish", "5 kun"),
        ("4", "Backend (Flask) va Frontend dasturlash ishlari", "15 kun"),
        ("5", "Kompleks testlash, xatoliklarni bartaraf etish", "5 kun"),
        ("6", "Joriy etish, o'rnatish va boshlang'ich ma'lumotlarni kiritish", "2 kun"),
    ]
    for idx, (n, name, duration) in enumerate(time_schedule):
        row = tbl12.add_row()
        row.cells[0].text = n
        row.cells[1].text = name
        row.cells[2].text = duration
        style_data_row(row, col_w12, is_even=(idx % 2 == 1))

    # Total row
    row_tot = tbl12.add_row()
    row_tot.cells[0].text = ""
    row_tot.cells[1].text = "JAMI AMALGA OSHIRISH MUDDATI:"
    row_tot.cells[2].text = "35 kun"
    style_data_row(row_tot, col_w12)
    for c in row_tot.cells:
        for r in c.paragraphs[0].runs:
            r.font.bold = True
            r.font.color.rgb = RGBColor(30, 58, 138)
    set_cell_shading(row_tot.cells[1], "EEF2FF")
    set_cell_shading(row_tot.cells[2], "EEF2FF")

    add_body_p("Eslatma: Belgilangan muddatlar namunaviy bo‘lib, kelgusidagi qo‘shimcha talablarga ko‘ra tomonlar kelishuvi asosida o‘zgartirilishi mumkin.")

    # 13. TOMONLARNING MAS'ULIYATI
    add_section_header("13.", "Tomonlarning mas’uliyati")
    tbl13 = doc.add_table(rows=1, cols=3)
    tbl13.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl13)
    col_w13 = [Inches(0.6), Inches(2.2), Inches(4.0)]
    format_table_headers(tbl13, col_w13, ["№", "Tomon", "Asosiy majburiyati va mas’uliyati"])

    resp_data = [
        ("1", "Buyurtmachi", "Loyiha talablarini o'z vaqtida taqdim etish, oraliq natijalarni ko'rib chiqish va tayyor mahsulotni qabul qilish"),
        ("2", "Ishlab chiquvchi", "Dasturiy ta’minot va ma'lumotlar bazasini sifatli, xavfsiz va belgilangan muddatda to'liq ishlab chiqish"),
        ("3", "Testlovchi (QA)", "Dasturiy ta'minotning to‘g‘ri, xatosiz va xavfsiz ishlashini to'liq sinovdan o'tkazish"),
        ("4", "Tizim administratori", "Dasturni ishchi serverga o‘rnatish, zaxira nusxalarini yuritish va uzluksiz texnik qo‘llab-quvvatlash")
    ]
    for idx, (n, party, resp) in enumerate(resp_data):
        row = tbl13.add_row()
        row.cells[0].text = n
        row.cells[1].text = party
        row.cells[2].text = resp
        style_data_row(row, col_w13, is_even=(idx % 2 == 1))

    # 14. TASDIQLASH
    add_section_header("14.", "Texnik topshiriqni tasdiqlash")
    add_body_p("Ushbu texnik topshiriq tomonlar tomonidan to'liq o'rganib chiqildi, ma'qullandi va tasdiqlandi:")

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    tbl14 = doc.add_table(rows=1, cols=2)
    tbl14.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl14, val="none")
    col_w14 = [Inches(3.4), Inches(3.4)]

    # Headers for parties
    cell_l = tbl14.rows[0].cells[0]
    cell_r = tbl14.rows[0].cells[1]
    cell_l.width = col_w14[0]
    cell_r.width = col_w14[1]

    def fill_sign_box(cell, party_title):
        p1 = cell.paragraphs[0]
        p1.paragraph_format.space_after = Pt(4)
        r = p1.add_run(party_title + "\n")
        r.font.name = 'Arial'
        r.font.size = Pt(11)
        r.font.bold = True
        r.font.color.rgb = RGBColor(30, 58, 138)

        fields = [
            ("F.I.Sh.:", "____________________________________"),
            ("Lavozimi:", "____________________________________"),
            ("Imzo:", "____________________________________"),
            ("Sana:", "«___» ________________ 2026-yil"),
            ("M.O‘.", "(Muhr o'rni)")
        ]
        for label, line in fields:
            p = cell.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.15
            rl = p.add_run(label + " ")
            rl.font.name = 'Arial'
            rl.font.size = Pt(9.5)
            rl.font.bold = True
            rl.font.color.rgb = RGBColor(15, 23, 42)
            rln = p.add_run(line)
            rln.font.name = 'Arial'
            rln.font.size = Pt(9.5)
            rln.font.color.rgb = RGBColor(71, 85, 105)

    fill_sign_box(cell_l, "BUYURTMACHI:")
    fill_sign_box(cell_r, "ISHLAB CHIQUVCHI:")

    output_filename = "Texnik_Topshiriq_Kochmas_Mulk_Savdosi.docx"
    doc.save(output_filename)
    print(f"File saved successfully as: {output_filename}")

if __name__ == "__main__":
    generate_technical_specification()
