# YURT360 — Backend API

KYK/öğrenci yurtları için geliştirilen web ve mobil yönetim uygulamasının Flask + PostgreSQL tabanlı REST API backend katmanı.

## Özellikler
- **Kimlik & Profil:** Öğrenci ve personel girişi, şifre güncelleme, öğrenci yönetimi (`/auth/*`, `/admin/students`)
- **Yemekhane:** Haftalık menü yönetimi ve öğün puanlama (`/meals/*`)
- **Duyurular:** Süreli ve acil duyuru yayını, okundu takibi (`/announcements/*`)
- **Arıza Bildirimi:** Öğrenci talep oluşturma, durum takibi (`/complaints/*`)
- **Çamaşırhane & Nevresim:** Makine arıza durumu, çakışma kontrollü randevu ve 7 günlük kural kontrollü nevresim talebi (`/laundry/*`, `/linen/*`)
- **Öğrenci Pazaryeri:** İlan CRUD işlemleri ve alıcı-satıcı satın alma talepleri (`/marketplace/*`)


Not: Bu proje bir prototiptir. Şifrelerin hash'lenmesi ve yetkilendirme (token tabanlı oturum) henüz eklenmemiştir; sıradaki geliştirme adımlarıdır.

## Kullanılan Teknolojiler
- Python, Flask, Flask-CORS
- PostgreSQL (`psycopg2`)

## Kurulum
```bash
pip install flask flask-cors psycopg2-binary
