"""Tests for the parser module."""

import pytest
from pathlib import Path

from cpp_indexer.parser import CppParser
from cpp_indexer.models import FunctionInfo


# Sample C code for testing
SAMPLE_C_CODE = """
#include <stdio.h>

int add(int a, int b) {
    return a + b;
}

void print_hello(void) {
    printf("Hello, World!\\n");
}

int main(int argc, char** argv) {
    int result = add(1, 2);
    print_hello();
    return 0;
}
"""

# Sample C++ code for testing
SAMPLE_CPP_CODE = """
#include <iostream>
#include <string>
#include <vector>

namespace myapp {

class Calculator {
public:
    int add(int a, int b) {
        return a + b;
    }

    int multiply(int a, int b);
};

int Calculator::multiply(int a, int b) {
    return a * b;
}

void process(const std::vector<int>& data) {
    for (int val : data) {
        std::cout << val << std::endl;
    }
}

template<typename T>
T maximum(T a, T b) {
    return (a > b) ? a : b;
}

} // namespace myapp

int main() {
    myapp::Calculator calc;
    int result = calc.add(1, 2);
    return 0;
}
"""

# Sample code with structs
SAMPLE_STRUCT_CODE = """
struct Point {
    int x;
    int y;
};

struct Player {
    char name[64];
    int health;
    struct Point position;
};

typedef struct {
    float r;
    float g;
    float b;
} Color;

void move_player(struct Player* player, int dx, int dy) {
    player->position.x += dx;
    player->position.y += dy;
    player->health -= 1;
}

int get_point_sum(struct Point* p) {
    return p->x + p->y;
}
"""


@pytest.fixture
def parser():
    """Create a parser instance."""
    return CppParser()


@pytest.fixture
def sample_c_file(tmp_path):
    """Create a sample C file."""
    file_path = tmp_path / "test.c"
    file_path.write_text(SAMPLE_C_CODE)
    return str(file_path)


@pytest.fixture
def sample_cpp_file(tmp_path):
    """Create a sample C++ file."""
    file_path = tmp_path / "test.cpp"
    file_path.write_text(SAMPLE_CPP_CODE)
    return str(file_path)


class TestCppParser:
    """Test cases for CppParser."""

    def test_parser_initialization(self, parser):
        """Test that parser initializes correctly."""
        assert parser.c_language is not None
        assert parser.cpp_language is not None
        assert parser.c_parser is not None
        assert parser.cpp_parser is not None

    def test_is_source_file(self, parser):
        """Test source file detection."""
        assert parser.is_source_file("test.c")
        assert parser.is_source_file("test.cpp")
        assert parser.is_source_file("test.h")
        assert parser.is_source_file("test.hpp")
        assert parser.is_source_file("test.cc")
        assert parser.is_source_file("test.cxx")
        assert not parser.is_source_file("test.py")
        assert not parser.is_source_file("test.java")

    def test_parse_c_file(self, parser, sample_c_file):
        """Test parsing a C file."""
        functions = parser.parse_file(sample_c_file)

        assert len(functions) >= 3  # add, print_hello, main

        # Check function names
        func_names = [f.name for f in functions]
        assert "add" in func_names
        assert "print_hello" in func_names
        assert "main" in func_names

    def test_parse_cpp_file(self, parser, sample_cpp_file):
        """Test parsing a C++ file."""
        functions = parser.parse_file(sample_cpp_file)

        assert len(functions) >= 2  # At least some functions

        # Check that we get function definitions
        func_names = [f.name for f in functions]
        # main should be there
        assert "main" in func_names

    def test_function_info_properties(self, parser, sample_c_file):
        """Test FunctionInfo properties."""
        functions = parser.parse_file(sample_c_file)

        # Find the add function
        add_func = next((f for f in functions if f.name == "add"), None)
        assert add_func is not None

        assert add_func.file_path == sample_c_file
        assert add_func.start_line > 0
        assert add_func.end_line >= add_func.start_line
        assert "int add" in add_func.code or "add" in add_func.code
        assert add_func.is_definition

    def test_extract_callees(self, parser, sample_c_file):
        """Test callee extraction."""
        functions = parser.parse_file(sample_c_file)

        # Find main function
        main_func = next((f for f in functions if f.name == "main"), None)
        assert main_func is not None

        # main should call add and print_hello
        assert "add" in main_func.callees
        assert "print_hello" in main_func.callees

    def test_parse_file_not_exists(self, parser):
        """Test parsing a non-existent file."""
        functions = parser.parse_file("/nonexistent/file.cpp")
        assert functions == []

    def test_get_parser_for_extension(self, parser):
        """Test getting correct parser for file extensions."""
        assert parser.get_parser("test.c") == parser.c_parser
        assert parser.get_parser("test.cpp") == parser.cpp_parser
        assert parser.get_parser("test.hpp") == parser.cpp_parser

    def test_parse_sample_project(self, parser):
        """Test parsing the sample project files."""
        sample_dir = Path(__file__).parent / "sample_project"

        if not sample_dir.exists():
            pytest.skip("Sample project directory not found")

        # Parse main.cpp
        main_cpp = sample_dir / "main.cpp"
        if main_cpp.exists():
            functions = parser.parse_file(str(main_cpp))
            assert len(functions) > 0

            func_names = [f.name for f in functions]
            assert "main" in func_names
            assert "calculate_sum" in func_names

            # Check callees in process_data
            process_data = next((f for f in functions if f.name == "process_data"), None)
            if process_data:
                assert "calculate_average" in process_data.callees


class TestFunctionInfo:
    """Test cases for FunctionInfo model."""

    def test_to_dict(self):
        """Test conversion to dictionary."""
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

        d = func.to_dict()

        assert d["name"] == "test_func"
        assert d["file_path"] == "/path/to/file.cpp"
        assert d["start_line"] == 10
        assert d["end_line"] == 20
        assert d["callees"] == ["foo", "bar"]

    def test_from_dict(self):
        """Test creation from dictionary."""
        d = {
            "name": "test_func",
            "file_path": "/path/to/file.cpp",
            "start_line": 10,
            "end_line": 20,
            "code": "void test_func() {}",
            "return_type": "void",
            "parameters": "()",
            "callers": ["main"],
            "callees": ["foo"],
        }

        func = FunctionInfo.from_dict(d)

        assert func.name == "test_func"
        assert func.callers == ["main"]
        assert func.callees == ["foo"]

    def test_str_representation(self):
        """Test string representation."""
        func = FunctionInfo(
            name="main",
            file_path="/src/main.cpp",
            start_line=1,
            end_line=10,
            code="int main() {}",
        )

        s = str(func)
        assert "main" in s
        assert "main.cpp" in s


class TestStructParsing:
    """Test cases for struct parsing."""

    @pytest.fixture
    def parser(self):
        """Create a parser instance."""
        return CppParser()

    @pytest.fixture
    def struct_file(self, tmp_path):
        """Create a sample file with structs."""
        file_path = tmp_path / "structs.cpp"
        file_path.write_text(SAMPLE_STRUCT_CODE)
        return str(file_path)

    def test_parse_structs(self, parser, struct_file):
        """Test parsing struct definitions."""
        structs = parser.parse_structs(struct_file)

        assert len(structs) >= 3  # Point, Player, Color

        # Check Point struct
        point = next((s for s in structs if s.name == "Point"), None)
        assert point is not None
        assert "x" in point.members
        assert "y" in point.members
        assert point.members["x"] == "int"
        assert point.members["y"] == "int"

        # Check Player struct
        player = next((s for s in structs if s.name == "Player"), None)
        assert player is not None
        assert "name" in player.members
        assert "health" in player.members
        assert "position" in player.members

        # Check typedef struct Color
        color = next((s for s in structs if s.name == "Color"), None)
        assert color is not None
        assert "r" in color.members
        assert "g" in color.members
        assert "b" in color.members

    def test_struct_access_extraction(self, parser, struct_file):
        """Test extracting struct member accesses."""
        functions = parser.parse_file(struct_file)

        # Find move_player function
        move_player = next((f for f in functions if f.name == "move_player"), None)
        assert move_player is not None

        # Check struct accesses
        assert len(move_player.struct_accesses) > 0

        # Check for specific accesses
        access_chains = [a.access_chain for a in move_player.struct_accesses]
        # Should have accesses like player->position.x
        assert any("player" in chain for chain in access_chains)
        assert any("position" in chain for chain in access_chains)

    def test_struct_access_in_get_point_sum(self, parser, struct_file):
        """Test struct access in simple function."""
        functions = parser.parse_file(struct_file)

        get_point_sum = next((f for f in functions if f.name == "get_point_sum"), None)
        assert get_point_sum is not None

        # Should have p->x and p->y accesses
        access_chains = [a.access_chain for a in get_point_sum.struct_accesses]
        assert any("p" in chain and "x" in chain for chain in access_chains)
        assert any("p" in chain and "y" in chain for chain in access_chains)
