from unittest import mock

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient, APITestCase

from scout import services

User = get_user_model()

NOMINATIM_HIT = [
    {
        "lat": "35.1961262",
        "lon": "-111.6574306",
        "display_name": "86001, Flagstaff, Coconino County, Arizona, United States",
    }
]


def fake_response(payload, status=200):
    response = mock.Mock()
    response.json.return_value = payload
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(f"{status} error")
    else:
        response.raise_for_status.return_value = None
    return response


def feature(manager, designation="ND", access="OA", unit="Test Unit"):
    return {"Mang_Name": manager, "Des_Tp": designation, "Pub_Access": access, "Unit_Nm": unit}


def padus(*features):
    return fake_response({"features": [{"attributes": f} for f in features]})


class LandStatusTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_classification(self):
        cases = [
            ([feature("BLM", "NCA")], "public_blm"),
            ([feature("USFS", "NF")], "public_usfs"),
            ([feature("NPS", "NP")], "restricted"),
            ([feature("FWS", "NWR")], "restricted"),
            ([feature("SPR", "SP")], "restricted"),
            ([feature("TRIB")], "restricted"),
            ([feature("USFS", "NF", access="XA")], "restricted"),  # closed to the public
            ([feature("BLM"), feature("NPS", "NP")], "restricted"),  # any restricted polygon wins
            ([feature("PVT", "PCON")], "unverified"),
            ([], "unverified"),  # not on any public land
        ]
        for features, expected in cases:
            with self.subTest(expected=expected, managers=[f["Mang_Name"] for f in features]):
                cache.clear()
                with mock.patch("scout.services.requests.get", return_value=padus(*features)):
                    result = services.check_land_status(35.0, -111.55)
                self.assertEqual(result["status"], expected)

    @mock.patch("scout.services.requests.get")
    def test_results_are_cached_and_name_the_unit(self, get):
        get.return_value = padus(feature("USFS", "NF", unit="Coconino National Forest"))
        first = services.check_land_status(35.0, -111.55)
        second = services.check_land_status(35.0, -111.55)
        self.assertEqual(first, second)
        self.assertEqual(first["unit_name"], "Coconino National Forest")
        self.assertEqual(get.call_count, 1)

    def test_failures_degrade_to_unavailable_and_are_never_cached(self):
        bad_json = fake_response({})
        bad_json.json.side_effect = ValueError("not json")
        scenarios = {
            "timeout": {"side_effect": requests.Timeout()},
            "connection error": {"side_effect": requests.ConnectionError()},
            "http 500": {"return_value": fake_response({}, status=500)},
            "arcgis error payload": {"return_value": fake_response({"error": {"code": 400}})},
            "invalid json": {"return_value": bad_json},
            "missing features key": {"return_value": fake_response({})},
        }
        for name, config in scenarios.items():
            with self.subTest(name), mock.patch("scout.services.requests.get", **config) as get:
                cache.clear()
                self.assertEqual(services.check_land_status(35.0, -111.55)["status"], "unavailable")
                services.check_land_status(35.0, -111.55)
                self.assertEqual(get.call_count, 2)  # not cached, so it tried again

    @mock.patch("scout.services.requests.get")
    def test_request_uses_lon_lat_order_and_a_timeout(self, get):
        get.return_value = padus()
        services.check_land_status(35.0, -111.55)
        self.assertEqual(get.call_args.kwargs["params"]["geometry"], "-111.55000,35.00000")
        self.assertIn("timeout", get.call_args.kwargs)


class GeocodeTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch("scout.services.requests.get")
    def test_success_returns_rounded_coordinates(self, get):
        get.return_value = fake_response(NOMINATIM_HIT)
        result = services.geocode("86001")
        self.assertEqual(result["lat"], 35.196126)
        self.assertEqual(result["lon"], -111.657431)
        self.assertIn("Flagstaff", result["label"])

    @mock.patch("scout.services.requests.get")
    def test_sends_user_agent_us_filter_and_timeout(self, get):
        get.return_value = fake_response(NOMINATIM_HIT)
        services.geocode("86001")
        self.assertEqual(get.call_args.kwargs["headers"]["User-Agent"], settings.APP_USER_AGENT)
        self.assertEqual(get.call_args.kwargs["params"]["countrycodes"], "us")
        self.assertIn("timeout", get.call_args.kwargs)

    @mock.patch("scout.services.requests.get")
    def test_cached_and_cache_key_ignores_case_and_spacing(self, get):
        get.return_value = fake_response(NOMINATIM_HIT)
        services.geocode("Flagstaff, AZ")
        services.geocode("  flagstaff,   az ")
        self.assertEqual(get.call_count, 1)

    @mock.patch("scout.services.requests.get")
    def test_unknown_place_raises_location_not_found(self, get):
        get.return_value = fake_response([])
        with self.assertRaises(services.LocationNotFound):
            services.geocode("zzzzqqqq nowhereville")

    def test_upstream_failures_raise_external_service_error(self):
        bad_json = fake_response({})
        bad_json.json.side_effect = ValueError("not json")
        scenarios = {
            "timeout": {"side_effect": requests.Timeout()},
            "http 500": {"return_value": fake_response([], status=500)},
            "invalid json": {"return_value": bad_json},
        }
        for name, config in scenarios.items():
            with self.subTest(name), mock.patch("scout.services.requests.get", **config):
                with self.assertRaises(services.ExternalServiceError):
                    services.geocode("86001")


class ElevationTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch("scout.services.requests.get")
    def test_meters_are_converted_to_feet_and_cached(self, get):
        get.return_value = fake_response({"elevation": [2105.0]})
        self.assertEqual(services.get_elevation_ft(35.1983, -111.6513), 6906)
        self.assertEqual(services.get_elevation_ft(35.1983, -111.6513), 6906)
        self.assertEqual(get.call_count, 1)

    def test_failures_return_none_and_are_not_cached(self):
        scenarios = {
            "timeout": {"side_effect": requests.Timeout()},
            "http 500": {"return_value": fake_response({}, status=500)},
            "empty list": {"return_value": fake_response({"elevation": []})},
            "null value": {"return_value": fake_response({"elevation": [None]})},
            "missing key": {"return_value": fake_response({})},
        }
        for name, config in scenarios.items():
            with self.subTest(name), mock.patch("scout.services.requests.get", **config) as get:
                cache.clear()
                self.assertIsNone(services.get_elevation_ft(35.0, -111.55))
                services.get_elevation_ft(35.0, -111.55)
                self.assertEqual(get.call_count, 2)


class CoordinateParsingTests(SimpleTestCase):
    def test_parse_coordinates(self):
        cases = {
            "35.2, -111.6": (35.2, -111.6),
            "35.2 -111.6": (35.2, -111.6),
            "  -33.9,18.4 ": (-33.9, 18.4),
            "86001": None,  # a ZIP code is not a coordinate pair
            "Flagstaff, AZ": None,
            "91, 0": None,  # latitude out of range
            "35.2,-111.6,5": None,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(services.parse_coordinates(text), expected)

    def test_typed_coordinates_never_touch_the_network(self):
        with mock.patch("scout.services.requests.get") as get:
            result = services.coordinates_for("35.2, -111.6")
        self.assertEqual(result, (35.2, -111.6, "35.2000, -111.6000"))
        get.assert_not_called()

    def test_text_is_geocoded(self):
        cache.clear()
        with mock.patch("scout.services.requests.get", return_value=fake_response(NOMINATIM_HIT)):
            lat, lon, label = services.coordinates_for("86001")
        self.assertEqual((lat, lon), (35.196126, -111.657431))
        self.assertIn("Flagstaff", label)


class ScoutEndpointTests(APITestCase):
    LAND_URL = "/api/scout/land-check/"
    LOCATE_URL = "/api/scout/locate/"
    PUBLIC = {"status": "public_usfs", "unit_name": "Coconino National Forest"}

    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(
            username="scout", email="scout@example.com", password="Sup3r-Secret-Pass!"
        )
        self.client.force_authenticate(self.user)

    def test_land_check_requires_login(self):
        res = APIClient().get(self.LAND_URL, {"lat": 35.0, "lon": -111.55})
        self.assertEqual(res.status_code, 401)

    @mock.patch("scout.views.check_land_status", return_value=PUBLIC)
    def test_land_check_returns_the_status(self, check):
        res = self.client.get(self.LAND_URL, {"lat": "35.0", "lon": "-111.55"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "public_usfs")
        check.assert_called_once_with(35.0, -111.55)

    def test_land_check_validates_coordinates(self):
        bad_inputs = [{}, {"lat": "35"}, {"lat": "999", "lon": "0"}, {"lat": "abc", "lon": "0"},
                      {"lat": "nan", "lon": "0"}, {"lat": "0", "lon": "inf"}]
        for params in bad_inputs:
            with self.subTest(params=params):
                self.assertEqual(self.client.get(self.LAND_URL, params).status_code, 400)

    @mock.patch("scout.views.resolve_location")
    def test_locate_returns_the_full_preview(self, resolve):
        resolve.return_value = {
            "query": "86001", "label": "86001, Flagstaff", "latitude": 35.196126,
            "longitude": -111.657431, "elevation_ft": 6900,
            "land_status": "unverified", "land_unit_name": None,
        }
        res = self.client.get(self.LOCATE_URL, {"q": "86001"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["elevation_ft"], 6900)
        resolve.assert_called_once_with("86001")

    @mock.patch("scout.views.resolve_location", side_effect=services.LocationNotFound("x"))
    def test_locate_unknown_place_is_404(self, _resolve):
        res = self.client.get(self.LOCATE_URL, {"q": "zzzzqqqq"})
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.data["detail"], services.LOCATION_NOT_FOUND_MESSAGE)

    @mock.patch("scout.views.resolve_location", side_effect=services.ExternalServiceError("down"))
    def test_locate_upstream_outage_is_503(self, _resolve):
        self.assertEqual(self.client.get(self.LOCATE_URL, {"q": "86001"}).status_code, 503)

    def test_locate_requires_a_query_and_a_login(self):
        self.assertEqual(self.client.get(self.LOCATE_URL).status_code, 400)
        self.assertEqual(APIClient().get(self.LOCATE_URL, {"q": "86001"}).status_code, 401)

    @mock.patch("scout.views.check_land_status", return_value=PUBLIC)
    def test_scout_endpoints_are_rate_limited(self, _check):
        for _ in range(30):
            self.assertEqual(self.client.get(self.LAND_URL, {"lat": "35", "lon": "-111"}).status_code, 200)
        self.assertEqual(self.client.get(self.LAND_URL, {"lat": "35", "lon": "-111"}).status_code, 429)


class HardeningTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_unknown_public_access_is_unverified_not_open(self):
        with mock.patch("scout.services.requests.get", return_value=padus(feature("BLM", access="UK"))):
            self.assertEqual(services.check_land_status(35.0, -111.55)["status"], "unverified")

    def test_land_query_uses_the_same_rounded_point_as_the_cache_key(self):
        with mock.patch("scout.services.requests.get", return_value=padus()) as get:
            services.check_land_status(35.1234567, -111.7654321)
        self.assertEqual(get.call_args.kwargs["params"]["geometry"], "-111.76543,35.12346")

    def test_malformed_geocoder_payloads_become_service_errors(self):
        payloads = [
            {"error": "rate limited"},
            [{"lon": "-111"}],
            [{"lat": None, "lon": "-111"}],
            [{"lat": "nan", "lon": "-111"}],
            [{"lat": "95", "lon": "-111"}],
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                cache.clear()
                with mock.patch("scout.services.requests.get", return_value=fake_response(payload)):
                    with self.assertRaises(services.ExternalServiceError):
                        services.geocode("86001")

    def test_not_found_is_cached_so_repeats_skip_nominatim(self):
        with mock.patch("scout.services.requests.get", return_value=fake_response([])) as get:
            for _ in range(2):
                with self.assertRaises(services.LocationNotFound):
                    services.geocode("zzzzqqqq")
        self.assertEqual(get.call_count, 1)

    def test_geocoder_is_limited_app_wide_to_one_request_per_second(self):
        with mock.patch("scout.services.requests.get", return_value=fake_response(NOMINATIM_HIT)) as get:
            services.geocode("86001")
            with self.assertRaises(services.ExternalServiceError):
                services.geocode("90210")  # different text, so not cached; slot is taken
        self.assertEqual(get.call_count, 1)

    def test_redirects_are_not_followed(self):
        with mock.patch("scout.services.requests.get", return_value=padus()) as get:
            services.check_land_status(35.0, -111.55)
        self.assertIs(get.call_args.kwargs["allow_redirects"], False)
