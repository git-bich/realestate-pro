@echo off
chcp 65001 > nul
title RealEstate Pro - Ko'chmas Mulk Savdosi Axborot Tizimi

echo =====================================================================
echo    REALESTATE PRO - KO'CHMAS MULK SAVDOSI AXBOROT TIZIMI
echo =====================================================================
echo.
echo 1. Kerakli kutubxonalar tekshirilmoqda...
python -m pip install -r requirements.txt > nul 2>&1

echo 2. Ma'lumotlar bazasi tekshirilmoqda...
python database.py

echo 3. Brauzerda tizim ochilmoqda: http://127.0.0.1:5000 ...
start http://127.0.0.1:5000

echo 4. Production WSGI serveri (Waitress) ishga tushirilmoqda...
python wsgi.py

pause
