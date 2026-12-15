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
            self.assertEqual(self.client.request("GET", "/scheduling-page")[0], 403)
        with patch("routes.scheduling.require_approved_user", return_value=user):
            self.assertEqual(self.client.request("GET", "/api/scheduling")[0], 403)
