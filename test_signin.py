import asyncio
import json
from http.cookies import SimpleCookie
import os
import re
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

with patch.dict(os.environ, {"SESSION_SECRET_KEY": "signin-test-session-key"}):
    from main import app
from routes.auth import password_hash
from routes.signin import return_path


class SigninTests(unittest.TestCase):
    def setUp(self):
        self.cookies = SimpleCookie()
        self.user = {"id": 42, "username": "test", "name": "Test", "role": "teacher"}
        config = patch.dict(os.environ, {
            "GOOGLE_CLIENT_ID": "test-client",
            "GOOGLE_CLIENT_SECRET": "test-secret",
            "GOOGLE_REDIRECT_URI": "http://localhost/auth/google/callback",
        })
        config.start()
        self.addCleanup(config.stop)

    def request(self, method, url, form=None):
        url = urlsplit(url)
        messages = []
        cookie = self.cookies.output(header="", sep=";").strip().encode()

        async def receive():
            return {"type": "http.request", "body": urlencode(form or {}).encode()}

        async def send(message):
            messages.append(message)

        asyncio.run(app({
            "type": "http", "asgi": {"version": "3.0"}, "method": method,
            "scheme": "http", "path": url.path, "query_string": url.query.encode(),
            "headers": [(b"host", b"localhost"), (b"cookie", cookie),
                        (b"content-type", b"application/x-www-form-urlencoded")],
            "server": ("localhost", 80),
        }, receive, send))
        response = messages[0]
        headers = dict(response["headers"])
        if b"set-cookie" in headers:
            self.cookies.load(headers[b"set-cookie"].decode())
        return response["status"], headers, messages[-1]["body"].decode()

    def csrf(self):
        status, _, html = self.request("GET", "/login")
        self.assertEqual(status, 200)
        return re.search(r'name="csrf" value="([^"]+)"', html)[1]

    def test_teacher_registration_requires_csrf_and_ignores_submitted_role(self):
        path = "/register/teacher"
        _, _, login = self.request("GET", "/login")
        self.assertIn(f'href="{path}"', login)
        status, _, form = self.request("GET", path)
        self.assertEqual(status, 200)
        self.assertIn('autocomplete="new-password"', form)
        fields = {"username": "demo-teacher", "password": "test-password", "name": "Demo", "role": "admin"}
        with patch("routes.signin.create_pending_account") as create:
            self.assertEqual(self.request("POST", path, dict(fields, csrf="invalid"))[0], 403)
            create.assert_not_called()
            status, headers, _ = self.request("POST", path, dict(fields, csrf=self.csrf()))
            self.assertEqual((status, headers[b"location"]), (303, b"/login?next=%2Fscheduling-page"))
            create.assert_called_once_with("demo-teacher", "test-password", "Demo", role="teacher")
        _, _, login = self.request("GET", headers[b"location"].decode())
        self.assertIn("教師帳號已送出，請等待管理員審核。", login)
        self.assertEqual(self.request("GET", "/auth/me")[0], 401)

    def test_teacher_review_rejects_non_admins(self):
        path = "/admin/teacher-accounts"
        form = {"csrf": self.csrf(), "action": "approve"}
        self.assertEqual(self.request("GET", path)[0], 401)
        for role in ("teacher", "user"):
            with self.subTest(role=role), patch("routes.admin.require_approved_user", return_value={"role": role}):
                self.assertEqual(self.request("GET", path)[0], 403)
                self.assertEqual(self.request("POST", f"{path}/13", form)[0], 403)

    def test_teacher_review_requires_csrf_and_limits_updates_to_teachers(self):
        path = "/admin/teacher-accounts"
        admin = {"id": 1, "role": "admin"}
        with patch("routes.admin.require_approved_user", return_value=admin), \
             patch("routes.signin.pending_users", return_value=[]) as pending, \
             patch("routes.signin.review_pending_user") as review:
            self.assertEqual(self.request("GET", path)[0], 200)
            pending.assert_called_once_with(teachers_only=True)
            self.assertEqual(self.request("POST", f"{path}/13", {"csrf": "invalid", "action": "approve"})[0], 403)
            review.assert_not_called()
            status, headers, _ = self.request("POST", f"{path}/13", {"csrf": self.csrf(), "action": "approve"})
            self.assertEqual((status, headers[b"location"]), (303, path.encode()))
            review.assert_called_once_with(13, 1, "approved", teachers_only=True)
            self.assertIn("教師帳號已核准。", self.request("GET", path)[2])
            self.assertNotIn("教師帳號已核准。", self.request("GET", path)[2])

    def test_guest_can_open_each_public_space_page(self):
        for path in ("/rooms-page", "/floorplans-page", "/rooms-page/42"):
            with self.subTest(path=path):
                status, _, html = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertIn(f"/login?next={path}", html)

    def test_language_switch_applies_to_home_spaces_and_booking(self):
        destination = "/borrows-room-page?room_id=42"
        status, headers, _ = self.request(
            "GET", "/language/en?" + urlencode({"next": destination})
        )
        self.assertEqual((status, headers[b"location"]), (303, destination.encode()))
        _, _, page = self.request("GET", "/")
        self.assertIn('lang="en"', page)
        self.assertIn("Course scheduling", page)
        self.assertIn('href="/scheduling-page"', page)
        self.assertIn('href="/borrows-page"', page)
        _, _, page = self.request("GET", "/rooms-page")
        self.assertIn("Search spaces", page)
        with patch("main.require_approved_user", return_value=self.user):
            status, _, page = self.request("GET", "/borrows-page")
        self.assertEqual(status, 200)
        self.assertIn("By room", page)
        self.request("GET", "/language/zh-Hant")
        _, _, page = self.request("GET", "/rooms-page")
        self.assertIn('lang="zh-Hant"', page)
        self.assertIn("空間搜尋", page)

    def test_room_booking_link_preserves_room_through_sign_in(self):
        destination = "/borrows-room-page?room_id=42"
        code, _, detail = self.request("GET", "/rooms-page/42")
        self.assertEqual(code, 200)
        self.assertIn(f'href="{destination}"', detail)
        code, headers, _ = self.request("GET", destination)
        self.assertEqual(code, 303)
        login_url = headers[b"location"].decode()
        code, _, login = self.request("GET", login_url)
        self.assertEqual(code, 200)
        target = re.search(r'name="next" value="([^"]+)"', login)[1]
        csrf = re.search(r'name="csrf" value="([^"]+)"', login)[1]
        with patch("routes.signin.authenticate", return_value=self.user):
            code, headers, _ = self.request("POST", "/login", {
                "csrf": csrf, "next": target, "username": "test", "password": "pw",
            })
        self.assertEqual((code, headers[b"location"]), (303, destination.encode()))
        with patch("main.require_approved_user", return_value=self.user):
            self.assertEqual(self.request("GET", destination)[0], 200)

    def test_booking_room_list_uses_shared_room_cards_and_metadata(self):
        self.assertEqual(self.request("GET", "/borrows/rooms")[0], 401)
        with patch("routes.signin.authenticate", return_value=self.user):
            self.assertEqual(self.request("POST", "/login", {
                "username": "test", "password": "pw", "csrf": self.csrf(),
            })[0], 303)
        room = {"id": 42, "code": "管112", "name": "一般教室", "floor": "1F",
                "capacity": 50, "equipment": "投影機、白板", "image_url": "/static/images/example.jpg"}
        with patch("routes.borrows.get_db") as database:
            cursor = database.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            cursor.fetchall.return_value = [room]
            status, _, body = self.request("GET", "/borrows/rooms")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), {"rooms": [room]})
            for column in ("floor", "capacity", "equipment", "image_url"):
                self.assertIn(column, cursor.execute.call_args.args[0])
        with patch("main.require_approved_user", return_value=self.user):
            _, _, booking = self.request("GET", "/borrows-page")
            _, _, spaces = self.request("GET", "/rooms-page")
            for page in (booking, spaces):
                self.assertIn('/static/js/room-cards.js', page)
                self.assertIn('/static/css/room-cards.css', page)
            self.assertIn('id="bookingRoomList" class="room-card-grid"', booking)
            self.assertIn('/borrows-room-page?room_id=', booking)

    def test_inventory_routes_require_an_administrator(self):
        form = {"code": "KEY", "name": "Key", "category": "key", "quantity": 1, "csrf": "bad"}
        self.assertEqual(self.request("GET", "/admin/inventory")[0], 401)
        self.assertEqual(self.request("POST", "/admin/inventory", form)[0], 401)
        with patch("routes.admin.require_approved_user", return_value=self.user):
            self.assertEqual(self.request("GET", "/admin/inventory")[0], 403)
            self.assertEqual(self.request("POST", "/admin/inventory", form)[0], 403)
        with patch("routes.admin.require_approved_user", return_value={**self.user, "role": "admin"}):
            self.assertEqual(self.request("POST", "/admin/inventory", form)[0], 403)

    def test_module_menus_show_only_local_functions_and_role_specific_links(self):
        def menu(html):
            match = re.search(r'<nav class="site-menu-panel"[^>]*>(.*?)</nav>', html, re.S)
            return match[1] if match else ""

        admin_links = {
            "A": ("/admin/rooms-page", "/admin/positions-page"),
            "B": ("/admin/borrows-page", "/admin/inventory"),
            "C": ("/admin/teacher-accounts",),
        }
        for role in ("user", "teacher", "admin"):
            with self.subTest(role=role):
                account = {**self.user, "role": role}
                form = {"username": "test", "password": "pw", "csrf": self.csrf()}
                with patch("routes.signin.authenticate", return_value=account):
                    self.assertEqual(self.request("POST", "/login", form)[0], 303)
                with patch("main.require_approved_user", return_value=account), patch("routes.admin.require_approved_user", return_value=account):
                    for module, path in (("home", "/"), ("A", "/rooms-page"), ("B", "/borrows-page?view=date"), ("C", "/scheduling-page")):
                        with self.subTest(module=module):
                            status, _, html = self.request("GET", path)
                            self.assertEqual(status, 403 if module == "C" and role == "user" else 200)
                            self.assertIn('class="site-header"', html)
                            tabs = re.search(r'<nav class="site-module-nav"[^>]*>(.*?)</nav>', html, re.S)[1]
                            self.assertEqual(tabs.count('class="module-tab'), 4)
                            self.assertEqual(tabs.count('aria-current="location"'), 1)
                            panel = menu(html)
                            for owner, links in admin_links.items():
                                for link in links:
                                    self.assertEqual(f'href="{link}"' in panel, owner == module and role == "admin")
                            if module == "home":
                                self.assertEqual('data-bs-target="#createAnnouncementModal"' in panel, role == "admin")
                            if module == "B":
                                self.assertIn('href="/borrows-page?view=date" class="active"', panel)
                                self.assertIn('class="tab-pane fade show active" id="date"', html)
                            if module == "C":
                                self.assertEqual(bool(panel), role == "admin")
                                self.assertEqual('class="site-menu"' in html, role == "admin")
                                if role == "admin":
                                    self.assertEqual(re.findall(r'href="([^"]+)"', panel), ["/admin/teacher-accounts"])
                                    self.assertIn('id="c-name"', html)
                                    self.assertIn('id="link-instructor"', html)
                                elif role == "teacher":
                                    self.assertIn('id="c-name"', html)

    def test_space_pages_show_management_links_only_to_admins(self):
        pages = ("/rooms-page", "/floorplans-page", "/rooms-page/42")
        admin_pages = ("/admin/rooms-page", "/admin/positions-page")
        for role in (None, "teacher", "admin"):
            with self.subTest(role=role):
                if role:
                    form = {"username": "test", "password": "pw", "csrf": self.csrf()}
                    with patch("routes.signin.authenticate", return_value={**self.user, "role": role}):
                        self.assertEqual(self.request("POST", "/login", form)[0], 303)
                for page in pages:
                    status, _, html = self.request("GET", page)
                    self.assertEqual(status, 200)
                    self.assertIn('class="site-header"', html)
                    for admin_page in admin_pages:
                        self.assertEqual(f'href="{admin_page}"' in html, role == "admin")
                if role:
                    with patch("routes.admin.require_approved_user", return_value={**self.user, "role": role}):
                        for page in admin_pages:
                            status, _, html = self.request("GET", page)
                            self.assertEqual(status, 200 if role == "admin" else 403)
                            if role == "admin":
                                self.assertIn('class="site-header"', html)
                                for path in (*pages[:2], *admin_pages):
                                    self.assertIn(f'href="{path}"', html)
                                self.assertIn(f'href="{page}" class="active" aria-current="page"', html)

    def test_inventory_add_item_preserves_custom_english_name(self):
        with patch("routes.admin.require_approved_user", return_value={**self.user, "role": "admin"}):
            with patch("routes.inventory.get_db") as database:
                cursor = database.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
                cursor.fetchall.return_value = []
                status, _, page = self.request("GET", "/admin/inventory")
                self.assertEqual(status, 200)
                csrf = re.search(r'name="csrf" value="([^"]+)"', page)[1]
                status, _, _ = self.request("POST", "/admin/inventory", {
                    "csrf": csrf, "code": "MARKER", "name": "白板筆", "name_en": " Dry-erase marker ",
                    "category": "stationery", "quantity": 3,
                })
                self.assertEqual(status, 303)
                sql, args = cursor.execute.call_args.args
                self.assertIn("name_en", sql)
                self.assertIn("Dry-erase marker", args)

    def test_password_login_preserves_existing_account_and_status(self):
        csrf = self.csrf()
        with patch("routes.auth.get_db") as database:
            conn = database.return_value.__enter__.return_value
            cursor = conn.cursor.return_value.__enter__.return_value
            row = {**self.user, "password_hash": password_hash.hash("original-password"), "status": "pending"}
            cursor.fetchone.return_value = row
            form = {"username": "test", "password": "original-password", "csrf": csrf, "next": "/booking?room=228"}
            self.assertEqual(self.request("POST", "/login", form)[0], 403)
            row["status"] = "approved"
            status, headers, _ = self.request("POST", "/login", form)
        self.assertEqual((status, headers[b"location"]), (303, b"/booking?room=228"))
        self.assertEqual(self.request("GET", "/auth/me")[0], 200)
        self.assertEqual(self.request("POST", "/logout", {"csrf": self.csrf()})[0], 303)
        self.assertEqual(self.request("GET", "/auth/me")[0], 401)

    def test_google_callback_sets_avatar_and_hides_binding_form(self):
        for account in (None, self.user):
            status, headers, _ = self.request("POST", "/auth/google", {"csrf": self.csrf(), "next": "/schedule"})
            self.assertEqual(status, 303)
            state = parse_qs(urlsplit(headers[b"location"].decode()).query)["state"][0]
            with patch("routes.signin.google_profile", return_value={
                "sub": "google-42", "name": "Test",
                "picture": "https://lh3.googleusercontent.com/test",
            }) as exchange:
                with patch("routes.signin.google_account", return_value=account):
                    self.assertEqual(self.request("GET", "/auth/google/callback?code=code&state=wrong")[0], 400)
                    exchange.assert_not_called()
                    callback = f"/auth/google/callback?code=code&state={state}"
                    status, headers, _ = self.request("GET", callback)
                    if account:
                        replay_status, replay_headers, _ = self.request("GET", callback)
                        self.assertEqual((replay_status, replay_headers.get(b"location")), (303, b"/login"))
                        exchange.assert_called_once()
            self.assertEqual(status, 303 if account else 403)
            if account:
                self.assertEqual(headers[b"location"], b"/schedule")
                _, _, page = self.request("GET", "/rooms-page")
                self.assertIn("https://lh3.googleusercontent.com/test", page)
                with patch("routes.admin.require_approved_user", return_value=account):
                    _, _, page = self.request("GET", "/")
                self.assertIn("https://lh3.googleusercontent.com/test", page)
                _, _, page = self.request("GET", "/login")
                self.assertNotIn('id="bind-password"', page)

    def test_google_binds_to_current_account_after_password_check(self):
        with patch("routes.signin.authenticate", return_value=self.user) as verify:
            self.request("POST", "/login", {"username": "test", "password": "pw", "csrf": self.csrf()})
            with patch("routes.signin.require_approved_user", return_value=self.user):
                status, headers, _ = self.request("POST", "/auth/google", {"csrf": self.csrf(), "password": "pw"})
            verify.assert_called_with("test", "pw")
        self.assertEqual(status, 303)
        state = parse_qs(urlsplit(headers[b"location"].decode()).query)["state"][0]
        with patch("routes.signin.google_profile", return_value={"sub": "google-42"}):
            with patch("routes.signin.google_account", return_value=self.user) as lookup:
                self.assertEqual(self.request("GET", f"/auth/google/callback?code=code&state={state}")[0], 303)
                lookup.assert_called_once_with("google-42", 42)

    def test_first_google_login_creates_approved_user(self):
        from routes.signin import google_account

        with patch("routes.signin.get_db") as database:
            conn = database.return_value.__enter__.return_value
            cursor = conn.cursor.return_value.__enter__.return_value
            cursor.fetchone.side_effect = [None, {**self.user, "role": "user", "status": "approved"}]
            account = google_account("new-google-user", None, name="New user")
            self.assertEqual(account["role"], "user")
            _, insert_params = cursor.execute.call_args.args
            self.assertEqual(insert_params[-2:], ("New user", "new-google-user"))


class ReturnPathTests(unittest.TestCase):
    def test_preserves_internal_module_path_and_query(self):
        self.assertEqual(return_path("/booking?room=228"), "/booking?room=228")

    def test_rejects_external_or_ambiguous_destinations(self):
        for destination in ("https://example.com", "//example.com", "/%5cexample.com", "/%2fexample.com", "/\t/example.com"):
            with self.subTest(destination=destination):
                self.assertEqual(return_path(destination), "/rooms-page")
