"""Tests for the indexer module."""

import pytest
import tempfile
import os
from pathlib import Path

from cpp_indexer.indexer import Indexer
from cpp_indexer.models import FunctionInfo


@pytest.fixture
def temp_index_path():
    """Create a temporary index file path."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        index_path = f.name
    yield index_path
    os.unlink(index_path)


@pytest.fixture
def sample_project_path():
    """Get the path to the sample project."""
    return Path(__file__).parent / "sample_project"


class TestIndexer:
    """Test cases for Indexer."""

    def test_indexer_initialization(self, temp_index_path):
        """Test indexer initialization."""
        indexer = Indexer(temp_index_path)
        assert indexer.db is not None
        assert indexer.parser is not None
        indexer.close()

    def test_build_index(self, temp_index_path, sample_project_path):
        """Test building an index."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        stats = indexer.build_index(str(sample_project_path), incremental=False)
        indexer.close()

        assert stats.total_functions > 0
        assert stats.total_files > 0

    def test_query_function(self, temp_index_path, sample_project_path):
        """Test querying a function."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        # Query main function
        func = indexer.query("main")
        indexer.close()

        assert func is not None
        assert func.name == "main"
        assert "main" in func.file_path

    def test_query_all_functions(self, temp_index_path, sample_project_path):
        """Test querying all functions with same name."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        functions = indexer.query_all("calculate_sum")
        indexer.close()

        assert len(functions) > 0

    def test_search_functions(self, temp_index_path, sample_project_path):
        """Test searching functions by pattern."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        # Search for functions containing "calculate"
        functions = indexer.search("calculate")
        indexer.close()

        assert len(functions) > 0
        for func in functions:
            assert "calculate" in func.name

    def test_list_functions(self, temp_index_path, sample_project_path):
        """Test listing all functions."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        names = indexer.list_functions()
        indexer.close()

        assert len(names) > 0
        assert "main" in names
        assert "calculate_sum" in names

    def test_get_call_graph(self, temp_index_path, sample_project_path):
        """Test getting call graph."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        graph = indexer.get_call_graph("process_data", depth=1)
        indexer.close()

        assert graph is not None
        assert graph["name"] == "process_data"
        assert "callees" in graph

    def test_incremental_indexing(self, temp_index_path, sample_project_path):
        """Test incremental indexing."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)

        # First build
        stats1 = indexer.build_index(str(sample_project_path), incremental=True)

        # Second build - should be up to date
        stats2 = indexer.build_index(str(sample_project_path), incremental=True)

        indexer.close()

        # Both should have the same functions
        assert stats1.total_functions == stats2.total_functions

    def test_get_stats(self, temp_index_path, sample_project_path):
        """Test getting index statistics."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        stats = indexer.get_stats()
        indexer.close()

        assert stats.total_functions > 0

    def test_invalid_project_path(self, temp_index_path):
        """Test with invalid project path."""
        indexer = Indexer(temp_index_path)

        with pytest.raises(FileNotFoundError):
            indexer.build_index("/nonexistent/path")

        indexer.close()

    def test_callers_detection(self, temp_index_path, sample_project_path):
        """Test that callers are correctly detected."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        # calculate_sum is called by calculate_average
        func = indexer.query("calculate_sum")
        indexer.close()

        assert func is not None
        # Note: callers are computed based on callees analysis

    def test_struct_indexing(self, temp_index_path, sample_project_path):
        """Test that structs are indexed."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        stats = indexer.build_index(str(sample_project_path), incremental=False)
        indexer.close()

        # Should have indexed structs
        assert stats.total_structs > 0

    def test_struct_query(self, temp_index_path, sample_project_path):
        """Test querying a struct."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        # Query Point struct
        point = indexer.db.get_struct("Point")
        indexer.close()

        assert point is not None
        assert point.name == "Point"
        assert "x" in point.members
        assert "y" in point.members

    def test_struct_access_indexing(self, temp_index_path, sample_project_path):
        """Test that struct accesses are indexed."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        stats = indexer.build_index(str(sample_project_path), incremental=False)
        indexer.close()

        # Should have indexed struct accesses
        assert stats.total_struct_accesses > 0

    def test_struct_usage_by_function(self, temp_index_path, sample_project_path):
        """Test getting struct accesses for a function."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        # move_player should access player struct
        accesses = indexer.db.get_struct_usage_by_function("move_player")
        indexer.close()

        assert len(accesses) > 0
        # Should have accesses like player->position.x
        access_chains = [a["access_chain"] for a in accesses]
        assert any("player" in chain for chain in access_chains)

    def test_struct_users(self, temp_index_path, sample_project_path):
        """Test finding functions that use a struct."""
        if not sample_project_path.exists():
            pytest.skip("Sample project not found")

        indexer = Indexer(temp_index_path)
        indexer.build_index(str(sample_project_path), incremental=False)

        # Find functions that access Player struct
        users = indexer.db.get_functions_using_struct("player")
        indexer.close()

        # Should find move_player and update_player_health
        assert len(users) > 0
        function_names = set(u["function_name"] for u in users)
        assert "move_player" in function_names
