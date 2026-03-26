# ui_edit.py
import json
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QTextEdit, QListWidget,
    QPushButton, QLabel, QMessageBox, QInputDialog, QListWidgetItem
)
from PySide6.QtCore import Qt
from db import get_conn

class EditDialog(QDialog):
    def __init__(self, parent=None, patologia_id=None):
        super().__init__(parent)
        self.patologia_id = patologia_id
        self.saved_id = None

        self.setWindowTitle("Editar patología" if patologia_id else "Nueva patología")
        self.resize(820, 600)

        # Campos
        self.nombre = QLineEdit()
        self.keywords = QLineEdit()
        self.resumen = QTextEdit()

        self.keywords.setPlaceholderText("Keywords separadas por coma (ej: fiebre, sepsis, shock)")
        self.resumen.setPlaceholderText("Resumen breve...")

        # Wizard de pasos
        self.pasos_list = QListWidget()
        self.paso_input = QTextEdit()
        self.paso_input.setPlaceholderText("Escribí el PASO de texto acá... (ej: 'Evaluar ABC y signos vitales')")

        self.btn_add_text = QPushButton("➕ Agregar paso (texto)")
        self.btn_add_timer = QPushButton("⏱ Agregar paso (contador)")

        self.btn_edit_step = QPushButton("✏️ Editar paso seleccionado")
        self.btn_del_step = QPushButton("🗑️ Borrar paso seleccionado")
        self.btn_up = QPushButton("⬆ Subir")
        self.btn_down = QPushButton("⬇ Bajar")

        # Guardar/cancelar
        self.btn_save = QPushButton("Guardar")
        self.btn_cancel = QPushButton("Cancelar")

        # Layout
        lay = QVBoxLayout()

        lay.addWidget(QLabel("NOMBRE"))
        lay.addWidget(self.nombre)

        lay.addWidget(QLabel("KEYWORDS"))
        lay.addWidget(self.keywords)

        lay.addWidget(QLabel("RESUMEN"))
        lay.addWidget(self.resumen, 1)

        lay.addWidget(QLabel("PROTOCOLO (paso a paso)"))

        steps_row = QHBoxLayout()

        left = QVBoxLayout()
        left.addWidget(QLabel("Pasos cargados (en orden)"))
        left.addWidget(self.pasos_list, 3)

        reorder = QHBoxLayout()
        reorder.addWidget(self.btn_up)
        reorder.addWidget(self.btn_down)
        reorder.addStretch(1)
        left.addLayout(reorder)

        step_actions = QHBoxLayout()
        step_actions.addWidget(self.btn_edit_step)
        step_actions.addWidget(self.btn_del_step)
        left.addLayout(step_actions)

        right = QVBoxLayout()
        right.addWidget(QLabel("Nuevo paso de texto"))
        right.addWidget(self.paso_input, 2)

        add_buttons = QHBoxLayout()
        add_buttons.addWidget(self.btn_add_text)
        add_buttons.addWidget(self.btn_add_timer)
        right.addLayout(add_buttons)

        steps_row.addLayout(left, 2)
        steps_row.addLayout(right, 2)

        lay.addLayout(steps_row, 3)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.btn_save)
        buttons.addWidget(self.btn_cancel)
        lay.addLayout(buttons)

        self.setLayout(lay)

        # Signals
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save.clicked.connect(self.save)

        self.btn_add_text.clicked.connect(self.add_text_step_wizard)
        self.btn_add_timer.clicked.connect(self.add_timer_step)

        self.btn_del_step.clicked.connect(self.delete_selected_step)
        self.btn_edit_step.clicked.connect(self.edit_selected_step)

        self.btn_up.clicked.connect(lambda: self.move_step(-1))
        self.btn_down.clicked.connect(lambda: self.move_step(1))

        # Load si edita
        if self.patologia_id:
            self.load()

    # ---------- helpers de item ----------
    def _add_step_item(self, step_obj: dict):
        """
        step_obj:
          - {"type":"text","text":"..."}
          - {"type":"timer","minutes":20,"label":"..."}
        """
        t = step_obj.get("type", "text")
        if t == "timer":
            minutes = int(step_obj.get("minutes", 0))
            label = (step_obj.get("label") or "Esperar").strip()
            display = f"⏱ {minutes} min — {label}"
        else:
            display = step_obj.get("text", "").strip()

        item = QListWidgetItem(display)
        item.setData(Qt.UserRole, step_obj)
        self.pasos_list.addItem(item)

    def _get_steps_from_list(self):
        steps = []
        for i in range(self.pasos_list.count()):
            item = self.pasos_list.item(i)
            obj = item.data(Qt.UserRole)
            if isinstance(obj, dict):
                steps.append(obj)
            else:
                # compat: si no hay dict, lo tratamos como texto
                steps.append({"type": "text", "text": item.text()})
        return steps

    # ---------- pasos ----------
    def add_text_step_wizard(self):
        text = self.paso_input.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Validación", "Escribí el texto del paso antes de agregar.")
            return

        self._add_step_item({"type": "text", "text": text})
        self.paso_input.clear()
        self.paso_input.setFocus()

        def refresh_list(self):
            q = self.search.text().strip().lower()
        current_id = self.selected_id()

        self.list.blockSignals(True)
        self.list.clear()

        with get_conn() as conn:
            if not q:
                rows = conn.execute(
                    "SELECT id, nombre FROM patologias ORDER BY nombre COLLATE NOCASE"
                ).fetchall()
            else:
                like = f"%{q}%"
                rows = conn.execute("""
                    SELECT id, nombre
                    FROM patologias
                    WHERE lower(nombre) LIKE ? OR lower(keywords) LIKE ?
                    ORDER BY nombre COLLATE NOCASE
                """, (like, like)).fetchall()

        for r in rows:
            self.list.addItem(f"{r['id']} — {r['nombre']}")

        self.list.blockSignals(False)

        # si quedó seleccionada una patología que todavía está en la lista, mantenela
        if current_id:
            self.select_by_id(current_id)
        else:
            # no obligues a limpiar todo cada vez que tipean,
            # solo limpia si no hay nada seleccionado
            if self.list.currentItem() is None:
                self.clear_detail()

            # Pregunta "¿hay otro paso?"
            while True:
                more = QMessageBox.question(
                    self, "¿Otro paso?", "¿Hay otro paso?",
                    QMessageBox.Yes | QMessageBox.No
                )
                if more == QMessageBox.No:
                    break

                nxt, ok = QInputDialog.getMultiLineText(
                    self, "Paso siguiente",
                    f"PASO {self.pasos_list.count() + 1} (texto):",
                    ""
                )
                if not ok:
                    break

                nxt = nxt.strip()
                if nxt:
                    self._add_step_item({"type": "text", "text": nxt})
                else:
                    QMessageBox.information(self, "Validación", "El paso no puede estar vacío.")
                    break

    def add_timer_step(self):
        minutes, ok = QInputDialog.getInt(
            self, "Paso contador", "¿Cuántos minutos querés esperar?",
            20, 1, 10000, 1
        )
        if not ok:
            return

        label, ok2 = QInputDialog.getText(
            self, "Paso contador", "Etiqueta del contador (opcional):",
        )
        if not ok2:
            label = ""

        label = (label or "Esperar").strip()
        self._add_step_item({"type": "timer", "minutes": int(minutes), "label": label})

    def delete_selected_step(self):
        row = self.pasos_list.currentRow()
        if row < 0:
            QMessageBox.information(self, "Borrar", "Seleccioná un paso primero.")
            return
        self.pasos_list.takeItem(row)

    def edit_selected_step(self):
        row = self.pasos_list.currentRow()
        if row < 0:
            QMessageBox.information(self, "Editar", "Seleccioná un paso primero.")
            return

        item = self.pasos_list.item(row)
        obj = item.data(Qt.UserRole) or {"type": "text", "text": item.text()}

        if obj.get("type") == "timer":
            minutes, ok = QInputDialog.getInt(
                self, "Editar contador", "Minutos:", int(obj.get("minutes", 20)), 1, 10000, 1
            )
            if not ok:
                return
            label, ok2 = QInputDialog.getText(
                self, "Editar contador", "Etiqueta:", obj.get("label", "Esperar")
            )
            if not ok2:
                return

            obj = {"type": "timer", "minutes": int(minutes), "label": (label or "Esperar").strip()}
        else:
            current = obj.get("text", item.text())
            new_text, ok = QInputDialog.getMultiLineText(
                self, "Editar paso (texto)", f"PASO {row + 1}:", current
            )
            if not ok:
                return
            new_text = new_text.strip()
            if not new_text:
                QMessageBox.information(self, "Validación", "El paso no puede quedar vacío.")
                return
            obj = {"type": "text", "text": new_text}

        # reescribimos display + data
        item.setData(Qt.UserRole, obj)
        if obj["type"] == "timer":
            item.setText(f"⏱ {obj['minutes']} min — {obj.get('label','Esperar')}")
        else:
            item.setText(obj["text"])

    def move_step(self, delta: int):
        row = self.pasos_list.currentRow()
        if row < 0:
            return
        new_row = row + delta
        if new_row < 0 or new_row >= self.pasos_list.count():
            return

        item = self.pasos_list.takeItem(row)
        self.pasos_list.insertItem(new_row, item)
        self.pasos_list.setCurrentRow(new_row)

    # ---------- load/save ----------
    def load(self):
        with get_conn() as conn:
            row = conn.execute("""
                SELECT nombre, keywords, resumen, pasos_json
                FROM patologias
                WHERE id = ?
            """, (self.patologia_id,)).fetchone()

        if not row:
            QMessageBox.warning(self, "Error", "No se encontró la patología.")
            self.reject()
            return

        self.nombre.setText(row["nombre"] or "")
        self.keywords.setText(row["keywords"] or "")
        self.resumen.setPlainText(row["resumen"] or "")

        # Compat: puede ser lista de strings (viejo) o lista de dicts (nuevo)
        try:
            raw = json.loads(row["pasos_json"] or "[]")
        except:
            raw = []

        self.pasos_list.clear()
        for step in raw:
            if isinstance(step, str):
                self._add_step_item({"type": "text", "text": step})
            elif isinstance(step, dict):
                self._add_step_item(step)
            else:
                self._add_step_item({"type": "text", "text": str(step)})

    def save(self):
        nombre = self.nombre.text().strip()
        keywords = self.keywords.text().strip()
        resumen = self.resumen.toPlainText().strip()
        pasos = self._get_steps_from_list()

        if not nombre:
            QMessageBox.information(self, "Validación", "El nombre es obligatorio.")
            return
        if not pasos:
            QMessageBox.information(self, "Validación", "Tenés que cargar al menos un paso.")
            return

        import json
        pasos_json = json.dumps(pasos, ensure_ascii=False)

        with get_conn() as conn:
            if self.patologia_id:
                conn.execute("""
                    UPDATE patologias
                    SET nombre=?, keywords=?, resumen=?, pasos_json=?
                    WHERE id=?
                """, (nombre, keywords, resumen, pasos_json, self.patologia_id))
            else:
                cur = conn.execute("""
                    INSERT INTO patologias (nombre, keywords, resumen, pasos_json)
                    VALUES (?, ?, ?, ?)
                """, (nombre, keywords, resumen, pasos_json))
                self.saved_id = cur.lastrowid  # 👈 clave para volver a seleccionarla

            conn.commit()

        self.accept()
