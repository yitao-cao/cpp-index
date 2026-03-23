"""Tests for the database module."""

import pytest
import tempfile
import os

from cpp_indexer.database import IndexDatabase
from cpp_indexer.models import FunctionInfo, StructInfo


@pytest.fixture
def temp_db():
    """Create a temporary database."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    db = IndexDatabase(db_path)
    yield db

    db.close()
    os.unlink(db_path)


class TestIndexDatabase:
    """Test cases for IndexDatabase."""

    def test_database_creation(self, temp_db):
        """Test that database is created correctly."""
        assert temp_db.conn is not None

    def test_insert_function(self, temp_db):
        """Test inserting a function."""
        func = FunctionInfo(
            name="test_func",
            file_path="/path/to/file.cpp",
            start_line=10,
            end_line=20,
            code="void test_func() {}",
            return_type="void",
            parameters="()",
            callees=["foo", "bar"],
        )

        func_id = temp_db.insert_function(func)
        assert func_id > 0

    def test_insert_functions_batch(self, temp_db):
        """Test batch inserting functions."""
        functions = [
            FunctionInfo(
                name="func1",
                file_path="/path/file.cpp",
                start_line=1,
                end_line=5,
                code="void func1() {}",
            ),
            FunctionInfo(
                name="func2",
                file_path="/path/file.cpp",
                start_line=10,
                end_line=15,
                code="void func2() {}",
            ),
        ]

        temp_db.insert_functions(functions)

        names = temp_db.list_function_names()
        assert "func1" in names
        assert "func2" in names

    def test_get_function(self, temp_db):
        """Test retrieving a function."""
        func = FunctionInfo(
            name="my_func",
            file_path="/path/to/file.cpp",
            start_line=10,
            end_line=20,
            code="int my_func() { return 42; }",
            return_type="int",
            callees=["helper"],
        )

        temp_db.insert_function(func)

        retrieved = temp_db.get_function("my_func")
        assert retrieved is not None
        assert retrieved.name == "my_func"
        assert retrieved.start_line == 10
        assert "helper" in retrieved.callees

    def test_get_function_not_found(self, temp_db):
        """Test retrieving a non-existent function."""
        result = temp_db.get_function("nonexistent")
        assert result is None

    def test_search_functions(self, temp_db):
        """Test searching functions by pattern."""
        functions = [
            FunctionInfo(
                name="get_value",
                file_path="/file.cpp",
                start_line=1,
                end_line=5,
                code="int get_value() {}",
            ),
            FunctionInfo(
                name="set_value",
                file_path="/file.cpp",
                start_line=10,
                end_line=15,
                code="void set_value() {}",
            ),
            FunctionInfo(
                name="process_data",
                file_path="/file.cpp",
                start_line=20,
                end_line=25,
                code="void process_data() {}",
            ),
        ]

        temp_db.insert_functions(functions)

        # Search for "value"
        results = temp_db.search_functions("value")
        assert len(results) == 2
        names = [f.name for f in results]
        assert "get_value" in names
        assert "set_value" in names

    def test_list_function_names(self, temp_db):
        """Test listing all function names."""
        functions = [
            FunctionInfo(
                name="alpha",
                file_path="/file.cpp",
                start_line=1,
                end_line=5,
                code="void alpha() {}",
            ),
            FunctionInfo(
                name="beta",
                file_path="/file.cpp",
                start_line=10,
                end_line=15,
                code="void beta() {}",
            ),
        ]

        temp_db.insert_functions(functions)

        names = temp_db.list_function_names()
        assert names == ["alpha", "beta"]

    def test_definition_vs_declaration(self, temp_db):
        """Test that definitions are preferred over declarations."""
        # Insert declaration first
        decl = FunctionInfo(
            name="my_func",
            file_path="/header.h",
            start_line=1,
            end_line=1,
            code="int my_func();",
            is_definition=False,
        )
        temp_db.insert_function(decl)

        # Insert definition
        defn = FunctionInfo(
            name="my_func",
            file_path="/source.cpp",
            start_line=10,
            end_line=20,
            code="int my_func() { return 0; }",
            is_definition=True,
        )
        temp_db.insert_function(defn)

        # Should get the definition
        result = temp_db.get_function("my_func")
        assert result.is_definition
        assert result.file_path == "/source.cpp"

    def test_get_stats(self, temp_db):
        """Test getting database statistics."""
        functions = [
            FunctionInfo(
                name="func1",
                file_path="/file.cpp",
                start_line=1,
                end_line=5,
                code="void func1() {}",
                is_definition=True,
            ),
            FunctionInfo(
                name="func2",
                file_path="/header.h",
                start_line=10,
                end_line=10,
                code="void func2();",
                is_definition=False,
            ),
        ]

        temp_db.insert_functions(functions)
        temp_db.mark_file_parsed("/file.cpp", 1234567890.0)
        temp_db.mark_file_parsed("/header.h", 1234567890.0)

        stats = temp_db.get_stats()
        assert stats.total_functions == 2
        assert stats.total_definitions == 1
        assert stats.total_declarations == 1

    def test_file_tracking(self, temp_db):
        """Test file modification tracking."""
        file_path = "/path/to/file.cpp"
        mtime = 1234567890.0

        temp_db.mark_file_parsed(file_path, mtime)

        # Same mtime - should be up to date
        assert temp_db.is_file_up_to_date(file_path, mtime)

        # Newer mtime - should not be up to date
        assert not temp_db.is_file_up_to_date(file_path, mtime + 100)

    def test_remove_file_functions(self, temp_db):
        """Test removing functions for a specific file."""
        functions = [
            FunctionInfo(
                name="func1",
                file_path="/file1.cpp",
                start_line=1,
                end_line=5,
                code="void func1() {}",
            ),
            FunctionInfo(
                name="func2",
                file_path="/file2.cpp",
                start_line=10,
                end_line=15,
                code="void func2() {}",
            ),
        ]

        temp_db.insert_functions(functions)

        # Remove functions from file1
        temp_db.remove_file_functions("/file1.cpp")

        names = temp_db.list_function_names()
        assert "func1" not in names
        assert "func2" in names

    def test_clear(self, temp_db):
        """Test clearing the database."""
        func = FunctionInfo(
            name="test",
            file_path="/file.cpp",
            start_line=1,
            end_line=5,
            code="void test() {}",
        )

        temp_db.insert_function(func)
        temp_db.mark_file_parsed("/file.cpp", 1234567890.0)

        temp_db.clear()

        assert temp_db.get_function("test") is None
        assert len(temp_db.list_function_names()) == 0

    def test_metadata(self, temp_db):
        """Test metadata storage."""
        temp_db.set_metadata("project_path", "/my/project")
        temp_db.set_metadata("version", "1.0.0")

        assert temp_db.get_metadata("project_path") == "/my/project"
        assert temp_db.get_metadata("version") == "1.0.0"
        assert temp_db.get_metadata("nonexistent") is None

    def test_insert_struct(self, temp_db):
        """Test inserting a struct."""
        struct = StructInfo(
            name="Point",
            file_path="/path/to/file.h",
            start_line=1,
            end_line=5,
            members={"x": "int", "y": "int"},
            code="struct Point { int x; int y; };",
        )

        struct_id = temp_db.insert_struct(struct)
        assert struct_id > 0

    def test_get_struct(self, temp_db):
        """Test retrieving a struct."""
        struct = StructInfo(
            name="Player",
            file_path="/path/to/file.h",
            start_line=10,
            end_line=15,
            members={"name": "char*", "health": "int"},
            nested_structs=["Point"],
            code="struct Player { char* name; int health; struct Point pos; };",
        )

        temp_db.insert_struct(struct)

        retrieved = temp_db.get_struct("Player")
        assert retrieved is not None
        assert retrieved.name == "Player"
        assert "name" in retrieved.members
        assert "health" in retrieved.members
        assert "Point" in retrieved.nested_structs

    def test_get_struct_case_insensitive(self, temp_db):
        """Test that struct lookup is case insensitive."""
        struct = StructInfo(
            name="MyStruct",
            file_path="/path/to/file.h",
            start_line=1,
            end_line=5,
            members={},
        )

        temp_db.insert_struct(struct)

        # Should find it with different case
        retrieved = temp_db.get_struct("mystruct")
        assert retrieved is not None
        assert retrieved.name == "MyStruct"

    def test_insert_struct_access(self, temp_db):
        """Test inserting struct access patterns."""
        temp_db.insert_struct_access(
            access_chain=["player", "position", "x"],
            file_path="/path/to/file.cpp",
            line_number=42,
            function_name="update_player",
        )

        accesses = temp_db.get_struct_accesses("player")
        assert len(accesses) == 1
        assert accesses[0]["access_chain"] == "player.position.x"
        assert accesses[0]["line_number"] == 42
        assert accesses[0]["function_name"] == "update_player"

    def test_get_struct_usage_by_function(self, temp_db):
        """Test getting struct accesses for a function."""
        temp_db.insert_struct_access(
            access_chain=["player", "health"],
            file_path="/file.cpp",
            line_number=10,
            function_name="damage_player",
        )
        temp_db.insert_struct_access(
            access_chain=["player", "position", "x"],
            file_path="/file.cpp",
            line_number=11,
            function_name="damage_player",
        )
        temp_db.insert_struct_access(
            access_chain=["enemy", "health"],
            file_path="/file.cpp",
            line_number=20,
            function_name="update_enemy",
        )

        accesses = temp_db.get_struct_usage_by_function("damage_player")
        assert len(accesses) == 2

        accesses = temp_db.get_struct_usage_by_function("update_enemy")
        assert len(accesses) == 1

    def test_get_functions_using_struct(self, temp_db):
        """Test finding functions that use a specific struct."""
        temp_db.insert_struct_access(
            access_chain=["player", "health"],
            file_path="/file.cpp",
            line_number=10,
            function_name="damage_player",
        )
        temp_db.insert_struct_access(
            access_chain=["player", "position"],
            file_path="/file.cpp",
            line_number=20,
            function_name="move_player",
        )
        temp_db.insert_struct_access(
            access_chain=["enemy", "health"],
            file_path="/file.cpp",
            line_number=30,
            function_name="update_enemy",
        )

        users = temp_db.get_functions_using_struct("player")
        assert len(users) == 2
        function_names = [u["function_name"] for u in users]
        assert "damage_player" in function_names
        assert "move_player" in function_names
        assert "update_enemy" not in function_names

    def test_get_all_structs(self, temp_db):
        """Test listing all structs."""
        structs = [
            StructInfo(name="Point", file_path="/a.h", start_line=1, end_line=3, members={"x": "int"}),
            StructInfo(name="Player", file_path="/b.h", start_line=1, end_line=5, members={"name": "char*"}),
        ]

        for s in structs:
            temp_db.insert_struct(s)

        all_structs = temp_db.get_all_structs()
        assert len(all_structs) == 2
        names = [s.name for s in all_structs]
        assert "Point" in names
        assert "Player" in names
