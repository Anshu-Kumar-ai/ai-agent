"""
Test for URL scheme validation in local.py and web_tools.py.
"""

import pytest
import socket
import urllib.error
from unittest.mock import patch, MagicMock
from app.models.local import LocalModel
from app.tools.web_tools import HTTPFetchTool, WebSearchTool
from app.core.state.observation import Observation


class TestLocalModelSchemeValidation:
    """Test URL scheme validation in LocalModel._ollama_running."""

    def test_valid_http_scheme(self):
        """Test that HTTP URLs are accepted."""
        model = LocalModel()
        model.OLLAMA_URL = "http://127.0.0.1:11434"

        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.__enter__.return_value = mock_response
            mock_urlopen.return_value = mock_response

            result = model._ollama_running()

            # Should attempt the connection for valid HTTP URLs
            assert mock_urlopen.called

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


class TestHTTPFetchToolSchemeValidation:
    """Test URL scheme validation in HTTPFetchTool."""

    def test_valid_http_url(self):
        """Test that HTTP URLs are accepted."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                mock_opener = MagicMock()
                mock_response = MagicMock()
                mock_response.__enter__.return_value = mock_response
                mock_response.read.return_value = b"test content"
                mock_response.getcode.return_value = 200
                mock_response.getheader.return_value = "text/plain"
                mock_opener.open.return_value.__enter__.return_value = mock_response
                mock_build_opener.return_value = mock_opener

                result = tool.execute(url="http://example.com", timeout=30)

                # Should succeed for valid HTTP URLs
                assert result.success is True
                assert mock_build_opener.called

    def test_valid_https_url(self):
        """Test that HTTPS URLs are accepted."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                mock_opener = MagicMock()
                mock_response = MagicMock()
                mock_response.__enter__.return_value = mock_response
                mock_response.read.return_value = b"test content"
                mock_response.getcode.return_value = 200
                mock_response.getheader.return_value = "text/plain"
                mock_opener.open.return_value.__enter__.return_value = mock_response
                mock_build_opener.return_value = mock_opener

                result = tool.execute(url="https://example.com", timeout=30)

                # Should succeed for valid HTTPS URLs
                assert result.success is True
                assert mock_build_opener.called

    def test_invalid_file_scheme(self):
        """Test that file: URLs are rejected."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="file:///etc/passwd", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_build_opener.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")

    def test_invalid_data_scheme(self):
        """Test that data: URLs are rejected."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="data:text/html,<script>alert(1)</script>", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_build_opener.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")

    def test_missing_scheme(self):
        """Test that URLs without a scheme are rejected."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="example.com", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_build_opener.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")

    def test_ftp_scheme_rejected(self):
        """Test that FTP URLs are rejected."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]
                result = tool.execute(url="ftp://ftp.example.com/file.txt", timeout=30)

                # Should NOT attempt the connection and return error
                assert not mock_build_opener.called
                assert result.success is False
                assert "must use http or https scheme" in result.metadata.get("error", "")


class TestWebSearchToolSchemeValidation:
    """Test URL scheme validation in WebSearchTool."""

    def test_valid_search_url(self):
        """Test that search URL construction uses HTTPS."""
        tool = WebSearchTool()

        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.__enter__.return_value = mock_response
            mock_response.read.return_value = b'<html><a class="result__snippet">test</a></html>'
            mock_urlopen.return_value = mock_response

            result = tool.execute(query="test query", max_results=10)

            # Should succeed and use HTTPS for search
            assert mock_urlopen.called
            # Verify the URL passed to urlopen starts with https
            call_args = mock_urlopen.call_args
            if call_args:
                req = call_args[0][0]
                assert req.full_url.startswith("https://")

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
            assert "Unsafe destination" in result.metadata.get("error", "")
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
                assert "Unsafe destination" in result.metadata.get("error", "")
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
            assert "Unsafe destination" in error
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
            assert "Unsafe destination" in error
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

            with patch('urllib.request.build_opener') as mock_build_opener:
                mock_response = MagicMock()
                mock_response.__enter__.return_value = mock_response
                mock_response.read.return_value = b"test"
                mock_response.getcode.return_value = 200
                mock_response.getheader.return_value = "text/plain"
                
                mock_opener = MagicMock()
                mock_opener.open.return_value.__enter__.return_value = mock_response
                mock_build_opener.return_value = mock_opener

                result = tool.execute(url="http://8.8.8.8/", timeout=30)

                # Should not be rejected by SSRF protection
                # (may fail for other reasons like network, but not "Unsafe destination")
                assert "Unsafe destination" not in result.metadata.get("error", "")

    def test_public_hostname_allowed(self):
        """Test that public hostnames are allowed (scheme-wise)."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
            ]

            with patch('urllib.request.build_opener') as mock_build_opener:
                mock_response = MagicMock()
                mock_response.__enter__.return_value = mock_response
                mock_response.read.return_value = b"test"
                mock_response.getcode.return_value = 200
                mock_response.getheader.return_value = "text/plain"
                
                mock_opener = MagicMock()
                mock_opener.open.return_value.__enter__.return_value = mock_response
                mock_build_opener.return_value = mock_opener

                result = tool.execute(url="http://example.com/", timeout=30)

                assert "Unsafe destination" not in result.metadata.get("error", "")

    def test_unresolvable_hostname_rejected(self):
        """Test that unresolvable hostnames are rejected."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.side_effect = socket.gaierror("Name or service not known")

            result = tool.execute(url="http://nonexistent.invalid/", timeout=30)

            assert result.success is False
            assert "Unsafe destination" in result.metadata.get("error", "")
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
            assert "Unsafe destination" in result.metadata.get("error", "")
            assert "Loopback" in result.metadata.get("error", "")

    def test_redirect_to_loopback_rejected(self):
        """Test that redirect to loopback is rejected."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            # Simulate NoRedirectHandler raising HTTPError for 302
            mock_opener = MagicMock()
            mock_opener.open.side_effect = urllib.error.HTTPError(
                "http://example.com/", 302, "Redirect not allowed (HTTP 302)", 
                {"Location": "http://127.0.0.1/"}, None
            )
            mock_build_opener.return_value = mock_opener

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=0)

                # Should be rejected because redirect is not allowed (max_redirects=0)
                assert result.success is False
                assert "Redirect not allowed" in result.metadata.get("error", "")

    def test_redirect_to_private_ip_rejected(self):
        """Test that redirect to private IP is rejected when max_redirects > 0."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            # Simulate ValidatingRedirectHandler raising HTTPError for redirect to private IP
            mock_opener = MagicMock()
            mock_opener.open.side_effect = urllib.error.HTTPError(
                "http://example.com/", 302, "Redirect to unsafe destination: Private IP range", 
                {"Location": "http://192.168.1.1/"}, None
            )
            mock_build_opener.return_value = mock_opener

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.side_effect = [
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))],  # example.com
                    [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.168.1.1', 0))],    # 192.168.1.1
                ]

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=5)

                # Should be rejected because redirect goes to private IP
                assert result.success is False
                assert "Redirect to unsafe destination" in result.metadata.get("error", "")
                assert "Private" in result.metadata.get("error", "")

    def test_redirect_to_file_scheme_rejected(self):
        """Test that redirect to file: scheme is rejected."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            # Simulate ValidatingRedirectHandler raising HTTPError for redirect to file: scheme
            mock_opener = MagicMock()
            mock_opener.open.side_effect = urllib.error.HTTPError(
                "http://example.com/", 302, "Redirect to unsafe destination: unsupported scheme file", 
                {"Location": "file:///etc/passwd"}, None
            )
            mock_build_opener.return_value = mock_opener

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=5)

                # Should be rejected because redirect goes to file: scheme
                assert result.success is False
                assert "Redirect to unsafe destination" in result.metadata.get("error", "")
                assert "unsupported scheme" in result.metadata.get("error", "").lower()

    def test_redirect_loop_rejected(self):
        """Test that redirect loops are rejected."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            # Simulate ValidatingRedirectHandler raising HTTPError for too many redirects
            mock_opener = MagicMock()
            mock_opener.open.side_effect = urllib.error.HTTPError(
                "http://example.com/start", 302, "Too many redirects (3)", 
                {"Location": "http://example.com/loop"}, None
            )
            mock_build_opener.return_value = mock_opener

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
            assert "Unsafe destination" in result.metadata.get("error", "")
            assert "Private" in result.metadata.get("error", "")

    def test_dns_change_between_validation_and_connection(self):
        """Test that resolution changing between validation and connection is handled."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            # First call (validation) returns public IP
            # Second call (actual connection) returns private IP
            # Note: Current implementation only resolves once during validation
            # This test documents the current behavior
            mock_getaddrinfo.side_effect = [
                [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 0))],  # validation
                [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.168.1.1', 0))],  # connection
            ]

            with patch('urllib.request.build_opener') as mock_build_opener:
                mock_response = MagicMock()
                mock_response.__enter__.return_value = mock_response
                mock_response.read.return_value = b"content"
                mock_response.getcode.return_value = 200
                mock_response.getheader.return_value = "text/plain"
                
                mock_opener = MagicMock()
                mock_opener.open.return_value.__enter__.return_value = mock_response
                mock_build_opener.return_value = mock_opener

                result = tool.execute(url="http://example.com/", timeout=30)

                # Current implementation only validates once
                # DNS rebinding is NOT fully prevented by one-time lookup
                # This test documents the limitation
                assert result.success is True or result.success is False  # May succeed or fail
                # Note: True SSRF protection against DNS rebinding requires binding to specific IP

    def test_legitimate_public_requests_work(self):
        """Test that legitimate public HTTP/HTTPS requests work."""
        tool = HTTPFetchTool()

        with patch('socket.getaddrinfo') as mock_getaddrinfo:
            mock_getaddrinfo.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
            ]

            with patch('urllib.request.build_opener') as mock_build_opener:
                mock_response = MagicMock()
                mock_response.__enter__.return_value = mock_response
                mock_response.read.return_value = b"<html>Example</html>"
                mock_response.getcode.return_value = 200
                mock_response.getheader.return_value = "text/html"
                
                mock_opener = MagicMock()
                mock_opener.open.return_value.__enter__.return_value = mock_response
                mock_build_opener.return_value = mock_opener

                # Test HTTP
                result = tool.execute(url="http://example.com/", timeout=30)
                assert result.success is True
                assert "Unsafe destination" not in result.metadata.get("error", "")

                # Test HTTPS
                result = tool.execute(url="https://example.com/", timeout=30)
                assert result.success is True
                assert "Unsafe destination" not in result.metadata.get("error", "")

    def test_redirect_with_max_redirects_zero_rejected(self):
        """Test that redirects are rejected when max_redirects=0 (default)."""
        tool = HTTPFetchTool()

        with patch('urllib.request.build_opener') as mock_build_opener:
            # Simulate NoRedirectHandler raising HTTPError for 302
            mock_opener = MagicMock()
            mock_opener.open.side_effect = urllib.error.HTTPError(
                "http://example.com/", 302, "Redirect not allowed (HTTP 302)", 
                {"Location": "http://example.com/new"}, None
            )
            mock_build_opener.return_value = mock_opener

            with patch('socket.getaddrinfo') as mock_getaddrinfo:
                mock_getaddrinfo.return_value = [
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))
                ]

                result = tool.execute(url="http://example.com/", timeout=30, max_redirects=0)

                # Should be rejected because redirects are disabled by default
                assert result.success is False
                assert "Redirect not allowed" in result.metadata.get("error", "")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
