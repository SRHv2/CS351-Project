from importlib.util import find_spec
import unittest
from unittest.mock import patch

from src.config import REGISTRY, ROOT


@unittest.skipUnless(
    all(find_spec(name) for name in ("streamlit", "fastapi", "httpx", "plotly", "pandas"))
    and (REGISTRY / "active.json").exists(),
    "Requires the web dependencies and an accepted release",
)
class DashboardChecks(unittest.TestCase):
    def test_four_views_and_scheduler_through_asgi(self):
        import requests
        from fastapi.testclient import TestClient
        from streamlit.testing.v1 import AppTest
        from api.main import create_app

        with TestClient(create_app()) as client:
            calls = []

            def transport(method, url, **kwargs):
                kwargs.pop("timeout")
                result = client.request(method, url, **kwargs)
                calls.append((method, result.request.url.path, result.status_code))
                response = requests.Response()
                response.status_code = result.status_code
                response._content = result.content
                response.url = url
                return response

            with (
                patch("requests.get", side_effect=lambda url, **kw: transport("GET", url, **kw)),
                patch("requests.post", side_effect=lambda url, **kw: transport("POST", url, **kw)),
            ):
                app = AppTest.from_file(ROOT / "dashboard/app.py", default_timeout=20).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.title[0].value, "Grid overview")
                self.assertTrue(app.get("plotly_chart"))
                app.sidebar.radio[0].set_value("Energy scheduler").run()
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertIn(("POST", "/recommend/schedule", 200), calls)
                self.assertTrue(app.get("plotly_chart"))
                output = " ".join(widget.value for widget in app.markdown)
                self.assertIn("Recommended start", output)
                self.assertIn("Finish", output)
                self.assertIn("Earliest feasible run", output)
                self.assertEqual(app.subheader[0].value, "Alternative windows")
                self.assertTrue(app.dataframe)

                app.number_input[0].set_value(3)
                app.number_input[1].set_value(2)
                app.button[0].click().run()
                self.assertIn(":30:00", " ".join(widget.value for widget in app.markdown))
                app.slider[0].set_value((0, 1))
                app.button[0].click().run()
                self.assertIn(("POST", "/recommend/schedule", 422), calls)
                self.assertTrue(app.error)
                self.assertTrue(app.get("plotly_chart"))

                app.sidebar.radio[0].set_value("ML laboratory").run()
                self.assertEqual(app.title[0].value, "Machine learning laboratory")
                for item in ("24-hour forecasts", "PCA and clusters", "Association rules", "Scheduling backtest"):
                    next(widget for widget in app.selectbox if widget.label == "Analysis").set_value(item).run()
                    self.assertFalse(app.exception)
                app.sidebar.radio[0].set_value("MLOps monitoring").run()
                self.assertEqual(app.title[0].value, "MLOps monitoring")
                self.assertTrue(app.dataframe)
                self.assertFalse(app.exception)
