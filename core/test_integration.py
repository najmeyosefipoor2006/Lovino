from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from ai_chat.models import Conversation
from core.app import User, hash_password


class SiteNavigationTests(TestCase):
    def test_main_site_links_to_economy_and_makeup(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, f'href="{reverse("weddings:economy")}"')
        self.assertContains(response, f'href="{reverse("home_page")}"')
        self.assertNotContains(response, 'class="btn-login-header">مشاور عروسی')
        for name in ("weddings:economy", "home_page", "upload_page", "shop_page", "salons_page"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertTrue(finders.find("face_makeup/js/makeup.js"))
        self.assertTrue(finders.find("face_makeup/css/studio.css"))


class SharedAuthenticationTests(TestCase):
    def setUp(self):
        self.legacy = User.objects.create(username="existing", phone="09123456789", password=hash_password("old-password-123"))

    def test_guest_history_follows_existing_account(self):
        self.client.get(reverse("ai_chat:chat"))
        guest_key = "guest:" + self.client.session["chat_guest_key"]
        conversation = Conversation.objects.create(owner_key=guest_key, title="Guest")
        response = self.client.post(reverse("login"), {"username": "existing", "password": "old-password-123", "next": reverse("ai_chat:chat")})
        self.assertRedirects(response, reverse("ai_chat:chat"))
        self.legacy.refresh_from_db()
        conversation.refresh_from_db()
        self.assertEqual(conversation.owner_key, f"user:{self.legacy.auth_user_id}")
        self.assertEqual(self.client.get(reverse("accounts:privacy_summary")).json()["authenticated"], True)
        self.client.get(reverse("logout"))
        self.assertFalse(self.client.get(reverse("accounts:privacy_summary")).json()["authenticated"])

    def test_password_change_updates_legacy_login(self):
        self.client.post(reverse("login"), {"username": "existing", "password": "old-password-123"})
        response = self.client.post(reverse("accounts:password_change"), {"old_password": "old-password-123", "new_password1": "new-password-456", "new_password2": "new-password-456"})
        self.assertEqual(response.status_code, 302)
        self.client.get(reverse("logout"))
        response = self.client.post(reverse("login"), {"username": "existing", "password": "new-password-456"})
        self.assertEqual(response.status_code, 302)

    def test_unverified_legacy_session_cannot_authenticate(self):
        session = self.client.session
        session["user_id"] = self.legacy.pk
        session.save()
        self.assertRedirects(self.client.get(reverse("profile")), reverse("login"))
