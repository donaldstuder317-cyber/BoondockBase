from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient, APITestCase

from basecamps.models import Basecamp

from .models import LoadoutItem
from .presets import PRESETS
from .views import MAX_ITEMS_PER_BASECAMP

User = get_user_model()
PASSWORD = "Sup3r-Secret-Pass!"
LIST_URL = "/api/loadout-presets/"


def apply_url(basecamp_id):
    return f"/api/basecamps/{basecamp_id}/items/apply-preset/"


class PresetDataTests(SimpleTestCase):
    """The preset data is code, so its rules are checked like code."""

    def test_there_are_exactly_five_with_the_expected_names(self):
        self.assertEqual(
            [p["name"] for p in PRESETS],
            ["Survivalist", "Bushcraft", "Cold Weather / Alpine", "Overlander", "Desert Heat"],
        )
        self.assertEqual(len({p["key"] for p in PRESETS}), 5)

    def test_every_item_is_valid(self):
        categories = set(LoadoutItem.Category.values)
        for preset in PRESETS:
            with self.subTest(preset["key"]):
                names = [item["item_name"].lower() for item in preset["items"]]
                self.assertEqual(len(names), len(set(names)), "duplicate item names")
                self.assertGreaterEqual(len(names), 15)
                self.assertLessEqual(len(names), MAX_ITEMS_PER_BASECAMP)
                for item in preset["items"]:
                    self.assertTrue(0 < len(item["item_name"]) <= 100)
                    self.assertTrue(1 <= item["quantity"] <= 99)
                    self.assertIn(item["category"], categories)

    def test_every_preset_covers_all_seven_categories(self):
        for preset in PRESETS:
            with self.subTest(preset["key"]):
                self.assertEqual({i["category"] for i in preset["items"]}, set(LoadoutItem.Category.values))


class PresetApiTests(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(username="packer", email="p@example.com", password=PASSWORD)
        self.other = User.objects.create_user(username="neighbor", email="n@example.com", password=PASSWORD)
        self.camp = self.make_camp(self.user)
        self.other_camp = self.make_camp(self.other)
        self.client.force_authenticate(self.user)
        self.preset = PRESETS[0]

    def make_camp(self, user):
        return Basecamp.objects.create(
            user=user, name="Camp", location_query="q", latitude=35, longitude=-111, vehicle_clearance="awd"
        )

    def apply(self, preset=None, mode=None, camp=None):
        body = {"preset": (preset or self.preset)["key"]}
        if mode:
            body["mode"] = mode
        return self.client.post(apply_url((camp or self.camp).pk), body, format="json")

    def names(self, camp=None):
        return set((camp or self.camp).items.values_list("item_name", flat=True))

    # --- listing ---
    def test_list_returns_the_five_presets_with_their_items(self):
        res = self.client.get(LIST_URL)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 5)
        first = res.data[0]
        self.assertEqual(first["key"], "survivalist")
        self.assertEqual(first["item_count"], len(first["items"]))
        self.assertEqual(set(first["items"][0]), {"item_name", "quantity", "category"})

    def test_list_requires_a_login(self):
        self.assertEqual(APIClient().get(LIST_URL).status_code, 401)

    def test_list_is_read_only(self):
        self.assertEqual(self.client.post(LIST_URL, {}, format="json").status_code, 405)

    # --- add ---
    def test_add_is_the_default_and_fills_an_empty_loadout(self):
        res = self.apply()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["added"], len(self.preset["items"]))
        self.assertEqual(res.data["skipped"], 0)
        self.assertEqual(res.data["removed"], 0)
        self.assertEqual(len(res.data["items"]), len(self.preset["items"]))
        self.assertFalse(self.camp.items.filter(is_packed=True).exists())

    def test_add_skips_items_you_already_have_ignoring_case(self):
        first = self.preset["items"][0]
        LoadoutItem.objects.create(
            basecamp=self.camp, item_name=first["item_name"].upper(), quantity=9, category=first["category"]
        )
        res = self.apply(mode="add")
        self.assertEqual(res.data["skipped"], 1)
        self.assertEqual(res.data["added"], len(self.preset["items"]) - 1)
        mine = self.camp.items.get(item_name=first["item_name"].upper())
        self.assertEqual(mine.quantity, 9)  # your own item is left exactly as it was

    def test_adding_the_same_preset_twice_adds_nothing_the_second_time(self):
        self.apply()
        res = self.apply()
        self.assertEqual(res.data["added"], 0)
        self.assertEqual(res.data["skipped"], len(self.preset["items"]))
        self.assertEqual(self.camp.items.count(), len(self.preset["items"]))

    def test_add_that_would_pass_the_cap_is_refused_and_changes_nothing(self):
        LoadoutItem.objects.bulk_create(
            [
                LoadoutItem(basecamp=self.camp, item_name=f"Filler {n}", quantity=1, category="power")
                for n in range(MAX_ITEMS_PER_BASECAMP - 3)
            ]
        )
        res = self.apply()
        self.assertEqual(res.status_code, 400)
        self.assertIn("non_field_errors", res.data)
        self.assertEqual(self.camp.items.count(), MAX_ITEMS_PER_BASECAMP - 3)

    # --- replace ---
    def test_replace_swaps_the_whole_list_and_reports_what_was_removed(self):
        for n in range(3):
            LoadoutItem.objects.create(basecamp=self.camp, item_name=f"Mine {n}", quantity=1, category="power")
        res = self.apply(mode="replace")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["removed"], 3)
        self.assertEqual(res.data["added"], len(self.preset["items"]))
        self.assertEqual(self.names(), {i["item_name"] for i in self.preset["items"]})

    def test_replace_never_touches_another_basecamp(self):
        LoadoutItem.objects.create(basecamp=self.other_camp, item_name="Theirs", quantity=1, category="power")
        second = self.make_camp(self.user)
        LoadoutItem.objects.create(basecamp=second, item_name="My other camp", quantity=1, category="power")
        self.apply(mode="replace")
        self.assertEqual(self.names(self.other_camp), {"Theirs"})
        self.assertEqual(self.names(second), {"My other camp"})

    def test_replace_can_fill_a_full_loadout(self):
        LoadoutItem.objects.bulk_create(
            [
                LoadoutItem(basecamp=self.camp, item_name=f"Filler {n}", quantity=1, category="power")
                for n in range(MAX_ITEMS_PER_BASECAMP)
            ]
        )
        res = self.apply(mode="replace")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["removed"], MAX_ITEMS_PER_BASECAMP)
        self.assertEqual(self.camp.items.count(), len(self.preset["items"]))

    # --- refusals ---
    def test_another_users_basecamp_is_a_404(self):
        res = self.apply(camp=self.other_camp)
        self.assertEqual(res.status_code, 404)
        self.assertEqual(self.other_camp.items.count(), 0)

    def test_a_missing_basecamp_is_a_404(self):
        self.assertEqual(self.client.post(apply_url(999999), {"preset": "survivalist"}, format="json").status_code, 404)

    def test_an_unknown_preset_is_a_400(self):
        res = self.client.post(apply_url(self.camp.pk), {"preset": "nope"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("preset", res.data)

    def test_a_missing_preset_is_a_400(self):
        self.assertEqual(self.client.post(apply_url(self.camp.pk), {}, format="json").status_code, 400)

    def test_an_unknown_mode_is_a_400(self):
        res = self.client.post(apply_url(self.camp.pk), {"preset": "survivalist", "mode": "merge"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("mode", res.data)

    def test_items_in_the_request_body_are_ignored(self):
        body = {"preset": "survivalist", "items": [{"item_name": "Injected", "quantity": 1, "category": "power"}]}
        self.client.post(apply_url(self.camp.pk), body, format="json")
        self.assertNotIn("Injected", self.names())

    def test_you_must_be_signed_in(self):
        res = APIClient().post(apply_url(self.camp.pk), {"preset": "survivalist"}, format="json")
        self.assertEqual(res.status_code, 401)

    def test_applying_is_rate_limited_with_the_other_loadout_writes(self):
        statuses = [self.apply(mode="add").status_code for _ in range(121)]
        self.assertEqual(statuses[-1], 429)
