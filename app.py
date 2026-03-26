# app.py
import sys
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox

from ui_main import MainWindow
from db import init_db, get_conn

ADMIN_PASSWORD = "SERGIO123"


def choose_mode_and_run():
    app = QApplication(sys.argv)

    # Inicializa DB (tablas, etc.)
    init_db()

    # 1) Elegir modo
    modes = ["Usuario", "Administrador"]
    mode, ok = QInputDialog.getItem(
        None,
        "Ingreso",
        "Elegí el modo de acceso:",
        modes,
        0,
        False
    )
    if not ok:
        return 0

    is_admin = (mode == "Administrador")

    # 2) Si es admin, pedir contraseña
    if is_admin:
        pwd, ok = QInputDialog.getText(
            None,
            "Administrador",
            "Ingresá la contraseña:",
            QLineEdit.Password
        )
        if (not ok) or (pwd != ADMIN_PASSWORD):
            QMessageBox.warning(None, "Acceso denegado", "Contraseña incorrecta.")
            return 0

    # 3) Pedir usuario (para ambos modos)
    username, ok = QInputDialog.getText(
        None,
        "Usuario",
        "Ingresá tu nombre de usuario:",
        QLineEdit.Normal
    )
    if (not ok) or (not username.strip()):
        return 0

    username = username.strip()

    # 4) Crear/obtener user_id
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM usuarios WHERE username = ?",
            (username,)
        ).fetchone()

        if row:
            user_id = row["id"]
        else:
            cur = conn.execute(
                "INSERT INTO usuarios (username) VALUES (?)",
                (username,)
            )
            user_id = cur.lastrowid

        conn.commit()

    # 5) Abrir ventana según modo
    w = MainWindow(admin=is_admin, user_id=user_id, username=username)
    w.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(choose_mode_and_run())
