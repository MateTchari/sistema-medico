# ui_protocol.py
import json
from datetime import datetime

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTextEdit, QMessageBox
)
from PySide6.QtCore import QTimer

from db import get_conn


def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ProtocolDialog(QDialog):
    def __init__(self, parent=None, patologia_id=None, atencion_id=None):
        super().__init__(parent)

        self.patologia_id = patologia_id
        self.atencion_id = atencion_id  # ✅ clave para multi-paciente

        self.steps = []
        self.idx = 0

        # Timer (estado persistible)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.remaining = 0
        self.current_is_timer = False
        self.timer_running = False

        self.setWindowTitle("Protocolo paso a paso")
        self.resize(800, 520)

        # UI
        self.header = QLabel("")
        self.header.setStyleSheet("font-size:18px;font-weight:700;")

        self.current = QTextEdit()
        self.current.setReadOnly(True)

        self.preview_label = QLabel("Siguiente paso (preview)")
        self.preview_label.setStyleSheet("font-weight:600;")

        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(100)

        self.timer_label = QLabel("")
        self.timer_label.setStyleSheet("font-weight:600;")

        self.btn_timer = QPushButton("⏱ Iniciar contador")
        self.btn_done = QPushButton("✅ Terminé este paso")
        self.btn_prev = QPushButton("⬅ Anterior")
        self.btn_close = QPushButton("Cerrar")

        lay = QVBoxLayout(self)
        lay.addWidget(self.header)
        lay.addWidget(self.current, 1)
        lay.addWidget(self.timer_label)
        lay.addWidget(self.btn_timer)
        lay.addWidget(self.preview_label)
        lay.addWidget(self.preview)

        nav = QHBoxLayout()
        nav.addWidget(self.btn_prev)
        nav.addWidget(self.btn_done)
        nav.addStretch()
        nav.addWidget(self.btn_close)
        lay.addLayout(nav)

        # Signals
        self.btn_close.clicked.connect(self.close)
        self.btn_prev.clicked.connect(self.prev_step)
        self.btn_done.clicked.connect(self.next_step)
        self.btn_timer.clicked.connect(self.start_timer)

        # Cargar datos
        self._load_steps()
        self._load_progress()   # ✅ trae idx + timer si existe
        self._render()

        # Si el progreso decía “timer corriendo”, retomar
        if self.timer_running and self.remaining > 0:
            self.timer.start()
            self._update_timer()
            # mientras corre, no puede “terminar este paso”
            self.btn_done.setEnabled(False)
            self.btn_timer.setEnabled(False)

    # =========================
    # LOAD PASOS
    # =========================
    def _load_steps(self):
        with get_conn() as conn:
            row = conn.execute(
                "SELECT nombre, pasos_json FROM patologias WHERE id=?",
                (self.patologia_id,)
            ).fetchone()

        if not row:
            self.steps = []
            return

        self.setWindowTitle(f"Protocolo: {row['nombre']}")

        try:
            raw = json.loads(row["pasos_json"] or "[]")
        except Exception:
            raw = []

        steps = []
        for s in raw:
            if isinstance(s, str):
                steps.append({"type": "text", "text": s})
            elif isinstance(s, dict):
                if "type" not in s:
                    steps.append({"type": "text", "text": str(s)})
                else:
                    steps.append(s)
            else:
                steps.append({"type": "text", "text": str(s)})

        self.steps = steps

    # =========================
    # PROGRESO (DB)
    # =========================
    def _load_progress(self):
        """
        Lee el progreso de la atención:
        - step_idx
        - remaining_seconds
        - timer_running
        """
        if not self.atencion_id:
            # fallback: sin persistencia (no debería pasar si venís desde MainWindow)
            self.idx = 0
            self.remaining = 0
            self.timer_running = False
            return

        with get_conn() as conn:
            row = conn.execute("""
                SELECT step_idx, remaining_seconds, timer_running, patologia_id
                FROM progreso
                WHERE atencion_id = ?
            """, (self.atencion_id,)).fetchone()

            if not row:
                # Si no existe, lo creamos acá también (por robustez)
                conn.execute("""
                    INSERT INTO progreso (atencion_id, patologia_id, step_idx, remaining_seconds, timer_running, updated_at)
                    VALUES (?, ?, 0, 0, 0, ?)
                """, (self.atencion_id, self.patologia_id, _now_str()))
                conn.commit()

                self.idx = 0
                self.remaining = 0
                self.timer_running = False
                return

        # si en DB había otra patología, por ahora la respetamos como “la que está corriendo”
        # (si querés permitir cambio, lo manejamos desde MainWindow)
        self.idx = int(row["step_idx"] or 0)
        self.remaining = int(row["remaining_seconds"] or 0)
        self.timer_running = bool(row["timer_running"])

        # si la idx quedó fuera de rango (por cambios de pasos), ajustamos
        if self.idx < 0:
            self.idx = 0
        if self.idx > max(len(self.steps) - 1, 0):
            self.idx = 0

    def _save_progress(self):
        if not self.atencion_id:
            return
        with get_conn() as conn:
            conn.execute("""
                UPDATE progreso
                SET step_idx = ?,
                    remaining_seconds = ?,
                    timer_running = ?,
                    updated_at = ?
                WHERE atencion_id = ?
            """, (int(self.idx), int(self.remaining), 1 if self.timer_running else 0, _now_str(), int(self.atencion_id)))
            conn.commit()

    # =========================
    # RENDER
    # =========================
    def _render(self):
        # OJO: no stop timer si está corriendo y corresponde al paso actual
        if self.timer.isActive():
            # si el paso cambió, lo paramos (seguridad)
            self._stop_timer()

        if self.idx >= len(self.steps):
            self.header.setText("✅ Protocolo finalizado")
            self.current.setPlainText("")
            self.preview.setPlainText("")
            self.btn_done.setEnabled(False)
            self.btn_timer.setEnabled(False)
            self.btn_prev.setEnabled(len(self.steps) > 0)
            self.current_is_timer = False
            self.timer_running = False
            self.remaining = 0
            self._save_progress()
            return

        step = self.steps[self.idx]
        self.header.setText(f"PASO {self.idx + 1}/{len(self.steps)}")

        if step.get("type") == "timer":
            self.current_is_timer = True
            minutes = int(step.get("minutes", 0))
            label = (step.get("label") or "").strip()

            self.current.setPlainText(f"⏱ Esperar {minutes} minutos\n\n{label}")

            # si no está corriendo, se puede iniciar
            if not self.timer_running:
                self.btn_timer.setEnabled(True)
                self.btn_done.setEnabled(False)  # 🔒 no avanza hasta terminar
                self.timer_label.setText("")
            else:
                # está corriendo: se ve el timer
                self.btn_timer.setEnabled(False)
                self.btn_done.setEnabled(False)
        else:
            self.current_is_timer = False
            self.current.setPlainText((step.get("text") or "").strip())
            self.btn_timer.setEnabled(False)
            self.btn_done.setEnabled(True)
            self.timer_label.setText("")
            self.timer_running = False
            self.remaining = 0

        # Preview siguiente
        if self.idx + 1 < len(self.steps):
            nxt = self.steps[self.idx + 1]
            if nxt.get("type") == "timer":
                minutes = int(nxt.get("minutes", 0))
                label = (nxt.get("label") or "").strip()
                self.preview.setPlainText(f"⏱ {minutes} min — {label}")
            else:
                self.preview.setPlainText((nxt.get("text") or "").strip())
        else:
            self.preview.setPlainText("— Fin del protocolo —")

        self.btn_prev.setEnabled(self.idx > 0)

        # persistimos el índice cada vez que renderizamos
        self._save_progress()

    # =========================
    # NAV
    # =========================
    def next_step(self):
        # bloquea si es timer y no terminó
        if self.current_is_timer:
            return
        self.idx += 1
        self._save_progress()
        self._render()

    def prev_step(self):
        if self.idx > 0:
            # si había timer corriendo, lo paramos y lo marcamos como no corriendo
            self._stop_timer()
            self.timer_running = False
            self.remaining = 0
            self.timer_label.setText("")
            self.idx -= 1
            self._save_progress()
            self._render()

    # =========================
    # TIMER
    # =========================
    def start_timer(self):
        if self.idx < 0 or self.idx >= len(self.steps):
            return

        step = self.steps[self.idx]
        if step.get("type") != "timer":
            return

        minutes = int(step.get("minutes", 0))
        if minutes <= 0:
            QMessageBox.information(self, "Contador", "Este paso contador no tiene minutos válidos.")
            return

        self.remaining = minutes * 60
        self.timer_running = True

        self.btn_timer.setEnabled(False)
        self.btn_done.setEnabled(False)

        self._save_progress()

        self.timer.start()
        self._update_timer()

    def _tick(self):
        if self.remaining > 0:
            self.remaining -= 1

        # persistimos (barato, pero robusto)
        self._save_progress()

        if self.remaining <= 0:
            self._stop_timer()
            self.timer_label.setText("✅ Contador finalizado")

            # 🔓 ya deja avanzar
            self.timer_running = False
            self.current_is_timer = False
            self.remaining = 0
            self._save_progress()

            self.btn_done.setEnabled(True)
            return

        self._update_timer()

    def _update_timer(self):
        m, s = divmod(int(self.remaining), 60)
        self.timer_label.setText(f"⏳ {m:02d}:{s:02d}")

    def _stop_timer(self):
        if self.timer.isActive():
            self.timer.stop()

    # =========================
    # CLOSE: guardar progreso
    # =========================
    def closeEvent(self, event):
        # guardamos lo último antes de cerrar
        self._save_progress()
        event.accept()
