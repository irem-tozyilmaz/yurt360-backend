from datetime import datetime
import json
import os
from flask import Flask, jsonify, request
from flask_cors import CORS
import psycopg2

app = Flask(__name__)
CORS(app)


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


def ensure_tables(cur):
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
        CREATE TABLE IF NOT EXISTS "Arizalar" (
            "Id" SERIAL PRIMARY KEY,
            "UserId" INT NOT NULL,
            "Aciklama" TEXT NOT NULL,
            "Kategori" VARCHAR(60) DEFAULT 'Genel',
            "Aciliyet" VARCHAR(30) DEFAULT 'Normal',
            "Durum" VARCHAR(30) DEFAULT 'bekliyor',
            "OlusturulmaTarihi" TIMESTAMP DEFAULT NOW()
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
        """
    )


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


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
        ensure_tables(cur)
        conn.commit()
        cur.execute(
            """
            SELECT k."Id", k."AdSoyad", k."Numara", k."Rol", k."BolumOrGorev", o."OdaNo"
            FROM "Kullanicilar" k
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
            WHERE k."Numara" = %s AND k."Sifre" = %s AND k."Rol" = 'Ogrenci'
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
    birim = (data.get("birim") or "").strip()
    sifre = (data.get("sifre") or "").strip()
    if not birim or not sifre:
        return jsonify({"error": "Birim ve sifre zorunludur"}), 400
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        ensure_tables(cur)
        conn.commit()
        cur.execute(
            """
            SELECT "Id", "AdSoyad", "Numara", "Rol", "BolumOrGorev", "Birim"
            FROM "Kullanicilar"
            WHERE "Birim" = %s AND "Sifre" = %s AND "Rol" = 'Personel'
            LIMIT 1
            """,
            (birim, sifre),
        )
        row = cur.fetchone()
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


@app.route("/complaints", methods=["GET", "POST"])
def complaints():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_tables(cur)
    conn.commit()
    if request.method == "GET":
        user_id = request.args.get("user_id", type=int)
        sql = """
            SELECT a."Id", a."Aciklama", a."Kategori", a."Aciliyet", a."Durum",
                   COALESCE(o."OdaNo", '-'), COALESCE(k."AdSoyad", 'Ogrenci'),
                   a."UserId", a."OlusturulmaTarihi"
            FROM "Arizalar" a
            LEFT JOIN "Kullanicilar" k ON a."UserId" = k."Id"
            LEFT JOIN "Odalar" o ON k."OdaId" = o."Id"
        """
        if user_id is not None:
            cur.execute(sql + ' WHERE a."UserId" = %s ORDER BY a."Id" DESC', (user_id,))
        else:
            cur.execute(sql + ' ORDER BY a."Id" DESC')
        rows = cur.fetchall()
        conn.close()
        return jsonify([
            {
                "id": r[0],
                "aciklama": r[1],
                "kategori": r[2],
                "aciliyet": r[3],
                "durum": r[4],
                "odaNo": r[5],
                "ogrenciAd": r[6],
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


@app.route("/marketplace", methods=["GET", "POST"])
def marketplace():
    conn = get_db_connection()
    cur = conn.cursor()
    ensure_tables(cur)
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
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING "Id"
        """,
        (user_id, baslik, fiyat, bool(data.get("satildi")), bool(data.get("favori")), json.dumps(data.get("gorseller") or [])),
    )
    yeni_id = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return jsonify({"id": str(yeni_id), "userId": user_id}), 201


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
