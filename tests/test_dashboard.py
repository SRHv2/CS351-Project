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
                def alltext(a):
                    parts = []
                    for kind in ("markdown", "success", "info", "warning", "error"):
                        parts += [str(getattr(w, "value", "")) for w in getattr(a, kind, [])]
                    return " ".join(parts)

                app = AppTest.from_file(ROOT / "dashboard/app.py", default_timeout=20).run()
                self.assertFalse(app.exception)
                # The scheduler is the default landing page.
                self.assertEqual(app.title[0].value, "⚡ Schedule a job")
                self.assertTrue(app.get("plotly_chart"))
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertIn(("POST", "/recommend/schedule", 200), calls)
                self.assertTrue(app.get("plotly_chart"))
                self.assertIn("Best time to start", alltext(app))
                self.assertIn("Runs from", alltext(app))
                self.assertTrue(app.dataframe)

                app.number_input[0].set_value(3)
                app.number_input[1].set_value(2)
                app.button[0].click().run()
                self.assertIn(":30", alltext(app))
                app.slider[0].set_value((0, 1))
                app.button[0].click().run()
                self.assertIn(("POST", "/recommend/schedule", 422), calls)
                self.assertTrue(app.error)
                self.assertTrue(app.get("plotly_chart"))

                app.sidebar.radio[0].set_value("📊 Live grid").run()
                self.assertEqual(app.title[0].value, "📊 Live grid")
                self.assertTrue(app.get("plotly_chart"))
                self.assertFalse(app.exception)

                app.sidebar.radio[0].set_value("🔬 Model insights").run()
                self.assertEqual(app.title[0].value, "🔬 Model insights")
                label = "What would you like to look at?"
                for item in ("24-hour forecasts", "PCA and clusters", "Association rules", "Scheduling backtest"):
                    next(widget for widget in app.selectbox if widget.label == label).set_value(item).run()
                    self.assertFalse(app.exception)
                app.sidebar.radio[0].set_value("🩺 System health").run()
                self.assertEqual(app.title[0].value, "🩺 System health")
                self.assertTrue(app.dataframe)
                self.assertFalse(app.exception)
