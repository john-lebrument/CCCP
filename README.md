# ⚡ CCCP - Couper, Copier, Coller, Persistant (v1.4.1)

Application Windows portable de gestion intelligente et persistante du presse-papier et d'extraits textuels avec arborescence, raccourcis clavier globaux et menu flottant déclenchable au curseur (souris ou clavier).

![Capture d’écran de CCCP — arborescence des extraits](docs/screenshot.jpg)

---

## 📥 Téléchargement Direct (Version Portable Autonome)

👉 **[Télécharger l’archive portable assainie (v1.4.1)](https://github.com/john-lebrument/CCCP/releases/download/v1.4.1/CCCP_v1.4.1_Portable.zip)** *(prête à l’emploi, sans installateur ; données personnelles exclues)*

1. Téléchargez et décompressez l'archive ZIP sur votre ordinateur ou clé USB.
2. Double-cliquez sur `cccp_1.4.1.exe` (ou `Lancer_cccp.bat`).
3. L'application se loge discrètement près de l'horloge Windows !

> **v1.4.1 (correctif)** : corrige le plantage du menu flottant et rend le raccourci global (ex. `F6`) fiable — il ouvre le même menu qu'`Alt + Clic Droit`, qui continue de fonctionner. Gestion 64-bit des fenêtres cibles.

---

## 🌟 Fonctionnalités Principales

1. **Menu Flottant au Curseur** :
   - Dans **n'importe quelle application** (Word, Chrome, Outlook, Bloc-notes, VS Code, etc.), utilisez votre déclencheur souris (ex: `Alt + Clic Droit`, `Ctrl + Clic Droit`, `Clic Molette`...) ou un raccourci clavier global (ex: `Ctrl+Alt+V`, `Win+Num0`...).
   - Le menu arborescent s'affiche instantanément sous la souris.
   - Sélectionnez un extrait ou un élément récent du presse-papier : il est **automatiquement collé** dans votre champ de texte !

2. **Aperçu instantané au survol (1 seconde)** :
   - Survolez n'importe quel extrait ou historique dans le menu : une bulle d'aperçu flottante affiche le **texte intégral** sans troncature.

3. **Menu contextuel (Clic Droit) sur les éléments du menu** :
   - Clic droit sur un extrait pour **modifier directement le contenu**, **supprimer le raccourci** ou **supprimer l'extrait**.
   - Clic droit sur un élément d'historique pour l'enregistrer comme extrait ou le retirer.

4. **Raccourcis Clavier Globaux (Windows & Pavé Numérique inclus)** :
   - Assignez des raccourcis globaux (ex: `Ctrl+Alt+D`, `Win+Num1`..`Win+Num9`).
   - Saisie intelligente avec détection de la touche Windows et menu d'aide pour le pavé numérique.

5. **Arborescence & Extraits Épinglés** :
   - Classez vos snippets par dossiers et sous-dossiers.
   - Épinglez (📌) vos extraits favoris pour les retrouver en haut de liste.
   - Bouton en 1 clic pour **Tout replier / Tout déplier**.
   - Réorganisation libre par glisser-déposer.

6. **Historique Automatique & Dépôt direct** :
   - Historique paramétrable (10 à 500 éléments).
   - Clic droit sur l'historique > *📁 Déposer dans un dossier...* pour classer directement un texte copié dans l'arborescence.

7. **Capture des images du presse-papier (v1.4)** :
   - Les images copiées (captures, PNG, JPG...) sont stockées dans l'historique (vignettes dans le gestionnaire, collage direct depuis le menu flottant).
   - **Les vidéos ne sont jamais capturées** : seul le bitmap (QImage) est enregistré.
   - Dédoublement automatique par empreinte (MD5) ; export/import incluent le dossier `cccp_images/`.

8. **Barre de recherche (v1.4)** :
   - Dans le **menu flottant** : tapez pour filtrer en temps réel extraits, dossiers et historique (Entrée pour fermer).
   - Dans l'onglet **Extraits** du gestionnaire : filtre l'arborescence par nom ou contenu.

9. **Lancement au démarrage de Windows (v1.4)** :
   - Case à cocher dans l'onglet **Paramètres** ; enregistrement propre dans `HKCU\...\Run` (sans élévation administrateur).

10. **Mise à jour automatique depuis GitHub (v1.4)** :
   - Bouton **« Vérifier les mises à jour sur GitHub... »** dans l'onglet Paramètres.
   - Compare la dernière release publique du dépôt avec la version installée, télécharge le zip portable avec barre de progression, puis bascule sur la nouvelle version **après fermeture**.
   - Le dossier `data/` (extraits, historique, images) est **mis de côté puis restauré intact : jamais écrasé**.

11. **Portabilité & sauvegarde** :
   - Données locales autonomes dans `data/` (historique du presse-papier et extraits).
   - Export/Import JSON et compatibilité d'import CopyQ (`.cpq`).
   - Les données locales ne sont jamais incluses dans les archives de distribution.

> **Confidentialité :** CCCP enregistre localement l'historique du presse-papier et les extraits dans `data/clipboard_data.json`. Ce fichier est ignoré par Git et exclu des paquets portables publiés. Il est créé avec des valeurs par défaut au premier lancement.

---

## 🚀 Lancement & Compilation

### Lancement depuis les sources
```bash
pip install -r requirements.txt
python main.py
```

### Compilation en application portable autonome
```bash
python package_release.py
```
L'exécutable autonome `cccp_1.4.1.exe` est généré avec son icône officielle et son environnement complet.

---

## 📁 Structure du Projet

```
CCCP/
├── app/
│   ├── config.py             # Chemins, titre CCCP, version, repo GitHub
│   ├── storage.py            # Sauvegarde JSON, arborescence, images, export/import
│   ├── clipboard_manager.py  # Surveillance du presse-papier (texte + images) & collage
│   ├── win_hooks.py          # Crochets bas-niveau Windows (Souris & Hotkeys Win32)
│   ├── autostart.py          # Lancement au démarrage (registre HKCU Run)
│   ├── updater.py            # Vérification & mise à jour auto depuis GitHub
│   └── ui/
│       ├── main_window.py    # Fenêtre principale (Extraits, Historique, Paramètres)
│       ├── popup_menu.py     # Menu flottant au curseur, recherche, aperçu hover & clic droit
│       ├── snippet_dialog.py # Dialogue création/édition d'extraits
│       ├── shortcuts_dialog.py # Vue d'ensemble de tous les raccourcis configurés
│       ├── shortcut_input_widget.py # Enregistreur intelligent Win + Pavé Num
│       └── tray_icon.py      # Icône de la zone de notification
├── Icone/
│   ├── icone.png             # Logo officiel CCCP
│   └── icone.ico             # Icône multi-résolutions Windows
├── tests/
│   └── test_smartclipboard.py# Tests unitaires automatisés
├── main.py                   # Point d'entrée de l'application
├── package_release.py        # Script de build PyInstaller & déploiement portable
└── requirements.txt          # Dépendances (PyQt6, Pillow)
```
