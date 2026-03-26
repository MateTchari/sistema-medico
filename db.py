# db.py
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).with_name("patologias.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # habilitar FK (SQLite lo requiere por conexión)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db():
    with get_conn() as conn:
        # =========================
        # PATOLOGÍAS (lo que ya tenías)
        # =========================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS patologias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL UNIQUE,
            keywords TEXT DEFAULT '',
            resumen TEXT DEFAULT '',
            pasos_json TEXT NOT NULL
        )
        """)

        # =========================
        # USUARIOS (para registrar quién hizo qué)
        # =========================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE
        )
        """)

        # =========================
        # PACIENTES
        # =========================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS pacientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL
        )
        """)

        # =========================
        # ATENCIONES (ingreso/egreso)
        # un paciente puede entrar varias veces (múltiples atenciones)
        # =========================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS atenciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paciente_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            ingreso_at TEXT NOT NULL,
            egreso_at TEXT,
            FOREIGN KEY (paciente_id) REFERENCES pacientes(id) ON DELETE RESTRICT,
            FOREIGN KEY (user_id) REFERENCES usuarios(id) ON DELETE RESTRICT
        )
        """)

        # Índices útiles
        conn.execute("CREATE INDEX IF NOT EXISTS idx_atenciones_egreso ON atenciones(egreso_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_atenciones_user ON atenciones(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_atenciones_paciente ON atenciones(paciente_id)")

        # =========================
        # PROGRESO (en qué paso va esa atención)
        # 1 fila por atención activa (o aunque egresó, si querés conservar histórico)
        # =========================
        conn.execute("""
        CREATE TABLE IF NOT EXISTS progreso (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            atencion_id INTEGER NOT NULL UNIQUE,
            patologia_id INTEGER NOT NULL,
            step_idx INTEGER NOT NULL DEFAULT 0,
            remaining_seconds INTEGER NOT NULL DEFAULT 0,
            timer_running INTEGER NOT NULL DEFAULT 0, -- 0/1
            updated_at TEXT NOT NULL,
            FOREIGN KEY (atencion_id) REFERENCES atenciones(id) ON DELETE CASCADE,
            FOREIGN KEY (patologia_id) REFERENCES patologias(id) ON DELETE RESTRICT
        )
        """)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_progreso_patologia ON progreso(patologia_id)")
        conn.commit()
