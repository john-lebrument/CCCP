"""Mise à jour de CCCP depuis les releases GitHub.

Principe (application portable Windows) :
1. Interroger ``/releases/latest`` de l'API GitHub (public, pas d'auth).
2. Comparer la version distante avec ``APP_VERSION``.
3. Télécharger le zip portable, l'extraire dans ``<app>/_cccp_update/``.
4. Générer un script batch (posé dans %TEMP%, pour éviter tout conflit
   d'auto-suppression) qui, APRÈS la fermeture de l'application :
     - met de côté le dossier ``data/`` (historique + extraits + images),
     - recopie la nouvelle version par-dessus (robocopy /MIR),
     - restaure ``data/`` intact (jamais écrasé),
     - relance le nouvel exécutable et nettoie le staging.

Aucune dépendance externe : urllib, zipfile, winreg, subprocess uniquement.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from app.config import (
    APP_VERSION,
    BASE_DIR,
    DATA_DIR,
    GITHUB_API_LATEST_RELEASE,
)

STAGING_DIR_NAME = "_cccp_update"
DATA_BACKUP_DIR_NAME = "_cccp_data_backup"


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------
def parse_version(version: str) -> tuple:
    """'v1.3.1' / '1.4' / '1.4-beta' -> (1, 3, 1) / (1, 4, 0) / (1, 4, 0)."""
    if not version:
        return (0, 0, 0)
    v = version.strip().lstrip("vV")
    parts = []
    for chunk in re.split(r"[.\-+]", v):
        m = re.match(r"^(\d+)", chunk)
        if m:
            parts.append(int(m.group(1)))
        else:
            break
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def is_newer(remote_version: str, local_version: str = APP_VERSION) -> bool:
    return parse_version(remote_version) > parse_version(local_version)


# ---------------------------------------------------------------------------
# API GitHub
# ---------------------------------------------------------------------------
def get_latest_release(timeout: int = 20) -> dict:
    """Renvoie les infos de la dernière release publique du dépôt."""
    req = urllib.request.Request(
        GITHUB_API_LATEST_RELEASE,
        headers={
            "User-Agent": f"CCCP-Updater/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp)

    assets = [
        a for a in data.get("assets", [])
        if a.get("name", "").lower().endswith(".zip")
    ]
    portable = [a for a in assets if "portable" in a.get("name", "").lower()]
    asset = (portable or assets or [None])[0]

    return {
        "tag": data.get("tag_name", ""),
        "version": (data.get("tag_name", "") or "").lstrip("vV"),
        "name": data.get("name", data.get("tag_name", "")),
        "html_url": data.get("html_url", ""),
        "published_at": data.get("published_at", ""),
        "zip_url": asset.get("browser_download_url") if asset else None,
        "zip_name": asset.get("name") if asset else None,
    }


# ---------------------------------------------------------------------------
# Workers Qt (réseau, hors thread UI)
# ---------------------------------------------------------------------------
class UpdateCheckWorker(QThread):
    """Vérifie rapidement s'il existe une release plus récente."""

    found_update = pyqtSignal(dict)      # infos de la release (si plus récente)
    up_to_date = pyqtSignal(str)         # version locale
    failed = pyqtSignal(str)             # message d'erreur

    def run(self):
        try:
            release = get_latest_release()
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
            return
        if not release.get("version"):
            self.failed.emit("Aucune release publiée sur GitHub.")
            return
        if is_newer(release["version"]):
            self.found_update.emit(release)
        else:
            self.up_to_date.emit(APP_VERSION)


class DownloadWorker(QThread):
    """Télécharge le zip de la release avec suivi de progression."""

    status_changed = pyqtSignal(str)
    progress = pyqtSignal(int, int)      # pourcentage, taille totale (octets)
    finished_ok = pyqtSignal(str)        # chemin local du zip téléchargé
    failed = pyqtSignal(str)

    def __init__(self, url: str, dest: Path, parent=None):
        super().__init__(parent)
        self.url = url
        self.dest = Path(dest)

    def run(self):
        try:
            self.dest.parent.mkdir(parents=True, exist_ok=True)
            tmp_dest = self.dest.with_suffix(".part")

            def _hook(blocks, block_size, total):
                if total and total > 0:
                    self.progress.emit(
                        min(99, int(blocks * block_size * 100 / total)),
                        int(total),
                    )

            urllib.request.urlretrieve(self.url, str(tmp_dest), reporthook=_hook)
            tmp_dest.replace(self.dest)
            self.progress.emit(100, self.dest.stat().st_size)
            self.finished_ok.emit(str(self.dest))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


# ---------------------------------------------------------------------------
# Extraction & préparation de la mise à jour
# ---------------------------------------------------------------------------
def staging_dir() -> Path:
    return BASE_DIR / STAGING_DIR_NAME


def prepare_update(zip_path: Path) -> dict:
    """Extrait le zip dans le staging et localise le nouvel exécutable.

    Retourne ``{"newapp": Path, "new_exe": str|None, "staging": Path}``.
    """
    zip_path = Path(zip_path)
    staging = staging_dir()
    extracted = staging / "extracted"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    extracted.mkdir(parents=True)

    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(extracted)

    entries = list(extracted.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        # Zip avec un dossier racine unique (format des releases CCCP)
        newapp = entries[0]
    else:
        newapp = extracted

    new_exe = None
    for candidate in sorted(newapp.glob("cccp_*.exe")):
        new_exe = candidate.name
        break
    if new_exe is None:
        for candidate in sorted(newapp.glob("*.exe")):
            new_exe = candidate.name
            break

    return {"newapp": newapp, "new_exe": new_exe, "staging": staging}


# ---------------------------------------------------------------------------
# Script de bascule (après fermeture de l'application)
# ---------------------------------------------------------------------------
def build_update_bat() -> str:
    """Contenu du batch de bascule. ASCII uniquement (codepage Windows).

    Arguments : %1=APPDIR  %2=PID  %3=NEWEXE  %4=NEWAPP (chemin relatif)
    """
    return f"""@echo off
setlocal EnableExtensions
set "APPDIR=%~1"
set "PID=%~2"
set "NEWEXE=%~3"
set "NEWAPP=%~4"
if not defined APPDIR exit /b 1
cd /d "%APPDIR%"

REM --- 1. Attendre la fermeture complete de l'application ---
:waitloop
tasklist /FI "PID eq %PID%" 2>nul | find "%PID%" >nul
if not errorlevel 1 (
  timeout /t 1 /nobreak >nul
  goto waitloop
)
timeout /t 2 /nobreak >nul

REM --- 2. Mettre de cote les donnees utilisateur (data/) ---
if exist "data" move /Y "data" "{DATA_BACKUP_DIR_NAME}" >nul 2>&1

REM --- 3. Copier la nouvelle version par-dessus (supprime les fichiers obsoles) ---
robocopy "%NEWAPP%" "%APPDIR%" /MIR /XD "{STAGING_DIR_NAME}" "{DATA_BACKUP_DIR_NAME}" /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo ERREUR: la mise a jour a echoue. Consultez les fichiers dans %APPDIR%\\{STAGING_DIR_NAME}
  pause
  exit /b 1
)

REM --- 4. Restaurer les donnees utilisateur (JAMAIS ecrasees) ---
if exist "{DATA_BACKUP_DIR_NAME}" (
  if exist "data" rmdir /s /q "data"
  move /Y "{DATA_BACKUP_DIR_NAME}" "data" >nul
)

REM --- 5. Relancer la nouvelle version ---
if exist "%APPDIR%\\%NEWEXE%" start "" "%APPDIR%\\%NEWEXE%"

REM --- 6. Nettoyage du staging ---
if exist "%APPDIR%\\{STAGING_DIR_NAME}" rmdir /s /q "%APPDIR%\\{STAGING_DIR_NAME}"

REM --- 7. Auto-suppression du batch (pose dans %%TEMP%%) ---
del "%~f0"
exit /b 0
"""


def launch_update_bat(app_dir: Path, new_exe: str, newapp_rel: str) -> Path:
    """Écrit le batch dans %TEMP% et le lance détaché, puis renvoie son chemin."""
    temp_root = Path(os.environ.get("TEMP") or os.environ.get("TMP")
                     or Path.home())
    bat_path = temp_root / f"cccp_maj_{os.getpid()}.bat"
    bat_path.write_text(build_update_bat(), encoding="ascii")

    cmd = [
        "cmd", "/c", str(bat_path),
        str(app_dir), str(os.getpid()), new_exe, newapp_rel,
    ]
    if sys.platform == "win32":
        subprocess.Popen(
            cmd,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
        )
    else:  # dev hors Windows : on exécute tel quel (pour tests)
        subprocess.Popen(cmd, close_fds=True)
    return bat_path
