"""Démarrage automatique de CCCP avec Windows.

Utilise la clé ``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``
(pas d'élévation d'administrateur requise, propre à l'utilisateur courant).
"""

import os
import sys

import winreg

from app.config import BASE_DIR

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "CCCP"


def _current_launch_command() -> str:
    """Commande de lancement adaptée au mode exécution (frozen ou sources)."""
    if getattr(sys, "frozen", False):
        # Application portable : on pointe directement vers l'exécutable.
        return f'"{sys.executable}"'

    # Lancement depuis les sources : on utilise pythonw (sans console)
    # pour que rien ne s'affiche dans la barre des tâches au démarrage.
    exe_dir = os.path.dirname(sys.executable) or "."
    pythonw = os.path.join(exe_dir, "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = sys.executable
    main_py = BASE_DIR / "main.py"
    return f'"{pythonw}" "{main_py}"'


def set_autostart(enable: bool, key_path: str = RUN_KEY_PATH,
                  value_name: str = VALUE_NAME) -> None:
    """Activer ou désactiver le lancement au démarrage de Windows."""
    cmd = _current_launch_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
        if enable:
            winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, value_name)
            except FileNotFoundError:
                pass


def is_autostart(key_path: str = RUN_KEY_PATH,
                 value_name: str = VALUE_NAME) -> bool:
    """Indiquer si CCCP est enregistré pour démarrer avec Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, value_name)
            return True
    except FileNotFoundError:
        return False
