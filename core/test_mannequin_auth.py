from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class MannequinAuthenticationTests(TestCase):
    def test_guest_is_sent_to_login_and_return_path_is_preserved(self):
        response = self.client.get(reverse("mannequin_continue"), {"next": "/body/?dress=17"})
        target = urlsplit(response["Location"])
        self.assertEqual(target.path, "/auth/login/")
        self.assertEqual(parse_qs(urlsplit(parse_qs(target.query)["next"][0]).query)["next"], ["/body/?dress=17"])
        self.assertEqual(self.client.get(reverse("mannequin_session")).status_code, 401)

    def test_logged_in_user_returns_to_selected_dress(self):
        user = get_user_model().objects.create_user(username="tester", password="test-password")
        self.client.force_login(user)
        response = self.client.get(reverse("mannequin_continue"), {"next": "/body/?dress=17"})
        self.assertEqual(response["Location"], "http://127.0.0.1:8011/body/?dress=17")
        self.assertEqual(self.client.get(reverse("mannequin_session")).json()["username"], "tester")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("mannequin_session")).status_code, 401)

    def test_external_return_path_is_rejected(self):
        response = self.client.get(reverse("mannequin_continue"), {"next": "//evil.example/body/"})
        self.assertEqual(response.status_code, 400)
