from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient, APITestCase

from basecamps.models import Basecamp

from .models import Pin
from .services import miles_between
from .views import MAX_PINS_PER_USER

User = get_user_model()
PASSWORD = "Sup3r-Secret-Pass!"
URL = "/api/pins/"


def detail(pk):
    return f"{URL}{pk}/"


class PinTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(username="hiker", email="h@example.com", password=PASSWORD)
        self.other = User.objects.create_user(username="paddler", email="p@example.com", password=PASSWORD)
        self.client.force_authenticate(self.user)

    def pin(self, lat=35.0, lon=-111.0, user=None, message="Spot", color="blue"):
        return Pin.objects.create(user=user or self.user, latitude=lat, longitude=lon, message=message, color=color)

    def camp(self, lat, lon, user=None, name="Camp"):
        return Basecamp.objects.create(
            user=user or self.user, name=name, location_query="q", latitude=lat, longitude=lon,
            vehicle_clearance="awd",
        )

    def payload(self, **overrides):
        data = {"latitude": 35.1983, "longitude": -111.6513, "message": "Water source", "color": "teal"}
        data.update(overrides)
        return data


class DistanceTests(SimpleTestCase):
    def test_same_point_is_zero(self):
        self.assertEqual(miles_between(35, -111, 35, -111), 0)

    def test_one_degree_of_latitude_is_about_69_miles(self):
        self.assertAlmostEqual(miles_between(35, -111, 36, -111), 69.09, delta=0.1)

    def test_it_is_symmetric(self):
        self.assertAlmostEqual(miles_between(35, -111, 35.3, -110.5), miles_between(35.3, -110.5, 35, -111))

    def test_degrees_of_longitude_shrink_away_from_the_equator(self):
        self.assertLess(miles_between(60, -111, 60, -110), miles_between(0, -111, 0, -110))


class PinCrudTests(PinTestCase):
    def test_create(self):
        res = self.client.post(URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["message"], "Water source")
        self.assertEqual(res.data["color"], "teal")
        self.assertAlmostEqual(float(res.data["latitude"]), 35.1983)
        self.assertEqual(Pin.objects.get(pk=res.data["id"]).user, self.user)

    def test_the_owner_comes_from_the_session_not_the_body(self):
        res = self.client.post(URL, self.payload(user=self.other.pk), format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Pin.objects.get(pk=res.data["id"]).user, self.user)

    def test_color_defaults_to_blue(self):
        data = self.payload()
        del data["color"]
        self.assertEqual(self.client.post(URL, data, format="json").data["color"], "blue")

    def test_message_is_stored_as_plain_text(self):
        res = self.client.post(URL, self.payload(message="<b>Spring</b> & creek"), format="json")
        self.assertEqual(res.data["message"], "<b>Spring</b> & creek")  # React escapes it when displayed

    def test_list_returns_only_my_pins_newest_first(self):
        first = self.pin(message="first")
        second = self.pin(message="second")
        self.pin(user=self.other, message="not mine")
        res = self.client.get(URL)
        self.assertEqual([p["id"] for p in res.data], [second.pk, first.pk])

    def test_reading_is_never_rate_limited(self):
        self.pin()
        self.assertTrue(all(self.client.get(URL).status_code == 200 for _ in range(70)))

    def test_update_changes_message_and_color(self):
        pin = self.pin()
        res = self.client.patch(detail(pin.pk), {"message": "Fishing spot", "color": "orange"}, format="json")
        self.assertEqual(res.status_code, 200)
        pin.refresh_from_db()
        self.assertEqual((pin.message, pin.color), ("Fishing spot", "orange"))

    def test_a_pin_cannot_be_moved(self):
        pin = self.pin(lat=35.0, lon=-111.0)
        res = self.client.patch(detail(pin.pk), {"latitude": 40.0, "longitude": -100.0, "message": "x"}, format="json")
        self.assertEqual(res.status_code, 200)
        pin.refresh_from_db()
        self.assertEqual((float(pin.latitude), float(pin.longitude)), (35.0, -111.0))

    def test_delete(self):
        pin = self.pin()
        self.assertEqual(self.client.delete(detail(pin.pk)).status_code, 204)
        self.assertFalse(Pin.objects.filter(pk=pin.pk).exists())

    def test_other_users_pins_are_invisible_to_every_method(self):
        theirs = self.pin(user=self.other)
        self.assertEqual(self.client.get(detail(theirs.pk)).status_code, 404)
        self.assertEqual(self.client.patch(detail(theirs.pk), {"message": "mine now"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(detail(theirs.pk)).status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual(theirs.message, "Spot")

    def test_you_must_be_signed_in(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get(URL).status_code, 401)
        self.assertEqual(anonymous.post(URL, self.payload(), format="json").status_code, 401)

    def test_validation(self):
        bad = {
            "empty message": {"message": ""},
            "spaces only": {"message": "   "},
            "too long": {"message": "x" * 81},
            "unknown color": {"color": "green"},
            "latitude too big": {"latitude": 91},
            "longitude too small": {"longitude": -181},
            "latitude not a number": {"latitude": "north"},
            "too many decimals": {"latitude": 35.1234567},
        }
        for label, override in bad.items():
            with self.subTest(label):
                res = self.client.post(URL, self.payload(**override), format="json")
                self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(Pin.objects.count(), 0)

    def test_message_error_wording(self):
        res = self.client.post(URL, self.payload(message=""), format="json")
        self.assertEqual(res.data["message"][0], "Enter a message for this pin")
        res = self.client.post(URL, self.payload(message="x" * 81), format="json")
        self.assertEqual(res.data["message"][0], "A pin message can be up to 80 characters")

    def test_missing_coordinates_are_a_400(self):
        for field in ("latitude", "longitude"):
            data = self.payload()
            del data[field]
            self.assertEqual(self.client.post(URL, data, format="json").status_code, 400)

    def test_the_pin_limit(self):
        Pin.objects.bulk_create(
            [Pin(user=self.user, latitude=35, longitude=-111, message=f"p{n}") for n in range(MAX_PINS_PER_USER)]
        )
        res = self.client.post(URL, self.payload(), format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("non_field_errors", res.data)
        self.client.force_authenticate(self.other)  # another user's limit is separate
        self.assertEqual(self.client.post(URL, self.payload(), format="json").status_code, 201)

    def test_writes_are_rate_limited(self):
        statuses = [self.client.post(URL, self.payload(), format="json").status_code for _ in range(61)]
        self.assertEqual(statuses[:60], [201] * 60)
        self.assertEqual(statuses[60], 429)

    def test_the_profile_counts_pins(self):
        self.pin()
        self.pin()
        self.pin(user=self.other)
        self.assertEqual(self.client.get("/api/auth/profile/").data["pin_count"], 2)


class PinCleanupTests(PinTestCase):
    """Deleting a basecamp deletes the owner's pins within 10 miles, unless another basecamp still covers them.

    Rough distances at latitude 35: 0.05 degrees of latitude is 3.5 miles, 0.15 is 10.4 miles.
    """

    def delete_camp(self, camp):
        res = self.client.delete(f"/api/basecamps/{camp.pk}/")
        self.assertEqual(res.status_code, 204)

    def exists(self, pin):
        return Pin.objects.filter(pk=pin.pk).exists()

    def test_pins_within_ten_miles_go_with_the_basecamp(self):
        camp = self.camp(35.0, -111.0)
        near = self.pin(35.05, -111.0)  # 3.5 miles
        edge = self.pin(35.13, -111.0)  # 9.0 miles
        self.delete_camp(camp)
        self.assertFalse(self.exists(near))
        self.assertFalse(self.exists(edge))

    def test_pins_beyond_ten_miles_stay(self):
        camp = self.camp(35.0, -111.0)
        far = self.pin(35.16, -111.0)  # 11.1 miles
        far_east = self.pin(35.0, -110.7)  # about 17 miles
        self.delete_camp(camp)
        self.assertTrue(self.exists(far))
        self.assertTrue(self.exists(far_east))

    def test_a_pin_inside_the_box_but_outside_the_circle_stays(self):
        # The corner of the search box is about 14 miles from the center.
        camp = self.camp(35.0, -111.0)
        corner = self.pin(35.13, -110.83)
        self.assertGreater(miles_between(35.0, -111.0, 35.13, -110.83), 10)
        self.delete_camp(camp)
        self.assertTrue(self.exists(corner))

    def test_a_pin_near_another_remaining_basecamp_stays(self):
        camp_a = self.camp(35.0, -111.0, name="A")
        self.camp(35.15, -111.0, name="B")  # 10.4 miles from A
        shared = self.pin(35.05, -111.0)  # 3.5 miles from A and 6.9 from B
        self.delete_camp(camp_a)
        self.assertTrue(self.exists(shared))

    def test_a_pin_outside_the_other_basecamps_radius_is_deleted(self):
        camp_a = self.camp(35.0, -111.0, name="A")
        self.camp(35.15, -111.0, name="B")
        only_a = self.pin(34.95, -111.0)  # 3.5 miles from A, 13.8 from B
        shared = self.pin(35.05, -111.0)
        self.delete_camp(camp_a)
        self.assertFalse(self.exists(only_a))
        self.assertTrue(self.exists(shared))

    def test_deleting_the_last_basecamp_clears_its_whole_neighbourhood(self):
        camp_a = self.camp(35.0, -111.0, name="A")
        camp_b = self.camp(35.15, -111.0, name="B")
        shared = self.pin(35.05, -111.0)
        self.delete_camp(camp_a)
        self.assertTrue(self.exists(shared))
        self.delete_camp(camp_b)  # now nothing covers it
        self.assertFalse(self.exists(shared))

    def test_other_users_pins_are_never_touched(self):
        camp = self.camp(35.0, -111.0)
        theirs = self.pin(35.02, -111.0, user=self.other)
        self.delete_camp(camp)
        self.assertTrue(self.exists(theirs))

    def test_another_users_basecamp_does_not_protect_my_pin(self):
        camp = self.camp(35.0, -111.0)
        self.camp(35.01, -111.0, user=self.other)  # right next to my pin, but not mine
        mine = self.pin(35.02, -111.0)
        self.delete_camp(camp)
        self.assertFalse(self.exists(mine))

    def test_deleting_a_basecamp_with_no_pins_still_works(self):
        self.delete_camp(self.camp(35.0, -111.0))
        self.assertEqual(Basecamp.objects.count(), 0)

    def test_the_preview_counts_exactly_what_will_be_deleted(self):
        camp_a = self.camp(35.0, -111.0, name="A")
        self.camp(35.15, -111.0, name="B")
        self.pin(34.95, -111.0)  # deleted
        self.pin(34.97, -111.0)  # deleted
        self.pin(35.05, -111.0)  # kept: near B
        self.pin(36.0, -111.0)  # kept: far away
        res = self.client.get(f"/api/basecamps/{camp_a.pk}/pin-cleanup/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, {"count": 2, "radius_miles": 10})
        before = Pin.objects.count()
        self.delete_camp(camp_a)
        self.assertEqual(before - Pin.objects.count(), 2)

    def test_the_preview_deletes_nothing(self):
        camp = self.camp(35.0, -111.0)
        self.pin(35.01, -111.0)
        self.client.get(f"/api/basecamps/{camp.pk}/pin-cleanup/")
        self.assertEqual(Pin.objects.count(), 1)

    def test_the_preview_for_another_users_basecamp_is_a_404(self):
        theirs = self.camp(35.0, -111.0, user=self.other)
        self.assertEqual(self.client.get(f"/api/basecamps/{theirs.pk}/pin-cleanup/").status_code, 404)

    def test_a_failed_delete_leaves_the_pins_alone(self):
        theirs = self.camp(35.0, -111.0, user=self.other)
        pin = self.pin(35.01, -111.0)
        self.assertEqual(self.client.delete(f"/api/basecamps/{theirs.pk}/").status_code, 404)
        self.assertTrue(self.exists(pin))
