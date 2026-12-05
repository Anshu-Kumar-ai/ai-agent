"""Web and HTTP tools for the AI agent.

Provides safe HTTP operations and web search capabilities.
"""

import urllib.error
import urllib.parse
import urllib.request
import http.client
import ssl
import re
import ipaddress
import socket
from typing import Any, Optional

from app.tools.base import BaseTool
from app.core.state.observation import Observation




class PinnedHTTPConnection:
    """HTTP/HTTPS connection that connects to a validated IP while preserving hostname verification.

    This prevents DNS rebinding by resolving the hostname once during validation,
    then connecting directly to the validated IP address while preserving:
    - TLS SNI (server_hostname)
    - HTTP Host header
    - Certificate verification against the original hostname
    """

    def __init__(self, hostname: str, port: int, timeout: float = 30.0):
        self.hostname = hostname
        self.port = port
        self.timeout = timeout
        self._validated_ips = None

    def validate_and_pin(self) -> tuple[bool, str]:
        """Validate destination and store resolved IPs for connection.
        Returns (is_safe, error_message)."""
        try:
            # Resolve hostname to IP addresses (both IPv4 and IPv6)
            infos = socket.getaddrinfo(
                self.hostname, self.port, socket.AF_UNSPEC, socket.SOCK_STREAM
            )
            self._validated_ips = []
            last_error = None
            for info in infos:
                ip_str = info[4][0]
                family = info[0]
                ip = ipaddress.ip_address(ip_str)

                # Check all safety properties - skip invalid IPs but continue checking others
                if ip.is_loopback:
                    last_error = f"Loopback address not allowed: {ip_str}"
                    continue  # Skip this IP, check others
                if ip.is_private:
                    last_error = f"Private address not allowed: {ip_str}"
                    continue  # Skip this IP, check others
                if ip.is_link_local:
                    last_error = f"Link-local address not allowed: {ip_str}"
                    continue  # Skip this IP, check others
                if ip.is_multicast:
                    last_error = f"Multicast address not allowed: {ip_str}"
                    continue  # Skip this IP, check others
                if ip.is_reserved:
                    last_error = f"Reserved address not allowed: {ip_str}"
                    continue  # Skip this IP, check others
                if ip.is_unspecified:
                    last_error = f"Unspecified address not allowed: {ip_str}"
                    continue  # Skip this IP, check others
                # Require globally routable addresses for public web fetching
                if not ip.is_global:
                    last_error = f"Non-global address not allowed: {ip_str}"
                    continue  # Skip this IP, check others

                # Use the original port (self.port) for connections, not the port from sockaddr
                # which can be 0 in mock/test scenarios
                self._validated_ips.append((family, ip_str, self.port))

            if not self._validated_ips:
                return False, f"No valid addresses resolved for {self.hostname}" + (f" ({last_error})" if last_error else "")

            return True, ""
        except socket.gaierror:
            return False, f"Could not resolve hostname: {self.hostname}"
        except Exception as e:
            return False, f"Error validating destination: {e}"

    def _create_ssl_context(self) -> ssl.SSLContext:
        """Create SSL context with proper certificate verification."""
        context = ssl.create_default_context()
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        return context

    def _connect_to_ip(self, family: int, ip: str, port: int) -> ssl.SSLSocket:
        """Establish TLS connection to specific IP with SNI set to original hostname."""
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect((ip, port))

        context = self._create_ssl_context()
        # Wrap socket with TLS, using original hostname for SNI and cert verification
        ssock = context.wrap_socket(sock, server_hostname=self.hostname)
        return ssock

    def _make_request(self, method: str, path: str, headers: dict, body: bytes | None = None, use_tls: bool = True) -> http.client.HTTPResponse:
        """Make HTTP/HTTPS request using pinned connection.

        The Host header should already be set in headers by make_pinned_request().
        """
        if not self._validated_ips:
            raise RuntimeError("Must call validate_and_pin() before making request")

        last_error = None

        # Try each validated IP until one works
        for family, ip, port in self._validated_ips:
            try:
                if use_tls:
                    ssock = self._connect_to_ip(family, ip, port)

                    # Create HTTPS connection over the pinned socket
                    conn = http.client.HTTPSConnection(self.hostname, port, timeout=self.timeout)
                    conn.sock = ssock
                else:
                    # Plain HTTP connection
                    sock = socket.socket(family, socket.SOCK_STREAM)
                    sock.settimeout(self.timeout)
                    sock.connect((ip, port))
                    conn = http.client.HTTPConnection(self.hostname, port, timeout=self.timeout)
                    conn.sock = sock

                # Use headers as-is (Host header already set by make_pinned_request)
                request_headers = dict(headers)

                conn.request(method, path, body=body, headers=request_headers)
                response = conn.getresponse()
                return response

            except Exception as e:
                last_error = e
                continue

        raise last_error or RuntimeError(f"Failed to connect to any validated IP for {self.hostname}")

    def request(self, method: str, path: str, headers: dict, body: bytes | None = None, use_tls: bool = True, max_chars: int | None = None) -> tuple[int, dict, bytes]:
        """Execute request and return (status_code, headers_dict, body_bytes)."""
        response = self._make_request(method, path, headers, body, use_tls)

        status_code = response.status
        # Convert headers to case-insensitive dict for easier lookup
        response_headers = {k.lower(): v for k, v in response.getheaders()}

        # Read response with optional size limit to prevent excessive memory usage
        if max_chars is not None and max_chars > 0:
            # Read up to max_chars * 4 bytes to be safe for UTF-8
            max_bytes = max_chars * 4
            response_body = response.read(max_bytes)
        else:
            response_body = response.read()

        response.close()
        return status_code, response_headers, response_body


def make_pinned_request(url: str, method: str = "GET", headers: dict | None = None,
                        body: bytes | None = None, timeout: float = 30.0, max_chars: int | None = None) -> tuple[int, dict, bytes]:
    """High-level function to make a connection-pinned HTTP request.

    Returns (status_code, headers_dict, body_bytes).
    Raises on validation failure or connection error.
    """
    from urllib.parse import urlparse
    parsed = urlparse(url)

    if parsed.scheme not in ('http', 'https'):
        raise ValueError(f"Unsupported scheme: {parsed.scheme}")

    hostname = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    path = parsed.path or '/'
    if parsed.query:
        path += '?' + parsed.query

    conn = PinnedHTTPConnection(hostname, port, timeout)
    safe, error = conn.validate_and_pin()
    if not safe:
        raise ValueError(f"SSRF protection: {error}")

    request_headers = dict(headers) if headers else {}
    request_headers.setdefault('User-Agent', 'Mozilla/5.0 (compatible; Hermes Agent)')

    # Build proper Host header preserving original hostname, not IP
    # Detect IPv6 literal using proper IP address parsing
    is_ipv6_literal = False
    if parsed.hostname:
        try:
            ip = ipaddress.ip_address(parsed.hostname)
            is_ipv6_literal = (ip.version == 6)
        except ValueError:
            # Not an IP address, so not an IPv6 literal
            pass

    # Build Host header according to RFC 7230
    default_port = 443 if parsed.scheme == "https" else 80
    include_port = port is not None and port != default_port

    if is_ipv6_literal:
        # IPv6 literals must be bracketed in Host header
        host_part = f"[{hostname}]"
    else:
        host_part = hostname

    if include_port:
        host_header = f"{host_part}:{port}"
    else:
        host_header = host_part

    # Remove any existing Host header (case-insensitive) then set canonical one
    for header in list(request_headers.keys()):
        if header.lower() == "host":
            request_headers.pop(header, None)
    request_headers["Host"] = host_header
    return conn.request(method, path, request_headers, body, use_tls=(parsed.scheme == 'https'), max_chars=max_chars)


class ValidatingRedirectHandler(urllib.request.HTTPRedirectHandler):

    """Redirect handler that validates each redirect destination before following."""

    def __init__(self, max_redirects: int, safety_check):
        self.max_redirects = max_redirects
        self.safety_check = safety_check
        self.redirect_count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.redirect_count >= self.max_redirects:
            raise urllib.error.HTTPError(req.full_url, code, f"Too many redirects ({self.max_redirects})", headers, fp)

        # Validate the redirect destination
        from urllib.parse import urlparse
        parsed = urlparse(newurl)

        # Check scheme
        if parsed.scheme not in ('http', 'https'):
            raise urllib.error.HTTPError(req.full_url, code, f"Redirect to unsupported scheme: {parsed.scheme}", headers, fp)

        # Validate destination IP
        if parsed.hostname:
            safe, reason = self.safety_check(parsed.hostname)
            if not safe:
                raise urllib.error.HTTPError(req.full_url, code, f"Redirect to unsafe destination: {reason}", headers, fp)

        self.redirect_count += 1
        return super().redirect_request(req, fp, code, msg, headers, newurl)

class HTTPFetchTool(BaseTool):
    """Fetch content from a URL via HTTP/HTTPS."""

    name = "http.fetch"
    description = "Fetch content from a URL (GET request)"
    parameters = {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "URL to fetch"},
            "timeout": {"type": "number", "description": "Timeout in seconds", "default": 30},
            "headers": {"type": "object", "description": "Optional HTTP headers", "additionalProperties": {"type": "string"}},
            "max_chars": {"type": "integer", "description": "Maximum characters to return (0 = no limit)", "default": 50000},
            "max_redirects": {
                "type": "integer",
                "description": "Maximum number of redirects to follow",
                "default": 0,
                "minimum": 0,
                "maximum": 20,
            },
        },
        "required": ["url"]
    }
    selection_phrases = ["fetch", "download", "get url", "http get", "http fetch"]

    def validate_arguments(self, arguments: dict[str, Any]) -> tuple[bool, str]:
        url = arguments.get("url")
        if url is None:
            return False, "Missing 'url' argument"
        if not isinstance(url, str):
            return False, "'url' must be a string"
        # Basic URL validation
        if not (url.startswith("http://") or url.startswith("https://")):
            return False, "'url' must start with http:// or https://"
        timeout = arguments.get("timeout", 30)
        if timeout is not None:
            if not isinstance(timeout, (int, float)) or timeout <= 0:
                return False, "'timeout' must be a positive number"
        max_chars = arguments.get("max_chars", 50000)
        if max_chars is not None:
            if not isinstance(max_chars, int) or max_chars < 0:
                return False, "'max_chars' must be a non-negative integer"
        headers = arguments.get("headers")
        if headers is not None:
            if not isinstance(headers, dict):
                return False, "'headers' must be an object"
            for k, v in headers.items():
                if not isinstance(k, str) or not isinstance(v, str):
                    return False, "Header keys and values must be strings"
        # Validate max_redirects
        # Validate max_redirects
        if "max_redirects" not in arguments:
            # Not provided, use default 0
            max_redirects = 0
        else:
            max_redirects = arguments["max_redirects"]
            if type(max_redirects) is not int:  # Reject booleans and non-integers
                return False, 'max_redirects must be an integer'
            if max_redirects < 0 or max_redirects > 20:
                return False, 'max_redirects must be between 0 and 20'
        return True, ""

    @staticmethod
    def _is_safe_destination(hostname: str) -> tuple[bool, str]:
        """Check if hostname resolves to a safe (non-private) IP address."""
        try:
            # Resolve hostname to IP addresses
            infos = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
            for info in infos:
                ip_str = info[4][0]
                ip = ipaddress.ip_address(ip_str)

                # Block loopback
                if ip.is_loopback:
                    return False, f"Loopback address not allowed: {ip_str}"

                # Block private ranges
                if ip.is_private:
                    return False, f"Private address not allowed: {ip_str}"

                # Block link-local
                if ip.is_link_local:
                    return False, f"Link-local address not allowed: {ip_str}"

                # Block multicast
                if ip.is_multicast:
                    return False, f"Multicast address not allowed: {ip_str}"

                # Block reserved
                if ip.is_reserved:
                    return False, f"Reserved address not allowed: {ip_str}"

                # Block unspecified (::, 0.0.0.0)
                if ip.is_unspecified:
                    return False, f"Unspecified address not allowed: {ip_str}"

                # Require globally routable addresses for public web fetching
                if not ip.is_global:
                    return False, f"Non-global address not allowed: {ip_str}"

            return True, ""
        except socket.gaierror:
            return False, f"Could not resolve hostname: {hostname}"
        except Exception as e:
            return False, f"Error validating destination: {e}"

    def execute(self, **kwargs) -> Observation:
        url = kwargs.get("url")
        timeout = kwargs.get("timeout", 30)
        headers = kwargs.get("headers", {})
        max_chars = kwargs.get("max_chars", 50000)
        max_redirects = kwargs.get("max_redirects", 0)  # Default: no redirects

        # Validate URL scheme - only allow http and https
        from urllib.parse import urlparse
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https'):
            return Observation.create_error(
                f"'url' must use http or https scheme, got: {parsed.scheme}",
                metadata={"url": url}
            )

        # Prepare request
        req_headers = dict(headers)
        req_headers.setdefault('User-Agent', 'Mozilla/5.0 (compatible; Hermes Agent)')

        try:
            if max_redirects <= 0:
                # No redirects - use connection-pinning for single request
                status_code, response_headers, content_bytes = make_pinned_request(
                    url, method="GET", headers=req_headers, timeout=timeout, max_chars=max_chars
                )
                content = content_bytes.decode('utf-8', errors='replace')
                content_type = response_headers.get('content-type', '')
            else:
                # With redirects - need to handle manually with validation at each step
                status_code, response_headers, content = self._execute_with_validated_redirects(
                    url, req_headers, timeout, max_chars, max_redirects
                )
                content_type = response_headers.get('content-type', '')

        except ValueError as e:
            # SSRF validation failure
            return Observation.create_error(
                str(e),
                metadata={"url": url}
            )
        except TimeoutError:
            return Observation.create_error(
                f"Request timeout after {timeout}s",
                metadata={"url": url}
            )
        except ssl.SSLError as e:
            return Observation.create_error(
                f"TLS error: {e}",
                metadata={"url": url}
            )
        except ConnectionError as e:
            return Observation.create_error(
                f"Connection error: {e}",
                metadata={"url": url}
            )
        except Exception as e:
            return Observation.create_error(
                f"Fetch failed: {e}",
                metadata={"url": url}
            )

        # Truncate if needed
        if max_chars > 0 and len(content) > max_chars:
            content = content[:max_chars] + f"\n... [truncated at {max_chars} chars]"

        # Treat 4xx and 5xx responses as errors to match prior behavior
        if 400 <= status_code < 600:
            return Observation.create_error(
                f"HTTP {status_code} error",
                payload={
                    "url": url,
                    "status_code": status_code,
                    "content_type": content_type,
                    "content": content,
                },
                metadata={
                    "url": url,
                    "status_code": status_code,
                    "size": len(content),
                }
            )

        return Observation.create_success(
            payload={
                "url": url,
                "status_code": status_code,
                "content_type": content_type,
                "content": content,
            },
            metadata={
                "url": url,
                "status_code": status_code,
                "size": len(content),
            }
        )


    def _get_normalized_origin(self, parsed_url):
        """Return normalized origin as scheme://hostname:effective_port
        where effective_port is the actual port or default for scheme (80 for HTTP, 443 for HTTPS).
        """
        scheme = parsed_url.scheme
        hostname = parsed_url.hostname
        port = parsed_url.port
        if port is None:
            port = 443 if scheme == "https" else 80
        return f"{scheme}://{hostname}:{port}"
    def _execute_with_validated_redirects(self, url: str, headers: dict,
                                            timeout: float, max_chars: int,
                                            max_redirects: int) -> tuple[int, dict, str]:
        """Execute request with validated redirects.

        Manually follows redirects up to max_redirects, validating each destination
        before connecting. Uses connection-pinning for each hop.
        """
        from urllib.parse import urlparse, urljoin

        # Compute the original origin for sensitive header filtering
        original_parsed = urlparse(url)
        original_origin = self._get_normalized_origin(original_parsed)
        current_url = url
        current_headers = dict(headers)  # Start with a copy of user headers
        redirect_count = 0

        while redirect_count <= max_redirects:
            parsed = urlparse(current_url)

            # Validate redirect destination
            safe, reason = self._is_safe_destination(parsed.hostname)
            if not safe:
                raise ValueError(f"Redirect to unsafe destination: {reason}")

            if parsed.scheme not in ('http', 'https'):
                raise ValueError(f"Redirect to unsupported scheme: {parsed.scheme}")

            # Prepare headers for this hop - don't forward sensitive headers to other origins
            hop_headers = dict(current_headers)
            current_parsed = urlparse(current_url)
            current_origin = self._get_normalized_origin(current_parsed)
            if current_origin != original_origin:
                # Remove headers that should not be forwarded to other origins (case-insensitive)
                sensitive_headers = {'authorization', 'cookie', 'x-api-key', 'api-key', 'x-auth-token', 'authentication', 'proxy-authorization'}
                sensitive_lower = {s.lower() for s in sensitive_headers}
                for header in list(hop_headers.keys()):
                    if header.lower() in sensitive_lower:
                        hop_headers.pop(header, None)

            # Make request to validated destination
            try:
                status_code, response_headers, content_bytes = make_pinned_request(
                    current_url, method="GET", headers=hop_headers, timeout=timeout, max_chars=max_chars
                )
            except ValueError as e:
                raise ValueError(f"SSRF protection on redirect: {e}")

            content = content_bytes.decode('utf-8', errors='replace')
            content_type = response_headers.get('content-type', '')

            # Check for redirect
            if status_code in (301, 302, 303, 307, 308):
                location = response_headers.get('location')
                if not location:
                    # No location header, return current response
                    break

                # Resolve relative redirects
                next_url = urljoin(current_url, location)

                # Reject HTTPS-to-HTTP downgrades by default (unconditionally)
                parsed_current = urlparse(current_url)
                next_parsed = urlparse(next_url)
                if parsed_current.scheme == 'https' and next_parsed.scheme == 'http':
                    raise ValueError(f"HTTPS-to-HTTP redirect not allowed: {current_url} -> {next_url}")

                # Update current_url for next iteration
                current_url = next_url
                # Carry forward the headers (possibly stripped) for the next hop
                current_headers = hop_headers
                redirect_count += 1
                if redirect_count > max_redirects:
                    raise ValueError(f"Too many redirects ({max_redirects})")
                continue

            # Not a redirect, return response
            break

        return status_code, response_headers, content
class WebSearchTool(BaseTool):
    """Search the web using a search API (DuckDuckGo HTML fallback)."""

    name = "web.search"
    description = "Search the web for information"
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query"},
            "max_results": {"type": "integer", "description": "Maximum results to return", "default": 10},
        },
        "required": ["query"]
    }
    selection_phrases = ["search web", "web search", "search internet", "google search", "duckduckgo"]

    def validate_arguments(self, arguments: dict[str, Any]) -> tuple[bool, str]:
        query = arguments.get("query")
        if query is None:
            return False, "Missing 'query' argument"
        if not isinstance(query, str) or not query.strip():
            return False, "'query' must be a non-empty string"
        max_results = arguments.get("max_results", 10)
        if max_results is not None:
            if not isinstance(max_results, int) or max_results <= 0:
                return False, "'max_results' must be a positive integer"
        return True, ""

    def execute(self, **kwargs) -> Observation:
        query = kwargs.get("query")
        max_results = kwargs.get("max_results", 10)

        # Use DuckDuckGo HTML as a free search fallback
        search_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"

        # Validate URL scheme - only allow http and https (defense in depth)
        from urllib.parse import urlparse
        parsed = urlparse(search_url)
        if parsed.scheme not in ('http', 'https'):
            return Observation.create_error(
                f"Invalid search URL scheme: {parsed.scheme}",
                metadata={"url": search_url}
            )

        # SSRF protection: validate destination is not internal/private (defense in depth)
        if parsed.hostname:
            safe, reason = HTTPFetchTool._is_safe_destination(parsed.hostname)
            if not safe:
                return Observation.create_error(
                    f"Unsafe destination: {reason}",
                    metadata={"url": search_url, "hostname": parsed.hostname}
                )

        req_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        try:
            # Use connection-pinning for search request (no redirects for search)
            status_code, response_headers, content_bytes = make_pinned_request(
                search_url, method="GET", headers=req_headers, timeout=15
            )
            html = content_bytes.decode('utf-8', errors='replace')
        except ValueError as e:
            return Observation.create_error(
                str(e),
                metadata={"url": search_url}
            )
        except TimeoutError:
            return Observation.create_error(
                "Search request timeout after 15s",
                metadata={"url": search_url}
            )
        except ssl.SSLError as e:
            return Observation.create_error(
                f"TLS error: {e}",
                metadata={"url": search_url}
            )
        except ConnectionError as e:
            return Observation.create_error(
                f"Connection error: {e}",
                metadata={"url": search_url}
            )
        except Exception as e:
            return Observation.create_error(
                f"Search failed: {e}",
                metadata={"url": search_url}
            )

        # Check for CAPTCHA/challenge page
        if "anomaly-modal" in html or "bots use DuckDuckGo" in html:
            return Observation.create_error(
                "Search temporarily unavailable: DuckDuckGo is showing a CAPTCHA challenge. "
                "This is a known limitation of the free HTML interface. "
                "Consider using a proper search API (Google, Bing, SerpAPI) for production use."
            )

        # Parse HTML for results (simplified regex-based extraction)
        result_patterns = [
            r'class="result__snippet">([^<]+)</a>',
            r'class="result__snippet">([^<]+)</span>',
            r'data-result="snippet">([^<]+)</a>',
            r'data-result="snippet">([^<]+)</span>',
            r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>([^<]+)</a>',
        ]

        url_patterns = [
            r'class="result__url">([^<]+)</a>',
            r'class="result__url">([^<]+)</span>',
            r'data-result="url">([^<]+)</a>',
            r'data-result="url">([^<]+)</span>',
        ]

        snippets = []
        urls = []

        # Try each pattern until we find matches
        for pattern in result_patterns:
            snippets = re.findall(pattern, html)
            if snippets:
                break

        for pattern in url_patterns:
            urls = re.findall(pattern, html)
            if urls:
                break

        # If still no results, try more generic patterns
        if not snippets:
            generic_pattern = r'<a[^>]*class="[^"]*result[^"]*"[^>]*>([^<]{20,})</a>'
            snippets = re.findall(generic_pattern, html)

        if not urls:
            generic_url_pattern = r'<a[^>]*class="[^"]*result__url[^"]*"[^>]*>([^<]+)</a>'
            urls = re.findall(generic_url_pattern, html)

        results = []
        for i, (snippet, url) in enumerate(zip(snippets, urls)):
            if i >= max_results:
                break
            results.append({
                "title": snippet[:100],
                "snippet": snippet,
                "url": url.strip()
            })

        # If parsing failed, return basic info
        if not results:
            return Observation.create_error(
                "Search completed but no structured results extracted. "
                "DuckDuckGo's HTML structure may have changed. "
                "Consider using a proper search API (Google, Bing, SerpAPI) for production use."
            )

        # Format results
        return Observation.create_success(
            payload={
                "query": query,
                "results": results,
            },
            metadata={
                "query": query,
                "result_count": len(results),
            }
        )


def register_web_tools(registry, executor):
    """Register web tools with the tool registry."""
    tools = [
        HTTPFetchTool(),
        WebSearchTool(),
    ]
    for tool in tools:
        registry.register(tool)
