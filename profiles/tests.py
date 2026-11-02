from io import BytesIO, StringIO
import tempfile
import csv
from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command, CommandError
from django.db import IntegrityError, OperationalError, transaction
from django.test import Client, TestCase, override_settings
from PIL import Image

from .forms import ProfileForm, RegistrationForm
from .matching import compatibility
from .models import Conversation, Favourite, Interest, Message, Notification, Profile, ProfileView


class PortalWorkflowTests(TestCase):
    def setUp(self):
        self.demo_password = "test-only-demo-password"
        self.enterContext(
            patch.dict("os.environ", {"DEMO_ACCOUNT_PASSWORD": self.demo_password})
        )
        self.enterContext(override_settings(DEBUG=True))
        self.enterContext(override_settings(ALLOW_PUBLIC_DEMO_ACCOUNTS=True))
        self.alex = User.objects.create_user(username="alex", password="StrongPass123!")
        self.blair = User.objects.create_user(username="blair", password="StrongPass123!")
        self.alex_profile = self.make_profile(self.alex, "Alex", "Pune")
        self.blair_profile = self.make_profile(self.blair, "Blair", "Pune")

    def make_profile(self, user, name, city, **overrides):
        defaults = {
            "display_name": name,
            "date_of_birth": date.today() - timedelta(days=30 * 365),
            "gender": "Other",
            "city": city,
            "education": "M.Sc.",
            "profession": "Designer",
            "interests": "reading, hiking",
            "about": "A fictional adult demo profile.",
            "lifestyle_preferences": "non-smoker",
        }
        defaults.update(overrides)
        return Profile.objects.create(user=user, **defaults)

    @override_settings(DEBUG=False, ALLOW_PUBLIC_DEMO_ACCOUNTS=False)
    def test_seed_command_refuses_shared_password_accounts_in_production(self):
        with self.assertRaisesMessage(CommandError, "disabled outside DEBUG mode"):
            call_command("seed_profiles")
        self.assertFalse(User.objects.filter(username__startswith="sample_").exists())

    def test_seed_command_requires_a_private_password(self):
        with (
            patch.dict("os.environ", {"DEMO_ACCOUNT_PASSWORD": ""}),
            override_settings(
                DEBUG=False,
                PUBLIC_DEMO_MODE=True,
                ALLOW_PUBLIC_DEMO_ACCOUNTS=True,
            ),
        ):
            with self.assertRaisesMessage(CommandError, "Set DEMO_ACCOUNT_PASSWORD"):
                call_command("seed_profiles")
        self.assertFalse(User.objects.filter(username__startswith="sample_").exists())

    @override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
    def test_production_seed_generates_private_unique_passwords_without_logging_them(self):
        with tempfile.TemporaryDirectory() as directory:
            credentials_path = f"{directory}/demo-credentials.csv"
            output = StringIO()
            existing_demo_user = User.objects.create_user(username="sample_01", password="old")
            self.make_profile(existing_demo_user, "Existing Sample", "Hyderabad")
            existing_request = Interest.objects.create(
                sender=self.alex,
                receiver=existing_demo_user,
                status="Accepted",
            )
            with override_settings(
                DEBUG=False,
                PUBLIC_DEMO_MODE=True,
                ALLOW_PUBLIC_DEMO_ACCOUNTS=True,
            ):
                call_command(
                    "seed_profiles",
                    "--generate-passwords",
                    "--credentials-file",
                    credentials_path,
                    stdout=output,
                )

            with open(credentials_path, newline="", encoding="utf-8") as file:
                credentials = list(csv.DictReader(file))
            self.assertEqual(len(credentials), 24)
            self.assertEqual(
                {row["username"] for row in credentials},
                {f"sample_{index:02}" for index in range(1, 25)},
            )
            passwords = [row["password"] for row in credentials]
            self.assertEqual(len(set(passwords)), 24)
            self.assertEqual(User.objects.filter(username__startswith="sample_").count(), 24)
            self.assertEqual(User.objects.get(username="sample_01").pk, existing_demo_user.pk)
            self.assertTrue(Interest.objects.filter(pk=existing_request.pk).exists())
            for row in credentials:
                self.assertTrue(
                    User.objects.get(username=row["username"]).check_password(row["password"])
                )
                self.assertTrue(
                    Profile.objects.filter(user__username=row["username"]).exists()
                )

            self.assertTrue(output.getvalue().strip())
            for password in passwords:
                self.assertNotIn(password, output.getvalue())
            sample_client = Client()
            self.assertTrue(sample_client.login(username="sample_01", password=passwords[0]))
            self.assertEqual(sample_client.get("/dashboard/").status_code, 200)

    def test_production_seed_requires_new_credentials_file_before_rotating_passwords(self):
        with tempfile.TemporaryDirectory() as directory:
            credentials_path = f"{directory}/demo-credentials.csv"
            with open(credentials_path, "w", encoding="utf-8") as file:
                file.write("operator-owned file")
            with (
                override_settings(
                    DEBUG=False,
                    PUBLIC_DEMO_MODE=True,
                    ALLOW_PUBLIC_DEMO_ACCOUNTS=True,
                ),
                self.assertRaisesMessage(CommandError, "credentials file already exists"),
            ):
                call_command(
                    "seed_profiles",
                    "--generate-passwords",
                    "--credentials-file",
                    credentials_path,
                )
            self.assertFalse(User.objects.filter(username__startswith="sample_").exists())

    @override_settings(PUBLIC_DEMO_MODE=True)
    def test_public_demo_mode_blocks_registration_and_nonfictional_login(self):
        registration = self.client.get("/register/")
        self.assertRedirects(registration, "/login/")
        self.assertFalse(User.objects.filter(username="new-member").exists())

        real_user = User.objects.create_user(
            username="real-user",
            password="RealOnlyTest!123",
        )
        response = self.client.post("/login/", {
            "username": real_user.username,
            "password": "RealOnlyTest!123",
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(PUBLIC_DEMO_MODE=True)
    def test_public_demo_hides_registration_links_without_changing_auth_pages(self):
        home = self.client.get("/")
        login = self.client.get("/login/")
        self.assertContains(home, "Start Your Journey")
        self.assertNotContains(home, 'href="/register/"')
        self.assertContains(home, 'href="/login/"')
        self.assertNotContains(home, "Register")
        self.assertContains(login, "Log in to MilanMatch")
        self.assertContains(login, "private credentials")
        self.assertNotContains(login, "Create an account")
        self.assertNotContains(login, 'href="/register/"')

    @override_settings(PUBLIC_DEMO_MODE=True)
    def test_public_demo_discovery_and_requests_are_limited_to_sample_accounts(self):
        call_command("seed_profiles", verbosity=0)
        anjali = User.objects.get(username="sample_01")
        venky = User.objects.get(username="sample_02")
        self.client.force_login(self.alex)

        home_profiles = list(self.client.get("/").context["featured"])
        self.assertEqual(
            {profile.user.username for profile in home_profiles},
            {f"sample_{index:02}" for index in range(1, 7)},
        )
        self.assertEqual(
            {
                profile.user.username
                for profile in self.client.get("/search/", {"age_range": "any"}).context["profiles"]
            },
            {f"sample_{index:02}" for index in range(1, 25)},
        )
        self.assertEqual(self.client.get(f"/profile/{self.blair.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/interest/send/{self.blair.pk}/").status_code, 302)

        sender = Client()
        sender.force_login(venky)
        self.assertEqual(sender.post(f"/interest/send/{anjali.pk}/").status_code, 302)
        self.assertEqual(Interest.objects.count(), 1)
        self.assertEqual(sender.get("/requests/sent/").context["items"].count(), 1)
    def test_registration_rejects_duplicate_email_case_insensitively(self):
        self.alex.email = "alex@example.test"
        self.alex.save(update_fields=["email"])
        form = RegistrationForm(data={
            "username": "another",
            "display_name": "Another Member",
            "email": "ALEX@example.test",
            "password1": "A-different-Strong-Password-123!",
            "password2": "A-different-Strong-Password-123!",
            "gender": "Other",
            "date_of_birth": (date.today() - timedelta(days=30 * 365)).isoformat(),
        })
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_registration_rejects_duplicate_username_case_insensitively(self):
        form = RegistrationForm(data={
            "username": "ALEX",
            "display_name": "Another Member",
            "email": "another@example.test",
            "password1": "A-different-Strong-Password-123!",
            "password2": "A-different-Strong-Password-123!",
            "gender": "Other",
            "date_of_birth": (date.today() - timedelta(days=30 * 365)).isoformat(),
        })
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_registration_creates_hashed_password_and_authenticates_member(self):
        response = self.client.post("/register/", {
            "display_name": "New Member",
            "email": "new-member@example.test",
            "username": "new_member",
            "password1": "UniquePassword!804",
            "password2": "UniquePassword!804",
            "gender": "Woman",
            "date_of_birth": (date.today() - timedelta(days=25 * 365)).isoformat(),
        })
        self.assertRedirects(response, "/profile/edit/")
        member = User.objects.get(email="new-member@example.test")
        self.assertTrue(member.check_password("UniquePassword!804"))
        self.assertNotEqual(member.password, "UniquePassword!804")
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(member.profile.display_name, "New Member")
        self.assertEqual(member.profile.gender, "Woman")
        self.client.logout()
        self.client.post("/login/", {
            "username": "new-member@example.test",
            "password": "UniquePassword!804",
        })
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/profile/edit/").status_code, 200)

    def test_registration_uses_submitted_username_and_rejects_underage_profiles(self):
        registration = {
            "display_name": "New Member",
            "email": "new-member@example.test",
            "username": "new_member",
            "password1": "UniquePassword!804",
            "password2": "UniquePassword!804",
            "gender": "Woman",
            "date_of_birth": (date.today() - timedelta(days=25 * 365)).isoformat(),
        }
        form = RegistrationForm(data=registration)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["username"], "new_member")

        registration["date_of_birth"] = (
            date.today() - timedelta(days=17 * 365)
        ).isoformat()
        underage_form = RegistrationForm(data=registration)
        self.assertFalse(underage_form.is_valid())
        self.assertIn("date_of_birth", underage_form.errors)

    def test_registration_page_renders_username_field_and_login_link(self):
        response = self.client.get("/register/")
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'href="/login/"')

    def test_login_page_has_register_link(self):
        response = self.client.get("/login/")
        self.assertContains(response, 'href="/register/"')

    def test_profile_form_rejects_underage_member(self):
        form = ProfileForm(data={
            "display_name": "Young Demo",
            "date_of_birth": date.today() - timedelta(days=17 * 365),
            "gender": "Other",
            "city": "Pune",
            "is_visible": "on",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("date_of_birth", form.errors)

    def test_member_can_upload_valid_photo_and_invalid_image_is_rejected(self):
        image_buffer = BytesIO()
        Image.new("RGB", (20, 20), color="maroon").save(image_buffer, format="PNG")
        image_content = image_buffer.getvalue()
        form_data = {
            "display_name": "Alex",
            "date_of_birth": self.alex_profile.date_of_birth.isoformat(),
            "gender": "Other",
            "city": "Pune",
            "education": "M.Sc.",
            "profession": "Designer",
            "interests": "reading, hiking",
            "about": "A fictional adult demo profile.",
            "lifestyle_preferences": "non-smoker",
            "languages": "Telugu",
            "avatar": self.alex_profile.avatar,
            "is_visible": "on",
        }
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.alex)
                response = self.client.post(
                    "/profile/edit/",
                    {**form_data, "photo": SimpleUploadedFile("profile.png", image_content, "image/png")},
                )
                self.assertRedirects(response, "/dashboard/")
                self.alex_profile.refresh_from_db()
                self.assertTrue(self.alex_profile.photo.name.endswith(".png"))
                self.assertTrue(self.alex_profile.photo.storage.exists(self.alex_profile.photo.name))

                response = self.client.post(
                    "/profile/edit/",
                    {**form_data, "photo": SimpleUploadedFile("not-an-image.png", b"not an image", "image/png")},
                )
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Upload a valid image")

    def test_matching_explains_shared_factors(self):
        result = compatibility(self.alex_profile, self.blair_profile)
        self.assertEqual(result["score"], 100)
        self.assertTrue(result["is_calculable"])
        self.assertEqual(result["common_interests"], ["hiking", "reading"])
        self.assertIn("Similar city", result["factors"])
        self.assertIn("not a scientifically validated", result["insight"])

    def test_matching_normalizes_interests_and_compares_city_without_region_suffix(self):
        self.alex_profile.interests = " Reading, HIKING, reading "
        self.alex_profile.city = "Hyderabad"
        self.alex_profile.save()
        self.blair_profile.interests = "hiking, reading, cycling"
        self.blair_profile.city = "hyderabad, Telangana"
        self.blair_profile.save()

        result = compatibility(self.alex_profile, self.blair_profile)

        self.assertEqual(result["common_interests"], ["hiking", "reading"])
        self.assertIn("2 shared interests", result["factors"])
        self.assertIn("Similar city", result["factors"])
        self.assertGreater(result["score"], 0)
        self.assertLessEqual(result["score"], 100)

    def test_matching_excludes_missing_fields_and_handles_no_comparable_data(self):
        self.alex_profile.interests = ""
        self.alex_profile.education = ""
        self.alex_profile.profession = ""
        self.alex_profile.lifestyle_preferences = ""
        self.alex_profile.city = "Hyderabad"
        self.alex_profile.save()
        self.blair_profile.interests = "reading"
        self.blair_profile.education = "B.Tech"
        self.blair_profile.profession = "Engineer"
        self.blair_profile.lifestyle_preferences = "Vegetarian"
        self.blair_profile.city = "Hyderabad, Telangana"
        self.blair_profile.save()

        result = compatibility(self.alex_profile, self.blair_profile)
        self.assertEqual(result["score"], 100)
        self.assertTrue(result["is_calculable"])
        self.assertEqual(result["common_interests"], [])
        self.assertIn("Similar city", result["factors"])
        self.assertIn("missing fields are excluded", result["insight"])

        self.alex_profile.city = ""
        self.alex_profile.save(update_fields=["city"])
        empty_result = compatibility(self.alex_profile, self.blair_profile)
        self.assertEqual(empty_result["score"], 0)
        self.assertFalse(empty_result["is_calculable"])
        self.assertIn("Add profile details", empty_result["factors"][0])
        self.assertIn("Add interests", empty_result["insight"])
        self.assertEqual(compatibility(None, self.blair_profile)["score"], 0)

    def test_city_only_profile_gets_a_compatibility_percentage(self):
        call_command("seed_profiles", verbosity=0)
        self.alex_profile.interests = ""
        self.alex_profile.education = ""
        self.alex_profile.profession = ""
        self.alex_profile.lifestyle_preferences = ""
        self.alex_profile.city = "Hyderabad"
        self.alex_profile.save()
        candidate = Profile.objects.get(user__username="sample_01")

        result = compatibility(self.alex_profile, candidate)

        self.assertTrue(result["is_calculable"])
        self.assertEqual(result["score"], 100)
        self.assertIn("Similar city", result["factors"])

        self.client.force_login(self.alex)
        dashboard = self.client.get("/dashboard/")
        search = self.client.get("/search/", {"age_range": "any"})
        dashboard_candidate = next(
            item for item in dashboard.context["recommendations"] if item.pk == candidate.pk
        )
        search_candidate = next(
            item for item in search.context["profiles"] if item.pk == candidate.pk
        )
        self.assertEqual(dashboard_candidate.match["score"], 100)
        self.assertTrue(search_candidate.match["is_calculable"])
        self.assertContains(search, 'class="score-badge">100%')

    def test_dashboard_and_find_matches_use_the_same_score_and_seeded_profiles(self):
        call_command("seed_profiles", verbosity=0)
        self.alex_profile.interests = "music, travel, books"
        self.alex_profile.city = "Hyderabad"
        self.alex_profile.education = "B.Tech"
        self.alex_profile.profession = "Software Engineer"
        self.alex_profile.save()
        candidate = Profile.objects.get(user__username="sample_01")
        expected = compatibility(self.alex_profile, candidate)
        self.assertGreater(expected["score"], 0)
        self.assertLessEqual(expected["score"], 100)
        self.assertIn("books", expected["common_interests"])

        self.client.force_login(self.alex)
        dashboard = self.client.get("/dashboard/")
        search = self.client.get("/search/", {"age_range": "any"})
        dashboard_candidate = next(
            item for item in dashboard.context["recommendations"] if item.pk == candidate.pk
        )
        search_candidate = next(
            item for item in search.context["profiles"] if item.pk == candidate.pk
        )
        self.assertEqual(dashboard_candidate.match, search_candidate.match)
        self.assertEqual(dashboard_candidate.match, expected)
        self.assertTrue(expected["is_calculable"])
        self.assertContains(dashboard, "Common interests: books, music, travel")
        self.assertContains(search, "Shared: books, music, travel")

    def test_incomplete_profile_shows_prompt_instead_of_zero_match_percent(self):
        call_command("seed_profiles", verbosity=0)
        self.alex_profile.interests = ""
        self.alex_profile.education = ""
        self.alex_profile.profession = ""
        self.alex_profile.city = ""
        self.alex_profile.lifestyle_preferences = ""
        self.alex_profile.save()
        self.client.force_login(self.alex)

        dashboard = self.client.get("/dashboard/")
        search = self.client.get("/search/", {"age_range": "any"})

        self.assertContains(dashboard, "Add profile details for a score")
        self.assertContains(dashboard, "Add details")
        self.assertNotContains(dashboard, "0%<small>Match</small>")
        self.assertContains(search, "Add details")
        self.assertNotContains(search, "0%<small>Match</small>")

    def test_send_request_and_duplicate_prevention(self):
        self.client.force_login(self.alex)
        response = self.client.post(f"/interest/send/{self.blair.id}/")
        self.assertEqual(response.status_code, 302)
        self.client.post(f"/interest/send/{self.blair.id}/")
        self.client.post(f"/interest/send/{self.alex.id}/")
        self.assertEqual(Interest.objects.count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.blair).count(), 1)

    def test_ajax_send_interest_reports_success_updates_match_card_and_is_idempotent(self):
        self.client.force_login(self.alex)
        url = f"/interest/send/{self.blair.pk}/"
        headers = {
            "HTTP_ACCEPT": "application/json",
            "HTTP_X_REQUESTED_WITH": "XMLHttpRequest",
        }

        first_response = self.client.post(url, **headers)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(first_response.json(), {
            "ok": True,
            "created": True,
            "direction": "sent",
            "request_status": "Pending",
            "message": "Interest sent successfully!",
        })
        self.assertEqual(Interest.objects.filter(sender=self.alex, receiver=self.blair).count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.blair).count(), 1)

        duplicate_response = self.client.post(url, **headers)

        self.assertEqual(duplicate_response.status_code, 200)
        self.assertFalse(duplicate_response.json()["created"])
        self.assertEqual(duplicate_response.json()["request_status"], "Pending")
        self.assertEqual(Interest.objects.count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.blair).count(), 1)

        matches = self.client.get("/search/", {"age_range": "any"})
        self.assertContains(matches, "Interest Sent")
        self.assertNotContains(matches, "Interest sent successfully!")
        self.assertNotContains(matches, f'action="{url}"')
        sent_requests = self.client.get("/requests/sent/")
        self.assertEqual(
            [item.pk for item in sent_requests.context["items"]],
            [Interest.objects.get(sender=self.alex, receiver=self.blair).pk],
        )
        dashboard = self.client.get("/dashboard/")
        self.assertEqual(dashboard.context["outgoing_count"], 1)
        recommendation = next(
            item for item in dashboard.context["recommendations"] if item.user_id == self.blair.pk
        )
        self.assertEqual(recommendation.request_status, "Pending")
        self.assertContains(dashboard, "Interest Sent")

    def test_ajax_send_interest_returns_clear_errors_for_invalid_and_failed_saves(self):
        headers = {"HTTP_ACCEPT": "application/json"}
        incomplete_member = User.objects.create_user(username="incomplete")
        self.client.force_login(incomplete_member)
        missing_profile = self.client.post("/interest/send/99999/", **headers)
        self.assertEqual(missing_profile.status_code, 400)
        self.assertEqual(
            missing_profile.json()["message"],
            "Complete your profile before sending an interest request.",
        )

        self.client.force_login(self.alex)
        missing_member = self.client.post("/interest/send/99999/", **headers)
        self.assertEqual(missing_member.status_code, 404)
        self.assertEqual(missing_member.json()["message"], "That profile is not available.")

        with patch(
            "profiles.views.Interest.objects.get_or_create",
            side_effect=IntegrityError("database write failed"),
        ):
            with self.assertLogs("profiles.views", level="ERROR"):
                failed_save = self.client.post(f"/interest/send/{self.blair.pk}/", **headers)
        self.assertEqual(failed_save.status_code, 500)
        self.assertEqual(
            failed_save.json()["message"],
            "We couldn't send your interest request right now. Please try again.",
        )
        with patch(
            "profiles.views.Interest.objects.get_or_create",
            side_effect=OperationalError("database unavailable"),
        ):
            with self.assertLogs("profiles.views", level="ERROR"):
                unavailable_database = self.client.post(
                    f"/interest/send/{self.blair.pk}/",
                    **headers,
                )
        self.assertEqual(unavailable_database.status_code, 503)
        self.assertEqual(
            unavailable_database.json()["message"],
            "We couldn't send your interest request right now. Please try again.",
        )
        self.assertEqual(Interest.objects.count(), 0)

    def test_reverse_direction_request_is_prevented_by_application_and_database(self):
        self.client.force_login(self.alex)
        self.client.post(f"/interest/send/{self.blair.id}/")
        self.client.force_login(self.blair)
        response = self.client.post(f"/interest/send/{self.alex.id}/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Interest.objects.count(), 1)
        json_response = self.client.post(
            f"/interest/send/{self.alex.id}/",
            HTTP_ACCEPT="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(json_response.status_code, 409)
        self.assertEqual(json_response.json()["direction"], "received")
        self.assertIn("already sent you", json_response.json()["message"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            Interest.objects.create(sender=self.blair, receiver=self.alex)

    def test_accepted_connections_page_displays_one_entry_for_the_pair(self):
        first = Interest.objects.create(
            sender=self.alex, receiver=self.blair, status="Accepted"
        )
        self.client.force_login(self.alex)

        response = self.client.get("/requests/accepted/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["items"]), 1)
        self.assertEqual(response.context["items"][0].pk, first.pk)
        self.assertContains(response, "Blair")
        self.assertEqual(response.content.count(b'<article class="request-card">'), 1)

    def test_received_and_sent_pages_keep_the_single_request_direction(self):
        item = Interest.objects.create(sender=self.alex, receiver=self.blair)
        self.client.force_login(self.alex)
        sent = self.client.get("/requests/sent/")
        self.assertEqual(sent.status_code, 200)
        self.assertEqual(list(sent.context["items"]), [item])
        self.assertContains(sent, "Pending")

        self.client.force_login(self.blair)
        received = self.client.get("/requests/received/")
        self.assertEqual(received.status_code, 200)
        self.assertEqual(list(received.context["items"]), [item])
        self.assertContains(received, "Pending")

    def test_sent_and_received_pending_counts_follow_database_status(self):
        pending = Interest.objects.create(sender=self.alex, receiver=self.blair)
        accepted = Interest.objects.create(
            sender=self.alex,
            receiver=User.objects.create_user(username="carol"),
            status="Accepted",
        )
        declined = Interest.objects.create(
            sender=self.alex,
            receiver=User.objects.create_user(username="dana"),
            status="Declined",
        )
        incoming_pending = Interest.objects.create(
            sender=User.objects.create_user(username="pending_sender"),
            receiver=self.alex,
        )
        incoming_accepted = Interest.objects.create(
            sender=User.objects.create_user(username="erin"),
            receiver=self.alex,
            status="Accepted",
        )
        incoming_declined = Interest.objects.create(
            sender=User.objects.create_user(username="frank"),
            receiver=self.alex,
            status="Declined",
        )
        self.client.force_login(self.alex)

        dashboard = self.client.get("/dashboard/")
        sent = self.client.get("/requests/sent/")
        received = self.client.get("/requests/received/")
        accepted_connections = self.client.get("/requests/accepted/")

        self.assertEqual(dashboard.context["outgoing_count"], 1)
        self.assertEqual(dashboard.context["incoming_count"], 1)
        self.assertEqual(list(dashboard.context["outgoing"]), [pending])
        self.assertEqual(list(dashboard.context["incoming"]), [incoming_pending])
        self.assertEqual(
            {item.pk for item in sent.context["items"]},
            {pending.pk, accepted.pk, declined.pk},
        )
        self.assertEqual(list(received.context["items"]), [incoming_pending])
        self.assertEqual(
            {item.pk for item in accepted_connections.context["items"]},
            {accepted.pk, incoming_accepted.pk},
        )
        self.assertIn(accepted, sent.context["items"])
        self.assertIn(declined, sent.context["items"])
        self.assertNotIn(incoming_accepted, received.context["items"])
        self.assertNotIn(incoming_declined, received.context["items"])

    def test_accepting_or_declining_sent_request_removes_it_from_pending_count(self):
        self.client.force_login(self.alex)
        self.client.post(f"/interest/send/{self.blair.pk}/")
        request = Interest.objects.get(sender=self.alex, receiver=self.blair)
        self.assertEqual(self.client.get("/dashboard/").context["outgoing_count"], 1)
        self.assertEqual(len(self.client.get("/requests/sent/").context["items"]), 1)

        self.client.force_login(self.blair)
        self.client.post(f"/interest/{request.pk}/accept/")
        self.client.force_login(self.alex)
        accepted_dashboard = self.client.get("/dashboard/")
        self.assertEqual(accepted_dashboard.context["outgoing_count"], 0)
        self.assertEqual(accepted_dashboard.context["accepted_count"], 1)
        self.assertEqual(list(accepted_dashboard.context["outgoing"]), [])
        sent_after_acceptance = self.client.get("/requests/sent/")
        self.assertEqual([item.pk for item in sent_after_acceptance.context["items"]], [request.pk])
        self.assertContains(sent_after_acceptance, "Accepted")
        self.assertContains(self.client.get("/search/", {"age_range": "any"}), "Accepted")
        self.assertEqual(
            [item.pk for item in self.client.get("/requests/accepted/").context["items"]],
            [request.pk],
        )

        gail = User.objects.create_user(username="gail")
        self.make_profile(gail, "Gail", "Chennai")
        other = Interest.objects.create(sender=self.alex, receiver=gail)
        self.assertEqual(self.client.get("/dashboard/").context["outgoing_count"], 1)
        self.client.force_login(other.receiver)
        self.client.post(f"/interest/{other.pk}/decline/")
        self.client.force_login(self.alex)
        declined_dashboard = self.client.get("/dashboard/")
        self.assertEqual(declined_dashboard.context["outgoing_count"], 0)
        self.assertEqual(declined_dashboard.context["accepted_count"], 1)
        sent_after_decline = self.client.get("/requests/sent/")
        self.assertEqual(
            {item.pk for item in sent_after_decline.context["items"]},
            {request.pk, other.pk},
        )
        self.assertContains(sent_after_decline, "Declined")
        self.assertContains(self.client.get("/search/", {"age_range": "any"}), "Declined")

    def test_accepted_connection_chat_workflow_between_venky_and_anjali(self):
        call_command("seed_profiles", verbosity=0)
        sender = Client()
        recipient = Client()
        anjali = User.objects.get(username="sample_01")
        sender.force_login(self.alex)
        self.assertTrue(recipient.login(username=anjali.username, password=self.demo_password))

        self.assertEqual(sender.post(f"/interest/send/{anjali.pk}/").status_code, 302)
        request = Interest.objects.get(sender=self.alex, receiver=anjali)
        self.assertEqual(recipient.get("/requests/received/").status_code, 200)
        accept_response = recipient.post(f"/interest/{request.pk}/accept/", follow=True)
        self.assertEqual(accept_response.status_code, 200)
        self.assertEqual(accept_response.redirect_chain[-1][0], f"/messages/{self.alex.pk}/")
        self.assertContains(accept_response, "connection-celebration")
        self.assertContains(accept_response, "You're Connected!")
        self.assertContains(accept_response, "Your connection with")
        self.assertContains(accept_response, "Alex")
        self.assertContains(accept_response, "Message Now")
        self.assertContains(accept_response, "bi-heart-fill celebration-heart")
        self.assertContains(accept_response, "celebration-sparkle")
        self.assertContains(
            accept_response,
            f'class="btn btn-primary celebration-message-button" href="/messages/{self.alex.pk}/"',
        )
        self.assertNotContains(
            recipient.get(f"/messages/{self.alex.pk}/"),
            'class="connection-celebration"',
        )
        request.refresh_from_db()
        self.assertEqual(request.status, "Accepted")
        self.assertTrue(Conversation.objects.filter(interest=request).exists())
        self.assertTrue(
            Notification.objects.filter(
                user=self.alex,
                message="You are now connected! You can start messaging.",
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                user=anjali,
                message="You are now connected! You can start messaging.",
            ).exists()
        )
        self.assertNotContains(
            sender.get(f"/messages/{anjali.pk}/"),
            'class="connection-celebration"',
        )

        accepted = sender.get("/requests/accepted/")
        self.assertEqual(accepted.status_code, 200)
        self.assertContains(accepted, "Message")
        self.assertContains(accepted, "View Profile")
        conversation_url = f"/messages/{anjali.pk}/"
        chat = sender.get(conversation_url)
        self.assertEqual(chat.status_code, 200)
        self.assertContains(chat, "Start a thoughtful conversation")
        self.assertContains(chat, "Chats")
        self.assertContains(chat, "bi-chat-dots-fill")
        self.assertEqual(
            sender.get("/messages/?q=Anjali").context["conversations"][0].other_member,
            anjali,
        )
        self.assertEqual(sender.get("/messages/?q=No%20Such%20Member").context["conversations"], [])
        recipient_inbox_before_message = recipient.get("/messages/")
        self.assertContains(recipient_inbox_before_message, "Alex")
        self.assertEqual(len(recipient_inbox_before_message.context["conversations"]), 1)
        self.assertEqual(
            sender.post(conversation_url, {"body": "Hello Anjali!"}).status_code,
            302,
        )
        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(Notification.objects.filter(user=anjali).count(), 3)

        recipient_conversation_url = f"/messages/{self.alex.pk}/"
        recipient_inbox = recipient.get("/messages/")
        self.assertEqual(recipient_inbox.context["unread_message_count"], 1)
        self.assertContains(recipient_inbox, "Hello Anjali!")
        recipient_chat = recipient.get(recipient_conversation_url)
        self.assertEqual(recipient_chat.status_code, 200)
        self.assertContains(recipient_chat, "Hello Anjali!")
        self.assertEqual(recipient_chat.context["unread_message_count"], 0)
        self.assertIsNotNone(Message.objects.get().read_at)
        self.assertEqual(
            recipient.post(
                recipient_conversation_url,
                {"body": "Hello Venky, nice to meet you!"},
            ).status_code,
            302,
        )
        self.assertEqual(sender.get("/messages/").context["unread_message_count"], 1)
        sender.logout()
        sender.force_login(self.alex)
        sender_chat = sender.get(conversation_url)
        self.assertEqual(sender_chat.status_code, 200)
        self.assertContains(sender_chat, "Hello Venky, nice to meet you!")
        self.assertEqual(Message.objects.count(), 2)
        self.assertEqual(
            Message.objects.filter(conversation__interest=request).count(),
            2,
        )
        self.assertEqual(
            list(Message.objects.filter(conversation__interest=request).values_list("sender_id", flat=True)),
            [self.alex.pk, anjali.pk],
        )
        self.assertEqual(
            sender.get("/messages/").context["unread_message_count"],
            0,
        )

    def test_two_seeded_demo_accounts_can_message_after_acceptance(self):
        call_command("seed_profiles", verbosity=0)
        sender = Client()
        recipient = Client()
        venky_demo = User.objects.get(username="sample_02")
        anjali = User.objects.get(username="sample_01")
        self.assertTrue(sender.login(username=venky_demo.username, password=self.demo_password))
        self.assertTrue(recipient.login(username=anjali.username, password=self.demo_password))

        self.assertEqual(sender.post(f"/interest/send/{anjali.pk}/").status_code, 302)
        interest = Interest.objects.get(sender=venky_demo, receiver=anjali)
        self.assertEqual(recipient.post(f"/interest/{interest.pk}/accept/").status_code, 302)
        self.assertTrue(Conversation.objects.filter(interest=interest).exists())
        self.assertEqual(len(sender.get("/messages/").context["conversations"]), 1)
        self.assertEqual(len(recipient.get("/messages/").context["conversations"]), 1)

        sender_chat_url = f"/messages/{anjali.pk}/"
        recipient_chat_url = f"/messages/{venky_demo.pk}/"
        self.assertEqual(
            sender.post(sender_chat_url, {"body": "Hello Anjali!"}).status_code,
            302,
        )
        recipient_inbox = recipient.get("/messages/")
        self.assertContains(recipient_inbox, "Hello Anjali!")
        self.assertEqual(recipient_inbox.context["unread_message_count"], 1)
        self.assertEqual(recipient.get(recipient_chat_url).status_code, 200)
        self.assertEqual(
            recipient.post(
                recipient_chat_url,
                {"body": "Hello, nice to meet you!"},
            ).status_code,
            302,
        )
        sender_inbox = sender.get("/messages/")
        self.assertContains(sender_inbox, "Hello, nice to meet you!")
        self.assertEqual(sender_inbox.context["unread_message_count"], 1)
        self.assertEqual(Message.objects.count(), 2)

    def test_chat_requires_accepted_connection_and_is_private_to_participants(self):
        call_command("seed_profiles", verbosity=0)
        anjali = User.objects.get(username="sample_01")
        outsider = User.objects.create_user(username="outsider", password="valid-password")
        self.make_profile(outsider, "Outsider", "Pune")
        connection = Interest.objects.create(
            sender=self.alex, receiver=anjali, status="Pending"
        )
        outsider_client = Client()
        self.assertTrue(outsider_client.login(username="outsider", password="valid-password"))
        self.assertEqual(outsider_client.get(f"/messages/{anjali.pk}/").status_code, 404)

        connection.status = "Accepted"
        connection.save(update_fields=["status"])
        conversation = Conversation.objects.create(interest=connection)
        Message.objects.create(
            conversation=conversation,
            sender=self.alex,
            body="Only accepted pair members can see this.",
        )
        private_response = outsider_client.get(f"/messages/{self.alex.pk}/")
        self.assertEqual(private_response.status_code, 404)
        self.assertNotContains(
            private_response,
            "Only accepted pair members can see this.",
            status_code=404,
        )

        unauthenticated = Client().get(f"/messages/{anjali.pk}/")
        self.assertEqual(unauthenticated.status_code, 302)

    def test_chat_rejects_empty_messages_and_escapes_html(self):
        connection = Interest.objects.create(
            sender=self.alex, receiver=self.blair, status="Accepted"
        )
        conversation = Conversation.objects.create(interest=connection)
        self.client.force_login(self.alex)

        empty_response = self.client.post(
            f"/messages/{self.blair.pk}/",
            {"body": "   "},
        )
        self.assertEqual(empty_response.status_code, 200)
        self.assertContains(empty_response, "Write a message before sending.")
        self.assertEqual(Message.objects.count(), 0)

        unsafe_text = "<script>alert('xss')</script>"
        self.client.post(f"/messages/{self.blair.pk}/", {"body": unsafe_text})
        self.assertEqual(Message.objects.get(conversation=conversation).body, unsafe_text)
        rendered_chat = self.client.get(f"/messages/{self.blair.pk}/")
        self.assertContains(rendered_chat, "&lt;script&gt;")
        self.assertNotContains(rendered_chat, "<script>alert")
        self.assertEqual(
            self.client.post(
                f"/messages/{self.blair.pk}/",
                {"body": "m" * 4001},
            ).status_code,
            200,
        )
        self.assertEqual(Message.objects.count(), 1)

    def test_chat_model_prevents_duplicate_conversations_and_nonparticipant_messages(self):
        connection = Interest.objects.create(
            sender=self.alex, receiver=self.blair, status="Accepted"
        )
        conversation = Conversation.objects.create(interest=connection)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Conversation.objects.create(interest=connection)
        with self.assertRaises(ValueError):
            Message.objects.create(
                conversation=conversation,
                sender=User.objects.create_user(username="stranger"),
                body="This message is not allowed.",
            )
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Message.objects.count(), 0)

    def test_seeded_demo_accounts_can_receive_and_accept_requests_separately(self):
        call_command("seed_profiles", verbosity=0)
        sender = Client()
        receiver = Client()
        demo_password = self.demo_password
        sample_sender = User.objects.get(username="sample_02")
        sample_receiver = User.objects.get(username="sample_01")

        self.assertTrue(sample_sender.check_password(demo_password))
        self.assertTrue(sample_receiver.check_password(demo_password))
        self.assertNotEqual(sample_sender.pk, sample_receiver.pk)
        self.assertTrue(sender.login(username=sample_sender.username, password=self.demo_password))
        self.assertTrue(receiver.login(username=sample_receiver.username, password=self.demo_password))

        send_url = f"/interest/send/{sample_receiver.pk}/"
        response = sender.post(send_url)
        self.assertEqual(response.status_code, 302)
        response = sender.post(send_url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            Interest.objects.filter(sender=sample_sender, receiver=sample_receiver).count(),
            1,
        )

        received = receiver.get("/requests/received/")
        self.assertEqual(received.status_code, 200)
        self.assertContains(received, "Priya Reddy")
        interest = Interest.objects.get(sender=sample_sender, receiver=sample_receiver)
        accept_url = f"/interest/{interest.pk}/accept/"
        self.assertEqual(receiver.post(accept_url).status_code, 302)

        sender_dashboard = sender.get("/dashboard/")
        self.assertEqual(sender_dashboard.context["outgoing_count"], 0)
        self.assertEqual(list(sender_dashboard.context["outgoing"]), [])
        sent = sender.get("/requests/sent/")
        self.assertEqual(sent.status_code, 200)
        self.assertEqual([item.pk for item in sent.context["items"]], [interest.pk])
        self.assertContains(sent, "Accepted")
        interest.refresh_from_db()
        self.assertEqual(interest.status, "Accepted")
        accepted = sender.get("/requests/accepted/")
        self.assertEqual([item.pk for item in accepted.context["items"]], [interest.pk])

        self_request = sender.post(f"/interest/send/{sample_sender.pk}/")
        self.assertEqual(self_request.status_code, 302)
        self.assertFalse(
            Interest.objects.filter(sender=sample_sender, receiver=sample_sender).exists()
        )

    def test_seeded_demo_recipient_can_decline_and_sender_sees_status(self):
        call_command("seed_profiles", verbosity=0)
        sender = Client()
        receiver = Client()
        demo_password = self.demo_password
        sample_sender = User.objects.get(username="sample_03")
        sample_receiver = User.objects.get(username="sample_04")
        self.assertTrue(sender.login(username=sample_sender.username, password=self.demo_password))
        self.assertTrue(receiver.login(username=sample_receiver.username, password=self.demo_password))

        sender.post(f"/interest/send/{sample_receiver.pk}/")
        interest = Interest.objects.get(sender=sample_sender, receiver=sample_receiver)
        received = receiver.get("/requests/received/")
        self.assertContains(received, "Meghana")
        self.assertEqual(
            receiver.post(f"/interest/{interest.pk}/decline/").status_code,
            302,
        )
        sent = sender.get("/requests/sent/")
        self.assertEqual([item.pk for item in sent.context["items"]], [interest.pk])
        self.assertContains(sent, "Declined")
        self.assertEqual(sender.get("/dashboard/").context["outgoing_count"], 0)
        interest.refresh_from_db()
        self.assertEqual(interest.status, "Declined")

    def test_recipient_can_accept_and_sender_gets_notification(self):
        item = Interest.objects.create(sender=self.alex, receiver=self.blair)
        self.client.force_login(self.blair)
        response = self.client.post(f"/interest/{item.id}/accept/", follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.redirect_chain[-1][0], f"/messages/{self.alex.pk}/")
        self.assertContains(response, "You're Connected!")
        self.assertContains(response, "Your connection with")
        self.assertContains(response, "Alex")
        self.assertContains(response, "Message Now")
        item.refresh_from_db()
        self.assertEqual(item.status, "Accepted")
        self.assertTrue(Conversation.objects.filter(interest=item).exists())
        self.assertEqual(Notification.objects.filter(user=self.alex).count(), 1)
        self.assertTrue(
            Notification.objects.filter(
                user=self.blair,
                message="You are now connected! You can start messaging.",
            ).exists()
        )
        inbox = self.client.get("/messages/")
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(len(inbox.context["conversations"]), 1)
        self.assertContains(inbox, "Alex")
        self.assertEqual(self.client.get("/requests/accepted/").status_code, 200)
        self.assertNotContains(
            self.client.get(f"/messages/{self.alex.pk}/"),
            'class="connection-celebration"',
        )

    def test_recipient_can_decline_request(self):
        item = Interest.objects.create(sender=self.alex, receiver=self.blair)
        self.client.force_login(self.blair)
        response = self.client.post(f"/interest/{item.id}/decline/")
        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.status, "Declined")
        self.assertNotIn("connection_celebration", self.client.session)

    def test_favourites_visibility_and_profile_view_tracking(self):
        self.client.force_login(self.alex)
        response = self.client.post(f"/favourites/{self.blair_profile.id}/toggle/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Favourite.objects.filter(user=self.alex, profile=self.blair_profile).exists())
        self.client.get(f"/profile/{self.blair.id}/")
        self.assertEqual(ProfileView.objects.filter(profile=self.blair_profile, viewer=self.alex).count(), 1)
        self.blair_profile.is_visible = False
        self.blair_profile.save(update_fields=["is_visible"])
        response = self.client.get(f"/profile/{self.blair.id}/")
        self.assertEqual(response.status_code, 302)

    def test_search_filters_and_member_pages_render(self):
        self.client.force_login(self.alex)
        search = self.client.get("/search/", {
            "city": "Pune", "gender": "Other", "interests": "hiking",
            "age_range": "25-35", "profession": "Design",
        })
        self.assertEqual(search.status_code, 200)
        self.assertContains(search, "Blair")
        age_filtered_search = self.client.get("/search/", {"age_range": "18-25"})
        self.assertNotContains(age_filtered_search, "Blair")
        manual_age_search = self.client.get("/search/", {
            "age_range": "18-25",
            "min_age": str(self.blair_profile.age),
            "max_age": str(self.blair_profile.age),
        })
        self.assertContains(manual_age_search, "Blair")
        self.alex_profile.languages = "Hindi"
        self.alex_profile.save(update_fields=["languages"])
        self.blair_profile.languages = "Telugu"
        self.blair_profile.save(update_fields=["languages"])
        language_search = self.client.get("/search/", {"languages": "Telugu"})
        self.assertContains(language_search, "Blair")
        self.assertNotContains(language_search, "Alex")
        for path in (
            "/dashboard/", "/profile/edit/", "/requests/received/", "/requests/sent/",
            "/requests/accepted/", "/favourites/", "/notifications/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_homepage_shows_member_actions_when_authenticated(self):
        response = self.client.get("/")
        self.assertContains(response, 'href="/register/"')
        self.client.force_login(self.alex)
        response = self.client.get("/")
        self.assertContains(response, 'href="/search/">Find Matches')
        self.assertContains(response, 'class="message-nav-link" href="/messages/"')
        self.assertContains(response, 'bi-chat-dots-fill')
        self.assertContains(response, f'href="/profile/{self.blair.id}/"')
        self.assertNotContains(response, 'href="/register/"')

    def test_seed_command_adds_24_telugu_speaking_ap_and_telangana_profiles_idempotently(self):
        call_command("seed_profiles", verbosity=0)
        call_command("seed_profiles", verbosity=0)
        profile = Profile.objects.get(user__username="sample_10")
        self.assertIn("Andhra Pradesh", profile.city)
        self.assertEqual(profile.avatar, "avatars/telugu-profile-10.webp")
        self.assertEqual(profile.languages, "Telugu")
        self.assertEqual(
            [
                Profile.objects.get(user__username=f"sample_{index:02}").display_name
                for index in (1, 2, 3)
            ],
            ["Anjali Sharma", "Priya Reddy", "Meghana"],
        )
        seeded = Profile.objects.filter(user__username__startswith="sample_")
        self.assertEqual(seeded.count(), 24)
        self.assertEqual(seeded.values("avatar").distinct().count(), 24)
        self.assertEqual(seeded.filter(gender="Woman", languages="Telugu").count(), 24)
        self.assertEqual(seeded.filter(city__endswith="Andhra Pradesh").count(), 12)
        self.assertEqual(seeded.filter(city__endswith="Telangana").count(), 12)
        self.assertEqual(seeded.values("user_id").distinct().count(), 24)
        self.assertEqual(seeded.filter(user__is_active=True).count(), 24)
        for item in seeded:
            with self.subTest(profile=item.display_name):
                image_path = settings.BASE_DIR / "static" / item.avatar
                with Image.open(image_path) as image:
                    self.assertEqual(image.width, 3840)

    def test_all_selectable_portraits_have_4k_long_edge(self):
        avatar_dir = settings.BASE_DIR / "static" / "avatars"
        for image_path in avatar_dir.glob("*.webp"):
            with self.subTest(image=image_path.name):
                with Image.open(image_path) as image:
                    self.assertEqual(max(image.size), 3840)

    def test_notifications_are_marked_read_when_opened(self):
        note = Notification.objects.create(user=self.alex, actor=self.blair, message="A fictional update.")
        self.client.force_login(self.alex)
        response = self.client.get("/notifications/")
        self.assertEqual(response.status_code, 200)
        note.refresh_from_db()
        self.assertTrue(note.is_read)
