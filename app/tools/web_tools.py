"""Web and HTTP tools for the AI agent.

Provides safe HTTP operations and web search capabilities.
"""

import urllib.error
import urllib.parse
import urllib.request
import re
import ipaddress
import socket
from typing import Any

from app.tools.base import BaseTool
from app.core.state.observation import Observation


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

        # SSRF protection: validate destination is not internal/private
        if parsed.hostname:
            safe, reason = self._is_safe_destination(parsed.hostname)
            if not safe:
                return Observation.create_error(
                    f"Unsafe destination: {reason}",
                    metadata={"url": url, "hostname": parsed.hostname}
                )

        # Prepare request
        req = urllib.request.Request(url, headers=headers)

        # Handle redirects based on max_redirects parameter
        if max_redirects <= 0:
            # Disable redirects completely by using a custom opener
            class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
                def http_error_302(self, req, fp, code, msg, headers):
                    raise urllib.error.HTTPError(req.full_url, code, "Redirect not allowed (HTTP 302)", headers, fp)
                def http_error_301(self, req, fp, code, msg, headers):
                    raise urllib.error.HTTPError(req.full_url, code, "Redirect not allowed (HTTP 301)", headers, fp)
                def http_error_303(self, req, fp, code, msg, headers):
                    raise urllib.error.HTTPError(req.full_url, code, "Redirect not allowed (HTTP 303)", headers, fp)
                def http_error_307(self, req, fp, code, msg, headers):
                    raise urllib.error.HTTPError(req.full_url, code, "Redirect not allowed (HTTP 307)", headers, fp)
                def http_error_308(self, req, fp, code, msg, headers):
                    raise urllib.error.HTTPError(req.full_url, code, "Redirect not allowed (HTTP 308)", headers, fp)
            
            opener = urllib.request.build_opener(NoRedirectHandler())
            
            try:
                with opener.open(req, timeout=timeout) as response:
                    content = response.read().decode('utf-8', errors='replace')
                    status_code = response.getcode()
                    content_type = response.getheader('Content-Type', '')
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308):
                    return Observation.create_error(
                        f"Redirect not allowed (HTTP {e.code}): {e.reason}",
                        metadata={"status_code": e.code, "url": url, "redirect_location": e.headers.get("Location", "")}
                    )
                return Observation.create_error(
                    f"HTTP {e.code}: {e.reason}",
                    metadata={"status_code": e.code, "url": url}
                )
            except urllib.error.URLError as e:
                return Observation.create_error(
                    f"URL error: {e.reason}",
                    metadata={"url": url}
                )
            except Exception as e:
                return Observation.create_error(
                    f"Fetch failed: {e}",
                    metadata={"url": url}
                )
        else:
            # Limited redirect loop with validation at each step
            opener = urllib.request.build_opener(ValidatingRedirectHandler(max_redirects, self._is_safe_destination))
            
            try:
                with opener.open(req, timeout=timeout) as response:
                    content = response.read().decode('utf-8', errors='replace')
                    status_code = response.getcode()
                    content_type = response.getheader('Content-Type', '')
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308):
                    return Observation.create_error(
                        f"Redirect not allowed (HTTP {e.code}): {e.reason}",
                        metadata={"status_code": e.code, "url": url, "redirect_location": e.headers.get("Location", "")}
                    )
                return Observation.create_error(
                    f"HTTP {e.code}: {e.reason}",
                    metadata={"status_code": e.code, "url": url}
                )
            except urllib.error.URLError as e:
                return Observation.create_error(
                    f"URL error: {e.reason}",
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

        req = urllib.request.Request(
            search_url,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                html = response.read().decode('utf-8', errors='replace')
        except Exception as e:
            return Observation.create_error(
                f"Search failed: {e}"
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
