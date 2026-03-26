# ui_main.py
from datetime import datetime

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QListWidget,
    QPushButton, QLabel, QMessageBox, QListWidgetItem, QInputDialog, QDialog
)
from PySide6.QtGui import QIcon, QPixmap, QPainter, QFont
from PySide6.QtCore import Qt, QSize

from db import get_conn
from ui_edit import EditDialog
from ui_protocol import ProtocolDialog


def _now_str():
    # ISO simple, ordenable
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class MainWindow(QWidget):
    def __init__(self, admin: bool = False, user_id: int | None = None, username: str = ""):
        super().__init__()
        self.is_admin = admin
        self.user_id = user_id
        self.username = username or ""

        self.setWindowTitle("Guía Sistemática Hospitalaria")
        self.resize(1100, 680)

        # =======================
        # ESTADO UI
        # =======================
        self._current_atencion_id = None  # paciente seleccionado "adentro"
        self._current_patologia_id = None # patología seleccionada

        # =======================
        # HEADER (modo + usuario)
        # =======================
        self.header = QLabel()
        if self.is_admin:
            self.header.setText("Modo: ADMINISTRADOR")
        else:
            self.header.setText(f"Modo: USUARIO  |  {self.username}")
        self.header.setStyleSheet("font-size: 14px; font-weight: 600;")

        # =======================
        # PANEL IZQUIERDO: PACIENTES ADENTRO
        # =======================
        self.patients_title = QLabel("Pacientes en consultorio (sin egreso)")
        self.patients_title.setStyleSheet("font-size: 14px; font-weight: 700;")

        self.patients_list = QListWidget()

        self.btn_ingresar = QPushButton("➕ Ingresar paciente")
        self.btn_egresar = QPushButton("🚪 Egresar paciente")
        self.btn_egresar.setEnabled(False)

        left = QVBoxLayout()
        left.addWidget(self.patients_title)
        left.addWidget(self.patients_list, 1)

        left_actions = QHBoxLayout()
        left_actions.addWidget(self.btn_ingresar)
        left_actions.addWidget(self.btn_egresar)
        left.addLayout(left_actions)

        # =======================
        # PANEL DERECHO: PATOLOGÍAS (TU GRILLA)
        # =======================
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar patología por nombre o keywords...")

        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setIconSize(QSize(96, 96))
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setSpacing(18)
        self.grid.setMovement(QListWidget.Static)

        self.selected_info = QLabel("Seleccioná un paciente y una patología para iniciar.")
        self.selected_info.setStyleSheet("font-weight:600;")

        self.btn_start = QPushButton("▶ Iniciar / Continuar protocolo del paciente")
        self.btn_start.setEnabled(False)

        # BOTONES ADMIN (CRUD patologías)
        if self.is_admin:
            self.btn_new = QPushButton("➕ Nueva patología")
            self.btn_edit = QPushButton("✏️ Editar patología")
            self.btn_del = QPushButton("🗑️ Borrar patología")

        right = QVBoxLayout()
        right.addWidget(QLabel("Patologías"))
        right.addWidget(self.search)
        right.addWidget(self.grid, 1)
        right.addWidget(self.selected_info)
        right.addWidget(self.btn_start)

        if self.is_admin:
            admin_actions = QHBoxLayout()
            admin_actions.addWidget(self.btn_new)
            admin_actions.addWidget(self.btn_edit)
            admin_actions.addWidget(self.btn_del)
            admin_actions.addStretch(1)
            right.addLayout(admin_actions)

        # =======================
        # ROOT LAYOUT
        # =======================
        root = QVBoxLayout()
        root.addWidget(self.header)

        mid = QHBoxLayout()
        mid.addLayout(left, 1)
        mid.addLayout(right, 2)
        root.addLayout(mid, 1)

        self.setLayout(root)

        # =======================
        # SIGNALS
        # =======================
        self.search.textChanged.connect(self.refresh_grid)
        self.grid.currentItemChanged.connect(self.on_patologia_selected)
        self.grid.itemDoubleClicked.connect(self.open_protocol_quick)

        self.patients_list.currentItemChanged.connect(self.on_patient_selected)
        self.btn_ingresar.clicked.connect(self.on_ingresar)
        self.btn_egresar.clicked.connect(self.on_egresar)

        self.btn_start.clicked.connect(self.open_protocol)

        if self.is_admin:
            self.btn_new.clicked.connect(self.on_new)
            self.btn_edit.clicked.connect(self.on_edit)
            self.btn_del.clicked.connect(self.on_delete)

        # =======================
        # INIT
        # =======================
        self.refresh_patients()
        self.refresh_grid()
        self._refresh_start_state()

    # =====================================================
    # ICONO CON LETRA
    # =====================================================
    def _letter_icon(self, letter: str) -> QIcon:
        size = 96
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)

        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)

        p.setBrush(Qt.white)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, size, size, 14, 14)

        p.setPen(Qt.black)
        f = QFont()
        f.setPointSize(34)
        f.setBold(True)
        p.setFont(f)
        p.drawText(pix.rect(), Qt.AlignCenter, letter.upper()[:1] if letter else "?")
        p.end()

        return QIcon(pix)

    # =====================================================
    # LISTA PACIENTES "ADENTRO"
    # =====================================================
    def refresh_patients(self):
        self.patients_list.blockSignals(True)
        self.patients_list.clear()

        with get_conn() as conn:
            if self.is_admin:
                rows = conn.execute("""
                    SELECT a.id AS atencion_id,
                        p.nombre AS paciente,
                        u.username AS usuario,
                        a.ingreso_at,
                        pr.step_idx,
                        pr.remaining_seconds,
                        pr.timer_running,
                        pa.nombre AS patologia
                    FROM atenciones a
                    JOIN pacientes p ON p.id = a.paciente_id
                    JOIN usuarios u ON u.id = a.user_id
                    LEFT JOIN progreso pr ON pr.atencion_id = a.id
                    LEFT JOIN patologias pa ON pa.id = pr.patologia_id
                    WHERE a.egreso_at IS NULL
                    ORDER BY a.ingreso_at DESC
                """).fetchall()

            else:
                rows = conn.execute("""
                    SELECT a.id AS atencion_id,
                           p.nombre AS paciente,
                           a.ingreso_at
                    FROM atenciones a
                    JOIN pacientes p ON p.id = a.paciente_id
                    WHERE a.egreso_at IS NULL AND a.user_id = ?
                    ORDER BY a.ingreso_at DESC
                """, (self.user_id,)).fetchall()

        for r in rows:
            if self.is_admin:
                pat = (r["patologia"] or "—")
                step = (int(r["step_idx"]) + 1) if r["step_idx"] is not None else "-"
                if r["timer_running"]:
                    rem = int(r["remaining_seconds"] or 0)
                    mm, ss = divmod(rem, 60)
                    timer_txt = f"⏳ {mm:02d}:{ss:02d}"
                else:
                    timer_txt = ""

                text = f"{r['paciente']} — {r['usuario']} — {r['ingreso_at']} — {pat} — Paso {step} {timer_txt}"
            else:
                text = f"{r['paciente']}  —  {r['ingreso_at']}"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, int(r["atencion_id"]))
            self.patients_list.addItem(item)

        self.patients_list.blockSignals(False)

        # reset selección si quedó inválida
        self._current_atencion_id = None
        self.btn_egresar.setEnabled(False)
        self._refresh_start_state()

    def on_patient_selected(self, item: QListWidgetItem):
        if not item:
            self._current_atencion_id = None
            self.btn_egresar.setEnabled(False)
            self._refresh_start_state()
            return

        self._current_atencion_id = item.data(Qt.UserRole)
        self.btn_egresar.setEnabled(True)
        self._refresh_start_state()

    def on_ingresar(self):
        nombre, ok = QInputDialog.getText(self, "Ingreso", "Nombre del paciente:")
        if not ok:
            return
        nombre = (nombre or "").strip()
        if not nombre:
            QMessageBox.information(self, "Validación", "El nombre no puede estar vacío.")
            return

        with get_conn() as conn:
            # paciente (si no existe, crear)
            row = conn.execute("SELECT id FROM pacientes WHERE nombre = ?", (nombre,)).fetchone()
            if row:
                paciente_id = row["id"]
            else:
                cur = conn.execute("INSERT INTO pacientes (nombre) VALUES (?)", (nombre,))
                paciente_id = cur.lastrowid

            # crear atención "adentro"
            conn.execute("""
                INSERT INTO atenciones (paciente_id, user_id, ingreso_at, egreso_at)
                VALUES (?, ?, ?, NULL)
            """, (paciente_id, self.user_id, _now_str()))

            conn.commit()

        self.refresh_patients()

    def on_egresar(self):
        item = self.patients_list.currentItem()
        if not item:
            return

        atencion_id = item.data(Qt.UserRole)
        res = QMessageBox.question(
            self,
            "Confirmar egreso",
            "¿Confirmás el egreso de este paciente?",
            QMessageBox.Yes | QMessageBox.No
        )
        if res != QMessageBox.Yes:
            return

        with get_conn() as conn:
            conn.execute("""
                UPDATE atenciones
                SET egreso_at = ?
                WHERE id = ?
            """, (_now_str(), atencion_id))
            conn.commit()

        self.refresh_patients()

    # =====================================================
    # GRID PATOLOGÍAS
    # =====================================================
    def refresh_grid(self):
        q = self.search.text().strip().lower()

        self.grid.blockSignals(True)
        self.grid.clear()

        with get_conn() as conn:
            if not q:
                rows = conn.execute("""
                    SELECT id, nombre
                    FROM patologias
                    ORDER BY nombre COLLATE NOCASE
                """).fetchall()
            else:
                like = f"%{q}%"
                rows = conn.execute("""
                    SELECT id, nombre
                    FROM patologias
                    WHERE lower(nombre) LIKE ? OR lower(keywords) LIKE ?
                    ORDER BY nombre COLLATE NOCASE
                """, (like, like)).fetchall()

        for r in rows:
            nombre = (r["nombre"] or "").strip()
            letter = nombre[:1] if nombre else "?"
            item = QListWidgetItem(nombre)
            item.setIcon(self._letter_icon(letter))
            item.setData(Qt.UserRole, int(r["id"]))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
            self.grid.addItem(item)

        self.grid.blockSignals(False)

        self._current_patologia_id = None
        self._refresh_start_state()

    def on_patologia_selected(self, curr: QListWidgetItem, prev: QListWidgetItem):
        if not curr:
            self._current_patologia_id = None
            self._refresh_start_state()
            return
        self._current_patologia_id = curr.data(Qt.UserRole)
        self._refresh_start_state()

    def _refresh_start_state(self):
        ok = bool(self._current_atencion_id) and bool(self._current_patologia_id)
        self.btn_start.setEnabled(ok)

        if not self._current_atencion_id:
            self.selected_info.setText("Seleccioná un paciente (adentro) para iniciar el proceso.")
            return
        if not self._current_patologia_id:
            self.selected_info.setText("Seleccioná una patología para ese paciente.")
            return

        self.selected_info.setText("Listo: podés iniciar/continuar el protocolo para el paciente seleccionado.")

    # =====================================================
    # ABRIR / CONTINUAR PROTOCOLO
    # =====================================================
    def _ensure_progress(self, atencion_id: int, patologia_id: int):
        """
        Si el paciente no tiene progreso, lo crea.
        Si ya tiene progreso, NO lo pisa (continúa).
        """
        with get_conn() as conn:
            row = conn.execute("""
                SELECT id, patologia_id
                FROM progreso
                WHERE atencion_id = ?
            """, (atencion_id,)).fetchone()

            if row:
                # Si querés forzar cambio de patología, acá sería el lugar (por ahora: no)
                return

            conn.execute("""
                INSERT INTO progreso (atencion_id, patologia_id, step_idx, remaining_seconds, timer_running, updated_at)
                VALUES (?, ?, 0, 0, 0, ?)
            """, (atencion_id, patologia_id, _now_str()))
            conn.commit()

    def open_protocol(self):
        if not self._current_atencion_id or not self._current_patologia_id:
            return

        self._ensure_progress(self._current_atencion_id, self._current_patologia_id)

        # ✅ ProtocolDialog ahora debería aceptar atencion_id para guardar progreso
        dlg = ProtocolDialog(self, patologia_id=self._current_patologia_id, atencion_id=self._current_atencion_id)
        dlg.exec()

        # al volver, refresco (por si admin quiere ver estado)
        self.refresh_patients()

    def open_protocol_quick(self, item: QListWidgetItem):
        # doble click: abre protocolo si hay paciente seleccionado
        if not self._current_atencion_id:
            QMessageBox.information(self, "Paciente", "Primero seleccioná un paciente que esté en consultorio.")
            return
        self._current_patologia_id = item.data(Qt.UserRole)
        self._refresh_start_state()
        self.open_protocol()

    # =====================================================
    # CRUD PATOLOGÍAS (ADMIN)
    # =====================================================
    def on_new(self):
        dlg = EditDialog(self, patologia_id=None)
        if dlg.exec() == QDialog.Accepted:
            self.refresh_grid()

    def on_edit(self):
        item = self.grid.currentItem()
        if not item:
            QMessageBox.information(self, "Editar", "Seleccioná una patología primero.")
            return
        pid = item.data(Qt.UserRole)
        dlg = EditDialog(self, patologia_id=pid)
        if dlg.exec() == QDialog.Accepted:
            self.refresh_grid()

    def on_delete(self):
        item = self.grid.currentItem()
        if not item:
            QMessageBox.information(self, "Borrar", "Seleccioná una patología primero.")
            return

        pid = item.data(Qt.UserRole)

        res = QMessageBox.question(
            self,
            "Confirmar",
            "¿Seguro que querés borrar esta patología?",
            QMessageBox.Yes | QMessageBox.No
        )
        if res != QMessageBox.Yes:
            return

        with get_conn() as conn:
            conn.execute("DELETE FROM patologias WHERE id = ?", (pid,))
            conn.commit()

        self.refresh_grid()
