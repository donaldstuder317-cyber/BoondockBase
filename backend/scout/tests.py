from datetime import date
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

def day(gust=10, low=40, date="2026-12-15"):
        return {"date": date, "gust_mph": gust, "low_f": low}


def forecast_payload(gusts=None, lows=None):
        gusts = gusts or [10, 12, 14, 9, 8, 11, 13]
        lows = lows or [40, 41, 42, 43, 44, 45, 46]
        return {
        "current": {"temperature_2m": 52.4, "wind_speed_10m": 7.6, "wind_gusts_10m": 11.2},
        "daily": {
            "time": [f"2026-12-{15 + i}" for i in range(7)],
            "weather_code": [0, 3, 61, 71, 95, 2, 45],
            "temperature_2m_max": [60.4, 61, 62, 63, 64, 65, 66],
            "temperature_2m_min": lows,
            "wind_gusts_10m_max": gusts,
            "wind_speed_10m_max": [g * 0.6 for g in gusts],
            "precipitation_sum": [0.0, 0.0, 0.4, 0.0, 0.0, 0.0, 0.0],
        },
    }


class ConditionsServiceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_current_and_daily_values_are_parsed_and_rounded(self):
        with mock.patch("scout.services.requests.get", return_value=fake_response(forecast_payload())):
            result = services.get_conditions(35.1983, -111.6513)
        self.assertEqual(result["current"], {"temp_f": 52, "wind_mph": 8, "gust_mph": 11})
        self.assertEqual(len(result["daily"]), 7)
        self.assertEqual(
            result["daily"][0],
            {
                "date": "2026-12-15", "weather_code": 0, "high_f": 60, "low_f": 40,
                "wind_mph": 6, "gust_mph": 10, "precip_in": 0.0,
                "high_wind": False, "freezing": False,
            },
        )

    @mock.patch("scout.services.requests.get")
    def test_request_uses_us_units_and_the_rounded_point(self, get):
        get.return_value = fake_response(forecast_payload())
        services.get_conditions(35.1983, -111.6513)
        params = get.call_args.kwargs["params"]
        self.assertEqual((params["latitude"], params["longitude"]), ("35.20", "-111.65"))
        self.assertEqual(params["temperature_unit"], "fahrenheit")
        self.assertEqual(params["wind_speed_unit"], "mph")
        self.assertEqual(params["precipitation_unit"], "inch")
        self.assertEqual(params["forecast_days"], 7)
        self.assertIn("timeout", get.call_args.kwargs)

    @mock.patch("scout.services.requests.get")
    def test_points_either_side_of_zero_share_one_cache_entry(self, get):
        get.return_value = fake_response(forecast_payload())
        services.get_conditions(-0.004, -0.004)
        services.get_conditions(0.004, 0.004)
        self.assertEqual(get.call_count, 1)

    @mock.patch("scout.services.requests.get")
    def test_nearby_points_share_one_cache_entry(self, get):
        get.return_value = fake_response(forecast_payload())
        services.get_conditions(35.001, -111.001)
        services.get_conditions(35.004, -111.004)
        self.assertEqual(get.call_count, 1)

    def test_failures_raise_and_are_never_cached(self):
        bad_json = fake_response({})
        bad_json.json.side_effect = ValueError("not json")
        null_low = forecast_payload()
        null_low["daily"]["temperature_2m_min"][2] = None
        no_days = forecast_payload()
        no_days["daily"]["time"] = []
        scenarios = {
            "timeout": {"side_effect": requests.Timeout()},
            "http 500": {"return_value": fake_response({}, status=500)},
            "invalid json": {"return_value": bad_json},
            "missing daily block": {"return_value": fake_response({"current": {}})},
            "null temperature": {"return_value": fake_response(null_low)},
            "no forecast days": {"return_value": fake_response(no_days)},
        }
        for name, config in scenarios.items():
            with self.subTest(name), mock.patch("scout.services.requests.get", **config) as get:
                cache.clear()
                for _ in range(2):
                    with self.assertRaises(services.ExternalServiceError):
                        services.get_conditions(35.0, -111.55)
                self.assertEqual(get.call_count, 2)  # never cached, so it tried again


class AdvisoryTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_thresholds_are_inclusive_at_exactly_30_mph_and_32_degrees(self):
        cases = [
            ([day(gust=29, low=33)], False, []),
            ([day(gust=30, low=33)], True, ["high_wind"]),
            ([day(gust=29, low=32)], True, ["freezing"]),
            ([day(gust=45, low=20)], True, ["high_wind", "freezing"]),
        ]
        for days, active, reasons in cases:
            with self.subTest(days=days):
                advisory = services.compute_advisory(days)
                self.assertEqual(advisory["active"], active)
                self.assertEqual(advisory["reasons"], reasons)

    def test_the_worst_day_is_reported_for_each_hazard(self):
        advisory = services.compute_advisory(
            [
                day(gust=31, low=40, date="2026-12-15"),
                day(gust=38, low=30, date="2026-12-16"),
                day(gust=32, low=25, date="2026-12-17"),
            ]
        )
        self.assertEqual((advisory["peak_gust_mph"], advisory["peak_gust_date"]), (38, "2026-12-16"))
        self.assertEqual((advisory["lowest_low_f"], advisory["lowest_low_date"]), (25, "2026-12-17"))

    def test_a_mild_week_reports_no_advisory_details(self):
        advisory = services.compute_advisory([day(), day()])
        self.assertEqual(
            advisory,
            {"active": False, "reasons": [], "peak_gust_mph": None, "peak_gust_date": None,
             "lowest_low_f": None, "lowest_low_date": None},
        )

    def test_parsed_days_are_flagged_with_the_same_thresholds(self):
        payload = forecast_payload(gusts=[10, 30, 29, 10, 10, 10, 10], lows=[32, 33, 40, 40, 40, 40, 40])
        with mock.patch("scout.services.requests.get", return_value=fake_response(payload)):
            result = services.get_conditions(35.0, -111.55)
        daily = result["daily"]
        self.assertTrue(daily[1]["high_wind"])
        self.assertFalse(daily[2]["high_wind"])
        self.assertTrue(daily[0]["freezing"])
        self.assertFalse(daily[1]["freezing"])
        self.assertTrue(result["advisory"]["active"])


class ConditionsEndpointTests(APITestCase):
    URL = "/api/scout/conditions/"
    CONDITIONS = {"current": {"temp_f": 50, "wind_mph": 5, "gust_mph": 9}, "daily": [],
                  "advisory": {"active": False, "reasons": []}}

    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(
            username="weather", email="weather@example.com", password="Sup3r-Secret-Pass!"
        )
        self.client.force_authenticate(self.user)

    def test_requires_login(self):
        self.assertEqual(APIClient().get(self.URL, {"lat": 35, "lon": -111}).status_code, 401)

    @mock.patch("scout.views.get_conditions", return_value=CONDITIONS)
    def test_returns_conditions(self, get):
        res = self.client.get(self.URL, {"lat": "35.2", "lon": "-111.65"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["current"]["temp_f"], 50)
        get.assert_called_once_with(35.2, -111.65)

    def test_validates_coordinates(self):
        for params in [{}, {"lat": "35"}, {"lat": "999", "lon": "0"}, {"lat": "nan", "lon": "0"}]:
            with self.subTest(params=params):
                self.assertEqual(self.client.get(self.URL, params).status_code, 400)

    @mock.patch("scout.views.get_conditions", side_effect=services.ExternalServiceError("down"))
    def test_weather_outage_is_a_503_with_the_specified_message(self, _get):
        res = self.client.get(self.URL, {"lat": "35", "lon": "-111"})
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.data["detail"], "Weather temporarily unavailable — refresh to retry")

    @mock.patch("scout.views.get_conditions", return_value=CONDITIONS)
    def test_conditions_are_rate_limited(self, _get):
        for _ in range(60):
            self.assertEqual(self.client.get(self.URL, {"lat": "35", "lon": "-111"}).status_code, 200)
        self.assertEqual(self.client.get(self.URL, {"lat": "35", "lon": "-111"}).status_code, 429)

