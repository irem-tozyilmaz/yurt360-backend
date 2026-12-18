from datetime import datetime, timedelta
import json
import os
import unicodedata
from flask import Flask, jsonify, request
from flask_cors import CORS
import psycopg2

app = Flask(__name__)
CORS(app)


def norm_text(val: str) -> str:
    s = (val or "").strip().lower()
    s = s.replace("ı", "i").replace("İ", "i")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(s.split())


def get_db_connection():
    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql://", 1)
        return psycopg2.connect(db_url, sslmode="require")
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "yurt360"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ.get("DB_PASSWORD", ""),
    )


def ensure_schema(cur):
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS "Odalar" (
            "Id" SERIAL PRIMARY KEY,
            "OdaNo" VARCHAR(50) NOT NULL,
            "BlokAdi" VARCHAR(20)
        );
        CREATE TABLE IF NOT EXISTS "Kullanicilar" (
            "Id" SERIAL PRIMARY KEY,
            "AdSoyad" VARCHAR(120) NOT NULL,
            "Numara" VARCHAR(50) NOT NULL,
            "Sifre" VARCHAR(120) NOT NULL,
            "Rol" VARCHAR(30) NOT NULL,
            "BolumOrGorev" VARCHAR(120),
            "Birim" VARCHAR(50),
            "OdaId" INT REFERENCES "Odalar"("Id")
        );
        CREATE TABLE IF NOT EXISTS "YemekMenuleri" (
            "Id" SERIAL PRIMARY KEY,
            "Donem" VARCHAR(120),
            "Tarih" VARCHAR(60) NOT NULL,
            "Kahvalti" TEXT,
            "AksamYemegi" TEXT
        );
        CREATE TABLE IF NOT EXISTS "YemekPuanlari" (
            "Id" SERIAL PRIMARY KEY,
            "YemekId" INT NOT NULL,
            "Ogun" VARCHAR(20) NOT NULL,
            "UserId" VARCHAR(100) NOT NULL,
            "Puan" INT NOT NULL,
            "OlusturulmaTarihi" TIMESTAMP DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "Duyurular" (
            "Id" SERIAL PRIMARY KEY,
            "Baslik" VARCHAR(200) NOT NULL,
            "Icerik" TEXT NOT NULL,
            "Tarih" VARCHAR(30),
            "SureSaat" INT DEFAULT 72,
            "OlusturmaZamani" TIMESTAMP DEFAULT NOW(),
            "Acil" BOOLEAN DEFAULT FALSE
        );
        CREATE TABLE IF NOT EXISTS "DuyuruOkunma" (
            "Id" SERIAL PRIMARY KEY,
            "DuyuruId" INT NOT NULL,
            "UserId" INT NOT NULL,
            "OkunmaZamani" TIMESTAMP DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "Arizalar" (
            "Id" SERIAL PRIMARY KEY,
            "UserId" INT NOT NULL,
            "Aciklama" TEXT NOT NULL,
            "Kategori" VARCHAR(60) DEFAULT 'Genel',
            "Aciliyet" VARCHAR(30) DEFAULT 'Normal',
            "Durum" VARCHAR(30) DEFAULT 'bekliyor',
            "OlusturulmaTarihi" TIMESTAMP DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "ArizaliMakineler" (
            "MakineAdi" VARCHAR(100) PRIMARY KEY,
            "GuncellemeTarihi" TIMESTAMP DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "CamasirRandevulari" (
            "Id" SERIAL PRIMARY KEY,
            "UserId" INT NOT NULL,
            "Makine" VARCHAR(100) NOT NULL,
            "Saat" VARCHAR(50) NOT NULL,
            "Durum" VARCHAR(30) DEFAULT 'Onaylandi',
            "Program" VARCHAR(100) DEFAULT 'Standart'
        );
        CREATE TABLE IF NOT EXISTS "NevresimTalepleri" (
            "Id" SERIAL PRIMARY KEY,
            "UserId" INT NOT NULL,
            "Tarih" VARCHAR(30) NOT NULL,
            "Durum" VARCHAR(60) DEFAULT 'Degisim Talep Edildi'
        );
        CREATE TABLE IF NOT EXISTS "PazaryeriIlanlari" (
            "Id" SERIAL PRIMARY KEY,
            "UserId" INT NOT NULL,
            "Baslik" VARCHAR(200) NOT NULL,
            "Fiyat" VARCHAR(60) NOT NULL,
            "Satildi" BOOLEAN DEFAULT FALSE,
            "Favori" BOOLEAN DEFAULT FALSE,
            "GorsellerJson" TEXT
        );
        CREATE TABLE IF NOT EXISTS "PazaryeriTalepleri" (
            "Id" SERIAL PRIMARY KEY,
            "IlanId" INT NOT NULL,
            "AliciUserId" VARCHAR(100) NOT NULL,
            "SaticiUserId" VARCHAR(100) NOT NULL,
            "NotMetni" TEXT,
            "Durum" VARCHAR(30) DEFAULT 'bekliyor',
            "OlusturulmaTarihi" TIMESTAMP DEFAULT NOW()
        );
        """
    )

    cur.execute('SELECT COUNT(*) FROM "Odalar"')
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO "Odalar" ("OdaNo", "BlokAdi")
            VALUES ('A-304', 'A'), ('B-204', 'B'), ('101', 'A')
            """
        )

    cur.execute('SELECT COUNT(*) FROM "Kullanicilar"')
    if cur.fetchone()[0] == 0:
        cur.execute('SELECT "Id" FROM "Odalar" WHERE "OdaNo" = %s LIMIT 1', ("A-304",))
        oda_row = cur.fetchone()
        oda_id = oda_row[0] if oda_row else None
        cur.execute(
            """
            INSERT INTO "Kullanicilar" ("AdSoyad", "Numara", "Sifre", "Rol", "BolumOrGorev", "Birim", "OdaId")
            VALUES
                ('Irem Tozyilmaz', '2024141001', '1111', 'Ogrenci', 'Bilgisayar Muhendisligi (3. Sinif)', NULL, %s),
                ('Yurt Yonetimi Birimi', 'YNT-01', '1234', 'Personel', 'Genel Yonetim ve Duyuru/Yemek', 'Yonetim', NULL),
                ('Camasirhane Gorevlisi', 'CMS-01', '7654', 'Personel', 'Camasirhane Sorumlusu', 'Camasirhane', NULL),
                ('Teknik Ekip', 'ARZ-01', '4321', 'Personel', 'Ariza Sorumlusu', 'Arizalar', NULL),
                ('Nevresim Birimi', 'NVR-01', '5678', 'Personel', 'Nevresim Sorumlusu', 'Nevresim', NULL)
            """,
            (oda_id,),
        )


def get_or_create_room_id(cur, oda_no: str):
    oda_clean = (oda_no or "A-304").strip()
    cur.execute('SELECT "Id" FROM "Odalar" WHERE LOWER("OdaNo") = LOWER(%s) LIMIT 1', (oda_clean,))
    row = cur.fetchone()
    if row:
        return row[0]
    blok = oda_clean.split("-")[0].strip().upper() if "-" in oda_clean else (oda_clean[:1].upper() or "A")
    cur.execute(
        'INSERT INTO "Odalar" ("OdaNo", "BlokAdi") VALUES (%s, %s) RETURNING "Id"',
        (oda_clean, blok),
    )
    return cur.fetchone()[0]


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/auth/profile", methods=["GET"])
def get_profile():
    role = (request.args.get("role") or "Ogrenci").strip()
    user_id = request.args.get("user_id", type=int)
    numara = (request.args.get("numara") or "").strip()
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        ensure_schema(cur)
        conn.commit()
        if user_id is not None:
            cur.execute(
                """
                SELECT k."Id", k."AdSoyad", k."Numara", k."Rol", k."BolumOrGorev", o."OdaNo"
                FROM "Kullanicilar" k
                LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
                WHERE k."Id" = %s LIMIT 1
                """,
                (user_id,),
            )
        elif numara:
            cur.execute(
                """
                SELECT k."Id", k."AdSoyad", k."Numara", k."Rol", k."BolumOrGorev", o."OdaNo"
                FROM "Kullanicilar" k
                LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
                WHERE k."Numara" = %s LIMIT 1
                """,
                (numara,),
            )
        elif role.lower() == "personel":
            cur.execute(
                """
                SELECT k."Id", k."AdSoyad", k."Numara", k."Rol", k."BolumOrGorev", o."OdaNo"
                FROM "Kullanicilar" k
                LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
                WHERE k."Rol" = 'Personel' ORDER BY k."Id" ASC LIMIT 1
                """
            )
        else:
            cur.execute(
                """
                SELECT k."Id", k."AdSoyad", k."Numara", k."Rol", k."BolumOrGorev", o."OdaNo"
                FROM "Kullanicilar" k
                LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
                WHERE k."Rol" = 'Ogrenci' ORDER BY k."Id" ASC LIMIT 1
                """
            )
        row = cur.fetchone()
        conn.close()
        if not row:
            return jsonify({"error": "Kullanici bulunamadi"}), 404
        return jsonify({
            "id": row[0],
            "adSoyad": row[1],
            "numara": row[2],
            "rol": row[3],
            "bolumOrGorev": row[4] or "",
            "odaNo": row[5] or "-",
            "yurt": "KYK Yurt",
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/auth/student-login", methods=["POST"])
def student_login():
    data = request.get_json(silent=True) or {}
    numara = (data.get("numara") or "").strip()
    sifre = (data.get("sifre") or "").strip()
    if not numara or not sifre:
        return jsonify({"error": "Ogrenci numarasi ve sifre zorunludur"}), 400
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        ensure_schema(cur)
        conn.commit()
        cur.execute(
            """
            SELECT k."Id", k."AdSoyad", k."Numara", k."Rol", k."BolumOrGorev", o."OdaNo"
            FROM "Kullanicilar" k
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
            WHERE TRIM(k."Numara") = %s AND k."Sifre" = %s AND k."Rol" = 'Ogrenci'
            LIMIT 1
            """,
            (numara, sifre),
        )
        row = cur.fetchone()
        conn.close()
        if not row:
            return jsonify({"error": "Numara veya sifre hatali"}), 401
        return jsonify({
            "id": row[0],
            "adSoyad": row[1],
            "numara": row[2],
            "rol": row[3],
            "bolumOrGorev": row[4] or "",
            "odaNo": row[5] or "-",
            "yurt": "KYK Yurt",
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/auth/staff-login", methods=["POST"])
def staff_login():
    data = request.get_json(silent=True) or {}
    birim_raw = (data.get("birim") or "").strip()
    sifre = (data.get("sifre") or "").strip()
    if not birim_raw or not sifre:
        return jsonify({"error": "Birim ve sifre zorunludur"}), 400
    target = norm_text(birim_raw)
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        ensure_schema(cur)
        conn.commit()
        cur.execute(
            """
            SELECT "Id", "AdSoyad", "Numara", "Rol", "BolumOrGorev", "Birim", "Sifre"
            FROM "Kullanicilar"
            WHERE "Rol" = 'Personel'
            """
        )
        rows = cur.fetchall()
        conn.close()
        matched = None
        for r in rows:
            if (norm_text(r[5] or "") == target or norm_text(r[2] or "") == target) and (r[6] or "").strip() == sifre:
                matched = r
                break
        if not matched:
            return jsonify({"error": "Birim veya sifre hatali"}), 401
        return jsonify({
            "id": matched[0],
            "adSoyad": matched[1],
            "numara": matched[2],
            "rol": matched[3],
            "bolumOrGorev": matched[4] or "",
            "birim": matched[5] or birim_raw,
            "yurt": "KYK Yurt",
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/auth/set-password", methods=["POST"])
def set_student_password():
    data = request.get_json(silent=True) or {}
    numara = str(data.get("numara") or "").strip()
    oda_no = str(data.get("odaNo") or "").strip()
    eski_sifre = str(data.get("eskiSifre") or "").strip()
    yeni_sifre = str(data.get("yeniSifre") or "").strip()
    if not numara or not oda_no or not eski_sifre or not yeni_sifre:
        return jsonify({"error": "Ogrenci numarasi, oda no, mevcut sifre ve yeni sifre zorunludur."}), 400
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        ensure_schema(cur)
        cur.execute(
            """
            SELECT k."Id", k."Sifre"
            FROM "Kullanicilar" k
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
            WHERE k."Numara" = %s AND LOWER(COALESCE(o."OdaNo", '')) = LOWER(%s) AND k."Rol" = 'Ogrenci'
            LIMIT 1
            """,
            (numara, oda_no),
        )
        row = cur.fetchone()
        if not row:
            conn.close()
            return jsonify({"error": "Ogrenci numarasi veya oda bilgisi eslesmedi."}), 404
        if str(row[1] or "").strip() != eski_sifre:
            conn.close()
            return jsonify({"error": "Mevcut sifre hatali."}), 401
        cur.execute('UPDATE "Kullanicilar" SET "Sifre" = %s WHERE "Id" = %s', (yeni_sifre, row[0]))
        conn.commit()
        conn.close()
        return jsonify({"message": "Sifreniz basariyla guncellendi."}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/admin/students", methods=["GET", "POST"])
def admin_students():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    if request.method == "GET":
        q = (request.args.get("q") or "").strip().lower()
        cur.execute(
            """
            SELECT k."Id", k."AdSoyad", k."Numara", COALESCE(k."BolumOrGorev", ''),
                   COALESCE(o."OdaNo", '-'), COALESCE(o."BlokAdi", '')
            FROM "Kullanicilar" k
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
            WHERE k."Rol" = 'Ogrenci'
            ORDER BY k."Id" DESC
            """
        )
        rows = cur.fetchall()
        conn.close()
        sonuc = []
        for r in rows:
            item = {
                "id": r[0],
                "adSoyad": r[1] or "",
                "numara": r[2] or "",
                "bolum": r[3] or "",
                "odaNo": r[4] or "-",
                "blokAdi": r[5] or "",
            }
            if q and q not in item["adSoyad"].lower() and q not in item["numara"].lower() and q not in item["odaNo"].lower():
                continue
            sonuc.append(item)
        return jsonify(sonuc), 200

    data = request.get_json(silent=True) or {}
    ad_soyad = str(data.get("adSoyad") or "").strip()
    numara = str(data.get("numara") or "").strip()
    oda_no = str(data.get("odaNo") or "").strip()
    bolum = str(data.get("bolum") or "Ogrenci").strip()
    sifre = str(data.get("sifre") or "1111").strip() or "1111"
    if not ad_soyad or not numara or not oda_no:
        conn.close()
        return jsonify({"error": "Ad soyad, ogrenci no ve oda no zorunludur."}), 400
    cur.execute('SELECT "Id" FROM "Kullanicilar" WHERE "Numara" = %s LIMIT 1', (numara,))
    if cur.fetchone():
        conn.close()
        return jsonify({"error": "Bu ogrenci numarasi zaten kayitli."}), 409
    oda_id = get_or_create_room_id(cur, oda_no)
    cur.execute(
        """
        INSERT INTO "Kullanicilar" ("AdSoyad", "Numara", "Sifre", "Rol", "BolumOrGorev", "OdaId")
        VALUES (%s, %s, %s, 'Ogrenci', %s, %s)
        RETURNING "Id"
        """,
        (ad_soyad, numara, sifre, bolum, oda_id),
    )
    new_id = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({"id": new_id, "message": f"{ad_soyad} ({numara}) sisteme tanimlandi."}), 201


@app.route("/admin/students/<int:student_id>", methods=["DELETE"])
def delete_admin_student(student_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('SELECT "Id" FROM "Kullanicilar" WHERE "Id" = %s AND "Rol" = \'Ogrenci\'', (student_id,))
    if not cur.fetchone():
        conn.close()
        return jsonify({"error": "Ogrenci bulunamadi."}), 404
    uid_str = str(student_id)
    cur.execute('DELETE FROM "NevresimTalepleri" WHERE "UserId" = %s', (student_id,))
    cur.execute('DELETE FROM "CamasirRandevulari" WHERE "UserId" = %s', (student_id,))
    cur.execute('DELETE FROM "Arizalar" WHERE "UserId" = %s', (student_id,))
    cur.execute('DELETE FROM "DuyuruOkunma" WHERE "UserId" = %s', (student_id,))
    cur.execute('DELETE FROM "YemekPuanlari" WHERE "UserId" = %s', (uid_str,))
    cur.execute('DELETE FROM "PazaryeriTalepleri" WHERE "AliciUserId" = %s OR "SaticiUserId" = %s', (uid_str, uid_str))
    cur.execute('DELETE FROM "PazaryeriIlanlari" WHERE "UserId" = %s', (student_id,))
    cur.execute('DELETE FROM "Kullanicilar" WHERE "Id" = %s AND "Rol" = \'Ogrenci\'', (student_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Ogrenci ve bagli kayitlari silindi."}), 200


@app.route("/meals", methods=["GET"])
def get_meals():
    user_id = str(request.args.get("user_id") or "").strip()
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    cur.execute('SELECT "Id", "Donem", "Tarih", "Kahvalti", "AksamYemegi" FROM "YemekMenuleri" ORDER BY "Tarih" ASC')
    rows = cur.fetchall()
    cur.execute('SELECT "YemekId", "Ogun", AVG("Puan"::float), COUNT(*) FROM "YemekPuanlari" GROUP BY "YemekId", "Ogun"')
    puan_map = {(r[0], (r[1] or "").strip().lower()): (round(float(r[2]), 1), int(r[3])) for r in cur.fetchall()}
    benim_map = {}
    if user_id:
        cur.execute('SELECT "YemekId", "Ogun", "Puan" FROM "YemekPuanlari" WHERE "UserId" = %s', (user_id,))
        benim_map = {(r[0], (r[1] or "").strip().lower()): int(r[2]) for r in cur.fetchall()}
    conn.close()
    sonuc = []
    for r in rows:
        y_id = r[0]
        k_ort, k_oy = puan_map.get((y_id, "kahvalti"), (0.0, 0))
        a_ort, a_oy = puan_map.get((y_id, "aksam"), (0.0, 0))
        sonuc.append({
            "id": y_id,
            "ay": r[1],
            "gun": r[2],
            "kahvalti": r[3],
            "aksam": r[4],
            "kahvalti_ort": k_ort,
            "kahvalti_oy": k_oy,
            "aksam_ort": a_ort,
            "aksam_oy": a_oy,
            "benim_kahvalti_puan": benim_map.get((y_id, "kahvalti"), 0),
            "benim_aksam_puan": benim_map.get((y_id, "aksam"), 0),
        })
    return jsonify(sonuc), 200


@app.route("/meals/weekly", methods=["POST"])
def save_weekly_meals():
    data = request.get_json(silent=True) or {}
    donem = (data.get("ay") or "Haftalik Menu").strip()
    gunler = data.get("gunler") or []
    if not isinstance(gunler, list) or not gunler:
        return jsonify({"error": "En az bir gun gerekli"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    cur.execute('DELETE FROM "YemekPuanlari" WHERE "YemekId" IN (SELECT "Id" FROM "YemekMenuleri" WHERE "Donem" = %s)', (donem,))
    cur.execute('DELETE FROM "YemekMenuleri" WHERE "Donem" = %s', (donem,))
    eklenen = 0
    for item in gunler:
        if not isinstance(item, dict):
            continue
        tarih = (item.get("gun") or "").strip()
        if not tarih:
            continue
        cur.execute(
            'INSERT INTO "YemekMenuleri" ("Donem", "Tarih", "Kahvalti", "AksamYemegi") VALUES (%s, %s, %s, %s)',
            (donem, tarih, (item.get("kahvalti") or "-").strip(), (item.get("aksam") or "-").strip()),
        )
        eklenen += 1
    conn.commit()
    conn.close()
    return jsonify({"message": "Haftalik yemek menusu kaydedildi.", "kayitSayisi": eklenen}), 201


@app.route("/meals/delete", methods=["POST"])
def delete_single_meal():
    data = request.get_json(silent=True) or {}
    try:
        yemek_id = int(data.get("id") or 0)
    except Exception:
        yemek_id = 0
    if yemek_id <= 0:
        return jsonify({"error": "Gecerli id gerekli"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('DELETE FROM "YemekPuanlari" WHERE "YemekId" = %s', (yemek_id,))
    cur.execute('DELETE FROM "YemekMenuleri" WHERE "Id" = %s', (yemek_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Gun silindi."}), 200


@app.route("/meals/rate", methods=["POST"])
def rate_meal():
    data = request.get_json(silent=True) or {}
    yemek_id = data.get("yemek_id")
    ogun = (data.get("ogun") or "").strip().lower()
    user_id = str(data.get("user_id") or "").strip()
    try:
        puan = int(data.get("puan") or 0)
    except Exception:
        puan = 0
    if not yemek_id or ogun not in ("kahvalti", "aksam") or not user_id or puan < 1 or puan > 5:
        return jsonify({"error": "Gecersiz puanlama verisi"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    cur.execute(
        'SELECT "Id" FROM "YemekPuanlari" WHERE "YemekId" = %s AND "Ogun" = %s AND "UserId" = %s LIMIT 1',
        (int(yemek_id), ogun, user_id),
    )
    mevcut = cur.fetchone()
    if mevcut:
        cur.execute('UPDATE "YemekPuanlari" SET "Puan" = %s, "OlusturulmaTarihi" = NOW() WHERE "Id" = %s', (puan, mevcut[0]))
    else:
        cur.execute(
            'INSERT INTO "YemekPuanlari" ("YemekId", "Ogun", "UserId", "Puan") VALUES (%s, %s, %s, %s)',
            (int(yemek_id), ogun, user_id, puan),
        )
    conn.commit()
    conn.close()
    return jsonify({"message": "Puan kaydedildi", "puan": puan}), 200


@app.route("/announcements", methods=["GET", "POST"])
def announcements():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    if request.method == "GET":
        user_id = request.args.get("user_id", type=int)
        cur.execute(
            'SELECT "Id", "Baslik", "Icerik", "Tarih", "SureSaat", "OlusturmaZamani", COALESCE("Acil", FALSE) FROM "Duyurular" ORDER BY COALESCE("Acil", FALSE) DESC, "Id" DESC'
        )
        rows = cur.fetchall()
        okunan = set()
        if user_id is not None:
            cur.execute('SELECT "DuyuruId" FROM "DuyuruOkunma" WHERE "UserId" = %s', (user_id,))
            okunan = {r[0] for r in cur.fetchall()}
        conn.close()
        simdi = datetime.now()
        out = []
        for r in rows:
            sure_saat = int(r[4]) if r[4] is not None else 72
            olusturma = r[5]
            suresi_doldu = False
            bitis_str = ""
            if isinstance(olusturma, datetime):
                bitis = olusturma + timedelta(hours=sure_saat)
                suresi_doldu = simdi > bitis
                bitis_str = bitis.strftime("%Y-%m-%d %H:%M")
            out.append({
                "id": r[0],
                "baslik": r[1],
                "icerik": r[2],
                "tarih": r[3],
                "sureSaat": sure_saat,
                "suresiDoldu": suresi_doldu,
                "bitisZamani": bitis_str,
                "acil": bool(r[6]),
                "okundu": r[0] in okunan,
            })
        return jsonify(out), 200

    data = request.get_json(silent=True) or {}
    baslik = (data.get("baslik") or "").strip()
    icerik = (data.get("icerik") or "").strip()
    if not baslik or not icerik:
        conn.close()
        return jsonify({"error": "Baslik ve icerik zorunludur."}), 400
    sure_saat = int(data.get("sure_saat", data.get("sureSaat", 72)))
    acil = bool(data.get("acil"))
    tarih = (data.get("tarih") or datetime.now().strftime("%Y-%m-%d")).strip()
    cur.execute(
        'INSERT INTO "Duyurular" ("Baslik", "Icerik", "Tarih", "SureSaat", "Acil") VALUES (%s, %s, %s, %s, %s) RETURNING "Id"',
        (baslik, icerik, tarih, sure_saat, acil),
    )
    yeni_id = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({"id": yeni_id, "sureSaat": sure_saat, "suresiDoldu": False, "acil": acil}), 201


@app.route("/announcements/<int:duyuru_id>/read", methods=["POST"])
def mark_announcement_read(duyuru_id):
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id gerekli"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    cur.execute('SELECT "Id" FROM "DuyuruOkunma" WHERE "DuyuruId" = %s AND "UserId" = %s LIMIT 1', (duyuru_id, int(user_id)))
    if not cur.fetchone():
        cur.execute('INSERT INTO "DuyuruOkunma" ("DuyuruId", "UserId") VALUES (%s, %s)', (duyuru_id, int(user_id)))
    conn.commit()
    conn.close()
    return jsonify({"message": "Okundu olarak isaretlendi"}), 200


@app.route("/announcements/<int:duyuru_id>", methods=["DELETE"])
def delete_announcement(duyuru_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('DELETE FROM "DuyuruOkunma" WHERE "DuyuruId" = %s', (duyuru_id,))
    cur.execute('DELETE FROM "Duyurular" WHERE "Id" = %s', (duyuru_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Duyuru silindi"}), 200


@app.route("/complaints", methods=["GET", "POST"])
def complaints():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    if request.method == "GET":
        user_id = request.args.get("user_id", type=int)
        base_sql = """
            SELECT a."Id", a."Aciklama", a."Kategori", a."Aciliyet", a."Durum",
                   COALESCE(o."OdaNo", '-'), COALESCE(k."AdSoyad", 'Ogrenci'),
                   a."UserId", a."OlusturulmaTarihi"
            FROM "Arizalar" a
            LEFT JOIN "Kullanicilar" k ON a."UserId" = k."Id"
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
        """
        if user_id is not None:
            cur.execute(base_sql + ' WHERE a."UserId" = %s ORDER BY a."Id" DESC', (user_id,))
        else:
            cur.execute(base_sql + ' ORDER BY a."Id" DESC')
        rows = cur.fetchall()
        conn.close()
        return jsonify([
            {
                "id": r[0],
                "aciklama": r[1],
                "kategori": r[2],
                "aciliyet": r[3],
                "durum": r[4],
                "odaNo": r[5] or "-",
                "ogrenciAd": r[6] or "Ogrenci",
                "userId": r[7],
                "tarih": r[8].strftime("%d.%m.%Y %H:%M") if isinstance(r[8], datetime) else str(r[8] or "")[:16],
            }
            for r in rows
        ]), 200

    data = request.get_json(silent=True) or {}
    user_id = int(data.get("user_id", 1))
    aciklama = (data.get("aciklama") or "").strip()
    if not aciklama:
        conn.close()
        return jsonify({"error": "Aciklama bos olamaz"}), 400
    cur.execute(
        """
        INSERT INTO "Arizalar" ("UserId", "Aciklama", "Kategori", "Aciliyet", "Durum")
        VALUES (%s, %s, %s, %s, 'bekliyor')
        RETURNING "Id", "OlusturulmaTarihi"
        """,
        (user_id, aciklama, (data.get("kategori") or "Genel").strip(), (data.get("aciliyet") or "Normal").strip()),
    )
    row = cur.fetchone()
    conn.commit()
    conn.close()
    return jsonify({
        "id": row[0],
        "durum": "bekliyor",
        "tarih": row[1].strftime("%d.%m.%Y %H:%M") if isinstance(row[1], datetime) else "",
    }), 201


@app.route("/complaints/completed", methods=["DELETE"])
def delete_completed_complaints():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""DELETE FROM "Arizalar" WHERE LOWER("Durum") IN ('cozuldu', 'çözüldü', 'tamamlandi', 'bitti')""")
    silinen = cur.rowcount
    conn.commit()
    conn.close()
    return jsonify({"silinen": silinen}), 200


@app.route("/complaints/<int:ariza_id>", methods=["PATCH", "DELETE"])
def complaint_detail(ariza_id):
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == "DELETE":
        cur.execute('DELETE FROM "Arizalar" WHERE "Id" = %s', (ariza_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Ariza kaydi silindi"}), 200
    data = request.get_json(silent=True) or {}
    durum = (data.get("durum") or "").strip()
    cur.execute('UPDATE "Arizalar" SET "Durum" = %s WHERE "Id" = %s', (durum, ariza_id))
    conn.commit()
    conn.close()
    return jsonify({"message": "Ariza durumu guncellendi", "durum": durum}), 200


@app.route("/laundry/broken-machines", methods=["GET"])
def get_broken_machines():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    cur.execute('SELECT "MakineAdi" FROM "ArizaliMakineler"')
    rows = [r[0] for r in cur.fetchall()]
    conn.close()
    return jsonify(rows), 200


@app.route("/laundry/broken-machines/toggle", methods=["POST"])
def toggle_broken_machine():
    data = request.get_json(silent=True) or {}
    makine = (data.get("makine") or "").strip()
    if not makine:
        return jsonify({"error": "Makine adi bos olamaz"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    cur.execute('SELECT 1 FROM "ArizaliMakineler" WHERE "MakineAdi" = %s', (makine,))
    if cur.fetchone():
        cur.execute('DELETE FROM "ArizaliMakineler" WHERE "MakineAdi" = %s', (makine,))
        durum = "aktif"
    else:
        cur.execute('INSERT INTO "ArizaliMakineler" ("MakineAdi") VALUES (%s)', (makine,))
        durum = "arizali"
    conn.commit()
    conn.close()
    return jsonify({"makine": makine, "durum": durum}), 200


@app.route("/laundry", methods=["GET", "POST"])
def laundry():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    if request.method == "GET":
        user_id = request.args.get("user_id", type=int)
        base_sql = """
            SELECT c."Id", c."Makine", c."Saat", c."Durum",
                   COALESCE(o."OdaNo", '-'), COALESCE(k."AdSoyad", 'Ogrenci'),
                   c."UserId", COALESCE(c."Program", 'Standart')
            FROM "CamasirRandevulari" c
            LEFT JOIN "Kullanicilar" k ON c."UserId" = k."Id"
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
        """
        if user_id is not None:
            cur.execute(base_sql + ' WHERE c."UserId" = %s ORDER BY c."Id" DESC', (user_id,))
        else:
            cur.execute(base_sql + ' ORDER BY c."Id" DESC')
        rows = cur.fetchall()
        conn.close()
        return jsonify([
            {
                "id": r[0],
                "makine": r[1],
                "saat": r[2],
                "durum": r[3],
                "odaNo": r[4] or "-",
                "ogrenciAd": r[5] or "Ogrenci",
                "userId": r[6],
                "program": r[7] or "Standart",
            }
            for r in rows
        ]), 200

    data = request.get_json(silent=True) or {}
    user_id = int(data.get("user_id", 1))
    makine = (data.get("makine") or "").strip()
    saat = (data.get("saat") or "").strip()
    program = (data.get("program") or "Standart").strip()
    durum = (data.get("durum") or "Onaylandi").strip()
    if not makine or not saat:
        conn.close()
        return jsonify({"error": "Makine ve saat zorunludur"}), 400
    cur.execute('SELECT 1 FROM "ArizaliMakineler" WHERE "MakineAdi" = %s', (makine,))
    if cur.fetchone():
        conn.close()
        return jsonify({"error": f"{makine} personel tarafindan arizali isaretlendi."}), 409
    cur.execute(
        """
        SELECT 1 FROM "CamasirRandevulari"
        WHERE "Makine" = %s AND "Saat" = %s AND LOWER(COALESCE("Durum", '')) != 'iptal'
        LIMIT 1
        """,
        (makine, saat),
    )
    if cur.fetchone():
        conn.close()
        return jsonify({"error": f"{makine} icin {saat} diliminde aktif randevu var."}), 409
    cur.execute(
        """
        INSERT INTO "CamasirRandevulari" ("UserId", "Makine", "Saat", "Durum", "Program")
        VALUES (%s, %s, %s, %s, %s) RETURNING "Id"
        """,
        (user_id, makine, saat, durum, program),
    )
    yeni_id = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({"id": yeni_id, "durum": durum, "program": program}), 201


@app.route("/laundry/<int:randevu_id>", methods=["PATCH", "DELETE"])
def laundry_detail(randevu_id):
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == "DELETE":
        cur.execute('DELETE FROM "CamasirRandevulari" WHERE "Id" = %s', (randevu_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Randevu silindi"}), 200
    data = request.get_json(silent=True) or {}
    durum = (data.get("durum") or "").strip()
    cur.execute('UPDATE "CamasirRandevulari" SET "Durum" = %s WHERE "Id" = %s', (durum, randevu_id))
    conn.commit()
    conn.close()
    return jsonify({"message": "Randevu guncellendi", "durum": durum}), 200

    @app.route("/laundry/completed", methods=["DELETE"])
def delete_completed_laundry():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    cur.execute(
        """
        DELETE FROM "CamasirRandevulari"
        WHERE LOWER(COALESCE("Durum", '')) IN ('tamamlandi', 'tamamlandı', 'bitti', 'iptal', 'gecmis', 'geçmiş')
        """
    )
    silinen = cur.rowcount
    conn.commit()
    conn.close()
    return jsonify({"silinen": silinen, "message": f"{silinen} kayit temizlendi."}), 200


@app.route("/laundry/completed", methods=["DELETE"])
def delete_completed_laundry():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    cur.execute(
        """
        DELETE FROM "CamasirRandevulari"
        WHERE LOWER(COALESCE("Durum", '')) IN ('tamamlandi', 'tamamlandı', 'bitti', 'iptal', 'gecmis', 'geçmiş')
        """
    )
    silinen = cur.rowcount
    conn.commit()
    conn.close()
    return jsonify({"silinen": silinen, "message": f"{silinen} kayit temizlendi."}), 200


@app.route("/linen", methods=["GET", "POST"])
def linen():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    if request.method == "GET":
        user_id = request.args.get("user_id", type=int)
        base_sql = """
            SELECT n."Id", n."Tarih", n."Durum", COALESCE(o."OdaNo", '-'),
                   COALESCE(k."AdSoyad", 'Ogrenci'), n."UserId"
            FROM "NevresimTalepleri" n
            LEFT JOIN "Kullanicilar" k ON n."UserId" = k."Id"
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
        """
        if user_id is not None:
            cur.execute(base_sql + ' WHERE n."UserId" = %s ORDER BY n."Id" DESC', (user_id,))
        else:
            cur.execute(base_sql + ' ORDER BY n."Id" DESC')
        rows = cur.fetchall()
        conn.close()
        return jsonify([
            {"id": r[0], "tarih": r[1], "durum": r[2], "odaNo": r[3] or "-", "ogrenciAd": r[4] or "Ogrenci", "userId": r[5]}
            for r in rows
        ]), 200

    data = request.get_json(silent=True) or {}
    user_id = int(data.get("user_id", 1))
    tarih_str = (data.get("tarih") or datetime.now().strftime("%Y-%m-%d")).strip()
    durum = (data.get("durum") or "Degisim Talep Edildi").strip()
    try:
        istek_tarihi = datetime.strptime(tarih_str[:10], "%Y-%m-%d").date()
    except ValueError:
        conn.close()
        return jsonify({"error": "Gecersiz tarih formati"}), 400
    cur.execute('SELECT "Tarih" FROM "NevresimTalepleri" WHERE "UserId" = %s ORDER BY "Id" DESC LIMIT 1', (user_id,))
    son = cur.fetchone()
    if son and son[0]:
        try:
            son_tarih = datetime.strptime(str(son[0])[:10], "%Y-%m-%d").date()
            gecen = (istek_tarihi - son_tarih).days
            if gecen < 7:
                conn.close()
                return jsonify({"error": f"7 gun dolmadan yeni nevresim talebi acilamaz. {max(1, 7 - gecen)} gun sonra tekrar deneyebilirsiniz."}), 409
        except Exception:
            pass
    cur.execute(
        'INSERT INTO "NevresimTalepleri" ("UserId", "Tarih", "Durum") VALUES (%s, %s, %s) RETURNING "Id"',
        (user_id, istek_tarihi.strftime("%Y-%m-%d"), durum),
    )
    yeni_id = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({"id": yeni_id, "durum": durum}), 201


@app.route("/linen/<int:talep_id>", methods=["PATCH", "DELETE"])
def linen_detail(talep_id):
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == "DELETE":
        cur.execute('DELETE FROM "NevresimTalepleri" WHERE "Id" = %s', (talep_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Talep silindi"}), 200
    data = request.get_json(silent=True) or {}
    durum = (data.get("durum") or "").strip()
    cur.execute('UPDATE "NevresimTalepleri" SET "Durum" = %s WHERE "Id" = %s', (durum, talep_id))
    conn.commit()
    conn.close()
    return jsonify({"message": "Guncellendi", "durum": durum}), 200


@app.route("/marketplace", methods=["GET", "POST"])
def marketplace():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    conn.commit()
    if request.method == "GET":
        cur.execute('SELECT "Id", "UserId", "Baslik", "Fiyat", "Satildi", "Favori", "GorsellerJson" FROM "PazaryeriIlanlari" ORDER BY "Id" DESC')
        rows = cur.fetchall()
        conn.close()
        out = []
        for r in rows:
            gorseller = []
            if r[6]:
                try:
                    parsed = json.loads(r[6])
                    if isinstance(parsed, list):
                        gorseller = parsed
                except Exception:
                    pass
            out.append({
                "id": str(r[0]),
                "userId": r[1],
                "baslik": r[2],
                "fiyat": r[3],
                "satildi": bool(r[4]),
                "favori": bool(r[5]),
                "gorseller": gorseller,
            })
        return jsonify(out), 200

    data = request.get_json(silent=True) or {}
    user_id = int(data.get("user_id", data.get("userId", 1)))
    baslik = (data.get("baslik") or "").strip()
    fiyat = (data.get("fiyat") or "").strip()
    if not baslik or not fiyat:
        conn.close()
        return jsonify({"error": "Baslik ve fiyat zorunludur"}), 400
    cur.execute(
        """
        INSERT INTO "PazaryeriIlanlari" ("UserId", "Baslik", "Fiyat", "Satildi", "Favori", "GorsellerJson")
        VALUES (%s, %s, %s, %s, %s, %s) RETURNING "Id"
        """,
        (user_id, baslik, fiyat, bool(data.get("satildi")), bool(data.get("favori")), json.dumps(data.get("gorseller") or [])),
    )
    yeni_id = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({"id": str(yeni_id), "userId": user_id}), 201


@app.route("/marketplace/<int:ilan_id>", methods=["PATCH", "DELETE"])
def marketplace_detail(ilan_id):
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == "DELETE":
        cur.execute('DELETE FROM "PazaryeriIlanlari" WHERE "Id" = %s', (ilan_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Ilan silindi"}), 200
    data = request.get_json(silent=True) or {}
    alanlar, params = [], []
    if "baslik" in data:
        alanlar.append('"Baslik" = %s')
        params.append(str(data["baslik"]).strip())
    if "fiyat" in data:
        alanlar.append('"Fiyat" = %s')
        params.append(str(data["fiyat"]).strip())
    if "satildi" in data:
        alanlar.append('"Satildi" = %s')
        params.append(bool(data["satildi"]))
    if "favori" in data:
        alanlar.append('"Favori" = %s')
        params.append(bool(data["favori"]))
    if "gorseller" in data:
        alanlar.append('"GorsellerJson" = %s')
        params.append(json.dumps(data["gorseller"] or []))
    if not alanlar:
        conn.close()
        return jsonify({"error": "Guncellenecek alan yok"}), 400
    params.append(ilan_id)
    cur.execute(f'UPDATE "PazaryeriIlanlari" SET {", ".join(alanlar)} WHERE "Id" = %s', params)
    conn.commit()
    conn.close()
    return jsonify({"message": "Ilan guncellendi"}), 200


@app.route("/marketplace/<int:ilan_id>/purchase-request", methods=["POST"])
def create_purchase_request(ilan_id):
    data = request.get_json(silent=True) or {}
    alici_id = str(data.get("alici_user_id") or "").strip()
    not_metni = str(data.get("not_metni") or "").strip()
    if not alici_id:
        return jsonify({"error": "alici_user_id zorunlu"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_schema(cur)
    cur.execute('SELECT "Id", "UserId", "Satildi" FROM "PazaryeriIlanlari" WHERE "Id" = %s', (ilan_id,))
    ilan = cur.fetchone()
    if not ilan:
        conn.close()
        return jsonify({"error": "Ilan bulunamadi"}), 404
    if bool(ilan[2]):
        conn.close()
        return jsonify({"error": "Bu ilan zaten satildi"}), 400
    satici_id = str(ilan[1] or "").strip()
    if satici_id and satici_id == alici_id:
        conn.close()
        return jsonify({"error": "Kendi ilanina talep gonderemezsin"}), 400
    cur.execute(
        'SELECT "Id" FROM "PazaryeriTalepleri" WHERE "IlanId" = %s AND "AliciUserId" = %s AND "Durum" = \'bekliyor\' LIMIT 1',
        (ilan_id, alici_id),
    )
    if cur.fetchone():
        conn.close()
        return jsonify({"error": "Bu ilana zaten bekleyen bir talebin var"}), 409
    cur.execute(
        """
        INSERT INTO "PazaryeriTalepleri" ("IlanId", "AliciUserId", "SaticiUserId", "NotMetni", "Durum")
        VALUES (%s, %s, %s, %s, 'bekliyor') RETURNING "Id"
        """,
        (ilan_id, alici_id, satici_id, not_metni),
    )
    talep_id = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({"id": talep_id, "ilan_id": ilan_id, "durum": "bekliyor"}), 201


@app.route("/marketplace/requests", methods=["GET"])
def list_purchase_requests():
    seller_id = str(request.args.get("seller_id") or "").strip()
    if not seller_id:
        return jsonify({"error": "seller_id zorunlu"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT t."Id", t."IlanId", t."AliciUserId", t."SaticiUserId", t."NotMetni",
               t."Durum", t."OlusturulmaTarihi", i."Baslik", i."Fiyat",
               COALESCE(k."AdSoyad", 'Ogrenci'), COALESCE(o."OdaNo", '-')
        FROM "PazaryeriTalepleri" t
        LEFT JOIN "PazaryeriIlanlari" i ON i."Id" = t."IlanId"
        LEFT JOIN "Kullanicilar" k ON k."Id"::text = t."AliciUserId"
        LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
        WHERE t."SaticiUserId" = %s ORDER BY t."Id" DESC
        """,
        (seller_id,),
    )
    rows = cur.fetchall()
    conn.close()
    return jsonify([
        {
            "id": r[0], "ilan_id": r[1], "alici_user_id": r[2], "satici_user_id": r[3],
            "not_metni": r[4] or "", "durum": r[5] or "bekliyor",
            "olusturulma_tarihi": str(r[6] or ""), "ilan_baslik": r[7] or f"Ilan #{r[1]}",
            "ilan_fiyat": r[8] or "", "alici_ad": r[9] or "Ogrenci", "alici_oda_no": r[10] or "-",
        }
        for r in rows
    ]), 200


@app.route("/marketplace/my-requests", methods=["GET"])
def list_my_purchase_requests():
    buyer_id = str(request.args.get("buyer_id") or "").strip()
    if not buyer_id:
        return jsonify({"error": "buyer_id zorunlu"}), 400
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT t."Id", t."IlanId", t."AliciUserId", t."SaticiUserId", t."NotMetni",
               t."Durum", t."OlusturulmaTarihi", i."Baslik", i."Fiyat",
               COALESCE(k."AdSoyad", 'Ogrenci'), COALESCE(o."OdaNo", '-')
        FROM "PazaryeriTalepleri" t
        LEFT JOIN "PazaryeriIlanlari" i ON i."Id" = t."IlanId"
        LEFT JOIN "Kullanicilar" k ON k."Id"::text = t."SaticiUserId"
        LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
        WHERE t."AliciUserId" = %s ORDER BY t."Id" DESC
        """,
        (buyer_id,),
    )
    rows = cur.fetchall()
    conn.close()
    return jsonify([
        {
            "id": r[0], "ilan_id": r[1], "alici_user_id": r[2], "satici_user_id": r[3],
            "not_metni": r[4] or "", "durum": r[5] or "bekliyor",
            "olusturulma_tarihi": str(r[6] or ""), "ilan_baslik": r[7] or f"Ilan #{r[1]}",
            "ilan_fiyat": r[8] or "", "satici_ad": r[9] or "Ogrenci", "satici_oda_no": r[10] or "-",
        }
        for r in rows
    ]), 200


@app.route("/marketplace/requests/<int:talep_id>", methods=["PATCH", "DELETE"])
def purchase_request_detail(talep_id):
    conn = get_db_connection()
    cur = conn.cursor()
    if request.method == "DELETE":
        buyer_id = str(request.args.get("buyer_id") or "").strip()
        cur.execute('SELECT "AliciUserId", "Durum" FROM "PazaryeriTalepleri" WHERE "Id" = %s', (talep_id,))
        kayit = cur.fetchone()
        if not kayit:
            conn.close()
            return jsonify({"error": "Talep bulunamadi"}), 404
        if buyer_id and str(kayit[0]).strip() != buyer_id:
            conn.close()
            return jsonify({"error": "Yetkisiz islem"}), 403
        cur.execute('DELETE FROM "PazaryeriTalepleri" WHERE "Id" = %s', (talep_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Talep iptal edildi"}), 200

    data = request.get_json(silent=True) or {}
    durum = str(data.get("durum") or "").strip().lower()
    satildi_yap = bool(data.get("ilan_satildi_yap"))
    if durum not in ("kabul", "red"):
        conn.close()
        return jsonify({"error": "Gecersiz durum"}), 400
    cur.execute('SELECT "IlanId" FROM "PazaryeriTalepleri" WHERE "Id" = %s', (talep_id,))
    talep = cur.fetchone()
    if not talep:
        conn.close()
        return jsonify({"error": "Talep bulunamadi"}), 404
    ilan_id = talep[0]
    cur.execute('UPDATE "PazaryeriTalepleri" SET "Durum" = %s WHERE "Id" = %s', (durum, talep_id))
    if durum == "kabul" and satildi_yap:
        cur.execute('UPDATE "PazaryeriIlanlari" SET "Satildi" = TRUE WHERE "Id" = %s', (ilan_id,))
        cur.execute(
            'UPDATE "PazaryeriTalepleri" SET "Durum" = \'red\' WHERE "IlanId" = %s AND "Id" <> %s AND "Durum" = \'bekliyor\'',
            (ilan_id, talep_id),
        )
    conn.commit()
    conn.close()
    return jsonify({"id": talep_id, "durum": durum}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
