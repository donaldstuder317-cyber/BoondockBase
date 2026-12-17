from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.middleware.csrf import get_token
from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from basecamps.models import Basecamp

from .models import LoadoutItem
from .views import MAX_ITEMS_PER_BASECAMP

User = get_user_model()
PASSWORD = "Sup3r-Secret-Pass!"


def items_url(basecamp_id):
    return f"/api/basecamps/{basecamp_id}/items/"


def item_url(pk):
    return f"/api/items/{pk}/"


class LoadoutTestCase(APITestCase):
    """Shared fixtures: two users, a basecamp each, and the first user logged in."""

    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(username="packer", email="p@example.com", password=PASSWORD)
        self.other = User.objects.create_user(username="neighbor", email="n@example.com", password=PASSWORD)
        self.camp = self.make_camp(self.user, "My Camp")
        self.other_camp = self.make_camp(self.other, "Their Camp")
        self.client.force_authenticate(self.user)

    def make_camp(self, user, name="Camp"):
        return Basecamp.objects.create(
            user=user, name=name, location_query="q", latitude=35, longitude=-111,
            vehicle_clearance="awd",
        )

    def make_item(self, camp=None, **overrides):
        fields = {"item_name": "Water jerry can", "quantity": 2, "category": "water_food"}
        fields.update(overrides)
        return LoadoutItem.objects.create(basecamp=camp or self.camp, **fields)

    def payload(self, **overrides):
        data = {"item_name": "Traction Recovery Boards", "quantity": 2, "category": "recovery"}
        data.update(overrides)
        return data


class LoadoutCreateTests(LoadoutTestCase):
    def test_create_adds_an_unpacked_item_to_the_url_basecamp(self):
        res = self.client.post(items_url(self.camp.pk), self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        item = LoadoutItem.objects.get()
        self.assertEqual((item.item_name, item.quantity, item.category), ("Traction Recovery Boards", 2, "recovery"))
        self.assertFalse(item.is_packed)
        self.assertEqual(item.basecamp, self.camp)
        self.assertEqual(res.data["basecamp"], self.camp.pk)

    def test_quantity_defaults_to_one_and_the_name_is_trimmed(self):
        res = self.client.post(
            items_url(self.camp.pk), {"item_name": "  Shovel  ", "category": "recovery"}, format="json"
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["item_name"], "Shovel")
        self.assertEqual(res.data["quantity"], 1)

    def test_a_missing_or_blank_name_says_enter_a_gear_item_name(self):
        for data in ({"category": "power"}, {"item_name": "", "category": "power"},
                     {"item_name": "   ", "category": "power"}):
            with self.subTest(data=data):
                res = self.client.post(items_url(self.camp.pk), data, format="json")
                self.assertEqual(res.status_code, 400)
                self.assertEqual(str(res.data["item_name"][0]), "Enter a gear item name")
        self.assertFalse(LoadoutItem.objects.exists())

    def test_quantity_must_be_a_whole_number_from_1_to_99(self):
        cases = {
            0: "Quantity must be at least 1",
            -3: "Quantity must be at least 1",
            100: "Quantity can be at most 99",
            2.5: "Enter a whole number",
            "x": "Enter a whole number",
        }
        for quantity, message in cases.items():
            with self.subTest(quantity=quantity):
                res = self.client.post(items_url(self.camp.pk), self.payload(quantity=quantity), format="json")
                self.assertEqual(res.status_code, 400)
                self.assertEqual(str(res.data["quantity"][0]), message)

    def test_category_and_name_length_are_validated(self):
        bad = [self.payload(category="snacks"), self.payload(item_name="x" * 101)]
        for data in bad:
            with self.subTest(data=data):
                self.assertEqual(self.client.post(items_url(self.camp.pk), data, format="json").status_code, 400)

    def test_the_client_cannot_choose_the_basecamp(self):
        res = self.client.post(
            items_url(self.camp.pk), self.payload(basecamp=self.other_camp.pk), format="json"
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(LoadoutItem.objects.get().basecamp, self.camp)  # taken from the URL, not the body


class LoadoutReadAndOwnershipTests(LoadoutTestCase):
    def test_the_list_is_this_basecamps_items_in_creation_order(self):
        self.make_item(item_name="First")
        self.make_item(item_name="Second")
        self.make_item(self.other_camp, item_name="Not mine")
        res = self.client.get(items_url(self.camp.pk))
        self.assertEqual(res.status_code, 200)
        self.assertEqual([i["item_name"] for i in res.data], ["First", "Second"])

    def test_category_filter_works_and_invalid_values_are_rejected(self):
        self.make_item(item_name="Jerry can", category="water_food")
        self.make_item(item_name="Solar panel", category="power")
        res = self.client.get(items_url(self.camp.pk), {"category": "power"})
        self.assertEqual([i["item_name"] for i in res.data], ["Solar panel"])
        self.assertEqual(self.client.get(items_url(self.camp.pk), {"category": "snacks"}).status_code, 400)

    def test_someone_elses_or_a_missing_basecamp_is_a_404(self):
        for pk in (self.other_camp.pk, 999999):
            with self.subTest(pk=pk):
                self.assertEqual(self.client.get(items_url(pk)).status_code, 404)
                self.assertEqual(self.client.post(items_url(pk), self.payload(), format="json").status_code, 404)
        self.assertFalse(LoadoutItem.objects.exists())

    def test_other_users_items_cannot_be_read_changed_or_deleted(self):
        theirs = self.make_item(self.other_camp, item_name="Secret stash")
        self.assertEqual(self.client.get(item_url(theirs.pk)).status_code, 404)
        self.assertEqual(self.client.patch(item_url(theirs.pk), {"is_packed": True}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(item_url(theirs.pk)).status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual((theirs.item_name, theirs.is_packed), ("Secret stash", False))

    def test_authentication_is_required_everywhere(self):
        item = self.make_item()
        anonymous = APIClient()
        self.assertEqual(anonymous.get(items_url(self.camp.pk)).status_code, 401)
        self.assertEqual(anonymous.post(items_url(self.camp.pk), self.payload(), format="json").status_code, 401)
        self.assertEqual(anonymous.patch(item_url(item.pk), {"is_packed": True}, format="json").status_code, 401)
        self.assertEqual(anonymous.delete(item_url(item.pk)).status_code, 401)


class LoadoutUpdateAndDeleteTests(LoadoutTestCase):
    def test_one_tap_toggle_with_patch(self):
        item = self.make_item()
        res = self.client.patch(item_url(item.pk), {"is_packed": True}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["is_packed"])
        item.refresh_from_db()
        self.assertTrue(item.is_packed)
        self.client.patch(item_url(item.pk), {"is_packed": False}, format="json")
        item.refresh_from_db()
        self.assertFalse(item.is_packed)

    def test_edit_name_quantity_and_category_with_patch_and_put(self):
        item = self.make_item()
        res = self.client.patch(
            item_url(item.pk), {"item_name": "Big jerry can", "quantity": 3}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.item_name, item.quantity, item.category), ("Big jerry can", 3, "water_food"))

        res = self.client.put(
            item_url(item.pk), {"item_name": "Solar panel", "quantity": 1, "category": "power"}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.item_name, item.category), ("Solar panel", "power"))

    def test_an_item_cannot_be_moved_to_another_basecamp(self):
        item = self.make_item()
        res = self.client.patch(item_url(item.pk), {"basecamp": self.other_camp.pk}, format="json")
        self.assertEqual(res.status_code, 200)  # the field is read-only, so it is ignored
        item.refresh_from_db()
        self.assertEqual(item.basecamp, self.camp)

    def test_invalid_edits_are_rejected(self):
        item = self.make_item()
        for data in ({"item_name": "  "}, {"quantity": 0}, {"quantity": 100}, {"category": "snacks"}):
            with self.subTest(data=data):
                self.assertEqual(self.client.patch(item_url(item.pk), data, format="json").status_code, 400)
        item.refresh_from_db()
        self.assertEqual((item.item_name, item.quantity), ("Water jerry can", 2))

    def test_delete_removes_the_item(self):
        item = self.make_item()
        self.assertEqual(self.client.delete(item_url(item.pk)).status_code, 204)
        self.assertFalse(LoadoutItem.objects.filter(pk=item.pk).exists())
        self.assertEqual(self.client.get(item_url(item.pk)).status_code, 404)


class LoadoutLimitTests(LoadoutTestCase):
    def test_the_database_rejects_an_impossible_quantity(self):
        for quantity in (0, 100):
            with self.subTest(quantity=quantity), self.assertRaises(IntegrityError), transaction.atomic():
                self.make_item(quantity=quantity)

    def test_a_loadout_is_capped(self):
        LoadoutItem.objects.bulk_create(
            [LoadoutItem(basecamp=self.camp, item_name=f"i{n}", category="power")
             for n in range(MAX_ITEMS_PER_BASECAMP)]
        )
        res = self.client.post(items_url(self.camp.pk), self.payload(), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("non_field_errors", res.data)
        self.assertEqual(LoadoutItem.objects.filter(basecamp=self.camp).count(), MAX_ITEMS_PER_BASECAMP)

    def test_adding_an_item_locks_the_basecamp_row(self):
        with CaptureQueriesContext(connection) as queries:
            res = self.client.post(items_url(self.camp.pk), self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        self.assertTrue(any("FOR UPDATE" in q["sql"] for q in queries.captured_queries))

    def test_writes_are_rate_limited_but_reads_are_not(self):
        item = self.make_item()
        for _ in range(120):
            res = self.client.patch(item_url(item.pk), {"is_packed": True}, format="json")
            self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.patch(item_url(item.pk), {"is_packed": False}, format="json").status_code, 429)
        self.assertEqual(self.client.get(item_url(item.pk)).status_code, 200)
        self.assertEqual(self.client.get(items_url(self.camp.pk)).status_code, 200)


class LoadoutCookieAuthTests(LoadoutTestCase):
    """Cookie-authenticated writes must carry a CSRF token; bad cookies are 401."""

    def setUp(self):
        super().setUp()
        self.client.force_authenticate(None)
        self.csrf_client = APIClient(enforce_csrf_checks=True)
        token = str(AccessToken.for_user(self.user))
        self.csrf_client.cookies[settings.AUTH_COOKIE_ACCESS] = token
        self.item = self.make_item()

    def test_unsafe_methods_without_a_csrf_token_are_rejected(self):
        c = self.csrf_client
        self.assertEqual(c.post(items_url(self.camp.pk), self.payload(), format="json").status_code, 403)
        self.assertEqual(c.patch(item_url(self.item.pk), {"is_packed": True}, format="json").status_code, 403)
        self.assertEqual(c.delete(item_url(self.item.pk)).status_code, 403)
        self.item.refresh_from_db()
        self.assertFalse(self.item.is_packed)
        self.assertEqual(LoadoutItem.objects.count(), 1)

    def test_safe_methods_do_not_need_a_csrf_token(self):
        self.assertEqual(self.csrf_client.get(items_url(self.camp.pk)).status_code, 200)

    def test_a_valid_csrf_token_allows_the_write(self):
        c = self.csrf_client
        c.cookies["csrftoken"] = get_token(c.get(items_url(self.camp.pk)).wsgi_request)
        res = c.post(
            items_url(self.camp.pk), self.payload(), format="json",
            HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value,
        )
        self.assertEqual(res.status_code, 201)

    def test_invalid_or_expired_access_cookie_is_401(self):
        expired = AccessToken.for_user(self.user)
        expired.set_exp(lifetime=-timedelta(minutes=5))
        for bad in ("not-a-jwt", str(expired)):
            with self.subTest(token=bad[:12]):
                c = APIClient(enforce_csrf_checks=True)
                c.cookies[settings.AUTH_COOKIE_ACCESS] = bad
                self.assertEqual(c.get(items_url(self.camp.pk)).status_code, 401)

    def test_deactivated_user_cookie_is_401(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.csrf_client.get(items_url(self.camp.pk)).status_code, 401)


class GearCountTests(LoadoutTestCase):
    def test_basecamp_endpoints_report_real_counts(self):
        self.make_item(item_name="a", is_packed=True)
        self.make_item(item_name="b", is_packed=True)
        self.make_item(item_name="c")
        self.make_item(self.other_camp, item_name="not mine", is_packed=True)

        detail = self.client.get(f"/api/basecamps/{self.camp.pk}/")
        self.assertEqual((detail.data["gear_packed_count"], detail.data["gear_total_count"]), (2, 3))

        listing = self.client.get("/api/basecamps/")
        self.assertEqual((listing.data[0]["gear_packed_count"], listing.data[0]["gear_total_count"]), (2, 3))

    def test_counts_follow_toggles_and_deletes(self):
        item = self.make_item()
        self.client.patch(item_url(item.pk), {"is_packed": True}, format="json")
        detail = self.client.get(f"/api/basecamps/{self.camp.pk}/")
        self.assertEqual((detail.data["gear_packed_count"], detail.data["gear_total_count"]), (1, 1))
        self.client.delete(item_url(item.pk))
        detail = self.client.get(f"/api/basecamps/{self.camp.pk}/")
        self.assertEqual((detail.data["gear_packed_count"], detail.data["gear_total_count"]), (0, 0))

    def test_a_newly_created_basecamp_reports_zero_counts(self):
        with mock.patch("basecamps.serializers.describe_point", return_value={"elevation_ft": 1, "land_status": "unverified"}):
            res = self.client.post(
                "/api/basecamps/", {"name": "Fresh", "location_query": "35, -111"}, format="json"
            )
        self.assertEqual(res.status_code, 201)
        self.assertEqual((res.data["gear_packed_count"], res.data["gear_total_count"]), (0, 0))

    def test_listing_basecamps_does_not_query_once_per_basecamp(self):
        self.make_item()
        with CaptureQueriesContext(connection) as few:
            self.client.get("/api/basecamps/")
        for n in range(5):
            camp = self.make_camp(self.user, f"More {n}")
            self.make_item(camp)
            self.make_item(camp, is_packed=True)
        with CaptureQueriesContext(connection) as many:
            self.client.get("/api/basecamps/")
        self.assertEqual(len(few), len(many))

    def test_the_profile_counts_only_my_gear(self):
        self.make_item()
        self.make_item()
        self.make_item(self.other_camp)
        res = self.client.get("/api/auth/profile/")
        self.assertEqual(res.data["gear_item_count"], 2)


class CascadeTests(LoadoutTestCase):
    def test_deleting_a_basecamp_deletes_its_items_and_only_its_items(self):
        self.make_item()
        self.make_item()
        theirs = self.make_item(self.other_camp)
        self.assertEqual(self.client.delete(f"/api/basecamps/{self.camp.pk}/").status_code, 204)
        self.assertFalse(LoadoutItem.objects.filter(basecamp_id=self.camp.pk).exists())
        self.assertTrue(LoadoutItem.objects.filter(pk=theirs.pk).exists())
