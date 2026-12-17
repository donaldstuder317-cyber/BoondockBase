from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient, APITestCase

from scout.services import ExternalServiceError, LocationNotFound

from .models import Basecamp

User = get_user_model()

LIST_URL = "/api/basecamps/"
PASSWORD = "Sup3r-Secret-Pass!"
COORDS = (35.196126, -111.657431, "86001, Flagstaff, Arizona")
POINT = {"elevation_ft": 6906, "land_status": "public_usfs"}


def detail_url(pk):
    return f"/api/basecamps/{pk}/"


class BasecampApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        # Patch the two outside lookups where the serializer imported them: no network in tests.
        self.coords = mock.patch("basecamps.serializers.coordinates_for", return_value=COORDS).start()
        self.point = mock.patch("basecamps.serializers.describe_point", return_value=POINT).start()
        self.addCleanup(mock.patch.stopall)

        self.user = User.objects.create_user(username="trailblazer", email="t@example.com", password=PASSWORD)
        self.other = User.objects.create_user(username="ridgerunner", email="r@example.com", password=PASSWORD)
        self.client.force_authenticate(self.user)

    def payload(self, **overrides):
        data = {
            "name": "Mogollon Rim Pullout",
            "location_query": "86001",
            "vehicle_clearance": "4x4",
            "cell_signal": 2,
            "notes": "Rim view, flat pad for a tent",
        }
        data.update(overrides)
        return data

    def make(self, user=None, **overrides):
        fields = {
            "name": "Existing", "location_query": "86001", "latitude": Decimal("35.196126"),
            "longitude": Decimal("-111.657431"), "vehicle_clearance": "awd",
            "land_status": "unverified", "elevation_ft": 6000,
        }
        fields.update(overrides)
        return Basecamp.objects.create(user=user or self.user, **fields)

    # --- create --------------------------------------------------------------
    def test_create_resolves_the_location_on_the_server(self):
        res = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        camp = Basecamp.objects.get()
        self.assertEqual(camp.user, self.user)
        self.assertEqual(camp.latitude, Decimal("35.196126"))
        self.assertEqual(camp.longitude, Decimal("-111.657431"))
        self.assertEqual(camp.elevation_ft, 6906)
        self.assertEqual(camp.land_status, "public_usfs")
        self.assertEqual(camp.cell_signal, 2)
        self.coords.assert_called_once_with("86001")

    def test_client_cannot_forge_verified_fields_or_the_owner(self):
        res = self.client.post(
            LIST_URL,
            self.payload(land_status="public_blm", elevation_ft=99999, user=self.other.id),
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        camp = Basecamp.objects.get()
        self.assertEqual(camp.land_status, "public_usfs")  # what the server decided, not "public_blm"
        self.assertEqual(camp.elevation_ft, 6906)
        self.assertEqual(camp.user, self.user)  # not the other user

    def test_supplied_coordinates_skip_geocoding(self):
        res = self.client.post(
            LIST_URL, self.payload(latitude=35.0, longitude=-111.55), format="json"
        )
        self.assertEqual(res.status_code, 201)
        self.coords.assert_not_called()
        self.point.assert_called_once_with(35.0, -111.55)

    def test_lookup_failures_do_not_block_saving(self):
        self.point.return_value = {"elevation_ft": None, "land_status": "unavailable"}
        res = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        camp = Basecamp.objects.get()
        self.assertIsNone(camp.elevation_ft)
        self.assertEqual(camp.land_status, "unavailable")

    def test_vehicle_clearance_defaults_to_the_profile_value(self):
        self.user.default_vehicle_clearance = "camper_van"
        self.user.save()
        data = self.payload()
        del data["vehicle_clearance"]
        res = self.client.post(LIST_URL, data, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["vehicle_clearance"], "camper_van")

    # --- validation ----------------------------------------------------------
    def test_missing_name_and_location_say_required_field(self):
        res = self.client.post(LIST_URL, {}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["name"][0]), "Required field")
        self.assertEqual(str(res.data["location_query"][0]), "Required field")

    def test_blank_name_says_required_field(self):
        res = self.client.post(LIST_URL, self.payload(name="   "), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["name"][0]), "Required field")

    def test_unknown_location_is_a_field_error_and_nothing_is_saved(self):
        self.coords.side_effect = LocationNotFound("x")
        res = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(
            str(res.data["location_query"][0]), "Couldn't locate that ZIP or place — try another"
        )
        self.assertFalse(Basecamp.objects.exists())

    def test_geocoder_outage_is_a_503(self):
        self.coords.side_effect = ExternalServiceError("down")
        res = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 503)
        self.assertFalse(Basecamp.objects.exists())

    def test_cell_signal_and_clearance_are_validated(self):
        for overrides in ({"cell_signal": 5}, {"cell_signal": -1}, {"cell_signal": "x"},
                          {"vehicle_clearance": "bicycle"}):
            with self.subTest(overrides=overrides):
                res = self.client.post(LIST_URL, self.payload(**overrides), format="json")
                self.assertEqual(res.status_code, 400)

    def test_latitude_without_longitude_is_rejected(self):
        res = self.client.post(LIST_URL, self.payload(latitude=35.0), format="json")
        self.assertEqual(res.status_code, 400)

    def test_out_of_range_coordinates_are_rejected(self):
        res = self.client.post(LIST_URL, self.payload(latitude=123, longitude=-111), format="json")
        self.assertEqual(res.status_code, 400)

    # --- ownership -----------------------------------------------------------
    def test_list_only_returns_my_basecamps(self):
        self.make(name="Mine 1")
        self.make(name="Mine 2")
        self.make(user=self.other, name="Not mine")
        res = self.client.get(LIST_URL)
        self.assertEqual(res.status_code, 200)
        self.assertEqual({item["name"] for item in res.data}, {"Mine 1", "Mine 2"})

    def test_other_users_basecamps_cannot_be_read_changed_or_deleted(self):
        theirs = self.make(user=self.other, name="Secret spot")
        url = detail_url(theirs.pk)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "Hacked"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual(theirs.name, "Secret spot")

    def test_authentication_is_required(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get(LIST_URL).status_code, 401)
        self.assertEqual(anonymous.post(LIST_URL, self.payload(), format="json").status_code, 401)

    # --- update and delete ---------------------------------------------------
    def test_patching_the_name_does_not_call_the_lookups(self):
        camp = self.make()
        res = self.client.patch(detail_url(camp.pk), {"name": "Renamed"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["name"], "Renamed")
        self.coords.assert_not_called()
        self.point.assert_not_called()

    def test_patching_the_location_re_resolves_everything(self):
        camp = self.make()
        self.coords.return_value = (34.8697, -111.7610, "Sedona, Arizona")
        self.point.return_value = {"elevation_ft": 4350, "land_status": "restricted"}
        res = self.client.patch(detail_url(camp.pk), {"location_query": "Sedona, AZ"}, format="json")
        self.assertEqual(res.status_code, 200)
        camp.refresh_from_db()
        self.assertEqual(camp.latitude, Decimal("34.869700"))
        self.assertEqual(camp.elevation_ft, 4350)
        self.assertEqual(camp.land_status, "restricted")
        self.coords.assert_called_once_with("Sedona, AZ")

    def test_patching_only_latitude_keeps_the_existing_longitude(self):
        camp = self.make()
        res = self.client.patch(detail_url(camp.pk), {"latitude": 36.0}, format="json")
        self.assertEqual(res.status_code, 200)
        self.point.assert_called_once_with(36.0, -111.657431)

    def test_put_and_delete_work_on_my_own_basecamp(self):
        camp = self.make()
        res = self.client.put(detail_url(camp.pk), self.payload(name="Replaced"), format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["name"], "Replaced")
        self.assertEqual(self.client.delete(detail_url(camp.pk)).status_code, 204)
        self.assertFalse(Basecamp.objects.filter(pk=camp.pk).exists())

    # --- profile and database ------------------------------------------------
    def test_profile_basecamp_count_is_real(self):
        self.make()
        self.make(name="Second")
        self.make(user=self.other, name="Not counted")
        res = self.client.get("/api/auth/profile/")
        self.assertEqual(res.data["basecamp_count"], 2)

    def test_database_rejects_an_impossible_cell_signal(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make(cell_signal=9)


class BasecampHardeningTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.user = get_user_model().objects.create_user(
            email="hard@example.com", username="hard", password="pw-12345-Strong"
        )
        self.client.force_authenticate(self.user)
        patcher = mock.patch(
            "basecamps.serializers.describe_point",
            return_value={"elevation_ft": 100, "land_status": "unverified"},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def payload(self, **extra):
        return {"name": "Camp", "location_query": "35, -111", **extra}

    def test_notes_are_length_limited(self):
        res = self.client.post("/api/basecamps/", self.payload(notes="x" * 2001), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("notes", res.data)

    def test_per_user_cap(self):
        from basecamps.serializers import MAX_BASECAMPS_PER_USER

        for i in range(MAX_BASECAMPS_PER_USER):
            Basecamp.objects.create(
                user=self.user, name=f"c{i}", location_query="q", latitude=35, longitude=-111,
                vehicle_clearance="awd",
            )
        res = self.client.post("/api/basecamps/", self.payload(), format="json")
        self.assertEqual(res.status_code, 400)

    def test_cap_is_rechecked_at_insert_time(self):
        """A parallel request can pass validate() before the others insert; create() must still stop it."""
        from unittest import mock

        from basecamps.serializers import MAX_BASECAMPS_PER_USER, BasecampSerializer

        for i in range(MAX_BASECAMPS_PER_USER):
            Basecamp.objects.create(
                user=self.user, name=f"c{i}", location_query="q", latitude=35, longitude=-111,
                vehicle_clearance="awd",
            )
        with mock.patch.object(BasecampSerializer, "validate", lambda self, attrs: attrs):
            res = self.client.post("/api/basecamps/", self.payload(), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(Basecamp.objects.filter(user=self.user).count(), MAX_BASECAMPS_PER_USER)

    def test_writes_are_rate_limited_but_reads_are_not(self):
        from django.core.cache import cache

        for i in range(20):
            Basecamp.objects.filter(user=self.user).delete()  # stay under the per-user cap
            self.assertEqual(
                self.client.post("/api/basecamps/", self.payload(), format="json").status_code, 201
            )
        self.assertEqual(
            self.client.post("/api/basecamps/", self.payload(), format="json").status_code, 429
        )
        self.assertEqual(self.client.get("/api/basecamps/").status_code, 200)
        cache.clear()

    def test_reverify_refreshes_unavailable_status_for_owner_only(self):
        camp = Basecamp.objects.create(
            user=self.user, name="c", location_query="q", latitude=35, longitude=-111,
            vehicle_clearance="awd", land_status="unavailable",
        )
        res = self.client.post(f"/api/basecamps/{camp.id}/reverify/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["land_status"], "unverified")
        other = get_user_model().objects.create_user(
            email="o@example.com", username="o", password="pw-12345-Strong"
        )
        self.client.force_authenticate(other)
        self.assertEqual(self.client.post(f"/api/basecamps/{camp.id}/reverify/").status_code, 404)

class BasecampFilterTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="filterer", email="f@example.com", password=PASSWORD)
        self.other = User.objects.create_user(username="someoneelse", email="s@example.com", password=PASSWORD)
        self.client.force_authenticate(self.user)
        self.a = self.make("A", "4x4", "public_usfs", 0)
        self.b = self.make("B", "awd", "public_blm", 2)
        self.c = self.make("C", "tent", "restricted", 4)
        self.d = self.make("D", "4x4", "unverified", 1)
        self.make("Not mine", "4x4", "public_usfs", 4, user=self.other)

    def make(self, name, clearance, land, signal, user=None):
        return Basecamp.objects.create(
            user=user or self.user, name=name, location_query="q", latitude=35, longitude=-111,
            vehicle_clearance=clearance, land_status=land, cell_signal=signal,
        )

    def names(self, **params):
        res = self.client.get(LIST_URL, params)
        self.assertEqual(res.status_code, 200)
        return {item["name"] for item in res.data}

    def test_filter_by_vehicle_clearance(self):
        self.assertEqual(self.names(vehicle_clearance="4x4"), {"A", "D"})

    def test_public_is_shorthand_for_blm_or_usfs(self):
        self.assertEqual(self.names(land_status="public"), {"A", "B"})

    def test_an_exact_land_status_can_be_requested(self):
        self.assertEqual(self.names(land_status="restricted"), {"C"})
        self.assertEqual(self.names(land_status="unverified"), {"D"})

    def test_min_signal_is_inclusive(self):
        self.assertEqual(self.names(min_signal=1), {"B", "C", "D"})
        self.assertEqual(self.names(min_signal=4), {"C"})
        self.assertEqual(self.names(min_signal=0), {"A", "B", "C", "D"})

    def test_filters_combine(self):
        self.assertEqual(self.names(vehicle_clearance="4x4", min_signal=1), {"D"})

    def test_invalid_filter_values_are_rejected_not_ignored(self):
        bad = [{"vehicle_clearance": "bicycle"}, {"land_status": "swamp"},
               {"min_signal": "9"}, {"min_signal": "abc"}]
        for params in bad:
            with self.subTest(params=params):
                self.assertEqual(self.client.get(LIST_URL, params).status_code, 400)

    def test_unknown_parameters_are_ignored(self):
        self.assertEqual(self.names(color="red"), {"A", "B", "C", "D"})

    def test_filters_never_reveal_other_users_basecamps(self):
        self.assertNotIn("Not mine", self.names())
        self.assertNotIn("Not mine", self.names(vehicle_clearance="4x4", min_signal=4))

    def test_filters_do_not_apply_to_the_detail_view(self):
        res = self.client.get(detail_url(self.b.pk), {"vehicle_clearance": "4x4"})  # B is an AWD camp
        self.assertEqual(res.status_code, 200)

    def test_gear_count_placeholders_are_present(self):
        res = self.client.get(LIST_URL)
        self.assertEqual(res.data[0]["gear_packed_count"], 0)
        self.assertEqual(res.data[0]["gear_total_count"], 0)

    def test_clearing_the_name_on_edit_is_rejected(self):
        res = self.client.patch(detail_url(self.a.pk), {"name": "   "}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data["name"][0]), "Required field")
        self.a.refresh_from_db()
        self.assertEqual(self.a.name, "A")


class BasecampOsmTests(APITestCase):
    """Saving a site from Scout: osm_id makes the save idempotent."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="scouter", email="scouter@example.com", password=PASSWORD)
        self.other = User.objects.create_user(username="otherscout", email="otherscout@example.com", password=PASSWORD)
        self.client.force_authenticate(self.user)
        patcher = mock.patch(
            "basecamps.serializers.describe_point",
            return_value={"elevation_ft": 7000, "land_status": "public_usfs"},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def payload(self, **extra):
        data = {
            "name": "Forest Road 300 Site", "location_query": "Forest Road 300 Site",
            "latitude": 35.1, "longitude": -111.6, "osm_id": "node/123",
        }
        data.update(extra)
        return data

    def test_a_scouted_site_is_saved_with_server_verified_fields(self):
        res = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["osm_id"], "node/123")
        self.assertEqual((res.data["land_status"], res.data["elevation_ft"]), ("public_usfs", 7000))
        self.assertEqual(res.data["vehicle_clearance"], self.user.default_vehicle_clearance)

    def test_saving_the_same_site_twice_is_a_409_naming_the_existing_basecamp(self):
        first = self.client.post(LIST_URL, self.payload(), format="json")
        second = self.client.post(LIST_URL, self.payload(name="Another name"), format="json")
        self.assertEqual(second.status_code, 409)
        self.assertEqual(str(second.data["existing_id"]), str(first.data["id"]))
        self.assertEqual(Basecamp.objects.filter(user=self.user).count(), 1)

    def test_another_user_can_save_the_same_site(self):
        self.client.post(LIST_URL, self.payload(), format="json")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(LIST_URL, self.payload(), format="json").status_code, 201)

    def test_osm_id_must_look_like_an_osm_id(self):
        for bad in ["relation/1", "node/abc", "node/", "../etc/passwd", "node/1234567890123456", "node/12 3"]:
            with self.subTest(osm_id=bad):
                res = self.client.post(LIST_URL, self.payload(osm_id=bad), format="json")
                self.assertEqual(res.status_code, 400)
                self.assertIn("osm_id", res.data)

    def test_osm_id_cannot_be_changed_after_saving(self):
        camp = self.client.post(LIST_URL, self.payload(), format="json").data
        res = self.client.patch(detail_url(camp["id"]), {"osm_id": "node/999"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["osm_id"], "node/123")

    def test_basecamps_without_an_osm_id_are_unaffected(self):
        for name in ("A", "B"):
            res = self.client.post(LIST_URL, {"name": name, "location_query": "35, -111"}, format="json")
            self.assertEqual(res.status_code, 201)
            self.assertEqual(res.data["osm_id"], "")

    def test_the_database_enforces_one_site_per_user(self):
        fields = dict(name="x", location_query="x", latitude=35, longitude=-111,
                      vehicle_clearance="awd", osm_id="node/5")
        Basecamp.objects.create(user=self.user, **fields)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Basecamp.objects.create(user=self.user, **fields)

    def test_the_list_includes_osm_id_so_scout_can_mark_saved_sites(self):
        self.client.post(LIST_URL, self.payload(), format="json")
        res = self.client.get(LIST_URL)
        self.assertEqual(res.data[0]["osm_id"], "node/123")

    def test_unicode_digits_cannot_dodge_the_duplicate_check(self):
        res = self.client.post(LIST_URL, self.payload(osm_id="node/\u0661\u0662\u0663"), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("osm_id", res.data)
        res = self.client.post(LIST_URL, self.payload(osm_id="node/12\n3"), format="json")
        self.assertEqual(res.status_code, 400)  # an embedded newline is not accepted either

    def test_a_duplicate_is_refused_before_any_upstream_lookup(self):
        self.client.post(LIST_URL, self.payload(), format="json")
        with mock.patch("basecamps.serializers.describe_point") as lookup:
            res = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 409)
        lookup.assert_not_called()

    def test_the_409_never_names_another_users_basecamp(self):
        theirs = self.client.post(LIST_URL, self.payload(), format="json").data
        self.client.force_authenticate(self.other)
        mine = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(mine.status_code, 201)
        again = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(str(again.data["existing_id"]), str(mine.data["id"]))
        self.assertNotEqual(str(again.data["existing_id"]), str(theirs["id"]))

    def test_an_integrity_error_race_becomes_the_same_409(self):
        from basecamps.serializers import BasecampSerializer

        winner = Basecamp.objects.create(
            user=self.user, name="x", location_query="x", latitude=35, longitude=-111,
            vehicle_clearance="awd", osm_id="node/123",
        )
        real = BasecampSerializer._existing_site
        calls = []

        def blind_until_the_race_is_lost(user, osm_id):
            calls.append(1)
            return None if len(calls) <= 2 else real(user, osm_id)  # validate() and the locked check miss it

        with mock.patch.object(BasecampSerializer, "_existing_site", side_effect=blind_until_the_race_is_lost):
            res = self.client.post(LIST_URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(str(res.data["existing_id"]), str(winner.pk))
        self.assertEqual(Basecamp.objects.filter(user=self.user).count(), 1)


class BasecampCsrfTests(APITestCase):
    """Unsafe basecamp requests must carry a CSRF token (review finding: only loadouts were covered)."""

    def setUp(self):
        from django.conf import settings
        from rest_framework_simplejwt.tokens import AccessToken

        cache.clear()
        user = User.objects.create_user(username="csrfcamper", email="c@example.com", password=PASSWORD)
        self.camp = Basecamp.objects.create(
            user=user, name="Spot", location_query="86001", latitude=35.1, longitude=-111.6,
            elevation_ft=6000, land_status="public_blm",
        )
        self.csrf_client = APIClient(enforce_csrf_checks=True)
        self.csrf_client.cookies[settings.AUTH_COOKIE_ACCESS] = str(AccessToken.for_user(user))

    def test_unsafe_methods_without_a_csrf_token_are_rejected(self):
        c = self.csrf_client
        self.assertEqual(c.post(LIST_URL, {"name": "New", "location_query": "86001"}, format="json").status_code, 403)
        self.assertEqual(c.patch(detail_url(self.camp.pk), {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(c.post(detail_url(self.camp.pk) + "reverify/").status_code, 403)
        self.assertEqual(c.delete(detail_url(self.camp.pk)).status_code, 403)
        self.assertTrue(Basecamp.objects.filter(pk=self.camp.pk, name="Spot").exists())

    def test_safe_methods_do_not_need_a_csrf_token(self):
        self.assertEqual(self.csrf_client.get(LIST_URL).status_code, 200)
