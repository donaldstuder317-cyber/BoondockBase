import itertools
import json
import time
from datetime import date
from unittest import mock

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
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


def fake_response(payload, status=200, body=None):
    """A streamed reply. `body` (bytes, or a list of byte chunks) overrides the JSON payload."""
    response = mock.Mock()
    response.headers = {"Content-Type": "application/json"}
    raw = body if body is not None else json.dumps(payload).encode()
    response.iter_content.return_value = [raw] if isinstance(raw, bytes) else raw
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
        bad_json = fake_response({}, body=b"not json")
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
        bad_json = fake_response({}, body=b"not json")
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
        # The second lookup is not failed ("busy"): it waits for the slot, so the two upstream
        # requests end up at least a second apart.
        with mock.patch("scout.services.requests.get", return_value=fake_response(NOMINATIM_HIT)) as get:
            started = time.monotonic()
            services.geocode("86001")
            services.geocode("90210")  # different text, so not cached; waits for the slot
            elapsed = time.monotonic() - started
        self.assertEqual(get.call_count, 2)
        self.assertGreaterEqual(elapsed, services.NOMINATIM_MIN_INTERVAL * 0.9)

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
        bad_json = fake_response({}, body=b"not json")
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


OVERPASS_URLS = ["https://overpass-a.example/api/interpreter", "https://overpass-b.example/api/interpreter"]


def overpass_response(elements=None, remark=None, content_type="application/json", status=200, body=None):
    """A streamed Overpass reply. `body` (bytes or a list of byte chunks) overrides the JSON payload."""
    response = mock.Mock()
    response.headers = {"Content-Type": content_type}
    payload = {"version": 0.6, "elements": elements if elements is not None else []}
    if remark:
        payload["remark"] = remark
    if body is None:
        body = [json.dumps(payload).encode()]
    response.iter_content.return_value = [body] if isinstance(body, bytes) else body
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(f"{status} error")
    else:
        response.raise_for_status.return_value = None
    return response


def camp(osm_id, lat, lon, name="Camp", kind="node", **tags):
    element = {"type": kind, "id": osm_id, "tags": {"tourism": "camp_site", "name": name, **tags}}
    if kind == "node":
        element.update(lat=lat, lon=lon)
    else:
        element["center"] = {"lat": lat, "lon": lon}
    return element


@override_settings(OVERPASS_URLS=OVERPASS_URLS)
class OverpassTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def discover(self, *responses, lat=35.2, lon=-111.65):
        with mock.patch("scout.services.requests.post", side_effect=list(responses)) as post:
            result = services.discover_sites(lat, lon)
        return result, post

    def test_nodes_and_ways_become_sites(self):
        (sites, stale), _ = self.discover(
            overpass_response(
                [
                    camp(1, 35.21, -111.66, "Forest Road 300", fee="no", motor_vehicle="yes"),
                    camp(2, 35.30, -111.70, "Ridge Camp", kind="way", backcountry="yes"),
                ]
            )
        )
        self.assertFalse(stale)
        self.assertEqual([s["id"] for s in sites], ["node/1", "way/2"])
        self.assertEqual(sites[0]["name"], "Forest Road 300")
        self.assertEqual((sites[1]["latitude"], sites[1]["longitude"]), (35.3, -111.7))
        self.assertEqual((sites[0]["vehicle_access"], sites[1]["vehicle_access"]), ("yes", "unknown"))

    def test_unnamed_sites_get_a_default_name(self):
        (sites, _), _ = self.discover(overpass_response([camp(1, 35.2, -111.6, name="   ")]))
        self.assertEqual(sites[0]["name"], "Dispersed campsite")

    def test_private_and_no_access_sites_are_dropped(self):
        (sites, _), _ = self.discover(
            overpass_response(
                [
                    camp(1, 35.20, -111.60, access="private"),
                    camp(2, 35.21, -111.61, access="no"),
                    camp(3, 35.22, -111.62, access="yes"),
                    camp(4, 35.23, -111.63),
                ]
            )
        )
        self.assertEqual([s["id"] for s in sites], ["node/3", "node/4"])

    def test_nearby_duplicates_are_merged(self):
        (sites, _), _ = self.discover(
            overpass_response(
                [
                    camp(1, 35.2000, -111.6000),
                    camp(2, 35.2001, -111.6000),  # about 11 m away: the same camp mapped twice
                    camp(3, 35.2010, -111.6000),  # about 110 m away: a different camp
                ]
            )
        )
        self.assertEqual([s["id"] for s in sites], ["node/1", "node/3"])

    def test_malformed_elements_are_skipped(self):
        (sites, _), _ = self.discover(
            overpass_response(
                [
                    {"type": "node", "id": 1, "tags": {}},  # no coordinates
                    {"type": "relation", "id": 2, "lat": 35.2, "lon": -111.6},  # unsupported type
                    {"type": "node", "id": "x", "lat": 35.2, "lon": -111.6},  # id isn't a number
                    {"type": "node", "id": 3, "lat": 95, "lon": 0},  # impossible latitude
                    camp(4, 35.2, -111.6),
                ]
            )
        )
        self.assertEqual([s["id"] for s in sites], ["node/4"])

    def test_vehicle_access_values(self):
        cases = {
            "yes": "yes", "designated": "yes", "permissive": "yes", "destination": "yes",
            "no": "no", "private": "no", "": "unknown", "maybe": "unknown",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(services._vehicle_access({"motor_vehicle": value}), expected)
        self.assertEqual(services._vehicle_access({}), "unknown")

    def test_results_are_cached_per_cell(self):
        with mock.patch("scout.services.requests.post", return_value=overpass_response([camp(1, 35.2, -111.6)])) as post:
            services.discover_sites(35.2001, -111.6501)
            services.discover_sites(35.2049, -111.6451)  # a different point in the same 2-decimal cell
        self.assertEqual(post.call_count, 1)

    def test_the_query_and_request_settings(self):
        _, post = self.discover(overpass_response([]))
        query = post.call_args.kwargs["data"]["data"]
        for expected in ('["fee"="no"]', '["backcountry"="yes"]', "around:40234,35.20000,-111.65000",
                         "[out:json]", "out center"):
            self.assertIn(expected, query)
        self.assertEqual(post.call_args.args[0], OVERPASS_URLS[0])
        self.assertEqual(post.call_args.kwargs["headers"]["User-Agent"], settings.APP_USER_AGENT)
        self.assertIn("timeout", post.call_args.kwargs)
        self.assertIs(post.call_args.kwargs["allow_redirects"], False)

    def test_a_failing_endpoint_falls_through_to_the_next(self):
        bad_json = overpass_response(body=b"not json")
        no_elements = overpass_response(body=b'{"version": 0.6}')
        infinity = overpass_response(body=b'{"elements": [{"type":"node","id":1,"lat":Infinity,"lon":0}]}')
        too_big = overpass_response(body=[b"x" * 600_000, b"x" * 600_000])  # no Content-Length header
        failures = {
            "timeout": requests.Timeout(),
            "connection error": requests.ConnectionError(),
            "http 502": overpass_response(status=502),
            "html page served with HTTP 200": overpass_response(content_type="text/html; charset=utf-8"),
            "runtime-error remark": overpass_response(
                [camp(9, 35.2, -111.6)], remark='runtime error: Query timed out in "query" at line 1.'
            ),
            "invalid json": bad_json,
            "no elements key": no_elements,
            "Infinity literal": infinity,
            "body over the size cap, no Content-Length": too_big,
        }
        good = overpass_response([camp(1, 35.2, -111.6)])
        for name, failure in failures.items():
            with self.subTest(name):
                cache.clear()
                (sites, stale), post = self.discover(failure, good)
                self.assertEqual([s["id"] for s in sites], ["node/1"])
                self.assertEqual(post.call_count, 2)

    def test_when_every_endpoint_fails_it_raises_and_caches_nothing(self):
        with mock.patch("scout.services.requests.post", side_effect=requests.Timeout()) as post:
            with self.assertRaises(services.ExternalServiceError):
                services.discover_sites(35.2, -111.65)
        self.assertEqual(post.call_count, len(OVERPASS_URLS))
        cache.delete("overpass:slot")  # the 2-second gate is covered by its own test
        (sites, _), _ = self.discover(overpass_response([camp(1, 35.2, -111.6)]))
        self.assertEqual(len(sites), 1)

    def test_stale_results_are_served_when_every_endpoint_fails(self):
        self.discover(overpass_response([camp(1, 35.2, -111.6)]))
        cache.delete(services._key("discover", 35.2, -111.65, 2))  # the 12 h copy expires; the stale one lives on
        cache.delete("overpass:slot")
        with mock.patch("scout.services.requests.post", side_effect=requests.Timeout()):
            sites, stale = services.discover_sites(35.2, -111.65)
        self.assertTrue(stale)
        self.assertEqual(sites[0]["id"], "node/1")

    def test_upstream_attempts_are_limited_app_wide(self):
        with mock.patch.object(services, "OVERPASS_GATE_WAIT_S", 0), mock.patch(
            "scout.services.requests.post", return_value=overpass_response([camp(1, 35.2, -111.6)])
        ) as post:
            services.discover_sites(35.2, -111.65)
            with self.assertRaises(services.ExternalServiceError):
                services.discover_sites(40.0, -105.0)  # another cell, so not cached, and the gate is taken
        self.assertEqual(post.call_count, 1)

    def test_a_request_that_loses_the_gate_waits_for_it_instead_of_failing(self):
        taken = [False, False, True]  # busy twice, then free
        with mock.patch("scout.services.cache.add", side_effect=lambda *a, **k: taken.pop(0)), mock.patch(
            "scout.services.time.sleep"
        ) as sleep, mock.patch(
            "scout.services.requests.post", return_value=overpass_response([camp(1, 35.2, -111.6)])
        ) as post:
            sites, stale = services.discover_sites(35.2, -111.65)
        self.assertEqual((len(sites), stale, post.call_count, sleep.call_count), (1, False, 1, 2))

    def test_a_waiting_request_uses_the_cell_filled_by_the_one_holding_the_gate(self):
        key = services._key("discover", 35.2, -111.65, 2)
        filled = [{"id": "node/7"}]
        with mock.patch("scout.services.cache.add", return_value=False), mock.patch(
            "scout.services.cache.get", side_effect=[None, None, filled]
        ), mock.patch("scout.services.time.sleep"), mock.patch("scout.services.requests.post") as post:
            sites, stale = services.discover_sites(35.2, -111.65)
        self.assertEqual((sites, stale, post.call_count), (filled, False, 0))
        self.assertTrue(key)

    def test_hostile_elements_are_skipped_not_fatal(self):
        (sites, _), _ = self.discover(
            overpass_response(
                [
                    {"type": "node", "id": 1, "lat": 35.20, "lon": -111.6, "tags": "oops"},  # tags a string
                    {"type": "node", "id": 2, "lat": 35.21, "lon": -111.6, "tags": ["a"]},  # tags a list
                    {"type": "node", "id": 3, "lat": 35.22, "lon": -111.6, "tags": {"name": 5}},  # name a number
                    {"type": "node", "id": 4, "lat": 35.23, "lon": -111.6, "tags": {"name": ["x"]}},
                    {"type": "node", "id": 5, "lat": "35.24", "lon": -111.6},  # coordinates must be numbers
                    {"type": "node", "id": True, "lat": 35.25, "lon": -111.6},  # a bool is not an id
                    {"type": "node", "id": 10**16, "lat": 35.26, "lon": -111.6},  # too many digits to save
                    {"type": "node", "id": 6, "lat": 1e308, "lon": 0},  # a finite number, but not a latitude
                    "not even a dict",
                    None,
                    camp(8, 35.30, -111.7, access=["private"], motor_vehicle={"x": 1}),
                ]
            )
        )
        self.assertEqual([s["id"] for s in sites], ["node/3", "node/4", "node/8"])
        self.assertEqual([s["name"] for s in sites[:2]], ["Dispersed campsite"] * 2)
        self.assertEqual(sites[2]["vehicle_access"], "unknown")

    def test_names_are_stripped_of_control_and_bidi_characters(self):
        raw = "Ridge\u202e Camp\u200b\x00\n  Two\u2028"
        (sites, _), _ = self.discover(overpass_response([camp(1, 35.2, -111.6, name=raw)]))
        self.assertEqual(sites[0]["name"], "Ridge Camp Two")

    def test_only_ascii_numeric_ids_are_emitted(self):
        self.assertIsNone(services._parse_site({"type": "node", "id": 0, "lat": 35, "lon": -111}))
        self.assertIsNotNone(services._parse_site({"type": "node", "id": 10**15 - 1, "lat": 35, "lon": -111}))


class OverpassSettingsTests(SimpleTestCase):
    """OVERPASS_URLS is trusted config, but the server POSTs to it, so it is validated at startup."""

    def load(self, urls, debug):
        import importlib
        import os

        env = {
            "OVERPASS_URLS": urls,
            "DEBUG": "true" if debug else "false",
            "DJANGO_SECRET_KEY": "k" * 60,
            "ALLOWED_HOSTS": "example.com",
            "FRONTEND_ORIGINS": "https://example.com",
        }

        with mock.patch.dict(os.environ, env):
            from boondock_proj import settings as project_settings

            return importlib.reload(project_settings)

    def tearDown(self):
        import importlib

        from boondock_proj import settings as project_settings

        importlib.reload(project_settings)

    def test_https_urls_are_accepted(self):
        self.assertEqual(self.load("https://a.example/api/interpreter", False).OVERPASS_URLS,
                         ["https://a.example/api/interpreter"])

    def test_bad_urls_fail_fast(self):
        from django.core.exceptions import ImproperlyConfigured

        for bad in ["http://a.example/x", "file:///etc/passwd", "ftp://a.example/x", "https://",
                    "https://user:pw@a.example/x", "a.example/x"]:
            with self.subTest(bad), self.assertRaises(ImproperlyConfigured):
                self.load(bad, False)

    def test_plain_http_is_allowed_only_in_debug(self):
        self.assertEqual(self.load("http://127.0.0.1:9/x", True).OVERPASS_URLS, ["http://127.0.0.1:9/x"])


class BatchElevationTests(SimpleTestCase):
    POINTS = [(35.1983, -111.6513), (33.45, -112.07)]

    def setUp(self):
        cache.clear()
    
    @mock.patch("scout.services.requests.get")
    def test_many_points_use_one_request_and_are_cached_per_point(self, get):
        get.return_value = fake_response({"elevation": [2105.0, 335.0]})
        result = services.get_elevations_ft(self.POINTS)
        self.assertEqual(result, {self.POINTS[0]: 6906, self.POINTS[1]: 1099})
        self.assertEqual(get.call_count, 1)
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["latitude"], "35.1983,33.4500")
        self.assertEqual(params["longitude"], "-111.6513,-112.0700")
        services.get_elevations_ft(self.POINTS)
        self.assertEqual(get.call_count, 1)  # both points came from the cache

    @mock.patch("scout.services.requests.get")
    def test_one_bad_value_only_affects_its_own_point(self, get):
        get.return_value = fake_response({"elevation": [2105.0, None]})
        result = services.get_elevations_ft(self.POINTS)
        self.assertEqual(result[self.POINTS[0]], 6906)
        self.assertIsNone(result[self.POINTS[1]])
        get.return_value = fake_response({"elevation": [335.0]})
        services.get_elevations_ft(self.POINTS)  # only the missing point is requested again
        self.assertEqual(get.call_args.kwargs["params"]["latitude"], "33.4500")

    def test_failures_return_none_and_cache_nothing(self):
        scenarios = {
            "timeout": {"side_effect": requests.Timeout()},
            "http 500": {"return_value": fake_response({}, status=500)},
            "count mismatch": {"return_value": fake_response({"elevation": [1.0]})},
            "missing key": {"return_value": fake_response({})},
        }
        for name, config in scenarios.items():
            with self.subTest(name), mock.patch("scout.services.requests.get", **config):
                cache.clear()
                result = services.get_elevations_ft(self.POINTS)
                self.assertEqual(result, {self.POINTS[0]: None, self.POINTS[1]: None})

    def test_more_than_100_points_are_split_into_batches(self):
        points = [(35 + i * 0.01, -111.0) for i in range(101)]

        def respond(url, **kwargs):
            return fake_response({"elevation": [100.0] * len(kwargs["params"]["latitude"].split(","))})

        with mock.patch("scout.services.requests.get", side_effect=respond) as get:
            result = services.get_elevations_ft(points)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(set(result.values()), {328})


class SiteEnrichmentTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @staticmethod
    def site(n, lat=35.0):
        return {"id": f"node/{n}", "name": f"Site {n}", "latitude": lat, "longitude": -111.0, "vehicle_access": "yes"}

    def test_land_status_is_checked_for_every_site(self):
        sites = [self.site(1, 35.0), self.site(2, 35.1), self.site(3, 35.2)]
        statuses = {35.0: "public_usfs", 35.1: "restricted", 35.2: "unverified"}

        def fake(lat, lon):
            return {"status": statuses[round(lat, 1)], "unit_name": f"Unit {round(lat, 1)}"}

        with mock.patch("scout.services.check_land_status", side_effect=fake):
            lands = services._classify_sites(sites)
        self.assertEqual([lands[s["id"]]["status"] for s in sites], ["public_usfs", "restricted", "unverified"])
        self.assertEqual(lands["node/2"]["unit_name"], "Unit 35.1")

    def test_one_failing_lookup_does_not_break_the_others(self):
        sites = [self.site(1, 35.0), self.site(2, 35.1)]

        def fake(lat, lon):
            if round(lat, 1) == 35.0:
                raise RuntimeError("boom")
            return {"status": "restricted", "unit_name": None}

        with mock.patch("scout.services.check_land_status", side_effect=fake):
            lands = services._classify_sites(sites)
        self.assertEqual(lands["node/1"]["status"], "unavailable")
        self.assertEqual(lands["node/2"]["status"], "restricted")

    def test_a_slow_lookup_is_given_up_on_at_the_deadline(self):
        sites = [self.site(1, 35.0), self.site(2, 35.1)]

        def fake(lat, lon):
            if round(lat, 1) == 35.0:
                time.sleep(0.6)
            return {"status": "public_usfs", "unit_name": None}

        started = time.monotonic()
        with mock.patch.object(services, "LAND_DEADLINE_S", 0.1), mock.patch(
            "scout.services.check_land_status", side_effect=fake
        ):
            lands = services._classify_sites(sites)
        self.assertLess(time.monotonic() - started, 0.5)  # did not wait for the slow one
        self.assertEqual(lands["node/1"]["status"], "unavailable")
        self.assertEqual(lands["node/2"]["status"], "public_usfs")


class DiscoverTests(SimpleTestCase):
    CENTER = (35.1983, -111.6513, "Flagstaff, Coconino County, Arizona, United States")
    LAND = {"status": "public_usfs", "unit_name": "Coconino National Forest"}

    @staticmethod
    def raw_sites(count):
        return [
            {"id": f"node/{i}", "name": f"Site {i}", "latitude": 35.2 + i * 0.01,
             "longitude": -111.65, "vehicle_access": "yes"}
            for i in range(count)
        ]

    def run_discover(self, sites, stale=False):
        with (
            mock.patch("scout.services.coordinates_for", return_value=self.CENTER),
            mock.patch("scout.services.discover_sites", return_value=(sites, stale)),
            mock.patch("scout.services.get_elevations_ft", side_effect=lambda pts: {p: 7000 for p in pts}),
            mock.patch("scout.services.check_land_status", return_value=self.LAND),
        ):
            return services.discover("Flagstaff, AZ")

    def test_discover_attaches_distance_elevation_and_land_nearest_first(self):
        result = self.run_discover(self.raw_sites(40))
        self.assertEqual(len(result["sites"]), 30)  # capped
        distances = [s["distance_mi"] for s in result["sites"]]
        self.assertEqual(distances, sorted(distances))
        first = result["sites"][0]
        self.assertEqual((first["elevation_ft"], first["land_status"]), (7000, "public_usfs"))
        self.assertEqual(first["land_unit_name"], "Coconino National Forest")
        self.assertEqual(result["center"], {"latitude": 35.1983, "longitude": -111.6513})
        self.assertEqual(result["radius_miles"], 25)
        self.assertFalse(result["stale"])

    def test_the_stale_flag_is_passed_through(self):
        self.assertTrue(self.run_discover(self.raw_sites(2), stale=True)["stale"])

    def test_no_sites_is_a_normal_empty_result(self):
        result = self.run_discover([])
        self.assertEqual(result["sites"], [])


class DiscoverEndpointTests(APITestCase):
    URL = "/api/scout/discover/"
    RESULT = {"query": "x", "label": "x", "center": {"latitude": 1, "longitude": 2},
              "radius_miles": 25, "stale": False, "sites": []}

    def setUp(self):
        cache.clear()  # throttle counters live in Redis and must not leak between tests
        self.user = User.objects.create_user(
            username="scouter", email="scouter@example.com", password="Sup3r-Secret-Pass!"
        )
        self.client.force_authenticate(self.user)

    def test_requires_login(self):
        self.assertEqual(APIClient().get(self.URL, {"q": "86001"}).status_code, 401)

    def test_a_query_is_required_and_length_limited(self):
        self.assertEqual(self.client.get(self.URL).status_code, 400)
        self.assertEqual(self.client.get(self.URL, {"q": "x" * 201}).status_code, 400)

    @mock.patch("scout.views.discover", return_value=RESULT)
    def test_returns_the_discovery_result(self, discover):
        res = self.client.get(self.URL, {"q": "86001"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["radius_miles"], 25)
        discover.assert_called_once_with("86001")

    @mock.patch("scout.views.discover", side_effect=services.LocationNotFound("x"))
    def test_an_unknown_place_is_a_404_with_the_specified_message(self, _discover):
        res = self.client.get(self.URL, {"q": "zzzzqqqq"})
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.data["detail"], "No location found for 'zzzzqqqq' — try a nearby town or ZIP")

    @mock.patch("scout.views.discover", side_effect=services.ExternalServiceError("down"))
    def test_a_busy_map_service_is_a_503_with_the_specified_message(self, _discover):
        res = self.client.get(self.URL, {"q": "86001"})
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.data["detail"], "Map service busy — try again in a moment")

    @mock.patch("scout.views.discover", return_value=RESULT)
    def test_searches_are_rate_limited(self, _discover):
        for _ in range(6):
            self.assertEqual(self.client.get(self.URL, {"q": "86001"}).status_code, 200)
        self.assertEqual(self.client.get(self.URL, {"q": "86001"}).status_code, 429)


class InspectEndpointTests(APITestCase):
    URL = "/api/scout/inspect/"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="inspector", email="inspector@example.com", password="Sup3r-Secret-Pass!"
        )
        self.client.force_authenticate(self.user)

    def test_requires_login(self):
        self.assertEqual(APIClient().get(self.URL, {"lat": 35, "lon": -111}).status_code, 401)

    def test_validates_coordinates(self):
        for params in [{}, {"lat": "35"}, {"lat": "999", "lon": "0"}, {"lat": "nan", "lon": "0"}]:
            with self.subTest(params=params):
                self.assertEqual(self.client.get(self.URL, params).status_code, 400)

    @mock.patch("scout.views.inspect_point")
    def test_returns_land_status_and_elevation(self, inspect):
        inspect.return_value = {"latitude": 35.0, "longitude": -111.55, "elevation_ft": 7000,
                                "land_status": "public_usfs", "land_unit_name": "Coconino National Forest"}
        res = self.client.get(self.URL, {"lat": "35.0", "lon": "-111.55"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["land_status"], "public_usfs")
        inspect.assert_called_once_with(35.0, -111.55)


class StreamedBodyTests(SimpleTestCase):
    """Every outside call reads its body in capped chunks and rejects JSON that isn't JSON."""

    def setUp(self):
        cache.clear()

    def oversized(self):
        return fake_response({}, body=[b"x" * 600_000, b"x" * 600_000])  # no Content-Length header

    def test_every_outside_call_is_streamed_and_closed(self):
        response = fake_response({"elevation": [2105.0]})
        with mock.patch("scout.services.requests.get", return_value=response) as get:
            services.get_elevation_ft(35.1983, -111.6513)
        self.assertIs(get.call_args.kwargs["stream"], True)
        response.close.assert_called()

    def test_an_oversized_body_is_refused_by_every_caller(self):
        with mock.patch("scout.services.requests.get", return_value=self.oversized()):
            self.assertEqual(services.check_land_status(35.0, -111.55)["status"], "unavailable")
            self.assertIsNone(services.get_elevation_ft(35.0, -111.55))
            with self.assertRaises(services.ExternalServiceError):
                services.get_conditions(35.0, -111.55)
        cache.clear()
        with mock.patch("scout.services.requests.get", return_value=self.oversized()):
            with self.assertRaises(services.ExternalServiceError):
                services.geocode("86001")

    def test_infinity_and_nan_literals_are_rejected(self):
        for literal in (b'{"elevation": [Infinity]}', b'{"elevation": [NaN]}'):
            with self.subTest(literal=literal), mock.patch(
                "scout.services.requests.get", return_value=fake_response({}, body=literal)
            ):
                cache.clear()
                self.assertIsNone(services.get_elevation_ft(35.0, -111.55))

    def test_a_declared_oversize_is_refused_before_reading(self):
        response = fake_response({"elevation": [1.0]})
        response.headers = {"Content-Type": "application/json", "Content-Length": "5000000"}
        with mock.patch("scout.services.requests.get", return_value=response):
            self.assertIsNone(services.get_elevation_ft(35.0, -111.55))
        response.iter_content.assert_not_called()


@override_settings(OVERPASS_URLS=OVERPASS_URLS)
class OverpassBudgetTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_no_endpoint_is_tried_once_the_budget_is_spent(self):
        with mock.patch.object(services, "OVERPASS_TOTAL_BUDGET_S", -1), mock.patch(
            "scout.services.requests.post"
        ) as post:
            with self.assertRaises(services.ExternalServiceError):
                services.discover_sites(35.2, -111.65)
        post.assert_not_called()

    def test_a_slow_first_endpoint_stops_the_search_for_more(self):
        def slow_failure(*args, **kwargs):
            time.sleep(0.05)
            raise requests.Timeout()

        with mock.patch.object(services, "OVERPASS_TOTAL_BUDGET_S", 0.01), mock.patch(
            "scout.services.requests.post", side_effect=slow_failure
        ) as post:
            with self.assertRaises(services.ExternalServiceError):
                services.discover_sites(35.2, -111.65)
        self.assertEqual(post.call_count, 1)  # the second endpoint was skipped



def photon(name, lon, lat, country="US", **props):
    return {
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": {"name": name, "countrycode": country, **props},
    }


PHOTON_MANY = {
    "features": [
        photon("Flagstaff", -111.6518, 35.1987, state="Arizona", county="Coconino"),
        photon("Flagstaff", -111.8125, 52.7117, country="CA", state="Alberta"),  # not in the US
        photon("Flag Pond", -86.8, 33.5, state="Maryland"),
        photon("Flagstaff", -111.6518, 35.1987, state="Arizona", county="Coconino"),  # duplicate
        photon("Bad latitude", 10, 999, state="Nowhere"),
        {"geometry": {"type": "Point", "coordinates": [1, 2]}, "properties": {"countrycode": "US"}},  # no name
    ]
}


class SuggestPlacesTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_short_text_needs_no_network(self):
        with mock.patch("scout.services.requests.get") as get:
            self.assertEqual(services.suggest_places("fl"), [])
        get.assert_not_called()

    def test_typed_coordinates_are_echoed_without_network(self):
        with mock.patch("scout.services.requests.get") as get:
            result = services.suggest_places("35.2, -111.6")
        get.assert_not_called()
        self.assertEqual(result, [{"label": "35.2000, -111.6000", "latitude": 35.2, "longitude": -111.6}])

    @mock.patch("scout.services.requests.get")
    def test_returns_clean_deduplicated_matches_and_asks_for_five(self, get):
        get.return_value = fake_response(PHOTON_MANY)
        result = services.suggest_places("Flag")
        self.assertEqual(
            result,
            [
                {"label": "Flagstaff, Coconino, Arizona", "latitude": 35.1987, "longitude": -111.6518},
                {"label": "Flag Pond, Maryland", "latitude": 33.5, "longitude": -86.8},
            ],
        )
        self.assertEqual(get.call_args.args[0], services.PHOTON_URL)
        self.assertEqual(get.call_args.kwargs["headers"]["User-Agent"], settings.APP_USER_AGENT)
        self.assertIn("timeout", get.call_args.kwargs)

    @mock.patch("scout.services.requests.get")
    def test_at_most_five_matches(self, get):
        get.return_value = fake_response({"features": [photon(f"Flag {n}", -100 - n, 35, state="Texas") for n in range(9)]})
        self.assertEqual(len(services.suggest_places("Flag")), services.SUGGEST_LIMIT)

    @mock.patch("scout.services.requests.get")
    def test_results_are_cached_ignoring_case_and_spacing(self, get):
        get.return_value = fake_response(PHOTON_MANY)
        services.suggest_places("Flag")
        services.suggest_places("  flag ")
        self.assertEqual(get.call_count, 1)

    @mock.patch("scout.services.requests.get", side_effect=requests.ConnectionError("down"))
    def test_an_upstream_failure_is_an_external_service_error(self, _get):
        with self.assertRaises(services.ExternalServiceError):
            services.suggest_places("Flagstaff")

    @mock.patch("scout.services.time.sleep")
    @mock.patch("scout.services.requests.get")
    def test_a_taken_nominatim_slot_is_waited_for_not_failed(self, get, _sleep):
        get.return_value = fake_response(NOMINATIM_HIT)
        taken = [False, False, True]  # busy twice, then free
        with mock.patch("scout.services.cache.add", side_effect=taken):
            result = services.geocode("86001")
        self.assertEqual(result["lat"], 35.196126)

    @mock.patch("scout.services.time.sleep")
    def test_the_nominatim_slot_gives_up_after_the_wait(self, _sleep):
        ticks = itertools.count(0, 2)  # each clock reading jumps 2 s, so the 3 s wait runs out quickly
        with mock.patch("scout.services.cache.add", return_value=False), mock.patch(
            "scout.services.time.monotonic", side_effect=lambda: next(ticks)
        ):
            with self.assertRaises(services.ExternalServiceError):
                services.geocode("86001")


class SuggestEndpointTests(APITestCase):
    URL = "/api/scout/suggest/"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="suggester", email="suggest@example.com", password="Sup3r-Secret-Pass!"
        )
        self.client.force_authenticate(self.user)

    def test_requires_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.URL, {"q": "Flag"}).status_code, 401)

    def test_missing_or_oversized_query_is_a_400(self):
        self.assertEqual(self.client.get(self.URL).status_code, 400)
        self.assertEqual(self.client.get(self.URL, {"q": "x" * 201}).status_code, 400)

    @mock.patch("scout.services.requests.get")
    def test_returns_a_results_list(self, get):
        get.return_value = fake_response(PHOTON_MANY)
        res = self.client.get(self.URL, {"q": "Flag"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["results"]), 2)
        self.assertEqual(set(res.data["results"][0]), {"label", "latitude", "longitude"})

    @mock.patch("scout.services.requests.get", side_effect=requests.ConnectionError("down"))
    def test_an_outage_is_a_503_with_a_helpful_message(self, _get):
        res = self.client.get(self.URL, {"q": "Flagstaff"})
        self.assertEqual(res.status_code, 503)
        self.assertIn("press Enter", res.data["detail"])

    @mock.patch("scout.services.suggest_places", return_value=[])
    def test_is_throttled_per_user(self, _suggest):
        for _ in range(90):
            self.assertEqual(self.client.get(self.URL, {"q": "Flag"}).status_code, 200)
        self.assertEqual(self.client.get(self.URL, {"q": "Flag"}).status_code, 429)
