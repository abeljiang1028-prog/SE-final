import re
import unittest
from http.cookies import SimpleCookie
from unittest.mock import patch

import test_signin


class SchedulingAccessTests(unittest.TestCase):
    def setUp(self):
        self.client = test_signin.SigninTests()
        self.client.cookies = SimpleCookie()

    def test_guest_is_redirected_and_cannot_access_scheduling_api(self):
        self.assertEqual(self.client.request("GET", "/scheduling-page")[0], 303)
        self.assertEqual(self.client.request("GET", "/api/scheduling")[0], 401)

    def test_approved_general_user_cannot_access_scheduling(self):
        user = {"id": 10, "role": "user", "name": "Student"}
        with patch("main.require_approved_user", return_value=user):
            status, headers, page = self.client.request("GET", "/scheduling-page")
            self.assertEqual(status, 403)
            self.assertTrue(headers[b"content-type"].startswith(b"text/html"))
            self.assertIn("無法進入志願排課", page)
            self.assertIn('href="/">回到主頁</a>', page)
            csrf = re.search(r'name="csrf" value="([^"]+)"', page)[1]
            destination = re.search(r'name="next" value="([^"]+)"', page)[1]
            status, headers, _ = self.client.request("POST", "/logout", {"csrf": csrf, "next": destination})
            self.assertEqual((status, headers[b"location"]), (303, b"/login?next=%2Fscheduling-page"))
            self.client.request("GET", "/language/en")
            self.assertIn("Switch accounts", self.client.request("GET", "/scheduling-page")[2])
        with patch("routes.scheduling.require_approved_user", return_value=user):
            status, headers, _ = self.client.request("GET", "/api/scheduling")
            self.assertEqual(status, 403)
            self.assertEqual(headers[b"content-type"], b"application/json")
