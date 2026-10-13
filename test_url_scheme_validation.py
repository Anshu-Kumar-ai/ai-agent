"""
Test for URL scheme validation in local.py and web_tools.py.
"""

import pytest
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
        
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.__enter__.return_value = mock_response
            mock_response.read.return_value = b"test content"
            mock_response.getcode.return_value = 200
            mock_response.getheader.return_value = "text/plain"
            mock_urlopen.return_value = mock_response
            
            result = tool.execute(url="http://example.com", timeout=30)
            
            # Should succeed for valid HTTP URLs
            assert result.success is True
            assert mock_urlopen.called
    
    def test_valid_https_url(self):
        """Test that HTTPS URLs are accepted."""
        tool = HTTPFetchTool()
        
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = MagicMock()
            mock_response.__enter__.return_value = mock_response
            mock_response.read.return_value = b"test content"
            mock_response.getcode.return_value = 200
            mock_response.getheader.return_value = "text/plain"
            mock_urlopen.return_value = mock_response
            
            result = tool.execute(url="https://example.com", timeout=30)
            
            # Should succeed for valid HTTPS URLs
            assert result.success is True
            assert mock_urlopen.called
    
    def test_invalid_file_scheme(self):
        """Test that file: URLs are rejected."""
        tool = HTTPFetchTool()
        
        with patch('urllib.request.urlopen') as mock_urlopen:
            result = tool.execute(url="file:///etc/passwd", timeout=30)
            
            # Should NOT attempt the connection and return error
            assert not mock_urlopen.called
            assert result.success is False
            assert "must use http or https scheme" in result.metadata.get("error", "")
    
    def test_invalid_data_scheme(self):
        """Test that data: URLs are rejected."""
        tool = HTTPFetchTool()
        
        with patch('urllib.request.urlopen') as mock_urlopen:
            result = tool.execute(url="data:text/html,<script>alert(1)</script>", timeout=30)
            
            # Should NOT attempt the connection and return error
            assert not mock_urlopen.called
            assert result.success is False
            assert "must use http or https scheme" in result.metadata.get("error", "")
    
    def test_missing_scheme(self):
        """Test that URLs without a scheme are rejected."""
        tool = HTTPFetchTool()
        
        with patch('urllib.request.urlopen') as mock_urlopen:
            result = tool.execute(url="example.com", timeout=30)
            
            # Should NOT attempt the connection and return error
            assert not mock_urlopen.called
            assert result.success is False
            assert "must use http or https scheme" in result.metadata.get("error", "")
    
    def test_ftp_scheme_rejected(self):
        """Test that FTP URLs are rejected."""
        tool = HTTPFetchTool()
        
        with patch('urllib.request.urlopen') as mock_urlopen:
            result = tool.execute(url="ftp://ftp.example.com/file.txt", timeout=30)
            
            # Should NOT attempt the connection and return error
            assert not mock_urlopen.called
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


if __name__ == "__main__":
    pytest.main([__file__, "-v"])