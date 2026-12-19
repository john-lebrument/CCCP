import json
import tempfile
import unittest
from pathlib import Path

from app.storage import StorageManager
from app.win_hooks import parse_shortcut, MOD_CONTROL, MOD_ALT, MOD_SHIFT, MOD_NOREPEAT
from app.copyq_importer import _extract_text_and_title
from package_release import package


class TestSmartClipboard(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_file = Path(self.temp_dir.name) / "test_data.json"
        self.storage = StorageManager(data_file=self.data_file)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_default_snippets_loaded(self):
        snippets = self.storage.snippets
        self.assertGreater(len(snippets), 0)
        # Check that 'Emails' folder exists in defaults
        folder_names = [s.get("name") for s in snippets if s.get("type") == "folder"]
        self.assertIn("Emails", folder_names)

    def test_history_addition_and_deduplication(self):
        # Add 3 items
        self.storage.add_history("Premier texte")
        self.storage.add_history("Deuxième texte")
        # Add consecutive duplicate
        added_dup = self.storage.add_history("Deuxième texte")
        self.assertFalse(added_dup)
        self.assertEqual(len(self.storage.history), 2)
        self.assertEqual(self.storage.history[0]["content"], "Deuxième texte")

        # Add earlier item -> should move to top without duplicate
        self.storage.add_history("Premier texte")
        self.assertEqual(len(self.storage.history), 2)
        self.assertEqual(self.storage.history[0]["content"], "Premier texte")

    def test_history_max_limit(self):
        self.storage.settings["max_history"] = 5
        for i in range(10):
            self.storage.add_history(f"Texte {i}")
        self.assertEqual(len(self.storage.history), 5)
        self.assertEqual(self.storage.history[0]["content"], "Texte 9")

    def test_add_folder_and_snippet(self):
        # Create folder
        folder = self.storage.add_folder(None, "Mon Dossier Test")
        self.assertEqual(folder["name"], "Mon Dossier Test")
        self.assertEqual(folder["type"], "folder")

        # Create snippet inside folder
        snippet = self.storage.add_snippet(
            parent_folder_id=folder["id"],
            name="Mon Snippet Test",
            content="Bonjour tout le monde",
            shortcut="Ctrl+Alt+B"
        )
        self.assertEqual(snippet["name"], "Mon Snippet Test")
        self.assertEqual(snippet["content"], "Bonjour tout le monde")
        self.assertEqual(snippet["shortcut"], "Ctrl+Alt+B")

        # Check retrieval in flat list
        flat = self.storage.get_all_snippets_flat()
        found = [p for n, p in flat if n["id"] == snippet["id"]]
        self.assertTrue(len(found) > 0)
        self.assertIn("Mon Dossier Test > Mon Snippet Test", found[0])

    def test_update_and_delete_node(self):
        snippet = self.storage.add_snippet(None, "Snippet Modif", "Avant modif", "")
        snip_id = snippet["id"]

        # Update
        updated = self.storage.update_node(snip_id, name="Snippet Modifié", content="Après modif", shortcut="Ctrl+Alt+M")
        self.assertTrue(updated)
        node = self.storage._find_node_by_id(self.storage.snippets, snip_id)
        self.assertEqual(node["name"], "Snippet Modifié")
        self.assertEqual(node["content"], "Après modif")
        self.assertEqual(node["shortcut"], "Ctrl+Alt+M")

        # Delete
        deleted = self.storage.delete_node(snip_id)
        self.assertTrue(deleted)
        self.assertIsNone(self.storage._find_node_by_id(self.storage.snippets, snip_id))

    def test_pinned_snippets(self):
        s1 = self.storage.add_snippet(None, "Snippet 1", "Contenu 1", "", pinned=False)
        s2 = self.storage.add_snippet(None, "Snippet 2", "Contenu 2", "", pinned=True)

        pinned = self.storage.get_pinned_snippets()
        pinned_ids = [s["id"] for s in pinned]
        self.assertIn(s2["id"], pinned_ids)
        self.assertNotIn(s1["id"], pinned_ids)

        # Toggle s1 to pinned
        new_state = self.storage.toggle_pinned(s1["id"])
        self.assertTrue(new_state)
        pinned = self.storage.get_pinned_snippets()
        self.assertIn(s1["id"], [s["id"] for s in pinned])

        # Toggle s1 back to unpinned
        new_state2 = self.storage.toggle_pinned(s1["id"])
        self.assertFalse(new_state2)

    def test_set_snippets_reorder(self):
        new_tree = [
            {"id": "custom-1", "type": "snippet", "name": "Premier", "content": "1", "shortcut": ""},
            {"id": "custom-2", "type": "snippet", "name": "Second", "content": "2", "shortcut": ""},
        ]
        self.storage.set_snippets(new_tree)
        self.assertEqual(len(self.storage.snippets), 2)
        self.assertEqual(self.storage.snippets[0]["name"], "Premier")
        self.assertEqual(self.storage.snippets[1]["name"], "Second")

    def test_bump_snippet_after_pinned(self):
        # Setup: Pinned 1, Unpinned A, Unpinned B, Unpinned C
        folder = self.storage.add_folder(None, "Test Folder")
        fid = folder["id"]
        p1 = self.storage.add_snippet(fid, "P1", "P1 content", pinned=True)
        a = self.storage.add_snippet(fid, "A", "A content", pinned=False)
        b = self.storage.add_snippet(fid, "B", "B content", pinned=False)
        c = self.storage.add_snippet(fid, "C", "C content", pinned=False)

        # Bump C -> should move to index 1 (right after P1)
        res = self.storage.bump_snippet(c["id"])
        self.assertTrue(res)

        f_node = self.storage._find_node_by_id(self.storage.snippets, fid)
        child_names = [ch["name"] for ch in f_node["children"]]
        self.assertEqual(child_names, ["P1", "C", "A", "B"])

        # Add P2 (pinned)
        p2 = self.storage.add_snippet(fid, "P2", "P2 content", pinned=True)
        # Bumping B -> should move right after all pinned (P1, P2)
        self.storage.bump_snippet(b["id"])
        f_node = self.storage._find_node_by_id(self.storage.snippets, fid)
        child_names = [ch["name"] for ch in f_node["children"]]
        # P1, P2 are first (or P1... P2 was inserted at end or bumped), B is right after all pinned
        pinned_count = sum(1 for ch in f_node["children"] if ch.get("pinned"))
        self.assertEqual(f_node["children"][pinned_count]["name"], "B")

    def test_rename_snippet(self):
        s = self.storage.add_snippet(None, "Original Name", "content")
        res = self.storage.rename_snippet(s["id"], "Nouveau Nom")
        self.assertTrue(res)
        node = self.storage._find_node_by_id(self.storage.snippets, s["id"])
        self.assertEqual(node["name"], "Nouveau Nom")

    def test_export_and_import(self):
        self.storage.add_history("Ceci est un test export")
        export_path = Path(self.temp_dir.name) / "export.json"

        # Export
        success = self.storage.export_data(str(export_path), include_history=True)
        self.assertTrue(success)
        self.assertTrue(export_path.exists())

        with open(export_path, "r", encoding="utf-8") as f:
            exported_content = json.load(f)
        self.assertIn("snippets", exported_content)
        self.assertIn("history", exported_content)

        # Import into fresh storage
        new_data_file = Path(self.temp_dir.name) / "imported_data.json"
        new_storage = StorageManager(data_file=new_data_file)
        new_storage.clear_history()
        new_storage.snippets.clear()

        imported = new_storage.import_data(str(export_path), merge=False)
        self.assertTrue(imported)
        self.assertEqual(len(new_storage.history), 1)
        self.assertEqual(new_storage.history[0]["content"], "Ceci est un test export")

    def test_parse_shortcut(self):
        parsed = parse_shortcut("Ctrl+Alt+D")
        self.assertIsNotNone(parsed)
        mod, vk = parsed
        self.assertEqual(mod, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT)
        self.assertEqual(vk, ord('D'))

        parsed_f = parse_shortcut("F9")
        self.assertIsNotNone(parsed_f)
        mod_f, vk_f = parsed_f
        self.assertEqual(mod_f, MOD_NOREPEAT)
        self.assertEqual(vk_f, 0x78)  # VK_F9

        # Win + Numpad test
        parsed_win_num = parse_shortcut("Win+Num1")
        self.assertIsNotNone(parsed_win_num)
        mod_w, vk_w = parsed_win_num
        self.assertEqual(mod_w, 0x0008 | MOD_NOREPEAT)
        self.assertEqual(vk_w, 0x61)  # VK_NUMPAD1

        # Meta alias test
        parsed_meta_num = parse_shortcut("Meta+Num5")
        self.assertIsNotNone(parsed_meta_num)
        mod_m, vk_m = parsed_meta_num
        self.assertEqual(mod_m, 0x0008 | MOD_NOREPEAT)
        self.assertEqual(vk_m, 0x65)  # VK_NUMPAD5

    def test_get_all_folders_flat(self):
        folder1 = self.storage.add_folder(None, "Dossier 1")
        subfolder = self.storage.add_folder(folder1["id"], "Sous-dossier")
        folder2 = self.storage.add_folder(None, "Dossier 2")

        folders = self.storage.get_all_folders_flat()
        folder_paths = [path for fid, path in folders]
        self.assertIn("(Racine)", folder_paths)
        self.assertIn("Dossier 1", folder_paths)
        self.assertIn("Dossier 1 > Sous-dossier", folder_paths)
        self.assertIn("Dossier 2", folder_paths)

    def test_copyq_plain_text_extraction(self):
        title, content = _extract_text_and_title({
            "2": b"Salutation",
            "4": "Bonjour,\nComment allez-vous ?".encode("utf-8"),
        })
        self.assertEqual(title, "Salutation")
        self.assertEqual(content, "Bonjour,\nComment allez-vous ?")

    def test_release_package_never_copies_local_user_data(self):
        source_dist = Path(self.temp_dir.name) / "build"
        source_dist.mkdir()
        (source_dist / "cccp_1.3.exe").write_bytes(b"test executable")
        user_data = source_dist / "data"
        user_data.mkdir()
        (user_data / "clipboard_data.json").write_text(
            '{"history": [{"content": "private clipboard text"}]}',
            encoding="utf-8",
        )

        output = Path(self.temp_dir.name) / "package"
        package(source_dist, output)

        self.assertTrue((output / "cccp_1.3.exe").is_file())
        self.assertFalse((output / "data" / "clipboard_data.json").exists())


class TestImageHistory(unittest.TestCase):
    """Stockage des images du presse-papier (PNG dans data/images, jamais de vidéo)."""

    def setUp(self):
        from PyQt6.QtGui import QImage
        self.QImage = QImage
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.storage = StorageManager(
            data_file=root / "test_data.json",
            images_dir=root / "images",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def _make_image(self, w: int, h: int, color: int = 0xFF0000FF) -> "QImage":
        img = self.QImage(w, h, self.QImage.Format.Format_ARGB32)
        img.fill(color)
        return img

    def test_image_added_with_png_file(self):
        img = self._make_image(20, 10, 0xFF00FF00)
        added = self.storage.add_image_history(img)
        self.assertTrue(added)
        self.assertEqual(len(self.storage.history), 1)
        item = self.storage.history[0]
        self.assertEqual(item["kind"], "image")
        self.assertEqual(item["width"], 20)
        self.assertEqual(item["height"], 10)
        path = self.storage.image_path_for(item)
        self.assertIsNotNone(path)
        self.assertTrue(path.is_file())

    def test_image_dedup_same_image(self):
        img1 = self._make_image(8, 8, 0xFF00FF00)
        img2 = self._make_image(8, 8, 0xFF00FF00)
        self.assertTrue(self.storage.add_image_history(img1))
        # Même contenu -> pas de doublon
        self.assertFalse(self.storage.add_image_history(img2))
        self.assertEqual(len(self.storage.history), 1)

    def test_image_readd_moves_to_top(self):
        img1 = self._make_image(8, 8, 0xFF0000FF)
        img2 = self._make_image(8, 8, 0xFF00FF00)
        self.storage.add_image_history(img1)
        self.storage.add_image_history(img2)
        self.assertEqual(self.storage.history[0]["height"], 8)
        # Re-ajouter la première image : elle remonte en tête, pas de doublon
        self.storage.add_image_history(img1)
        self.assertEqual(len(self.storage.history), 2)
        self.assertEqual(
            self.storage.history[0]["content_hash"],
            self._hash_of(img1),
        )

    def _hash_of(self, img):
        import hashlib
        import os
        fd, tmp = __import__("tempfile").mkstemp(suffix=".png")
        os.close(fd)
        try:
            img.save(tmp, "PNG")
            with open(tmp, "rb") as f:
                return hashlib.md5(f.read()).hexdigest()
        finally:
            os.remove(tmp)

    def test_image_max_limit_removes_files(self):
        self.storage.settings["max_history"] = 2
        imgs = [self._make_image(8, 8, c) for c in (0xFF0000FF, 0xFF00FF00, 0xFFFF00FF)]
        for img in imgs:
            self.storage.add_image_history(img)
        self.assertEqual(len(self.storage.history), 2)
        # Le fichier de l'image éjectée doit être supprimé du disque
        remaining_files = {
            it["image_file"] for it in self.storage.history
            if it.get("kind") == "image"
        }
        disk_files = {f.name for f in self.storage.images_dir.glob("*.png")}
        self.assertEqual(remaining_files, disk_files)

    def test_remove_history_item_deletes_image_file(self):
        self.storage.add_image_history(self._make_image(8, 8, 0xFF0000FF))
        item = self.storage.history[0]
        path = self.storage.image_path_for(item)
        self.storage.remove_history_item(item["id"])
        self.assertFalse(path.exists())
        self.assertEqual(len(self.storage.history), 0)

    def test_export_import_restores_images(self):
        self.storage.add_image_history(self._make_image(16, 9, 0xFF0000FF))
        self.storage.add_history("Un texte de test")

        export_root = Path(self.temp_dir.name) / "export"
        export_root.mkdir()
        json_path = export_root / "cccp_export.json"
        self.storage.export_data(json_path)

        # Les images sont copiées à côté du JSON
        images_out = export_root / "cccp_images"
        self.assertTrue(images_out.is_dir())
        self.assertEqual(len(list(images_out.glob("*.png"))), 1)

        # Import dans un stockage neuf (autre dossier d'images)
        import_root = Path(self.temp_dir.name) / "import"
        import_root.mkdir()
        new_storage = StorageManager(
            data_file=import_root / "test_data.json",
            images_dir=import_root / "images",
        )
        new_storage.import_data(json_path, merge=False)
        image_items = [it for it in new_storage.history if it.get("kind") == "image"]
        self.assertEqual(len(image_items), 1)
        restored = new_storage.image_path_for(image_items[0])
        self.assertTrue(restored.is_file())


class TestUpdaterVersions(unittest.TestCase):
    """Comparaison des versions pour la mise à jour auto (GitHub)."""

    def test_parse_version(self):
        from app.updater import parse_version
        self.assertEqual(parse_version("1.4"), (1, 4, 0))
        self.assertEqual(parse_version("v1.3.1"), (1, 3, 1))
        self.assertEqual(parse_version("1.4-beta"), (1, 4, 0))
        self.assertEqual(parse_version("2.0.10"), (2, 0, 10))
        self.assertEqual(parse_version(""), (0, 0, 0))

    def test_is_newer(self):
        from app.updater import is_newer
        self.assertTrue(is_newer("1.4", "1.3"))
        self.assertTrue(is_newer("1.3.1", "1.3"))
        self.assertFalse(is_newer("1.3", "1.4"))
        self.assertFalse(is_newer("1.4", "1.4"))
        self.assertFalse(is_newer("1.4", "2.0"))


class TestPopupMenuBuild(unittest.TestCase):
    """Régression : le menu flottant doit se CONSTRUIRE sans crash (F6 / Alt+clic droit).

    Bug corrigé en v1.4.1 : la barre de recherche utilisait QWidgetAction.setWidget()
    qui n'existe pas en Qt -> AttributeError au build du menu -> PyQt tuait l'app.
    """

    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = StorageManager(data_file=Path(self.temp_dir.name) / "test_data.json")
        self.storage.add_history("Entrée de test")
        from app.ui.popup_menu import SnippetPopupMenu
        self.popup = SnippetPopupMenu(
            storage=self.storage,
            on_select_paste=lambda t, h=None: None,
            on_open_manager=lambda: None,
            on_data_changed=lambda: None,
            on_select_paste_image=lambda p, h=None: None,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_build_menu_no_crash(self):
        menu = self.popup.build_menu(None)
        self.assertIsNotNone(menu)
        self.assertGreater(len(menu.actions()), 0)
        # Le menu doit contenir le titre, la barre de recherche est un widget d'angle.
        labels = [a.text() for a in menu.actions() if a.text()]
        self.assertTrue(any("CCCP" in t for t in labels))

    def test_build_menu_has_search_action(self):
        from PyQt6.QtWidgets import QLineEdit, QWidgetAction
        menu = self.popup.build_menu(None)
        search_actions = [a for a in menu.actions() if a.property("cccp_widget")]
        self.assertEqual(len(search_actions), 1)
        self.assertIsInstance(search_actions[0], QWidgetAction)
        self.assertIsInstance(search_actions[0].defaultWidget(), QLineEdit)

    def test_search_filter_hides_content_actions(self):
        from PyQt6.QtWidgets import QLineEdit

        def find_search_action(menu):
            for a in menu.actions():
                if a.property("cccp_widget"):
                    return a
            return None

        def count_visible_content(menu):
            n = 0
            for a in menu.actions():
                if a.property("cccp_role") == "content" and a.isVisible():
                    n += 1
                sub = a.menu()
                if sub is not None:
                    n += count_visible_content(sub)
            return n

        menu = self.popup.build_menu(None)
        search_action = find_search_action(menu)
        self.assertIsNotNone(search_action)
        search_edit = search_action.defaultWidget()
        self.assertIsInstance(search_edit, QLineEdit)
        before = count_visible_content(menu)
        self.assertGreater(before, 0)
        search_edit.setText("zzz_rien_n_existe_")
        after = count_visible_content(menu)
        self.assertLess(after, before)
        # La barre de recherche reste visible pendant le filtre.
        self.assertTrue(search_action.isVisible())
        # Et le reset restaure tout.
        search_edit.setText("")
        self.assertEqual(count_visible_content(menu), before)


class TestAutostart(unittest.TestCase):
    """Commande de lancement au démarrage (registre HKCU\\...\\Run)."""

    def test_launch_command_not_frozen_points_to_main_py(self):
        from app import autostart
        cmd = autostart._current_launch_command()
        self.assertIn("main.py", cmd)

    def test_set_and_query_autostart(self):
        # Le registre est modifié pour l'utilisateur courant : on le restaure après.
        from app import autostart
        previous = autostart.is_autostart()
        try:
            autostart.set_autostart(True)
            self.assertTrue(autostart.is_autostart())
            autostart.set_autostart(False)
            self.assertFalse(autostart.is_autostart())
        finally:
            autostart.set_autostart(previous)


if __name__ == "__main__":
    unittest.main()
