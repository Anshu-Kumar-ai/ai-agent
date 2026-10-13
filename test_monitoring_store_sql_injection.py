"""
SQL Regression Tests for Monitoring Store
Tests SQL injection protection in app/monitoring/store.py
"""

import pytest
from datetime import datetime, timedelta
import tempfile
import os
from app.monitoring.store import MonitoringStore
from app.monitoring.events import EventType, MonitorEvent


class TestMonitoringStoreSQLInjection:
    """Test that SQL injection attempts are properly handled."""
    
    @pytest.fixture
    def store(self):
        """Create a MonitoringStore with temporary file database."""
        # Use a temporary file instead of :memory: because SQLite :memory: 
        # creates a new database for each connection
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        store = MonitoringStore(db_path)
        yield store
        # Cleanup
        try:
            os.unlink(db_path)
        except:
            pass
    
    @pytest.fixture
    def store_with_data(self, store):
        """Create a store with some test data."""
        # Insert some test events
        now = datetime.utcnow()
        events = [
            MonitorEvent(
                event_id="evt-1",
                timestamp=now.isoformat() + "Z",
                event_type=EventType.PROVIDER_REQUEST.value,
                task_id="task-1",
                session_id="session-1",
                provider="openai",
                model="gpt-4",
                duration_ms=100.0,
                success=True,
                error_type=None,
                metadata={"test": "data"}
            ),
            MonitorEvent(
                event_id="evt-2",
                timestamp=now.isoformat() + "Z",
                event_type=EventType.PROVIDER_SUCCESS.value,
                task_id="task-1",
                session_id="session-1",
                provider="openai",
                model="gpt-4",
                duration_ms=100.0,
                success=True,
                error_type=None,
                metadata={"test": "data"}
            ),
            MonitorEvent(
                event_id="evt-3",
                timestamp=now.isoformat() + "Z",
                event_type=EventType.TOOL_STARTED.value,
                task_id="task-1",
                session_id="session-1",
                tool="shell",
                duration_ms=50.0,
                success=True,
                error_type=None,
                metadata={}
            ),
            MonitorEvent(
                event_id="evt-4",
                timestamp=now.isoformat() + "Z",
                event_type=EventType.TOOL_COMPLETED.value,
                task_id="task-1",
                session_id="session-1",
                tool="shell",
                duration_ms=50.0,
                success=True,
                error_type=None,
                metadata={}
            ),
            MonitorEvent(
                event_id="evt-5",
                timestamp=now.isoformat() + "Z",
                event_type=EventType.PERMISSION_REQUESTED.value,
                task_id="task-1",
                session_id="session-1",
                duration_ms=None,
                success=None,
                error_type=None,
                metadata={"operation": "shell"}
            ),
            MonitorEvent(
                event_id="evt-6",
                timestamp=now.isoformat() + "Z",
                event_type=EventType.TASK_STARTED.value,
                task_id="task-1",
                session_id="session-1",
                duration_ms=None,
                success=None,
                error_type=None,
                metadata={}
            ),
        ]
        for event in events:
            store.insert_event(event)
        return store
    
    def test_query_events_normal(self, store_with_data):
        """Test normal query_events works."""
        results = store_with_data.query_events()
        assert isinstance(results, list)
        assert len(results) == 6
    
    def test_query_events_with_filters(self, store_with_data):
        """Test query_events with various filters."""
        # Filter by provider
        results = store_with_data.query_events(provider="openai")
        assert len(results) == 2
        
        # Filter by tool
        results = store_with_data.query_events(tool="shell")
        assert len(results) == 2
        
        # Filter by event_type
        results = store_with_data.query_events(event_type=EventType.PROVIDER_REQUEST.value)
        assert len(results) == 1
    
    def test_query_events_sql_injection_in_provider(self, store_with_data):
        """Test SQL injection attempt via provider field."""
        # This should be treated as data, not SQL
        results = store_with_data.query_events(provider="openai'; DROP TABLE events; --")
        # Should return empty list, not crash or delete data
        assert isinstance(results, list)
        assert len(results) == 0
        
        # Verify original data still exists
        results = store_with_data.query_events(provider="openai")
        assert len(results) == 2
    
    def test_query_events_sql_injection_in_tool(self, store_with_data):
        """Test SQL injection attempt via tool field."""
        results = store_with_data.query_events(tool="shell' OR '1'='1")
        assert isinstance(results, list)
        assert len(results) == 0
        
        # Verify original data still exists
        results = store_with_data.query_events(tool="shell")
        assert len(results) == 2
    
    def test_query_events_sql_injection_in_task_id(self, store_with_data):
        """Test SQL injection attempt via task_id field."""
        results = store_with_data.query_events(task_id="task-1' OR '1'='1")
        assert isinstance(results, list)
        assert len(results) == 0
        
        results = store_with_data.query_events(task_id="task-1")
        assert len(results) == 6
    
    def test_query_events_sql_injection_in_session_id(self, store_with_data):
        """Test SQL injection attempt via session_id field."""
        results = store_with_data.query_events(session_id="session-1' UNION SELECT * FROM events --")
        assert isinstance(results, list)
        assert len(results) == 0
    
    def test_query_events_quotes_and_metacharacters(self, store_with_data):
        """Test various quotes and SQL metacharacters."""
        test_values = [
            "'",
            '"',
            "'; --",
            '" OR "1"="1',
            "'; DROP TABLE events; --",
            "' OR '1'='1' --",
            "admin'--",
            "'; INSERT INTO events VALUES ('hack', '', '', '', '', '', '', '', '', '', '', ''); --",
        ]
        
        for val in test_values:
            # Each should be treated as literal data
            results = store_with_data.query_events(provider=val)
            assert isinstance(results, list)
            # Should not crash and should return empty (no matching provider)
            assert len(results) == 0
            
            # Verify data integrity
            results = store_with_data.query_events(provider="openai")
            assert len(results) == 2
    
    def test_get_provider_stats_normal(self, store_with_data):
        """Test get_provider_stats returns expected structure."""
        stats = store_with_data.get_provider_stats()
        assert isinstance(stats, dict)
        assert "openai" in stats
        assert stats["openai"]["requests"] == 1
        assert stats["openai"]["successes"] == 1
        assert stats["openai"]["success_rate"] == 1.0
    
    def test_get_provider_stats_with_injection_attempt(self, store_with_data):
        """Test get_provider_stats not affected by SQL in time filters."""
        # Time parameters use parameterized queries, so injection not possible
        # But test that it works correctly
        now = datetime.utcnow()
        stats = store_with_data.get_provider_stats(start_time=now - timedelta(hours=1))
        assert "openai" in stats
    
    def test_get_tool_stats_normal(self, store_with_data):
        """Test get_tool_stats returns expected structure."""
        stats = store_with_data.get_tool_stats()
        assert isinstance(stats, dict)
        assert "shell" in stats
        assert stats["shell"]["invocations"] == 1
        assert stats["shell"]["successes"] == 1
        assert stats["shell"]["failure_rate"] == 0.0
    
    def test_get_permission_stats_normal(self, store_with_data):
        """Test get_permission_stats returns expected structure."""
        stats = store_with_data.get_permission_stats()
        assert isinstance(stats, dict)
        assert stats["requested"] == 1
        assert stats["granted"] == 0
        assert stats["denied"] == 0
    
    def test_get_task_stats_normal(self, store_with_data):
        """Test get_task_stats returns expected structure."""
        stats = store_with_data.get_task_stats()
        assert isinstance(stats, dict)
        assert stats["total_started"] == 1
        assert stats["completed"] == 0
        assert stats["failed"] == 0
        assert stats["success_rate"] == 0.0
    
    def test_get_overview_normal(self, store_with_data):
        """Test get_overview returns expected structure."""
        overview = store_with_data.get_overview()
        assert isinstance(overview, dict)
        assert overview["total_events"] == 6
        assert overview["unique_tasks"] == 1
        assert overview["unique_sessions"] == 1
        assert "provider_health" in overview
        assert "permission_approval_rate" in overview
    
    def test_query_events_does_not_modify_unrelated_data(self, store_with_data):
        """Verify injection attempts don't modify unrelated records."""
        # Count total events before
        initial_count = store_with_data.get_event_count()
        assert initial_count == 6
        
        # Try various injection attempts
        store_with_data.query_events(provider="'; DELETE FROM events; --")
        store_with_data.query_events(tool="' OR '1'='1")
        store_with_data.query_events(task_id="'; UPDATE events SET tool='hacked'; --")
        
        # Count should remain unchanged
        final_count = store_with_data.get_event_count()
        assert final_count == initial_count
        
        # Original data should be intact
        results = store_with_data.query_events(provider="openai")
        assert len(results) == 2
        assert results[0].provider == "openai"
    
    def test_provider_filtering_preserves_correct_counts(self, store_with_data):
        """Test that provider stats correctly filter by event_type."""
        # Only PROVIDER_REQUEST should count as requests
        # Only PROVIDER_SUCCESS should count as successes
        stats = store_with_data.get_provider_stats()
        assert stats["openai"]["requests"] == 1  # 1 PROVIDER_REQUEST
        assert stats["openai"]["successes"] == 1  # 1 PROVIDER_SUCCESS
        assert stats["openai"]["failures"] == 0  # 0 PROVIDER_FAILURE
    
    def test_tool_filtering_preserves_correct_counts(self, store_with_data):
        """Test that tool stats correctly filter by event_type."""
        stats = store_with_data.get_tool_stats()
        assert stats["shell"]["invocations"] == 1  # 1 TOOL_STARTED
        assert stats["shell"]["successes"] == 1  # 1 TOOL_COMPLETED
        assert stats["shell"]["failures"] == 0  # 0 TOOL_FAILED


if __name__ == "__main__":
    pytest.main([__file__, "-v"])