import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import requests

import generate_ics as scraper


class DecemberDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 8)


def page(events, years=(2027, 2026), selected=None):
    options = "".join(
        f'<option value="{year}"{" selected" if year == selected else ""}>{year}</option>'
        for year in years
    )
    selector = (
        (
            f'<form method="post" action="./Full_Council_24620.aspx">'
            '<input type="hidden" name="__VIEWSTATE" value="state">'
            '<input type="hidden" name="__EVENTVALIDATION" value="validation">'
            f'<p><select name="ctl$ddlYear">{options}</select>'
            '<input type="submit" name="ctl$Button1" value="Submit"></p></form>'
        )
        if years
        else ""
    )
    return selector + "".join(
        f'<div class="minutes"><h4>{day}</h4><p>19:00 to 21:00</p>'
        f"<p>Ordinary Council Meeting at St Marks Church Hall, Sticker</p></div>"
        for day in events
    )


def response(html):
    result = Mock()
    result.text = html
    result.url = "https://www.stmewanparishcouncil.gov.uk/Full_Council_24620.aspx"
    return result


MEETING = {"name": "Full Council", "url": response("").url}


class YearRolloverTests(unittest.TestCase):
    @patch.object(scraper, "date", DecemberDate)
    @patch.object(scraper, "fetch_with_retries")
    def test_current_and_next_year(self, fetch):
        fetch.side_effect = [
            response(page(["9 Dec 26"])),
            response(page(["13 Jan 27"], selected=2027)),
        ]
        events, success = scraper.fetch_meeting_events(MEETING)
        self.assertTrue(success)
        self.assertEqual(len(events), 2)
        self.assertIn("DTSTART;TZID=Europe/London:20261209T190000", events[0])
        self.assertIn("DTSTART;TZID=Europe/London:20270113T190000", events[1])
        self.assertIn("DTEND;TZID=Europe/London:20270113T210000", events[1])
        self.assertIn("St Marks Church Hall", events[1])
        self.assertEqual(fetch.call_args.kwargs["method"], "POST")
        self.assertEqual(
            fetch.call_args.kwargs["data"],
            {
                "__VIEWSTATE": "state",
                "__EVENTVALIDATION": "validation",
                "ctl$ddlYear": "2027",
                "ctl$Button1": "Submit",
            },
        )
        self.assertIs(fetch.call_args_list[0].kwargs["session"], fetch.call_args.kwargs["session"])

    @patch.object(scraper, "date", DecemberDate)
    @patch.object(scraper, "fetch_with_retries")
    def test_next_year_not_published(self, fetch):
        fetch.return_value = response(page(["9 Dec 26"], years=(2026, 2025)))
        events, success = scraper.fetch_meeting_events(MEETING)
        self.assertTrue(success)
        self.assertEqual(len(events), 1)
        self.assertEqual(fetch.call_count, 1)

    @patch.object(scraper, "date", DecemberDate)
    @patch.object(scraper, "fetch_with_retries")
    def test_refused_year_filter_does_not_report_success(self, fetch):
        fetch.side_effect = [
            response(page(["9 Dec 26"])),
            response(page(["9 Dec 26"], selected=2026)),
        ]
        self.assertEqual(scraper.fetch_meeting_events(MEETING), ([], False))

    @patch.object(scraper, "date", DecemberDate)
    @patch.object(scraper, "fetch_with_retries")
    def test_next_year_request_failure(self, fetch):
        fetch.side_effect = [response(page(["9 Dec 26"])), requests.Timeout()]
        self.assertEqual(scraper.fetch_meeting_events(MEETING), ([], False))

    @patch.object(scraper, "date", DecemberDate)
    @patch.object(scraper, "fetch_with_retries")
    def test_page_without_filter(self, fetch):
        fetch.return_value = response(page(["13 Jan 27", "13 Jan 27"], years=()))
        events, success = scraper.fetch_meeting_events(MEETING)
        self.assertTrue(success)
        self.assertEqual(len(events), 1)
        self.assertEqual(fetch.call_count, 1)

    def test_incomplete_scrape_keeps_existing_calendar(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(scraper, "OUTPUT_DIR", tmp),
            patch.object(scraper, "fetch_with_retries", return_value=response("")),
            patch.object(scraper, "discover_meeting_pages", return_value=[MEETING, MEETING]),
            patch.object(
                scraper, "fetch_meeting_events", side_effect=[(["event"], True), ([], False)]
            ),
        ):
            output = Path(tmp) / scraper.OUTPUT_FILE
            output.write_text("previous calendar")
            with self.assertRaises(SystemExit) as error:
                scraper.main()
            self.assertEqual(error.exception.code, 1)
            self.assertEqual(output.read_text(), "previous calendar")


if __name__ == "__main__":
    unittest.main()
