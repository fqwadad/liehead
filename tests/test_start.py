import unittest
from unittest.mock import MagicMock, patch

import start


class StartTests(unittest.TestCase):
    @patch("start.threading.Thread")
    @patch("start.uvicorn.run")
    @patch("start.ensure_port_available")
    def test_main_uses_localhost_without_reload(self, check_port, run, thread):
        start.main()
        check_port.assert_called_once_with()
        thread.return_value.start.assert_called_once_with()
        run.assert_called_once_with("app.main:app", host="127.0.0.1", port=8000, reload=False, use_colors=False)

    @patch("start.webbrowser.open")
    @patch("start.urllib.request.urlopen")
    def test_browser_opens_only_after_health_check(self, urlopen, browser):
        response = MagicMock()
        response.status = 200
        urlopen.return_value.__enter__.return_value = response
        start.open_browser_when_ready()
        urlopen.assert_called_once_with(start.HEALTH_URL, timeout=0.5)
        browser.assert_called_once_with(start.HOME_URL)

    @patch("start.socket.socket")
    def test_port_conflict_stops_launch(self, socket_factory):
        socket_factory.return_value.__enter__.return_value.connect_ex.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "Port 8000 is already in use"):
            start.ensure_port_available()
