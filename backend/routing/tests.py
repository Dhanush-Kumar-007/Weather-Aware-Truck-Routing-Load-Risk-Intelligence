from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from routing.services.checkpoints import generate_checkpoints
from routing.services.geocoding import GeoLocation
from routing.services.recommendation import (
    compute_route_metrics,
    rank_and_recommend_routes,
)
from routing.services.risk_engine import (
    HIGH,
    LOW,
    MODERATE,
    NO_TRAVEL,
    SEVERE,
    assess_checkpoint_risk,
    calculate_rain_risk,
    calculate_snow_risk,
    calculate_wind_risk,
)
from routing.services.routing import RouteOption
from routing.services.weather import (
    WeatherObservation,
    _convert_precip_to_inches,
    _convert_wind_to_mph,
    fetch_weather_for_coordinates,
)


class RiskEngineTests(TestCase):
    def test_wind_thresholds(self):
        self.assertEqual(calculate_wind_risk(0.0), LOW)
        self.assertEqual(calculate_wind_risk(24.9), LOW)
        self.assertEqual(calculate_wind_risk(25.0), MODERATE)
        self.assertEqual(calculate_wind_risk(34.9), MODERATE)
        self.assertEqual(calculate_wind_risk(35.0), HIGH)
        self.assertEqual(calculate_wind_risk(44.9), HIGH)
        self.assertEqual(calculate_wind_risk(45.0), SEVERE)
        self.assertEqual(calculate_wind_risk(54.9), SEVERE)
        self.assertEqual(calculate_wind_risk(55.0), NO_TRAVEL)
        self.assertEqual(calculate_wind_risk(70.0), NO_TRAVEL)

    def test_rain_thresholds(self):
        self.assertEqual(calculate_rain_risk(0.09), LOW)
        self.assertEqual(calculate_rain_risk(0.10), MODERATE)
        self.assertEqual(calculate_rain_risk(0.24), MODERATE)
        self.assertEqual(calculate_rain_risk(0.25), HIGH)
        self.assertEqual(calculate_rain_risk(0.49), HIGH)
        self.assertEqual(calculate_rain_risk(0.50), SEVERE)
        self.assertEqual(calculate_rain_risk(1.00), SEVERE)
        self.assertEqual(calculate_rain_risk(1.01), NO_TRAVEL)

    def test_snow_thresholds(self):
        self.assertEqual(calculate_snow_risk(0.49), LOW)
        self.assertEqual(calculate_snow_risk(0.50), MODERATE)
        self.assertEqual(calculate_snow_risk(0.99), MODERATE)
        self.assertEqual(calculate_snow_risk(1.00), HIGH)
        self.assertEqual(calculate_snow_risk(1.99), HIGH)
        self.assertEqual(calculate_snow_risk(2.00), SEVERE)
        self.assertEqual(calculate_snow_risk(3.00), SEVERE)
        self.assertEqual(calculate_snow_risk(3.01), NO_TRAVEL)

    def test_truck_load_rules(self):
        # Rule 1: Wind >= 55 mph -> NO TRAVEL for any load
        res1 = assess_checkpoint_risk(55.0, 0.0, 0.0, 10000.0)
        self.assertEqual(res1.final_risk, NO_TRAVEL)

        # Rule 2: Wind 45-54 mph AND load > 30,000 lb -> NO TRAVEL
        res2_heavy = assess_checkpoint_risk(48.0, 0.0, 0.0, 35000.0)
        self.assertEqual(res2_heavy.final_risk, NO_TRAVEL)
        res2_light = assess_checkpoint_risk(48.0, 0.0, 0.0, 30000.0)
        self.assertEqual(res2_light.final_risk, SEVERE)

        # Rule 3: Wind 35-44 mph AND load > 40,000 lb -> SEVERE
        res3_heavy = assess_checkpoint_risk(38.0, 0.0, 0.0, 45000.0)
        self.assertEqual(res3_heavy.final_risk, SEVERE)
        res3_light = assess_checkpoint_risk(38.0, 0.0, 0.0, 40000.0)
        self.assertEqual(res3_light.final_risk, HIGH)

    def test_worst_risk_combines_weather_and_load(self):
        # Severe rain overrides moderate wind
        res = assess_checkpoint_risk(26.0, 0.75, 0.0, 20000.0)
        self.assertEqual(res.weather_risk, SEVERE)
        self.assertEqual(res.final_risk, SEVERE)


class CheckpointGenerationTests(TestCase):
    def test_checkpoints_intervals_and_arrival_times(self):
        # Roughly ~69 miles per degree of latitude
        coords = [(40.0, -89.0), (41.0, -89.0)]
        dep = datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc)
        total_dist = 69.0
        total_dur = 3600.0  # 1 hour

        for interval in (10, 25, 50):
            cps = generate_checkpoints(coords, total_dist, total_dur, dep, interval)
            self.assertEqual(cps[0].cumulative_distance_miles, 0.0)
            self.assertEqual(cps[0].estimated_arrival, dep)
            self.assertTrue(cps[-1].is_destination)
            self.assertEqual(cps[-1].cumulative_distance_miles, total_dist)
            self.assertEqual(
                cps[-1].estimated_arrival, dep + timedelta(seconds=total_dur)
            )
            # Check intermediate interval spacing
            if len(cps) > 2:
                self.assertEqual(cps[1].cumulative_distance_miles, float(interval))


class RecommendationEngineTests(TestCase):
    def _make_route(self, route_id, name, duration, cp_risks_and_miles):
        cps = []
        for idx, (dist, risk, score) in enumerate(cp_risks_and_miles):
            cps.append(
                {
                    "index": idx,
                    "distance_miles": dist,
                    "load_adjusted_risk": risk,
                    "risk_score": score,
                }
            )
        r = {
            "route_id": route_id,
            "name": name,
            "distance_miles": cp_risks_and_miles[-1][0],
            "duration_seconds": duration,
            "checkpoints": cps,
        }
        r["metrics"] = compute_route_metrics(r)
        return r

    def test_lexicographic_priority(self):
        # Route 1: 0 severe, 25 high
        r1 = self._make_route("r1", "Route 1", 7200, [(0, LOW, 1.0), (25, HIGH, 3.0), (50, LOW, 1.0)])
        # Route 2: 25 severe, 0 high (even though faster, loses on severe miles)
        r2 = self._make_route("r2", "Route 2", 3600, [(0, LOW, 1.0), (25, SEVERE, 4.0), (50, LOW, 1.0)])
        # Route 3: NO TRAVEL
        r3 = self._make_route("r3", "Route 3", 3000, [(0, LOW, 1.0), (25, NO_TRAVEL, 5.0), (50, LOW, 1.0)])

        ranked, summary = rank_and_recommend_routes([r2, r3, r1])
        self.assertEqual(ranked[0]["route_id"], "r1")
        self.assertEqual(ranked[0]["recommendation_status"], "RECOMMENDED")
        self.assertEqual(ranked[2]["recommendation_status"], "UNSAFE / NO TRAVEL")
        self.assertEqual(summary["recommended_route_id"], "r1")
        self.assertFalse(summary["all_routes_unsafe"])

    def test_all_no_travel_routes(self):
        r1 = self._make_route("r1", "Route 1", 3600, [(0, NO_TRAVEL, 5.0), (50, LOW, 1.0)])
        r2 = self._make_route("r2", "Route 2", 3600, [(0, NO_TRAVEL, 5.0), (50, NO_TRAVEL, 5.0)])
        ranked, summary = rank_and_recommend_routes([r2, r1])
        self.assertTrue(summary["all_routes_unsafe"])
        self.assertIsNone(summary["recommended_route_id"])
        self.assertEqual(ranked[0]["recommendation_status"], "UNSAFE / NO TRAVEL")

    def test_lexicographic_tie_breakers(self):
        # Tie on severe (0) and high (0), r_low_avg wins on average risk score
        r_high_avg = self._make_route("r1", "Route 1", 3600, [(0, LOW, 1.0), (50, MODERATE, 2.0)])
        r_low_avg = self._make_route("r2", "Route 2", 5400, [(0, LOW, 1.0), (50, LOW, 1.0)])
        ranked, _ = rank_and_recommend_routes([r_high_avg, r_low_avg])
        self.assertEqual(ranked[0]["route_id"], "r2")

        # Tie on all risk metrics -> shortest travel time wins
        r_slow = self._make_route("r3", "Route 3", 7200, [(0, LOW, 1.0), (50, LOW, 1.0)])
        r_fast = self._make_route("r4", "Route 4", 3600, [(0, LOW, 1.0), (50, LOW, 1.0)])
        ranked2, _ = rank_and_recommend_routes([r_slow, r_fast])
        self.assertEqual(ranked2[0]["route_id"], "r4")


class WeatherConversionAndMissingDataTests(TestCase):
    def test_unit_conversions(self):
        self.assertAlmostEqual(_convert_wind_to_mph(100.0, "km/h"), 62.1371, places=3)
        self.assertAlmostEqual(_convert_wind_to_mph(10.0, "m/s"), 22.3694, places=3)
        self.assertAlmostEqual(_convert_precip_to_inches(2.54, "cm"), 1.0, places=3)
        self.assertAlmostEqual(_convert_precip_to_inches(25.4, "mm"), 1.0, places=3)

    @patch("routing.services.weather.requests.get")
    def test_missing_weather_data_handled_gracefully(self, mock_get):
        mock_get.side_effect = Exception("Network timeout") if False else None
        import requests
        mock_get.side_effect = requests.RequestException("Simulated API outage")
        dep = datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc)
        obs, meta = fetch_weather_for_coordinates([(41.8781, -87.6298, dep)], dep)
        self.assertEqual(len(obs), 1)
        self.assertFalse(obs[0].data_available)
        self.assertIsNone(obs[0].wind_mph)
        self.assertIsNotNone(meta["warning"])


class AnalyzeRoutesAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("routing.views._probe_url", return_value=True)
    def test_health_endpoint(self, mock_probe):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["routing_status"], "available")
        self.assertEqual(body["weather_status"], "available")

    @patch("routing.views._probe_url", side_effect=[True, False])
    def test_health_endpoint_degraded_when_weather_down(self, mock_probe):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "degraded")
        self.assertEqual(body["routing_status"], "available")
        self.assertEqual(body["weather_status"], "unavailable")

    def test_validation_rejects_same_origin_and_dest(self):
        resp = self.client.post(
            "/api/routes/analyze/",
            {
                "origin": "Chicago, IL",
                "destination": "Chicago, IL",
                "departure_date": "2026-12-18",
                "departure_time": "09:00",
                "load_weight_lb": 35000,
                "sampling_interval_miles": 25,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 400)

    @patch("routing.views.fetch_weather_for_coordinates")
    @patch("routing.views.fetch_alternative_routes")
    @patch("routing.views.geocode_location")
    def test_analyze_routes_success(self, mock_geo, mock_routes, mock_weather):
        mock_geo.side_effect = [
            GeoLocation("Chicago, IL", "Chicago, Illinois, USA", 41.8781, -87.6298),
            GeoLocation("Indianapolis, IN", "Indianapolis, Indiana, USA", 39.7684, -86.1581),
        ]
        mock_routes.return_value = (
            [
                RouteOption(
                    route_id="route-1",
                    name="Route 1 via I-65 S",
                    distance_miles=180.0,
                    duration_seconds=10800.0,
                    coordinates=[(41.8781, -87.6298), (39.7684, -86.1581)],
                    provider="OSRM",
                )
            ],
            "The routing provider returned 1 genuine alternative route(s).",
        )

        def fake_weather(pairs, dep):
            obs = [
                WeatherObservation(
                    wind_mph=15.0,
                    rain_in_per_hr=0.0,
                    snow_in_per_hr=0.0,
                    forecast_timestamp="2026-12-18T10:00Z",
                    data_available=True,
                    hourly_series=[
                        {
                            "offset_hours": 0,
                            "timestamp": "2026-12-18T09:00Z",
                            "wind_mph": 15.0,
                            "rain_in_per_hr": 0.0,
                            "snow_in_per_hr": 0.0,
                        }
                    ],
                )
                for _ in pairs
            ]
            return obs, {"provider": "Open-Meteo", "max_forecast_hours": 48, "warning": None}

        mock_weather.side_effect = fake_weather

        resp = self.client.post(
            "/api/routes/analyze/",
            {
                "origin": "Chicago, IL",
                "destination": "Indianapolis, IN",
                "departure_date": "2026-12-18",
                "departure_time": "09:00",
                "load_weight_lb": 35000,
                "sampling_interval_miles": 50,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(len(body["routes"]), 1)
        self.assertEqual(body["recommendation"]["recommended_route_id"], "route-1")
        self.assertEqual(body["routes"][0]["checkpoints"][-1]["distance_miles"], 180.0)
