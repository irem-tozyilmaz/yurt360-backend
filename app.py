from datetime import datetime, timedelta
import json
import os
from flask import Flask, jsonify, request
from flask_cors import CORS
import pyodbc

app = Flask(__name__)
CORS(app)

DB_DRIVER = os.environ.get("DB_DRIVER", "ODBC Driver 17 for SQL Server")
DB_SERVER = os.environ.get("DB_SERVER", r"localhost\SQLEXPRESS")
DB_NAME = os.environ.get("DB_NAME", "YurtYonetimDB")
DB_USER = os.environ.get("DB_USER", "")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")

def build_connection_string():
    env_conn = os.environ.get("DB_CONNECTION_STRING")
    if env_conn:
        return env_conn
    if DB_USER and DB_PASSWORD:
        return (
            f"DRIVER={{{DB_DRIVER}}};"
            f"SERVER={DB_SERVER};"
            f"DATABASE={DB_NAME};"
            f"UID={DB_USER};"
            f"PWD={DB_PASSWORD};"
            "TrustServerCertificate=yes;"
        )
    return (
        f"DRIVER={{{DB_DRIVER}}};"
        f"SERVER={DB_SERVER};"
        f"DATABASE={DB_NAME};"
        "Trusted_Connection=yes;"
    )

def get_db_connection():
    return pyodbc.connect(build_connection_string())


@app.route("/auth/profile", methods=["GET"])
def get_profile():
    role = (request.args.get("role") or "Ogrenci").strip()
    user_id = request.args.get("user_id", type=int)
    numara = (request.args.get("numara") or "").strip()
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        if user_id is not None:
            cursor.execute(
                """
                SELECT TOP 1 k.Id, k.AdSoyad, k.Numara, k.Rol, k.BolumOrGorev, o.OdaNo
                FROM dbo.Kullanicilar k
                LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
                WHERE k.Id = ?
                """,
                (user_id,),
            )
        elif numara:
            cursor.execute(
                """
                SELECT TOP 1 k.Id, k.AdSoyad, k.Numara, k.Rol, k.BolumOrGorev, o.OdaNo
                FROM dbo.Kullanicilar k
                LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
                WHERE k.Numara = ?
                """,
                (numara,),
            )
        elif role.lower() == "personel":
            cursor.execute(
                """
                SELECT TOP 1 k.Id, k.AdSoyad, k.Numara, k.Rol, k.BolumOrGorev, o.OdaNo
                FROM dbo.Kullanicilar k
                LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
                WHERE k.Rol = 'Personel'
                ORDER BY k.Id ASC
                """
            )
        else:
            cursor.execute(
                """
                SELECT TOP 1 k.Id, k.AdSoyad, k.Numara, k.Rol, k.BolumOrGorev, o.OdaNo
                FROM dbo.Kullanicilar k
                LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
                WHERE k.Rol = 'Ogrenci'
                ORDER BY k.Id ASC
                """
            )

        row = cursor.fetchone()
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
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT k.Id, k.AdSoyad, k.Numara, k.Rol, k.BolumOrGorev, o.OdaNo
            FROM dbo.Kullanicilar k
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
            WHERE k.Numara = ? AND k.Sifre = ? AND k.Rol = 'Ogrenci'
            """,
            (numara, sifre),
        )
        row = cursor.fetchone()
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
    birim = (data.get("birim") or "").strip()
    sifre = (data.get("sifre") or "").strip()

    if not birim or not sifre:
        return jsonify({"error": "Birim ve sifre zorunludur"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT TOP 1 Id, AdSoyad, Numara, Rol, BolumOrGorev, Birim
            FROM dbo.Kullanicilar
            WHERE Birim = ? AND Sifre = ? AND Rol = 'Personel'
            """,
            (birim, sifre),
        )
        row = cursor.fetchone()
        conn.close()

        if not row:
            return jsonify({"error": "Birim veya sifre hatali"}), 401

        return jsonify({
            "id": row[0],
            "adSoyad": row[1],
            "numara": row[2],
            "rol": row[3],
            "bolumOrGorev": row[4] or "",
            "birim": row[5] or birim,
            "yurt": "KYK Yurt",
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def ensure_meal_ratings_table(cursor):
    cursor.execute(
        """
        IF OBJECT_ID('dbo.YemekPuanlari', 'U') IS NULL
        BEGIN
            CREATE TABLE dbo.YemekPuanlari (
                Id INT IDENTITY(1,1) PRIMARY KEY,
                YemekId INT NOT NULL,
                Ogun NVARCHAR(20) NOT NULL,
                UserId NVARCHAR(100) NOT NULL,
                Puan INT NOT NULL,
                OlusturulmaTarihi DATETIME DEFAULT GETDATE()
            )
        END
        """
    )


@app.route("/meals", methods=["GET", "OPTIONS"])
def get_meals():
    if request.method == "OPTIONS":
        return ("", 200)

    user_id = str(request.args.get("user_id") or "").strip()

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_meal_ratings_table(cursor)
        conn.commit()

        cursor.execute(
            """
            SELECT Id, Donem, Tarih, Kahvalti, AksamYemegi
            FROM dbo.YemekMenuleri
            ORDER BY Tarih ASC
            """
        )
        rows = cursor.fetchall()

        cursor.execute(
            """
            SELECT YemekId, Ogun, AVG(CAST(Puan AS FLOAT)) AS Ort, COUNT(*) AS OySayisi
            FROM dbo.YemekPuanlari
            GROUP BY YemekId, Ogun
            """
        )
        puan_map = {}
        for pr in cursor.fetchall():
            puan_map[(pr[0], (pr[1] or "").strip().lower())] = (
                round(float(pr[2]), 1),
                int(pr[3]),
            )

        benim_map = {}
        if user_id:
            cursor.execute(
                """
                SELECT YemekId, Ogun, Puan
                FROM dbo.YemekPuanlari
                WHERE UserId = ?
                """,
                (user_id,),
            )
            for br in cursor.fetchall():
                benim_map[(br[0], (br[1] or "").strip().lower())] = int(br[2])

        conn.close()

        sonuc = []
        for r in rows:
            y_id = r[0]
            k_ort, k_oy = puan_map.get((y_id, "kahvalti"), (0.0, 0))
            a_ort, a_oy = puan_map.get((y_id, "aksam"), (0.0, 0))
            sonuc.append(
                {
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
                }
            )
        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/meals/clear", methods=["DELETE", "OPTIONS"])
def clear_meals():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM dbo.YemekPuanlari")
        cursor.execute("DELETE FROM dbo.YemekMenuleri")
        conn.commit()
        return jsonify({"message": "Tum menuler temizlendi."}), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route("/meals/delete", methods=["POST", "OPTIONS"])
def delete_single_meal():
    if request.method == "OPTIONS":
        return jsonify({}), 200
    data = request.get_json(silent=True) or {}
    try:
        yemek_id = int(data.get("id") or 0)
    except Exception:
        yemek_id = 0

    if yemek_id <= 0:
        return jsonify({"error": "Gecerli bir id gerekli"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM dbo.YemekPuanlari WHERE YemekId = ?", (yemek_id,))
        cursor.execute("DELETE FROM dbo.YemekMenuleri WHERE Id = ?", (yemek_id,))
        conn.commit()
        return jsonify({"message": "Gun silindi."}), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route("/meals/rate", methods=["POST", "OPTIONS"])
def rate_meal():
    if request.method == "OPTIONS":
        return ("", 200)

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

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_meal_ratings_table(cursor)

        cursor.execute(
            """
            SELECT Id FROM dbo.YemekPuanlari
            WHERE YemekId = ? AND Ogun = ? AND UserId = ?
            """,
            (yemek_id, ogun, user_id),
        )
        mevcut = cursor.fetchone()
        if mevcut:
            cursor.execute(
                """
                UPDATE dbo.YemekPuanlari
                SET Puan = ?, OlusturulmaTarihi = GETDATE()
                WHERE Id = ?
                """,
                (puan, mevcut[0]),
            )
        else:
            cursor.execute(
                """
                INSERT INTO dbo.YemekPuanlari (YemekId, Ogun, UserId, Puan)
                VALUES (?, ?, ?, ?)
                """,
                (yemek_id, ogun, user_id, puan),
            )

        conn.commit()
        conn.close()
        return jsonify({"message": "Puan kaydedildi", "puan": puan}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/meals", methods=["POST"])
def upsert_meal():
    data = request.get_json(silent=True) or {}
    donem = (data.get("ay") or "Haftalik Menu").strip()
    tarih = (data.get("gun") or "").strip()
    kahvalti = (data.get("kahvalti") or "-").strip()
    aksam = (data.get("aksam") or "-").strip()

    if not tarih:
        return jsonify({"error": "Tarih zorunludur"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT Id FROM dbo.YemekMenuleri WHERE Tarih = ?", (tarih,))
        mevcut = cursor.fetchone()

        if mevcut:
            cursor.execute(
                """
                UPDATE dbo.YemekMenuleri
                SET Donem = ?, Kahvalti = ?, AksamYemegi = ?
                WHERE Tarih = ?
                """,
                (donem, kahvalti, aksam, tarih),
            )
            kayit_id = mevcut[0]
        else:
            cursor.execute(
                """
                INSERT INTO dbo.YemekMenuleri (Donem, Tarih, Kahvalti, AksamYemegi)
                OUTPUT INSERTED.Id
                VALUES (?, ?, ?, ?)
                """,
                (donem, tarih, kahvalti, aksam),
            )
            kayit_id = cursor.fetchone()[0]

        conn.commit()
        conn.close()
        return jsonify({"id": kayit_id, "message": "Yemek menusu kaydedildi"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/meals/weekly", methods=["POST"])
def save_weekly_meals():
    data = request.get_json(silent=True) or {}
    donem = (data.get("ay") or "Haftalik Menu").strip()
    gunler = data.get("gunler") or []

    if not isinstance(gunler, list) or len(gunler) == 0:
        return jsonify({"error": "Haftalik menu icin en az bir gun gereklidir."}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        eklenen_sayisi = 0

        cursor.execute("DELETE FROM dbo.YemekPuanlari WHERE YemekId IN (SELECT Id FROM dbo.YemekMenuleri WHERE Donem = ?)", (donem,))
        cursor.execute("DELETE FROM dbo.YemekMenuleri WHERE Donem = ?", (donem,))

        for item in gunler:
            if not isinstance(item, dict):
                continue
            tarih = (item.get("gun") or "").strip()
            kahvalti = (item.get("kahvalti") or "-").strip()
            aksam = (item.get("aksam") or "-").strip()
            if not tarih:
                continue

            cursor.execute("SELECT Id FROM dbo.YemekMenuleri WHERE Tarih = ?", (tarih,))
            mevcut = cursor.fetchone()
            if mevcut:
                cursor.execute(
                    """
                    UPDATE dbo.YemekMenuleri
                    SET Donem = ?, Kahvalti = ?, AksamYemegi = ?
                    WHERE Tarih = ?
                    """,
                    (donem, kahvalti, aksam, tarih),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO dbo.YemekMenuleri (Donem, Tarih, Kahvalti, AksamYemegi)
                    VALUES (?, ?, ?, ?)
                    """,
                    (donem, tarih, kahvalti, aksam),
                )
            eklenen_sayisi += 1

        conn.commit()
        conn.close()
        return jsonify({
            "message": "Haftalik yemek menusu kaydedildi.",
            "kayitSayisi": eklenen_sayisi,
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def ensure_announcement_columns(cursor):
    cursor.execute("""
        IF COL_LENGTH('dbo.Duyurular', 'Acil') IS NULL
        BEGIN
            ALTER TABLE dbo.Duyurular ADD Acil BIT NOT NULL DEFAULT 0
        END
    """)
    cursor.execute("""
        IF OBJECT_ID('dbo.DuyuruOkunma', 'U') IS NULL
        BEGIN
            CREATE TABLE dbo.DuyuruOkunma (
                Id INT IDENTITY(1,1) PRIMARY KEY,
                DuyuruId INT NOT NULL,
                UserId INT NOT NULL,
                OkunmaZamani DATETIME DEFAULT GETDATE()
            )
        END
    """)


@app.route("/announcements", methods=["GET"])
def get_announcements():
    user_id = request.args.get("user_id", type=int)
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_announcement_columns(cursor)
        conn.commit()

        cursor.execute("""
            SELECT Id, Baslik, Icerik, Tarih, SureSaat, OlusturmaZamani, ISNULL(Acil, 0)
            FROM Duyurular
            ORDER BY ISNULL(Acil, 0) DESC, Id DESC
        """)
        rows = cursor.fetchall()

        okunan_idler = set()
        if user_id is not None:
            cursor.execute("SELECT DuyuruId FROM dbo.DuyuruOkunma WHERE UserId = ?", (user_id,))
            okunan_idler = {r[0] for r in cursor.fetchall()}

        conn.close()

        simdi = datetime.now()
        result = []
        for row in rows:
            sure_saat = int(row[4]) if row[4] is not None else 72
            olusturma = row[5]
            suresi_doldu = False
            bitis_str = ""
            if isinstance(olusturma, datetime):
                bitis = olusturma + timedelta(hours=sure_saat)
                suresi_doldu = simdi > bitis
                bitis_str = bitis.strftime("%Y-%m-%d %H:%M")

            result.append({
                "id": row[0],
                "baslik": row[1],
                "icerik": row[2],
                "tarih": row[3],
                "sureSaat": sure_saat,
                "suresiDoldu": suresi_doldu,
                "bitisZamani": bitis_str,
                "acil": bool(row[6]),
                "okundu": row[0] in okunan_idler,
            })
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/announcements", methods=["POST"])
def add_announcement():
    data = request.get_json(silent=True) or {}
    baslik = (data.get("baslik") or "").strip()
    icerik = (data.get("icerik") or "").strip()
    tarih = (data.get("tarih") or datetime.now().strftime("%Y-%m-%d")).strip()
    sure_saat = int(data.get("sure_saat", 72))
    acil = 1 if data.get("acil") else 0

    if not baslik or not icerik:
        return jsonify({"error": "Baslik ve icerik zorunludur."}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_announcement_columns(cursor)
        cursor.execute("""
            INSERT INTO Duyurular (Baslik, Icerik, Tarih, SureSaat, OlusturmaZamani, Acil)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, GETDATE(), ?)
        """, (baslik, icerik, tarih, sure_saat, acil))
        yeni_id = cursor.fetchone()[0]
        conn.commit()
        conn.close()
        return jsonify({
            "id": yeni_id,
            "message": "Duyuru eklendi.",
            "sureSaat": sure_saat,
            "suresiDoldu": False,
            "acil": bool(acil),
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/announcements/<int:duyuru_id>/read", methods=["POST", "OPTIONS"])
def mark_announcement_read(duyuru_id):
    if request.method == "OPTIONS":
        return ("", 200)
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id gerekli"}), 400
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_announcement_columns(cursor)
        cursor.execute(
            "SELECT Id FROM dbo.DuyuruOkunma WHERE DuyuruId = ? AND UserId = ?",
            (duyuru_id, int(user_id)),
        )
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO dbo.DuyuruOkunma (DuyuruId, UserId) VALUES (?, ?)",
                (duyuru_id, int(user_id)),
            )
        conn.commit()
        conn.close()
        return jsonify({"message": "Okundu olarak isaretlendi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/announcements/<int:duyuru_id>", methods=["DELETE"])
def delete_announcement(duyuru_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM Duyurular WHERE Id = ?", (duyuru_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Duyuru silindi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def ensure_complaint_columns(cursor):
    cursor.execute("""
        IF COL_LENGTH('dbo.Arizalar', 'OlusturulmaTarihi') IS NULL
        BEGIN
            ALTER TABLE dbo.Arizalar ADD OlusturulmaTarihi DATETIME NOT NULL DEFAULT GETDATE()
        END
    """)


@app.route("/complaints", methods=["GET"])
def get_complaints():
    user_id = request.args.get("user_id", type=int)
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_complaint_columns(cursor)
        conn.commit()

        base_sql = """
            SELECT
                a.Id,
                a.Aciklama,
                a.Kategori,
                a.Aciliyet,
                a.Durum,
                COALESCE(o.OdaNo, '-') AS OdaNo,
                COALESCE(k.AdSoyad, 'Ogrenci') AS OgrenciAd,
                a.UserId,
                a.OlusturulmaTarihi
            FROM dbo.Arizalar a
            LEFT JOIN dbo.Kullanicilar k ON a.UserId = k.Id
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
        """

        if user_id is not None:
            cursor.execute(base_sql + " WHERE a.UserId = ? ORDER BY a.Id DESC", (user_id,))
        else:
            cursor.execute(base_sql + " ORDER BY a.Id DESC")

        rows = cursor.fetchall()
        conn.close()

        sonuc = []
        for r in rows:
            tarih_str = ""
            if isinstance(r[8], datetime):
                tarih_str = r[8].strftime("%d.%m.%Y %H:%M")
            elif r[8] is not None:
                tarih_str = str(r[8])[:16]

            sonuc.append(
                {
                    "id": r[0],
                    "aciklama": r[1],
                    "kategori": r[2],
                    "aciliyet": r[3],
                    "durum": r[4],
                    "odaNo": r[5] or "-",
                    "ogrenciAd": r[6] or "Ogrenci",
                    "userId": r[7],
                    "tarih": tarih_str,
                }
            )
        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/complaints", methods=["POST"])
def add_complaint():
    try:
        data = request.get_json(silent=True) or {}
        user_id = int(data.get("user_id", 1))
        aciklama = (data.get("aciklama") or "").strip()
        kategori = (data.get("kategori") or "Genel").strip()
        aciliyet = (data.get("aciliyet") or "Normal").strip()
        durum = "bekliyor"

        if not aciklama:
            return jsonify({"error": "Aciklama bos olamaz"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_complaint_columns(cursor)
        cursor.execute(
            """
            INSERT INTO Arizalar (UserId, Aciklama, Kategori, Aciliyet, Durum, OlusturulmaTarihi)
            OUTPUT INSERTED.Id, INSERTED.OlusturulmaTarihi
            VALUES (?, ?, ?, ?, ?, GETDATE())
            """,
            (user_id, aciklama, kategori, aciliyet, durum),
        )
        row = cursor.fetchone()
        yeni_id = row[0]
        tarih_str = row[1].strftime("%d.%m.%Y %H:%M") if isinstance(row[1], datetime) else datetime.now().strftime("%d.%m.%Y %H:%M")
        conn.commit()
        conn.close()
        return jsonify({
            "id": yeni_id,
            "message": "Ariza kaydedildi",
            "durum": durum,
            "tarih": tarih_str,
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/complaints/<int:ariza_id>", methods=["PATCH"])
def update_complaint(ariza_id):
    try:
        data = request.get_json(silent=True) or {}
        durum = (data.get("durum") or "").strip()
        if not durum:
            return jsonify({"error": "Durum zorunludur"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE Arizalar SET Durum = ? WHERE Id = ?",
            (durum, ariza_id),
        )
        conn.commit()
        conn.close()
        return jsonify({"message": "Ariza durumu guncellendi", "durum": durum}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/complaints/<int:ariza_id>", methods=["DELETE"])
def delete_complaint(ariza_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM Arizalar WHERE Id = ?", (ariza_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Ariza kaydi silindi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/complaints/completed", methods=["DELETE"])
def delete_completed_complaints():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # Durum degerin ('cozuldu', 'tamamlandi', 'bitti' vb.) hangisiyse ona gore guncelle
        cursor.execute(
            "DELETE FROM dbo.Arizalar WHERE LOWER(Durum) IN ('cozuldu', 'tamamlandi', 'bitti')"
        )
        silinen_adet = cursor.rowcount
        conn.commit()
        conn.close()
        return jsonify({"silinen": silinen_adet, "message": "Biten arizalar silindi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def ensure_laundry_schema(cursor):
    cursor.execute("""
        IF OBJECT_ID('dbo.ArizaliMakineler', 'U') IS NULL
        BEGIN
            CREATE TABLE dbo.ArizaliMakineler (
                MakineAdi NVARCHAR(100) PRIMARY KEY,
                GuncellemeTarihi DATETIME NOT NULL DEFAULT GETDATE()
            )
        END
    """)
    cursor.execute("""
        IF COL_LENGTH('dbo.CamasirRandevulari', 'Program') IS NULL
        BEGIN
            ALTER TABLE dbo.CamasirRandevulari ADD Program NVARCHAR(100) NULL
        END
    """)


@app.route("/laundry/broken-machines", methods=["GET"])
def get_broken_machines():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_laundry_schema(cursor)
        conn.commit()
        cursor.execute("SELECT MakineAdi FROM dbo.ArizaliMakineler")
        rows = cursor.fetchall()
        conn.close()
        return jsonify([r[0] for r in rows]), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/laundry/broken-machines/toggle", methods=["POST"])
def toggle_broken_machine():
    try:
        data = request.get_json(silent=True) or {}
        makine = (data.get("makine") or "").strip()
        if not makine:
            return jsonify({"error": "Makine adi bos olamaz"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_laundry_schema(cursor)

        cursor.execute(
            "SELECT COUNT(1) FROM dbo.ArizaliMakineler WHERE MakineAdi = ?",
            (makine,),
        )
        var_mi = cursor.fetchone()[0] > 0

        if var_mi:
            cursor.execute(
                "DELETE FROM dbo.ArizaliMakineler WHERE MakineAdi = ?",
                (makine,),
            )
            durum = "aktif"
        else:
            cursor.execute(
                "INSERT INTO dbo.ArizaliMakineler (MakineAdi) VALUES (?)",
                (makine,),
            )
            durum = "arizali"

        conn.commit()
        conn.close()
        return jsonify({"makine": makine, "durum": durum}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/laundry", methods=["GET"])
def get_laundry():
    user_id = request.args.get("user_id", type=int)
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_laundry_schema(cursor)
        conn.commit()

        base_sql = """
            SELECT
                c.Id,
                c.Makine,
                c.Saat,
                c.Durum,
                COALESCE(o.OdaNo, '-') AS OdaNo,
                COALESCE(k.AdSoyad, 'Ogrenci') AS OgrenciAd,
                c.UserId,
                COALESCE(c.Program, 'Standart') AS Program
            FROM dbo.CamasirRandevulari c
            LEFT JOIN dbo.Kullanicilar k ON c.UserId = k.Id
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
        """

        if user_id is not None:
            cursor.execute(base_sql + " WHERE c.UserId = ? ORDER BY c.Id DESC", (user_id,))
        else:
            cursor.execute(base_sql + " ORDER BY c.Id DESC")

        rows = cursor.fetchall()
        conn.close()

        sonuc = [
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
        ]
        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/laundry", methods=["POST"])
def add_laundry():
    try:
        data = request.get_json(silent=True) or {}
        user_id = int(data.get("user_id", 1))
        makine = (data.get("makine") or "").strip()
        saat = (data.get("saat") or "").strip()
        program = (data.get("program") or "Standart").strip()
        durum = (data.get("durum") or "Onaylandi").strip()

        if not makine or not saat:
            return jsonify({"error": "Makine ve saat zorunludur"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_laundry_schema(cursor)

        # 1. Makine arizali mi kontrol et
        cursor.execute(
            "SELECT COUNT(1) FROM dbo.ArizaliMakineler WHERE MakineAdi = ?",
            (makine,),
        )
        if cursor.fetchone()[0] > 0:
            conn.close()
            return jsonify({
                "error": f"{makine} personel tarafindan arizali (bakimda) isaretlendi."
            }), 409

        # 2. Cakisma kontrolu (Iptal edilmis randevular saati bloke etmez)
        cursor.execute(
            """
            SELECT COUNT(1)
            FROM CamasirRandevulari
            WHERE Makine = ? AND Saat = ? AND LOWER(COALESCE(Durum, '')) != 'iptal'
            """,
            (makine, saat),
        )
        cakisma_sayisi = cursor.fetchone()[0]
        if cakisma_sayisi > 0:
            conn.close()
            return jsonify({
                "error": f"{makine} icin {saat} diliminde zaten aktif randevu var."
            }), 409

        cursor.execute(
            """
            INSERT INTO CamasirRandevulari (UserId, Makine, Saat, Durum, Program)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, makine, saat, durum, program),
        )
        yeni_id = cursor.fetchone()[0]
        conn.commit()
        conn.close()
        return jsonify({
            "id": yeni_id,
            "message": "Camasir randevusu kaydedildi",
            "durum": durum,
            "program": program,
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/laundry/<int:randevu_id>", methods=["PATCH"])
def update_laundry(randevu_id):
    try:
        data = request.get_json(silent=True) or {}
        durum = (data.get("durum") or "").strip()
        if not durum:
            return jsonify({"error": "Durum zorunludur"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE CamasirRandevulari SET Durum = ? WHERE Id = ?",
            (durum, randevu_id),
        )
        conn.commit()
        conn.close()
        return jsonify({"message": "Randevu durumu guncellendi", "durum": durum}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/laundry/<int:randevu_id>", methods=["DELETE"])
def delete_laundry(randevu_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM CamasirRandevulari WHERE Id = ?", (randevu_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Camasir randevusu silindi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/linen", methods=["GET"])
def get_linen():
    user_id = request.args.get("user_id", type=int)
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        base_sql = """
            SELECT
                n.Id,
                n.Tarih,
                n.Durum,
                COALESCE(o.OdaNo, '-') AS OdaNo,
                COALESCE(k.AdSoyad, 'Ogrenci') AS OgrenciAd,
                n.UserId
            FROM dbo.NevresimTalepleri n
            LEFT JOIN dbo.Kullanicilar k ON n.UserId = k.Id
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
        """

        if user_id is not None:
            cursor.execute(base_sql + " WHERE n.UserId = ? ORDER BY n.Id DESC", (user_id,))
        else:
            cursor.execute(base_sql + " ORDER BY n.Id DESC")

        rows = cursor.fetchall()
        conn.close()

        sonuc = [
            {
                "id": r[0],
                "tarih": r[1],
                "durum": r[2],
                "odaNo": r[3] or "-",
                "ogrenciAd": r[4] or "Ogrenci",
                "userId": r[5],
            }
            for r in rows
        ]
        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/linen", methods=["POST"])
def add_linen():
    try:
        data = request.get_json(silent=True) or {}
        user_id = int(data.get("user_id", 1))
        tarih_str = (data.get("tarih") or datetime.now().strftime("%Y-%m-%d")).strip()
        durum = (data.get("durum") or "Degisim Talep Edildi").strip()

        try:
            istek_tarihi = datetime.strptime(tarih_str[:10], "%Y-%m-%d").date()
        except ValueError:
            return jsonify({"error": "Gecersiz tarih formati (YYYY-AA-GG olmali)"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT TOP 1 Tarih
            FROM NevresimTalepleri
            WHERE UserId = ?
            ORDER BY Id DESC
            """,
            (user_id,),
        )
        son_kayit = cursor.fetchone()

        if son_kayit and son_kayit[0]:
            try:
                son_tarih = datetime.strptime(str(son_kayit[0])[:10], "%Y-%m-%d").date()
                gecen_gun = (istek_tarihi - son_tarih).days
                if gecen_gun < 7:
                    kalan_gun = max(1, 7 - gecen_gun)
                    conn.close()
                    return jsonify({
                        "error": f"7 gun dolmadan yeni nevresim talebi acilamaz. {kalan_gun} gun sonra tekrar deneyebilirsiniz."
                    }), 409
            except Exception:
                pass

        cursor.execute(
            """
            INSERT INTO NevresimTalepleri (UserId, Tarih, Durum)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?)
            """,
            (user_id, istek_tarihi.strftime("%Y-%m-%d"), durum),
        )
        yeni_id = cursor.fetchone()[0]
        conn.commit()
        conn.close()
        return jsonify({
            "id": yeni_id,
            "message": "Nevresim talebi kaydedildi",
            "durum": durum,
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/linen/<int:talep_id>", methods=["PATCH"])
def update_linen(talep_id):
    try:
        data = request.get_json(silent=True) or {}
        durum = (data.get("durum") or "").strip()
        if not durum:
            return jsonify({"error": "Durum zorunludur"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE NevresimTalepleri SET Durum = ? WHERE Id = ?",
            (durum, talep_id),
        )
        conn.commit()
        conn.close()
        return jsonify({"message": "Nevresim durumu guncellendi", "durum": durum}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/linen/<int:talep_id>", methods=["DELETE"])
def delete_linen(talep_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM NevresimTalepleri WHERE Id = ?", (talep_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Nevresim talebi silindi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/marketplace", methods=["POST"])
def add_marketplace():
    try:
        data = request.get_json(silent=True) or {}
        raw_user_id = data.get("user_id", data.get("userId", 1))
        user_id = int(raw_user_id)
        baslik = (data.get("baslik") or "").strip()
        fiyat = (data.get("fiyat") or "").strip()
        satildi = 1 if data.get("satildi") else 0
        favori = 1 if data.get("favori") else 0
        gorseller = data.get("gorseller") or []
        gorseller_json = json.dumps(gorseller)

        if not baslik or not fiyat:
            return jsonify({"error": "Baslik ve fiyat zorunludur"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO PazaryeriIlanlari (UserId, Baslik, Fiyat, Satildi, Favori, GorsellerJson)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, baslik, fiyat, satildi, favori, gorseller_json),
        )
        yeni_id = cursor.fetchone()[0]
        conn.commit()
        conn.close()
        return jsonify({
            "id": str(yeni_id),
            "userId": user_id,
            "message": "Ilan kaydedildi",
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/marketplace", methods=["GET"])
def get_marketplace():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT Id, UserId, Baslik, Fiyat, Satildi, Favori, GorsellerJson
            FROM PazaryeriIlanlari
            ORDER BY Id DESC
            """
        )
        rows = cursor.fetchall()
        sonuc = []
        for r in rows:
            gorseller = []
            if r[6]:
                try:
                    parsed = json.loads(r[6])
                    if isinstance(parsed, list):
                        gorseller = parsed
                except Exception:
                    gorseller = []
            sonuc.append(
                {
                    "id": str(r[0]),
                    "userId": r[1],
                    "baslik": r[2],
                    "fiyat": r[3],
                    "satildi": bool(r[4]),
                    "favori": bool(r[5]),
                    "gorseller": gorseller,
                }
            )
        conn.close()
        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/marketplace/<int:ilan_id>", methods=["PATCH"])
def update_marketplace(ilan_id):
    try:
        data = request.get_json(silent=True) or {}
        conn = get_db_connection()
        cursor = conn.cursor()

        alanlar = []
        parametreler = []

        if "baslik" in data:
            alanlar.append("Baslik = ?")
            parametreler.append(str(data["baslik"]).strip())
        if "fiyat" in data:
            alanlar.append("Fiyat = ?")
            parametreler.append(str(data["fiyat"]).strip())
        if "satildi" in data:
            alanlar.append("Satildi = ?")
            parametreler.append(1 if data["satildi"] else 0)
        if "favori" in data:
            alanlar.append("Favori = ?")
            parametreler.append(1 if data["favori"] else 0)
        if "gorseller" in data:
            alanlar.append("GorsellerJson = ?")
            parametreler.append(json.dumps(data["gorseller"] or []))

        if not alanlar:
            conn.close()
            return jsonify({"error": "Guncellenecek alan bulunamadi"}), 400

        parametreler.append(ilan_id)
        sorgu = f"UPDATE PazaryeriIlanlari SET {', '.join(alanlar)} WHERE Id = ?"
        cursor.execute(sorgu, tuple(parametreler))
        conn.commit()
        conn.close()
        return jsonify({"message": "Ilan guncellendi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/marketplace/<int:ilan_id>", methods=["DELETE"])
def delete_marketplace(ilan_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM PazaryeriIlanlari WHERE Id = ?", (ilan_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Ilan silindi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/marketplace/<int:ilan_id>/purchase-request", methods=["POST", "OPTIONS"])
def create_purchase_request(ilan_id):
    if request.method == "OPTIONS":
        return ("", 200)

    veri = request.get_json(silent=True) or {}
    alici_id = str(veri.get("alici_user_id") or "").strip()
    not_metni = str(veri.get("not_metni") or "").strip()

    if not alici_id:
        return jsonify({"error": "alici_user_id zorunlu"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT Id, UserId, Satildi FROM dbo.PazaryeriIlanlari WHERE Id = ?",
            (ilan_id,),
        )
        ilan = cursor.fetchone()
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

        # 1. Mükerrer bekleyen talep kontrolü
        cursor.execute(
            """
            SELECT TOP 1 Id
            FROM dbo.PazaryeriTalepleri
            WHERE IlanId = ? AND AliciUserId = ? AND Durum = 'bekliyor'
            """,
            (ilan_id, alici_id),
        )
        if cursor.fetchone():
            conn.close()
            return jsonify({"error": "Bu ilana zaten bekleyen bir talebin var"}), 409

        cursor.execute(
            """
            INSERT INTO dbo.PazaryeriTalepleri
                (IlanId, AliciUserId, SaticiUserId, NotMetni, Durum)
            OUTPUT INSERTED.Id
            VALUES (?, ?, ?, ?, 'bekliyor')
            """,
            (ilan_id, alici_id, satici_id, not_metni),
        )
        talep_id = cursor.fetchone()[0]
        conn.commit()
        conn.close()

        return jsonify({
            "id": talep_id,
            "ilan_id": ilan_id,
            "durum": "bekliyor",
            "message": "Satin alma talebi olusturuldu",
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/marketplace/requests", methods=["GET", "OPTIONS"])
def list_purchase_requests():
    if request.method == "OPTIONS":
        return ("", 200)

    seller_id = str(request.args.get("seller_id") or "").strip()
    if not seller_id:
        return jsonify({"error": "seller_id zorunlu"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # 3. Alıcı adı ve oda bilgisi JOIN ile çekiliyor
        cursor.execute(
            """
            SELECT
                t.Id,
                t.IlanId,
                t.AliciUserId,
                t.SaticiUserId,
                t.NotMetni,
                t.Durum,
                t.OlusturulmaTarihi,
                i.Baslik,
                i.Fiyat,
                COALESCE(k.AdSoyad, 'Ogrenci') AS AliciAd,
                COALESCE(o.OdaNo, '-') AS AliciOdaNo
            FROM dbo.PazaryeriTalepleri t
            LEFT JOIN dbo.PazaryeriIlanlari i ON i.Id = t.IlanId
            LEFT JOIN dbo.Kullanicilar k ON CAST(k.Id AS NVARCHAR(100)) = t.AliciUserId
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
            WHERE t.SaticiUserId = ?
            ORDER BY t.Id DESC
            """,
            (seller_id,),
        )
        rows = cursor.fetchall()
        conn.close()

        sonuc = [
            {
                "id": r[0],
                "ilan_id": r[1],
                "alici_user_id": r[2],
                "satici_user_id": r[3],
                "not_metni": r[4] or "",
                "durum": r[5] or "bekliyor",
                "olusturulma_tarihi": str(r[6]) if r[6] is not None else "",
                "ilan_baslik": r[7] or f"Ilan #{r[1]}",
                "ilan_fiyat": r[8] or "",
                "alici_ad": r[9] or "Ogrenci",
                "alici_oda_no": r[10] or "-",
            }
            for r in rows
        ]
        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/marketplace/my-requests", methods=["GET", "OPTIONS"])
def list_my_purchase_requests():
    if request.method == "OPTIONS":
        return ("", 200)

    buyer_id = str(request.args.get("buyer_id") or "").strip()
    if not buyer_id:
        return jsonify({"error": "buyer_id zorunlu"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                t.Id,
                t.IlanId,
                t.AliciUserId,
                t.SaticiUserId,
                t.NotMetni,
                t.Durum,
                t.OlusturulmaTarihi,
                i.Baslik,
                i.Fiyat,
                COALESCE(k.AdSoyad, 'Ogrenci') AS SaticiAd,
                COALESCE(o.OdaNo, '-') AS SaticiOdaNo
            FROM dbo.PazaryeriTalepleri t
            LEFT JOIN dbo.PazaryeriIlanlari i ON i.Id = t.IlanId
            LEFT JOIN dbo.Kullanicilar k ON CAST(k.Id AS NVARCHAR(100)) = t.SaticiUserId
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
            WHERE t.AliciUserId = ?
            ORDER BY t.Id DESC
            """,
            (buyer_id,),
        )
        rows = cursor.fetchall()
        conn.close()

        sonuc = [
            {
                "id": r[0],
                "ilan_id": r[1],
                "alici_user_id": r[2],
                "satici_user_id": r[3],
                "not_metni": r[4] or "",
                "durum": r[5] or "bekliyor",
                "olusturulma_tarihi": str(r[6]) if r[6] is not None else "",
                "ilan_baslik": r[7] or f"Ilan #{r[1]}",
                "ilan_fiyat": r[8] or "",
                "satici_ad": r[9] or "Ogrenci",
                "satici_oda_no": r[10] or "-",
            }
            for r in rows
        ]
        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/marketplace/requests/<int:talep_id>", methods=["DELETE", "OPTIONS"])
def cancel_purchase_request(talep_id):
    if request.method == "OPTIONS":
        return ("", 200)

    buyer_id = str(request.args.get("buyer_id") or "").strip()
    if not buyer_id:
        return jsonify({"error": "buyer_id zorunlu"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT AliciUserId, Durum FROM dbo.PazaryeriTalepleri WHERE Id = ?",
            (talep_id,),
        )
        kayit = cursor.fetchone()
        if not kayit:
            conn.close()
            return jsonify({"error": "Talep bulunamadi"}), 404

        if str(kayit[0]).strip() != buyer_id:
            conn.close()
            return jsonify({"error": "Bu talebi iptal etme yetkin yok"}), 403

        if (kayit[1] or "").strip().lower() != "bekliyor":
            conn.close()
            return jsonify({"error": "Sadece bekleyen talepler iptal edilebilir"}), 400

        cursor.execute("DELETE FROM dbo.PazaryeriTalepleri WHERE Id = ?", (talep_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Talep iptal edildi"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/marketplace/requests/<int:talep_id>", methods=["PATCH", "OPTIONS"])
def respond_purchase_request(talep_id):
    if request.method == "OPTIONS":
        return ("", 200)

    veri = request.get_json(silent=True) or {}
    durum = str(veri.get("durum") or "").strip().lower()
    ilan_satildi_yap = bool(veri.get("ilan_satildi_yap"))

    if durum not in ("kabul", "red"):
        return jsonify({"error": "Gecersiz durum ('kabul' veya 'red' olmali)"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT Id, IlanId FROM dbo.PazaryeriTalepleri WHERE Id = ?",
            (talep_id,),
        )
        talep = cursor.fetchone()
        if not talep:
            conn.close()
            return jsonify({"error": "Talep bulunamadi"}), 404

        ilan_id = talep[1]

        cursor.execute(
            "UPDATE dbo.PazaryeriTalepleri SET Durum = ? WHERE Id = ?",
            (durum, talep_id),
        )

        if durum == "kabul" and ilan_satildi_yap:
            cursor.execute(
                "UPDATE dbo.PazaryeriIlanlari SET Satildi = 1 WHERE Id = ?",
                (ilan_id,),
            )
            cursor.execute(
                """
                UPDATE dbo.PazaryeriTalepleri
                SET Durum = 'red'
                WHERE IlanId = ? AND Id <> ? AND Durum = 'bekliyor'
                """,
                (ilan_id, talep_id),
            )

        conn.commit()
        conn.close()
        return jsonify({
            "id": talep_id,
            "durum": durum,
            "ilan_satildi_yap": ilan_satildi_yap,
            "message": "Talep guncellendi",
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/auth/set-password", methods=["POST", "OPTIONS"])
def set_student_password():
    if request.method == "OPTIONS":
        return ("", 200)

    data = request.get_json(silent=True) or {}
    numara = str(data.get("numara") or "").strip()
    oda_no = str(data.get("odaNo") or "").strip()
    eski_sifre = str(data.get("eskiSifre") or "").strip()
    yeni_sifre = str(data.get("yeniSifre") or "").strip()

    if not numara or not oda_no or not eski_sifre or not yeni_sifre:
        return jsonify({
            "error": "Öğrenci numarası, oda no, mevcut şifre ve yeni şifre zorunludur."
        }), 400

    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT k.Id, k.Sifre
            FROM dbo.Kullanicilar k
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
            WHERE k.Numara = ? AND LOWER(COALESCE(o.OdaNo, '')) = LOWER(?) AND k.Rol = 'Ogrenci'
            """,
            (numara, oda_no),
        )
        row = cur.fetchone()
        if not row:
            conn.close()
            return jsonify({"error": "Öğrenci numarası veya oda bilgisi eşleşmedi."}), 404

        kayitli_sifre = str(row[1] or "").strip()
        if kayitli_sifre != eski_sifre:
            conn.close()
            return jsonify({"error": "Mevcut şifre hatalı."}), 401

        cur.execute("UPDATE dbo.Kullanicilar SET Sifre = ? WHERE Id = ?", (yeni_sifre, row[0]))
        conn.commit()
        conn.close()
        return jsonify({"message": "Şifreniz başarıyla güncellendi. Giriş yapabilirsiniz."}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/admin/students", methods=["POST", "OPTIONS"])
def add_or_import_student():
    if request.method == "OPTIONS":
        return ("", 200)

    data = request.get_json(silent=True) or {}
    ad_soyad = str(data.get("adSoyad") or "").strip()
    numara = str(data.get("numara") or "").strip()
    oda_no = str(data.get("odaNo") or "").strip()
    bolum = str(data.get("bolum") or "Öğrenci").strip()
    sifre = str(data.get("sifre") or "1111").strip() or "1111"

    if not ad_soyad or not numara or not oda_no:
        return jsonify({"error": "Ad soyad, öğrenci no ve oda no zorunludur."}), 400

    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("SELECT Id FROM dbo.Kullanicilar WHERE Numara = ?", (numara,))
        if cur.fetchone():
            conn.close()
            return jsonify({"error": "Bu öğrenci numarası zaten kayıtlı."}), 409

      # Oda varsa Id'sini al, yoksa dbo.Odalar tablosuna BlokAdi ile ekle
        cur.execute("SELECT Id FROM dbo.Odalar WHERE LOWER(OdaNo) = LOWER(?)", (oda_no,))
        oda_row = cur.fetchone()
        if oda_row:
            oda_id = oda_row[0]
        else:
            blok_adi = oda_no.split("-")[0].strip().upper() if "-" in oda_no else oda_no[:1].upper()
            blok_adi = blok_adi or "A"
            cur.execute(
                """
                INSERT INTO dbo.Odalar (OdaNo, BlokAdi)
                OUTPUT INSERTED.Id
                VALUES (?, ?)
                """,
                (oda_no, blok_adi),
            )
            oda_id = cur.fetchone()[0]

        cur.execute(
            """
            INSERT INTO dbo.Kullanicilar (AdSoyad, Numara, Sifre, Rol, BolumOrGorev, OdaId)
            VALUES (?, ?, ?, 'Ogrenci', ?, ?)
            """,
            (ad_soyad, numara, sifre, bolum, oda_id),
        )
        conn.commit()
        conn.close()
        return jsonify({"message": f"{ad_soyad} ({numara}) sisteme tanımlandı."}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/admin/students", methods=["GET", "OPTIONS"])
def list_students():
    if request.method == "OPTIONS":
        return ("", 200)

    q = (request.args.get("q") or "").strip().lower()
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                k.Id,
                k.AdSoyad,
                k.Numara,
                COALESCE(k.BolumOrGorev, '') AS Bolum,
                COALESCE(o.OdaNo, '-') AS OdaNo,
                COALESCE(o.BlokAdi, '') AS BlokAdi
            FROM dbo.Kullanicilar k
            LEFT JOIN dbo.Odalar o ON k.OdaId = o.Id
            WHERE k.Rol = 'Ogrenci'
            ORDER BY k.Id DESC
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
            if q and (
                q not in item["adSoyad"].lower()
                and q not in item["numara"].lower()
                and q not in item["odaNo"].lower()
            ):
                continue
            sonuc.append(item)

        return jsonify(sonuc), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/admin/students/<int:student_id>", methods=["DELETE", "OPTIONS"])
def delete_student(student_id):
    if request.method == "OPTIONS":
        return ("", 200)

    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT Id FROM dbo.Kullanicilar WHERE Id = ? AND Rol = 'Ogrenci'",
            (student_id,),
        )
        if not cur.fetchone():
            conn.close()
            return jsonify({"error": "Ogrenci bulunamadi."}), 404

        user_id_str = str(student_id)

        # Bağlı kayıtları temizle (FK kısıtına takılmamak için)
        cur.execute("DELETE FROM dbo.NevresimTalepleri WHERE UserId = ?", (student_id,))
        cur.execute("DELETE FROM dbo.CamasirRandevulari WHERE UserId = ?", (student_id,))
        cur.execute("DELETE FROM dbo.Arizalar WHERE UserId = ?", (student_id,))
        cur.execute("DELETE FROM dbo.DuyuruOkunma WHERE UserId = ?", (student_id,))
        cur.execute("DELETE FROM dbo.YemekPuanlari WHERE UserId = ?", (user_id_str,))
        cur.execute(
            "DELETE FROM dbo.PazaryeriTalepleri WHERE AliciUserId = ? OR SaticiUserId = ?",
            (user_id_str, user_id_str),
        )
        cur.execute("DELETE FROM dbo.PazaryeriIlanlari WHERE UserId = ?", (student_id,))

        cur.execute("DELETE FROM dbo.Kullanicilar WHERE Id = ? AND Rol = 'Ogrenci'", (student_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Ogrenci ve bagli kayitlari silindi."}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)