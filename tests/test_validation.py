import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_year_rollover import MEETING, DecemberDate, response

import generate_ics as scraper

HOME = """<div class="minutes"><h4><a href="Full_Council_24620.aspx">Full Council</a></h4>
<p>13 Jan 27 - 19:00 to 21:00</p><p>Ordinary Council Meeting at St Marks Church Hall, Sticker</p></div>"""


def event(day=13, month=1, year=2027):
    return scraper.make_ics_event(
        datetime(year, month, day, 19),
        datetime(year, month, day, 21),
        "St Mewan Parish - Ordinary Council Meeting at St Marks Church Hall, Sticker",
    )


@patch.object(scraper, "date", DecemberDate)
class CalendarValidationTests(unittest.TestCase):
    def test_homepage_advertised_event_must_be_in_scraped_feed(self):
        scraper.validate_homepage_meetings(HOME, {"full council": [event()]})
        with self.assertRaisesRegex(ValueError, "Missing advertised homepage meeting"):
            scraper.validate_homepage_meetings(HOME, {"full council": [event(9, 12, 2026)]})
        with self.assertRaisesRegex(ValueError, "Missing advertised homepage meeting"):
            scraper.validate_homepage_meetings(HOME, {"planning": [event()]})

    def test_does_not_overwrite_feed_on_homepage_mismatch(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(scraper, "OUTPUT_DIR", tmp),
            patch.object(scraper, "fetch_with_retries", return_value=response(HOME)),
            patch.object(scraper, "discover_meeting_pages", return_value=[MEETING]),
            patch.object(
                scraper, "fetch_meeting_events", return_value=([event(9, 12, 2026)], True)
            ),
        ):
            output = Path(tmp) / scraper.OUTPUT_FILE
            output.write_text("previous calendar")
            with self.assertRaises(SystemExit) as error:
                scraper.main()
            self.assertEqual(error.exception.code, 1)
            self.assertEqual(output.read_text(), "previous calendar")

    def test_validate_calendar_rejects_empty_duplicate_past_and_bad_time(self):
        self.assertEqual(scraper.validate_calendar(scraper.generate_ical_content([event()])), 1)
        with self.assertRaises(ValueError):
            scraper.validate_calendar(scraper.generate_ical_content([]))
        with self.assertRaises(ValueError):
            scraper.validate_calendar(scraper.generate_ical_content([event(), event()]))
        with self.assertRaises(ValueError):
            scraper.validate_calendar(scraper.generate_ical_content([event(1, 12, 2026)]))
        with self.assertRaises(ValueError):
            scraper.validate_calendar(
                scraper.generate_ical_content(
                    [event().replace("20270113T210000", "20270113T180000")]
                )
            )

    def test_unparseable_future_meeting_fails(self):
        with self.assertRaises(ValueError):
            scraper.extract_events_from_html(
                '<div class="minutes"><h4>13 Jan 27</h4><p>unknown</p></div>', "Full Council"
            )


if __name__ == "__main__":
    unittest.main()
