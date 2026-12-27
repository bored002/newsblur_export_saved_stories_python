import datetime
import json
import re
import unittest
from pathlib import Path

import pandas

from src.parse import Content_Parser


TEMPLATE_PATH = Path(__file__).parents[1] / "templates" / "dashboard.html"


class DashboardRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = TEMPLATE_PATH.read_text(encoding="utf-8")

    def render(self, feeds):
        return Content_Parser.render_dashboard_html(
            self.template,
            delta_stories=3,
            total_stories=42,
            duplicate_stories=2,
            origin_distribution_df=feeds,
            saved_stories_df=pandas.DataFrame([
                {"origin": "Example feed", "tags": ["python", "ai"]},
                {"origin": "Example feed", "tags": ["python"]},
                {"origin": "Another feed", "tags": ["python", "news"]},
            ]),
            updated_at=datetime.datetime(2025, 1, 2, 3, 4, tzinfo=datetime.timezone.utc),
        )

    def get_embedded_data(self, rendered):
        match = re.search(
            r'<script type="application/json" id="dashboard-data">(.*?)</script>',
            rendered,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        return json.loads(match.group(1))

    def test_renders_only_aggregate_data_and_safely_encodes_feed_names(self):
        feed_name = "</script><script>alert('not markup')</script>"
        rendered = self.render(pandas.Series([8, 4], index=[feed_name, "Example feed"]))

        self.assertIn("<title>Saved stories | NewsBlur Insights</title>", rendered)
        self.assertIn("\\u003c/script\\u003e", rendered)
        self.assertNotIn(feed_name, rendered)
        self.assertNotIn("story_title", rendered)
        self.assertNotIn("story_permalink", rendered)

        data = self.get_embedded_data(rendered)
        self.assertEqual(
            set(data),
            {"delta", "total", "duplicates", "updated", "feeds", "graphs"},
        )
        self.assertEqual(data["feeds"][0], {"origin": feed_name, "count": 8})
        self.assertEqual(data["feeds"][1], {"origin": "Example feed", "count": 4})
        self.assertEqual((data["delta"], data["total"], data["duplicates"]), (3, 42, 2))
        self.assertEqual(
            data["graphs"]["sankey"]["links"],
            [
                {"source": "origin:Example feed", "target": "tag:python", "value": 2},
                {"source": "origin:Another feed", "target": "tag:news", "value": 1},
                {"source": "origin:Another feed", "target": "tag:python", "value": 1},
                {"source": "origin:Example feed", "target": "tag:ai", "value": 1},
            ],
        )
        self.assertEqual(
            data["graphs"]["network"]["edges"],
            [{"source": "Example feed", "target": "Another feed", "weight": 1}],
        )

    def test_renders_without_feed_data(self):
        rendered = Content_Parser.render_dashboard_html(
            self.template,
            delta_stories=0,
            total_stories=0,
            duplicate_stories=0,
        )

        self.assertEqual(self.get_embedded_data(rendered)["feeds"], [])
        self.assertEqual(
            self.get_embedded_data(rendered)["graphs"],
            {"sankey": {"nodes": [], "links": []}, "network": {"nodes": [], "edges": []}},
        )
        self.assertNotIn("__DASHBOARD_DATA__", rendered)
        self.assertNotIn("__UPDATED_AT__", rendered)

    def test_rejects_negative_feed_counts(self):
        with self.assertRaisesRegex(ValueError, "must not be negative"):
            self.render(pandas.Series([-1], index=["Example feed"]))

    def test_template_has_readable_graph_layout(self):
        self.assertIn(".graph-svg { display: block; width: 100%; min-width: 760px;", self.template)
        self.assertIn("const width = 960;", self.template)
        self.assertIn("const height = 520;", self.template)
        self.assertIn('id="delta-icon"', self.template)
        self.assertIn('direction === "positive" ? "↗"', self.template)
        self.assertIn('direction === "negative" ? "↘"', self.template)
        self.assertIn(': "→"', self.template)
        self.assertIn('textContent = "Origins"', self.template)
        self.assertIn('textContent = "Tags"', self.template)
        self.assertIn("function truncateLabel(value, maxLength)", self.template)


if __name__ == "__main__":
    unittest.main()
