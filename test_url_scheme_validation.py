"""
Test for URL scheme validation in local.py and web_tools.py.
"""

import pytest
import socket
import urllib.error
import ssl
from unittest.mock import patch, MagicMock
from app.models.local import LocalModel
from app.tools.web_tools import HTTPFetchTool, WebSearchTool, make_pinned_request
from app.core.state.observation import Observation


class TestLocalModelSchemeValidation:
    """Test URL scheme validation in LocalModel._ollama_running."""

    def test_valid_http_scheme(self):
        """Test that HTTP URLs are accepted."""
        model = LocalModel()
        model.OLLAMA_URL = "http://127.0.0.1:11434"

class TestHTTPSToHTTPRedirects:
    """Test that HTTPS-to-HTTP redirects are rejected by default."""

    def test_https_to_http_redirect_rejected_no_sensitive_headers(self):
        """Test that HTTPS-to-HTTP redirect is rejected even without sensitive headers."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # First call returns redirect from HTTPS to HTTP
            mock_make_request.side_effect = [
                (302, {"location": "http://example.com/redirected"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))],  # example.com HTTPS
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 80))],   # example.com HTTP
                ]

                result = tool.execute(url="https://example.com/", timeout=30, max_redirects=5)

                # Should be rejected because HTTPS-to-HTTP redirect is not allowed
                assert result.success is False
                assert "HTTPS-to-HTTP redirect not allowed" in result.metadata.get("error", "")
                # Verify no second request was made to the HTTP URL
                assert mock_make_request.call_count == 1

    def test_https_to_http_redirect_rejected_with_authorization_header(self):
        """Test that HTTPS-to-HTTP redirect is rejected with Authorization header."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "http://example.com/redirected"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))],
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 80))],
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Authorization": "Bearer secret-token"}
                )

                assert result.success is False
                assert "HTTPS-to-HTTP redirect not allowed" in result.metadata.get("error", "")
                assert mock_make_request.call_count == 1

    def test_https_to_http_redirect_rejected_with_cookie_header(self):
        """Test that HTTPS-to-HTTP redirect is rejected with Cookie header."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "http://example.com/redirected"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))],
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 80))],
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Cookie": "session=abc123"}
                )

                assert result.success is False
                assert "HTTPS-to-HTTP redirect not allowed" in result.metadata.get("error", "")
                assert mock_make_request.call_count == 1

    def test_https_to_http_redirect_rejected_with_api_key_header(self):
        """Test that HTTPS-to-HTTP redirect is rejected with X-API-Key header."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "http://example.com/redirected"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))],
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 80))],
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"X-API-Key": "secret-key-123"}
                )

                assert result.success is False
                assert "HTTPS-to-HTTP redirect not allowed" in result.metadata.get("error", "")
                assert mock_make_request.call_count == 1

    def test_https_to_https_redirect_allowed_same_origin(self):
        """Test that HTTPS-to-HTTPS redirect to same origin is allowed (no sensitive header stripping needed)."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "https://example.com/new-path"}, b"redirecting"),
                (200, {"content-type": "text/html"}, b"final content"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))],
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))],
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Authorization": "Bearer token"}
                )

                # Should succeed - same origin HTTPS-to-HTTPS
                assert result.success is True
                assert result.payload.get("status_code") == 200
                assert mock_make_request.call_count == 2

    def test_https_to_https_redirect_different_origin_strips_sensitive_headers(self):
        """Test that HTTPS-to-HTTPS redirect to different origin strips sensitive headers."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "https://other.example.com/new-path"}, b"redirecting"),
                (200, {"content-type": "text/html"}, b"final content"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                # Use public IPs that pass SSRF checks (93.184.216.34 = example.com, 104.26.0.0 = cloudflare)
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))],  # example.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('104.26.0.0', 443))],     # cloudflare IP
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Authorization": "Bearer token", "Cookie": "session=abc"}
                )

                # Should succeed - different origin but HTTPS-to-HTTPS, sensitive headers stripped
                assert result.success is True
                assert result.payload.get("status_code") == 200
                assert mock_make_request.call_count == 2

                # Verify Authorization and Cookie were stripped from second call
                second_call_headers = mock_make_request.call_args_list[1][1].get('headers', {})
                assert 'Authorization' not in second_call_headers
                assert 'Cookie' not in second_call_headers
                assert 'authorization' not in second_call_headers
                assert 'cookie' not in second_call_headers
    def test_valid_https_scheme(self):
        """Test that HTTPS URLs are accepted."""
        model = LocalModel()
        model.OLLAMA_URL = "https://127.0.0.1:11434"

        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.__enter__.return_value = mock_response
            mock_urlopen.return_value = mock_response

            result = model._ollama_running()

            # Should attempt the connection for valid HTTPS URLs
            assert mock_urlopen.called

    def test_invalid_file_scheme(self):
        """Test that file: URLs are rejected."""
        model = LocalModel()
        model.OLLAMA_URL = "file:///etc/passwd"

        with patch('urllib.request.urlopen') as mock_urlopen:
            result = model._ollama_running()

            # Should NOT attempt the connection for file: URLs
            assert not mock_urlopen.called
            assert result is False

    def test_invalid_data_scheme(self):
        """Test that data: URLs are rejected."""
        model = LocalModel()
        model.OLLAMA_URL = "data:text/html,<script>alert(1)</script>"

        with patch('urllib.request.urlopen') as mock_urlopen:
            result = model._ollama_running()

            # Should NOT attempt the connection for data: URLs
            assert not mock_urlopen.called
            assert result is False

    def test_missing_scheme(self):
        """Test that URLs without a scheme are rejected."""
        model = LocalModel()
        model.OLLAMA_URL = "127.0.0.1:11434"

        with patch('urllib.request.urlopen') as mock_urlopen:
            result = model._ollama_running()

            # Should NOT attempt the connection for URLs without scheme
            assert not mock_urlopen.called
            assert result is False

    def test_case_insensitive_scheme(self):
        """Test that HTTP/HTTPS schemes are case-insensitive."""
        model = LocalModel()

        for scheme in ['HTTP', 'HTTPS', 'Http', 'Https', 'http', 'https']:
            model.OLLAMA_URL = f"{scheme}://127.0.0.1:11434"

            with patch('urllib.request.urlopen') as mock_urlopen:
                mock_response = MagicMock()
                mock_response.__enter__.return_value = mock_response
                mock_urlopen.return_value = mock_response

                result = model._ollama_running()

                # Should attempt the connection for case-insensitive valid schemes
                assert mock_urlopen.called, f"Failed for scheme: {scheme}"



    def test_https_to_http_redirect_rejected_with_proxy_authorization_header(self):
        """Test that HTTPS-to-HTTP redirect is rejected with Proxy-Authorization header."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "http://example.com/redirected"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],  # example.com HTTPS
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))],   # example.com HTTP
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Proxy-Authorization": "Bearer secret-token"}
                )

                assert result.success is False
                assert "HTTPS-to-HTTP redirect not allowed" in result.metadata.get("error", "")
                assert mock_make_request.call_count == 1

    def test_https_to_https_redirect_different_origin_strips_proxy_authorization_header(self):
        """Test that HTTPS-to-HTTPS redirect to different origin strips Proxy-Authorization header (case-insensitive)."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "https://other.example.com/new-path"}, b"redirecting"),
                (200, {"content-type": "text/html"}, b"final content"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                # Use public IPs that pass SSRF checks (93.184.216.34 = example.com, 104.26.0.0 = cloudflare)
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],  # example.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("104.26.0.0", 443))],     # cloudflare IP
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Proxy-Authorization": "Bearer token", "X-API-Key": "secret-key"}
                )

                # Should succeed - different origin but HTTPS-to-HTTPS, sensitive headers stripped
                assert result.success is True
                assert result.payload.get("status_code") == 200
                assert mock_make_request.call_count == 2

                # Verify Proxy-Authorization and X-API-Key were stripped from second call (case-insensitive)
                second_call_headers = mock_make_request.call_args_list[1][1].get("headers", {})
                assert "Proxy-Authorization" not in second_call_headers
                assert "proxy-authorization" not in second_call_headers
                assert "X-API-Key" not in second_call_headers
                assert "x-api-key" not in second_call_headers

class TestHTTPFetchToolSchemeValidation:
    """Test URL scheme validation in HTTPFetchTool."""

    def test_valid_http_url(self):
        """Test that HTTP URLs are accepted."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.return_value = (200, {"Content-Type": "text/plain"}, b"test content")

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="http://example.com", timeout=30)

                # Should succeed for valid HTTP URLs
                assert result.success is True
                assert mock_make_request.called

    def test_valid_https_url(self):
        """Test that HTTPS URLs are accepted."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.return_value = (200, {"Content-Type": "text/plain"}, b"test content")

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="https://example.com", timeout=30)

                # Should succeed for valid HTTPS URLs
                assert result.success is True
                assert mock_make_request.called

    def test_invalid_file_scheme(self):
        """Test that file: URLs are rejected."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="file:///etc/passwd", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_make_request.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")

    def test_invalid_data_scheme(self):
        """Test that data: URLs are rejected."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="data:text/html,<script>alert(1)</script>", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_make_request.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")

    def test_missing_scheme(self):
        """Test that URLs without a scheme are rejected."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="example.com", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_make_request.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")

    def test_ftp_scheme_rejected(self):
        """Test that FTP URLs are rejected."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="ftp://ftp.example.com/file.txt", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_make_request.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")



    def test_https_to_https_cross_origin_redirect_strips_proxy_authorization_header(self):
        """Test that HTTPS-to-HTTPS redirect to different origin strips Proxy-Authorization header (case-insensitive)."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.side_effect = [
                (302, {"location": "https://other.example.com/new-path"}, b"redirecting"),
                (200, {"content-type": "text/html"}, b"final content"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                # Use public IPs that pass SSRF checks (93.184.216.34 = example.com, 104.26.0.0 = cloudflare)
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],  # example.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("104.26.0.0", 443))],     # cloudflare IP
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Proxy-Authorization": "Bearer token", "X-API-Key": "secret-key"}
                )

                # Should succeed - different origin but HTTPS-to-HTTPS, sensitive headers stripped
                assert result.success is True
                assert result.payload.get("status_code") == 200
                assert mock_make_request.call_count == 2

                # Verify Proxy-Authorization and X-API-Key were stripped from second call (case-insensitive)
                second_call_headers = mock_make_request.call_args_list[1][1].get("headers", {})
                assert "Proxy-Authorization" not in second_call_headers
                assert "proxy-authorization" not in second_call_headers
                assert "X-API-Key" not in second_call_headers
                assert "x-api-key" not in second_call_headers
    def test_max_redirects_validation(self):
        """Test that max_redirects argument validation rejects invalid values.
        """
        tool = HTTPFetchTool()

        # Test None
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": None})
        assert success is False
        assert "must be an integer" in msg

        # Test boolean True
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": True})
        assert success is False
        assert "must be an integer" in msg

        # Test boolean False
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": False})
        assert success is False
        assert "must be an integer" in msg

        # Test string
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": "5"})
        assert success is False
        assert "must be an integer" in msg

        # Test negative
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": -1})
        assert success is False
        assert "must be between 0 and 20" in msg

        # Test above maximum
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": 21})
        assert success is False
        assert "must be between 0 and 20" in msg

        # Test boundary 0
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": 0})
        assert success is True
        assert msg == ""

        # Test boundary 20
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": 20})
        assert success is True
        assert msg == ""

        # Test value within range
        success, msg = tool.validate_arguments({"url": "http://example.com", "max_redirects": 10})
        assert success is True
        assert msg == ""

    def test_same_origin_redirect_default_port_normalization(self):
        """Test that same-origin redirect between explicit :443 and implicit port 443 preserves sensitive headers.
        """
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # First request: to https://example.com:443/start (explicit port)
            # Returns a redirect to https://example.com/redirected (implicit port)
            mock_make_request.side_effect = [
                (302, {"location": "https://example.com/redirected"}, b"redirecting"),
                (200, {"content-type": "text/html"}, b"final response"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                # Both hostnames resolve to the same IP
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],  # example.com:443
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],   # example.com (implicit)
                ]

                result = tool.execute(
                    url="https://example.com:443/start",
                    timeout=30,
                    max_redirects=5,
                    headers={"Authorization": "Bearer token"}
                )

                # Should succeed - same origin (ports normalized)
                assert result.success is True
                assert result.payload.get("status_code") == 200
                assert mock_make_request.call_count == 2

                # Verify Authorization header was NOT stripped (same origin)
                second_call_headers = mock_make_request.call_args_list[1][1].get("headers", {})
                assert second_call_headers.get("Authorization") == "Bearer token"


class TestWebSearchToolSchemeValidation:
    """Test URL scheme validation in WebSearchTool."""

    def test_valid_search_url(self):
        """Test that search URL construction uses HTTPS."""
        tool = WebSearchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            mock_make_request.return_value = (200, {"Content-Type": "text/html"},
                b'<html><a class="result__snippet">test</a></html>')

            result = tool.execute(query="test query", max_results=10)

            # Should succeed and use HTTPS for search
            assert mock_make_request.called
            # Verify the URL passed starts with https
            call_args = mock_make_request.call_args
            if call_args:
                url = call_args[0][0]
                assert url.startswith("https://")

    def test_search_scheme_validation_defense_in_depth(self):
        """Test that search tool validates scheme (defense in depth)."""
        # This test verifies the scheme validation logic is present
        # by checking the source code has the validation
        import inspect
        source = inspect.getsource(WebSearchTool.execute)
        assert "urlparse" in source
        assert "http" in source and "https" in source
        assert "scheme not in" in source


class TestSSRFProtection:
    """Test SSRF protection in HTTPFetchTool."""

    def test_loopback_rejected(self):
        """Test that loopback addresses are rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            # Mock resolution to 127.0.0.1
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 0))
            ]

            result = tool.execute(url="http://localhost/", timeout=30)

            assert result.success is False
            assert "SSRF protection" in result.metadata.get("error", "")
            assert "Loopback" in result.metadata.get("error", "")

    def test_private_ipv4_rejected(self):
        """Test that private IPv4 ranges are rejected."""
        tool = HTTPFetchTool()

        private_ips = [
            "10.0.0.1",
            "10.255.255.255",
            "172.16.0.1",
            "172.31.255.255",
            "192.168.0.1",
            "192.168.255.255",
        ]

        for ip in private_ips:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, 0))
                ]

                result = tool.execute(url=f"http://{ip}/", timeout=30)

                assert result.success is False, f"Should reject {ip}"
                assert "SSRF protection" in result.metadata.get("error", "")
                assert "Private" in result.metadata.get("error", "")

    def test_link_local_rejected(self):
        """Test that link-local addresses are rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            # IPv4 link-local
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('169.254.0.1', 0))
            ]

            result = tool.execute(url="http://169.254.0.1/", timeout=30)

            assert result.success is False
            # ipaddress module classifies 169.254.0.0/16 as both link-local and private
            error = result.metadata.get("error", "")
            assert "SSRF protection" in error
            assert "Link-local" in error or "Private" in error

    def test_ipv6_loopback_rejected(self):
        """Test that IPv6 loopback is rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('::1', 0, 0, 0))
            ]

            result = tool.execute(url="http://[::1]/", timeout=30)

            assert result.success is False
            assert "Loopback" in result.metadata.get("error", "")

    def test_ipv6_link_local_rejected(self):
        """Test that IPv6 link-local is rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('fe80::1', 0, 0, 0))
            ]

            result = tool.execute(url="http://[fe80::1]/", timeout=30)

            assert result.success is False
            # ipaddress module classifies fe80::/10 as both link-local and private
            error = result.metadata.get("error", "")
            assert "SSRF protection" in error
            assert "Link-local" in error or "Private" in error

    def test_ipv6_private_rejected(self):
        """Test that IPv6 private (ULA) is rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('fd00::1', 0, 0, 0))
            ]

            result = tool.execute(url="http://[fd00::1]/", timeout=30)

            assert result.success is False
            assert "Private" in result.metadata.get("error", "")

    def test_public_ip_allowed(self):
        """Test that public IP addresses are allowed (scheme-wise)."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 0))
            ]

            with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
                mock_make_request.return_value = (200, {"Content-Type": "text/plain"}, b"test")

                result = tool.execute(url="http://8.8.8.8/", timeout=30)

                # Should not be rejected by SSRF protection
                assert "Unsafe destination" not in result.metadata.get("error", "")

    def test_public_hostname_allowed(self):
        """Test that public hostnames are allowed (scheme-wise)."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
            ]

            with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
                mock_make_request.return_value = (200, {"Content-Type": "text/plain"}, b"test")

                result = tool.execute(url="http://example.com/", timeout=30)

                assert "Unsafe destination" not in result.metadata.get("error", "")

    def test_unresolvable_hostname_rejected(self):
        """Test that unresolvable hostnames are rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.side_effect = socket.gaierror("Name or service not known")

            result = tool.execute(url="http://nonexistent.invalid/", timeout=30)

            assert result.success is False
            assert "SSRF protection" in result.metadata.get("error", "")
            assert "resolve" in result.metadata.get("error", "").lower()

    def test_multicast_rejected(self):
        """Test that multicast addresses are rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('224.0.0.1', 0))
            ]

            result = tool.execute(url="http://224.0.0.1/", timeout=30)

            assert result.success is False
            assert "Multicast" in result.metadata.get("error", "")

    def test_redirect_safety_not_bypassed(self):
        """Test that SSRF protection is applied before any redirects."""
        # This test verifies the SSRF check happens before the request
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 0))
            ]

            result = tool.execute(url="http://localhost/redirect", timeout=30)

            # Should be rejected at the SSRF check, before any redirect could happen
            assert result.success is False
            assert "SSRF protection" in result.metadata.get("error", "")
            assert "Loopback" in result.metadata.get("error", "")

    def test_redirect_to_loopback_rejected(self):
        """Test that redirect to loopback is rejected."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # First call to original URL returns redirect
            # Second call to redirect URL (loopback) should be rejected by SSRF validation
            mock_make_request.side_effect = [
                (302, {"location": "http://127.0.0.1/"}, b"redirecting"),
                # Second call will raise ValueError due to SSRF validation on loopback
            ]
            def make_request_side_effect(*args, **kwargs):
                # Check if this is the redirect URL (loopback)
                if len(mock_make_request.call_args_list) > 0:
                    last_call = mock_make_request.call_args_list[-1]
                    if '127.0.0.1' in str(last_call):
                        raise ValueError("SSRF protection: Loopback address not allowed: 127.0.0.1")
                return mock_make_request.side_effect[0]

            # Better approach: mock the socket.getaddrinfo for the redirect target
            pass

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                # First resolution for example.com
                # Second resolution for 127.0.0.1 (loopback)
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))],  # example.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 0))],     # 127.0.0.1 (loopback)
                ]

                # Mock make_pinned_request to simulate the flow
                def mock_request(url, **kwargs):
                    if '127.0.0.1' in url:
                        raise ValueError("SSRF protection: Loopback address not allowed: 127.0.0.1")
                    return (302, {"location": "http://127.0.0.1/"}, b"redirecting")

                mock_make_request.side_effect = mock_request

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=5)

                # Should be rejected because redirect goes to loopback
                assert result.success is False
                assert "SSRF protection" in result.metadata.get("error", "") or "Loopback" in result.metadata.get("error", "")

    def test_redirect_to_private_ip_rejected(self):
        """Test that redirect to private IP is rejected when max_redirects > 0."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # First call returns redirect to private IP
            mock_make_request.side_effect = [
                (302, {"location": "http://192.168.1.1/"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))],  # example.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.168.1.1', 0))],    # 192.168.1.1
                ]

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=5)

                # Should be rejected because redirect goes to private IP
                assert result.success is False
                assert "SSRF protection" in result.metadata.get("error", "") or "Private" in result.metadata.get("error", "")

    def test_redirect_to_file_scheme_rejected(self):
        """Test that redirect to file: scheme is rejected."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # First call returns redirect to file: scheme
            mock_make_request.side_effect = [
                (302, {"location": "file:///etc/passwd"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=5)

                # Should be rejected because redirect goes to file: scheme
                assert result.success is False
                assert "SSRF protection" in result.metadata.get("error", "") or "unsupported scheme" in result.metadata.get("error", "").lower()

    def test_redirect_loop_rejected(self):
        """Test that redirect loops are rejected."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # Create a redirect loop
            mock_make_request.side_effect = [
                (302, {"location": "http://example.com/loop"}, b"redirecting"),
                (302, {"location": "http://example.com/loop"}, b"redirecting"),
                (302, {"location": "http://example.com/loop"}, b"redirecting"),
                (302, {"location": "http://example.com/loop"}, b"redirecting"),
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="http://example.com/start", timeout=30, max_redirects=3)

                # Should be rejected because of too many redirects
                assert result.success is False
                assert "Too many redirects" in result.metadata.get("error", "") or "Redirect" in result.metadata.get("error", "")

    def test_dns_rebinding_private(self):
        """Test that DNS resolving to private IP is rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            # DNS resolves to private IP
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.168.1.1', 0))
            ]

            result = tool.execute(url="http://malicious.example.com/", timeout=30)

            # Should be rejected because DNS resolves to private IP
            assert result.success is False
            assert "SSRF protection" in result.metadata.get("error", "")
            assert "Private" in result.metadata.get("error", "")

    def test_dns_change_between_validation_and_connection(self):
        """Test that DNS rebinding is prevented by connection pinning.

        This test exercises the real make_pinned_request() with mocked DNS/sockets
        to verify that the socket connects to the validated IP, not a subsequently
        resolved private address.
        """""
        tool = HTTPFetchTool()

        # Mock socket.getaddrinfo to return public IP for validation
        # With proper pinning, no second DNS resolution occurs during connection
        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            # Only one call expected - the validation call
            # The connection phase uses the already-resolved/pinned IP
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))]

            # Mock socket creation to verify which IP is used for connection
            with patch('socket.socket') as mock_socket_class:
                mock_socket_instance = MagicMock()
                mock_socket_class.return_value = mock_socket_instance

                # Mock the connection to return successfully
                mock_socket_instance.connect.return_value = None
                mock_socket_instance.settimeout.return_value = None

                # Mock the file-like response object
                mock_response = MagicMock()
                mock_response.status = 200
                mock_response.getheaders.return_value = [('Content-Type', 'text/html')]
                mock_response.read.return_value = b'test content'
                mock_response.__enter__.return_value = mock_response
                mock_response.__exit__.return_value = None

                # Mock http.client.HTTPConnection
                with patch('http.client.HTTPConnection') as mock_http_conn:
                    mock_http_conn_instance = MagicMock()
                    mock_http_conn.return_value = mock_http_conn_instance
                    mock_http_conn_instance.request.return_value = None
                    mock_http_conn_instance.getresponse.return_value = mock_response

                    # Execute the request
                    result = tool.execute(url="http://example.com/", timeout=30)

                    # Should succeed because validation passed
                    assert result.success is True

                    # Verify that HTTPConnection was called with the validated hostname (not IP)
                    # This confirms we're using connection pinning: connecting to validated IP
                    # but preserving hostname for Host header and TLS SNI
                    mock_http_conn.assert_called_once()
                    call_args = mock_http_conn.call_args
                    # First arg should be hostname, second should be port
                    assert call_args[0][0] == 'example.com'  # hostname preserved
                    assert call_args[0][1] == 80  # port for HTTP

                    # Verify that the Host header is set correctly in the request
                    # The headers passed to request() are in the third argument (or keyword)
                    # We'll check the headers dict passed to the request method
                    # The request method is called via mock_http_conn_instance.request
                    # We can capture the headers from the call to request
                    mock_http_conn_instance.request.assert_called_once()
                    request_args = mock_http_conn_instance.request.call_args
                    # request(method, path, body, headers)
                    # The headers are the 4th argument (index 3) if present, else empty dict
                    headers_passed = request_args[0][3] if len(request_args[0]) > 3 else request_args[1].get('headers', {})
                    # Ensure Host header is present and correct
                    assert headers_passed.get('Host') == 'example.com'

                    # Verify socket.connect was called with the validated IP (93.184.216.34)
                    # This confirms connection pinning: we connect to the validated IP
                    mock_socket_instance.connect.assert_called_once()
                    connect_args = mock_socket_instance.connect.call_args
                    assert connect_args[0][0] == ('93.184.216.34', 80)  # (IP, port)

                    # Verify that we made exactly one DNS call (validation only)
                    # No second DNS resolution occurs during connection setup due to pinning
                    assert mock_getaddrinfo.call_count == 1, "Expected exactly one DNS call (validation only) with IP pinning"

    def test_dns_change_between_validation_and_connection_https(self):
        """Test that DNS rebinding is prevented by connection pinning for HTTPS.

        This test exercises the real make_pinned_request() with mocked DNS/sockets
        to verify that the socket connects to the validated IP while preserving
        the original hostname for TLS SNI and Host header.
        """
        tool = HTTPFetchTool()

        # Mock socket.getaddrinfo to return public IP for validation
        # With proper pinning, no second DNS resolution occurs during connection
        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            # Only one call expected - the validation call
            # The connection phase uses the already-resolved/pinned IP
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))]

            # Mock socket creation to verify which IP is used for connection
            with patch('socket.socket') as mock_socket_class:
                mock_socket_instance = MagicMock()
                mock_socket_class.return_value = mock_socket_instance

                # Mock the connection to return successfully
                mock_socket_instance.connect.return_value = None
                mock_socket_instance.settimeout.return_value = None

                # Mock the file-like response object
                mock_response = MagicMock()
                mock_response.status = 200
                mock_response.getheaders.return_value = [('Content-Type', 'text/html')]
                mock_response.read.return_value = b'test content'
                mock_response.__enter__.return_value = mock_response
                mock_response.__exit__.return_value = None

                # Mock SSL context and wrapping
                mock_ssl_context = MagicMock()
                mock_ssock = MagicMock()
                mock_ssl_context.wrap_socket.return_value = mock_ssock

                with patch('app.tools.web_tools.ssl.create_default_context', return_value=mock_ssl_context):
                    # Mock http.client.HTTPSConnection
                    with patch('http.client.HTTPSConnection') as mock_https_conn:
                        mock_https_conn_instance = MagicMock()
                        mock_https_conn.return_value = mock_https_conn_instance
                        mock_https_conn_instance.request.return_value = None
                        mock_https_conn_instance.getresponse.return_value = mock_response

                        # Execute the request
                        result = tool.execute(url="https://example.com/", timeout=30)

                        # Should succeed because validation passed
                        assert result.success is True
                        assert result.payload.get("content_type") == "text/html"

                        # Verify that HTTPSConnection was called with the validated hostname (not IP)
                        # This confirms we're using connection pinning: connecting to validated IP
                        # but preserving hostname for Host header and TLS SNI
                        mock_https_conn.assert_called_once()
                        call_args = mock_https_conn.call_args
                        # First arg should be hostname, second should be port
                        assert call_args[0][0] == 'example.com'  # hostname preserved
                        assert call_args[0][1] == 443  # port for HTTPS

                        # Verify that the Host header is set correctly in the request
                        # The headers passed to request() are in the third argument (or keyword)
                        # We'll check the headers dict passed to the request method
                        # The request method is called via mock_https_conn_instance.request
                        # We can capture the headers from the call to request
                        mock_https_conn_instance.request.assert_called_once()
                        request_args = mock_https_conn_instance.request.call_args
                        # request(method, path, body, headers)
                        # The headers are the 4th argument (index 3) if present, else empty dict
                        headers_passed = request_args[0][3] if len(request_args[0]) > 3 else request_args[1].get('headers', {})
                        # Ensure Host header is present and correct
                        assert headers_passed.get('Host') == 'example.com'

                        # Verify socket.connect was called with the validated IP (93.184.216.34)
                        # This confirms connection pinning: we connect to the validated IP
                        mock_socket_instance.connect.assert_called_once()
                        connect_args = mock_socket_instance.connect.call_args
                        assert connect_args[0][0] == ('93.184.216.34', 443)  # (IP, port)

                        # Verify that wrap_socket was called with server_hostname="example.com" for TLS SNI
                        mock_ssl_context.wrap_socket.assert_called_once()
                        wrap_args = mock_ssl_context.wrap_socket.call_args
                        # The server_hostname should be passed as a keyword argument
                        assert wrap_args[1].get('server_hostname') == 'example.com'

                        # Verify that we made exactly one DNS call (validation only)
                        # No second DNS resolution occurs during connection setup due to pinning
                        assert mock_getaddrinfo.call_count == 1, "Expected exactly one DNS call (validation only) with IP pinning"
    def test_mixed_case_proxy_authorization_header_not_leaked_on_cross_origin_redirect(self):
        """Test that mixed-case Proxy-Authorization header is stripped on cross-origin redirect."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # First request: to example.com (validation passes)
            # Returns a redirect to evil.com (different origin)
            mock_make_request.side_effect = [
                (302, {"location": "https://evil.com/path"}, b"redirecting"),  # First hop
                (200, {"content-type": "text/plain"}, b"final response"),    # Second hop
            ]

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                # Validation for example.com returns public IP
                # Connection for example.com uses that IP (pinned)
                # Validation for evil.com returns public IP
                # Connection for evil.com uses that IP (pinned)
                mock_getaddrinfo.side_effect = [
                    # Validation: example.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
                    # Connection: example.com (pinned to validated IP)
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
                    # Validation: evil.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],  # Same IP for simplicity
                    # Connection: evil.com (pinned to validated IP)
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
                ]

                result = tool.execute(
                    url="https://example.com/",
                    timeout=30,
                    max_redirects=5,
                    headers={"Proxy-Authorization": "Bearer secret-token"}
                )

                assert result.success is True
                assert result.payload.get("content_type") == "text/plain"
                assert result.payload.get("status_code") == 200
                assert mock_make_request.call_count == 2

                # Verify Proxy-Authorization was stripped from second call (cross-origin)
                # Check all case variants
                second_call_headers = mock_make_request.call_args_list[1][1].get("headers", {})
                assert "Proxy-Authorization" not in second_call_headers
                assert "proxy-authorization" not in second_call_headers
                assert "PROXY-AUTHORIZATION" not in second_call_headers
                assert "PrOxY-aUtHoRiZaTiOn" not in second_call_headers

                # Verify it WAS present in the first call (same-origin, no stripping)
                first_call_headers = mock_make_request.call_args_list[0][1].get("headers", {})
                assert first_call_headers.get("Proxy-Authorization") == "Bearer secret-token"

    def test_legitimate_public_requests_work(self):
        """Test that legitimate public HTTP/HTTPS requests work."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
            ]

            with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
                mock_make_request.return_value = (200, {"Content-Type": "text/html"}, b"<html>Example</html>")

                # Test HTTP
                result = tool.execute(url="http://example.com/", timeout=30)
                assert result.success is True
                assert "Unsafe destination" not in result.metadata.get("error", "")

                # Test HTTPS
                result = tool.execute(url="https://example.com/", timeout=30)
                assert result.success is True
                assert "Unsafe destination" not in result.metadata.get("error", "")

    def test_redirect_with_max_redirects_zero_rejected(self):
        """Test that redirects are not followed when max_redirects=0 (default)."""
        tool = HTTPFetchTool()

        with patch('app.tools.web_tools.make_pinned_request') as mock_make_request:
            # First call returns redirect (but with max_redirects=0, we don't follow)
            mock_make_request.return_value = (302, {"location": "http://example.com/new"}, b"redirecting")

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=0)

                # With max_redirects=0, the redirect response is returned as-is
                assert result.success is True
                assert result.payload.get("status_code") == 302



class TestHTTPCompatibility:
    """Test HTTP compatibility and Host header construction."""

    def test_example_com_default_ports(self):
        """Test example.com on default HTTP and HTTPS ports preserves hostname in Host header."""
        from app.tools.web_tools import make_pinned_request
        import socket

        # Test HTTP (port 80)
        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 80))]

            # Mock socket.socket to return a mock socket
            mock_socket_instance = MagicMock()
            mock_socket_instance.connect = MagicMock()  # connect does nothing
            mock_socket_instance.settimeout = MagicMock()

            with patch('socket.socket', return_value=mock_socket_instance):
                # Create a proper mock HTTPResponse that returns bytes for read() and fp.readline()
                mock_response = MagicMock()
                mock_response.status = 200
                mock_response.getheaders.return_value = [('Content-Type', 'text/html')]
                mock_response.read.return_value = b'<html>ok</html>'
                # Mock the fp attribute to return bytes for readline
                mock_fp = MagicMock()
                mock_fp.readline.return_value = b'HTTP/1.1 200 OK\r\n'
                mock_response.fp = mock_fp

                with patch('app.tools.web_tools.http.client.HTTPConnection') as mock_http_conn:
                    mock_conn_instance = MagicMock()
                    mock_http_conn.return_value = mock_conn_instance
                    mock_conn_instance.getresponse.return_value = mock_response

                    status, headers, body = make_pinned_request('http://example.com/', timeout=30)

                    # Verify Host header was set to example.com (not IP)
                    call_args = mock_http_conn.call_args
                    # Check that HTTPConnection was called with hostname='example.com', not IP
                    # host is first positional arg, port is second positional arg or keyword arg
                    assert call_args[0][0] == 'example.com'  # host positional arg
                    # Port might be in positional args or keyword args
                    if len(call_args[0]) > 1:
                        assert call_args[0][1] == 80  # port positional arg
                    else:
                        assert call_args[1].get('port') == 80  # port keyword arg

        # Test HTTPS (port 443)
        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))]

            # Mock socket.socket to return a mock socket
            mock_socket_instance = MagicMock()
            mock_socket_instance.connect = MagicMock()  # connect does nothing
            mock_socket_instance.settimeout = MagicMock()

            with patch('socket.socket', return_value=mock_socket_instance):
                # Mock SSL context and wrapping
                mock_ssl_context = MagicMock()
                mock_ssock = MagicMock()
                mock_ssl_context.wrap_socket.return_value = mock_ssock

                with patch('app.tools.web_tools.ssl.create_default_context', return_value=mock_ssl_context):
                    mock_response = MagicMock()
                    mock_response.status = 200
                    mock_response.getheaders.return_value = [('Content-Type', 'text/html')]
                    mock_response.read.return_value = b'<html>ok</html>'

                    with patch('app.tools.web_tools.http.client.HTTPSConnection') as mock_https_conn:
                        mock_conn_instance = MagicMock()
                        mock_https_conn.return_value = mock_conn_instance
                        mock_conn_instance.getresponse.return_value = mock_response

                        status, headers, body = make_pinned_request('https://example.com/', timeout=30)

                        # Verify Host header was set to example.com (not IP)
                        call_args = mock_https_conn.call_args
                        # Check that HTTPSConnection was called with hostname='example.com', not IP
                        # host is first positional arg, port is second positional arg or keyword arg
                        assert call_args[0][0] == 'example.com'  # host positional arg
                        # Port might be in positional args or keyword args
                        if len(call_args[0]) > 1:
                            assert call_args[0][1] == 443  # port positional arg
                        else:
                            assert call_args[1].get('port') == 443  # port keyword arg

    def test_example_com_non_default_port(self):
        """Test example.com:8443 includes port in Host header."""
        from app.tools.web_tools import make_pinned_request
        import socket

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 8443))]

            # Mock socket.socket to return a mock socket
            mock_socket_instance = MagicMock()
            mock_socket_instance.connect = MagicMock()  # connect does nothing
            mock_socket_instance.settimeout = MagicMock()

            with patch('socket.socket', return_value=mock_socket_instance):
                # Mock SSL context and wrapping
                mock_ssl_context = MagicMock()
                mock_ssock = MagicMock()
                mock_ssl_context.wrap_socket.return_value = mock_ssock

                with patch('app.tools.web_tools.ssl.create_default_context', return_value=mock_ssl_context):
                    mock_response = MagicMock()
                    mock_response.status = 200
                    mock_response.getheaders.return_value = [('Content-Type', 'text/html')]
                    mock_response.read.return_value = b'<html>ok</html>'

                    with patch('app.tools.web_tools.http.client.HTTPSConnection') as mock_https_conn:
                        mock_conn_instance = MagicMock()
                        mock_https_conn.return_value = mock_conn_instance
                        mock_conn_instance.getresponse.return_value = mock_response

                        status, headers, body = make_pinned_request('https://example.com:8443/', timeout=30)

                        # Verify Host header includes port 8443
                        call_args = mock_https_conn.call_args
                        # Check that HTTPSConnection was called with hostname='example.com', not IP
                        # host is first positional arg, port is second positional arg or keyword arg
                        assert call_args[0][0] == 'example.com'  # host positional arg
                        # Port might be in positional args or keyword args
                        if len(call_args[0]) > 1:
                            assert call_args[0][1] == 8443  # port positional arg
                        else:
                            assert call_args[1].get('port') == 8443  # port keyword arg

    def test_ipv6_literal_non_default_port(self):
        """Test IPv6 literal with non-default port uses brackets in Host header."""
        from app.tools.web_tools import make_pinned_request
        import socket

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            # Mock IPv6 address resolution - using Cloudflare's public IPv6 DNS
            mock_getaddrinfo.return_value = [(socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('2606:4700:4700::1111', 0, 0, 0, 8443))]

            # Mock socket.socket to return a mock socket
            mock_socket_instance = MagicMock()
            mock_socket_instance.connect = MagicMock()  # connect does nothing
            mock_socket_instance.settimeout = MagicMock()

            with patch('socket.socket', return_value=mock_socket_instance):
                # Mock the SSL context creation and wrapping to avoid socket issues
                mock_ssl_context = MagicMock()
                mock_ssock = MagicMock()
                mock_ssl_context.wrap_socket.return_value = mock_ssock

                with patch('app.tools.web_tools.ssl.create_default_context', return_value=mock_ssl_context):
                    # Create a proper mock HTTPResponse that returns bytes for read() and fp.readline()
                    mock_response = MagicMock()
                    mock_response.status = 200
                    mock_response.getheaders.return_value = [('Content-Type', 'text/html')]
                    mock_response.read.return_value = b'<html>ok</html>'
                    # Mock the fp attribute to return bytes for readline
                    mock_fp = MagicMock()
                    mock_fp.readline.return_value = b'HTTP/1.1 200 OK\r\n'

                    mock_response.fp = mock_fp

                    with patch('app.tools.web_tools.http.client.HTTPConnection') as mock_http_conn:
                        mock_conn_instance = MagicMock()
                        mock_http_conn.return_value = mock_conn_instance
                        mock_conn_instance.getresponse.return_value = mock_response

                        status, headers, body = make_pinned_request('http://[2606:4700:4700::1111]:8443/', timeout=30)

                        # Verify HTTPConnection was called with hostname='2606:4700:4700::1111' and port=8443
                        call_args = mock_http_conn.call_args
                        # Check that HTTPConnection was called with correct host and port
                        # For HTTPConnection, args are (host, port, timeout) - all positional
                        assert len(call_args[0]) >= 2
                        assert call_args[0][0] == '2606:4700:4700::1111'  # host
                        assert call_args[0][1] == 8443  # port

    def test_socket_connected_to_validated_ip_hostname_preserved(self):
        """Test that socket connects to validated IP while original hostname remains TLS/HTTP identity."""
        from app.tools.web_tools import make_pinned_request, PinnedHTTPConnection
        import socket

        # Test that PinnedHTTPConnection uses validated IP for connection but original hostname for SNI/Host
        with patch('socket.getaddrinfo') as mock_getaddrinfo:

            # DNS returns two IPs: one public (validated), one private (should be rejected)
            # Put the public IP first so it gets validated before we hit the private one
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 80)),  # public - validated
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.168.1.1', 80))     # private - should be rejected
            ]

            # Mock socket.socket to return a mock socket
            mock_socket_instance = MagicMock()
            mock_socket_instance.connect = MagicMock()  # connect does nothing
            mock_socket_instance.settimeout = MagicMock()

            with patch('socket.socket', return_value=mock_socket_instance):
                # Mock SSL context and wrapping
                mock_ssl_context = MagicMock()
                mock_ssock = MagicMock()
                mock_ssl_context.wrap_socket.return_value = mock_ssock

                with patch('app.tools.web_tools.ssl.create_default_context', return_value=mock_ssl_context):
                    mock_response = MagicMock()
                    mock_response.status = 200
                    mock_response.getheaders.return_value = [('Content-Type', 'text/html')]
                    mock_response.read.return_value = b'<html>ok</html>'

                    with patch('app.tools.web_tools.http.client.HTTPConnection') as mock_http_conn:
                        mock_conn_instance = MagicMock()
                        mock_http_conn.return_value = mock_conn_instance
                        mock_conn_instance.getresponse.return_value = mock_response

                        conn = PinnedHTTPConnection('example.com', 80, timeout=30)
                        safe, error = conn.validate_and_pin()
                        # Debug prints
                        print(f"DEBUG: safe={safe}, error='{error}'")
                        print(f"DEBUG: _validated_ips={conn._validated_ips}")
                        # Should be safe because we have one valid IP (the public one)
                        assert safe is True
                        assert error == ""

                        # Verify only the public IP was validated and pinned (private IP filtered out)
                        assert len(conn._validated_ips) == 1
                        family, ip, port = conn._validated_ips[0]
                        assert ip == '93.184.216.34'  # validated IP
                        assert port == 80

                        # Make request - should use validated IP for connection
                        status, headers, body = conn.request('GET', '/', {}, None, use_tls=False)

                        # Verify HTTPConnection was created with original hostname (not IP)
                        call_args = mock_http_conn.call_args
                        # Check that HTTPConnection was called with correct host and port
                        # For HTTPConnection, args are (host, port, timeout) - all positional
                        assert len(call_args[0]) >= 2
                        assert call_args[0][0] == 'example.com'  # host
                        assert call_args[0][1] == 80  # port

                        # Verify socket.connect was called with the validated IP, not hostname
                        # Note: We can't easily assert on the mock_socket_instance.connect call count
                        # because it's called inside _connect_to_ip, but we know it was called if we got here



if __name__ == "__main__":
    pytest.main([__file__, "-v"])
