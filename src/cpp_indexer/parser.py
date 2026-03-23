"""Tree-sitter based C/C++ parser."""

import tree_sitter_c as tsc
import tree_sitter_cpp as tscpp
from pathlib import Path
from tree_sitter import Language, Parser
from typing import Optional
from dataclasses import dataclass

from .models import FunctionInfo, StructInfo, StructMemberAccess


@dataclass
class ParseResult:
    """Result of parsing a single file."""
    file_path: str
    functions: list[FunctionInfo]
    structs: list[StructInfo]
    struct_accesses: list[dict]  # List of {access_chain, line_number, function_name}


class CppParser:
    """Parser for C/C++ source files using tree-sitter."""

    # File extensions to parse
    C_EXTENSIONS = {".c", ".h"}
    CPP_EXTENSIONS = {".cpp", ".hpp", ".cc", ".cxx", ".hxx", ".cxx", ".C"}

    def __init__(self):
        """Initialize the parser with C and C++ languages."""
        self.c_language = Language(tsc.language())
        self.cpp_language = Language(tscpp.language())

        self.c_parser = Parser(self.c_language)
        self.cpp_parser = Parser(self.cpp_language)

    def get_parser(self, file_path: str) -> Parser:
        """Get appropriate parser based on file extension."""
        ext = Path(file_path).suffix.lower()
        if ext in self.C_EXTENSIONS:
            return self.c_parser
        return self.cpp_parser

    def get_language(self, file_path: str) -> Language:
        """Get appropriate language based on file extension."""
        ext = Path(file_path).suffix.lower()
        if ext in self.C_EXTENSIONS:
            return self.c_language
        return self.cpp_language

    def is_source_file(self, file_path: str) -> bool:
        """Check if file is a C/C++ source file."""
        ext = Path(file_path).suffix.lower()
        return ext in self.C_EXTENSIONS or ext in self.CPP_EXTENSIONS

    def parse_file(self, file_path: str) -> list[FunctionInfo]:
        """Parse a single C/C++ file and extract function information."""
        path = Path(file_path)
        if not path.exists():
            return []

        with open(path, "rb") as f:
            source_code = f.read()

        parser = self.get_parser(file_path)
        tree = parser.parse(source_code)

        functions = []
        self._extract_functions(
            tree.root_node,
            source_code,
            str(path.absolute()),
            functions,
        )

        return functions

    def parse_file_complete(self, file_path: str) -> ParseResult:
        """Parse a file once and extract structs, functions, and struct accesses.

        This is more efficient than calling parse_structs and parse_file separately
        because it reads the file only once.
        """
        path = Path(file_path)
        if not path.exists():
            return ParseResult(file_path=file_path, functions=[], structs=[], struct_accesses=[])

        with open(path, "rb") as f:
            source_code = f.read()

        parser = self.get_parser(file_path)
        tree = parser.parse(source_code)

        abs_path = str(path.absolute())
        functions = []
        structs = []

        # Extract both structs and functions in a single traversal
        self._extract_all(tree.root_node, source_code, abs_path, functions, structs)

        # Build struct_accesses list from functions
        struct_accesses = []
        for func in functions:
            for access in func.struct_accesses:
                struct_accesses.append({
                    "access_chain": access.access_chain,
                    "file_path": abs_path,
                    "line_number": access.line_number,
                    "function_name": func.name,
                })

        return ParseResult(
            file_path=abs_path,
            functions=functions,
            structs=structs,
            struct_accesses=struct_accesses,
        )

    def _extract_all(
        self,
        node,
        source_code: bytes,
        file_path: str,
        functions: list[FunctionInfo],
        structs: list[StructInfo],
    ):
        """Recursively extract both functions and structs in a single traversal."""
        # Handle struct definition
        if node.type == "struct_specifier":
            struct_info = self._parse_struct_definition(node, source_code, file_path)
            if struct_info:
                structs.append(struct_info)
            # Continue to check for nested items
        elif node.type == "type_definition":
            struct_info = self._parse_typedef_struct(node, source_code, file_path)
            if struct_info:
                structs.append(struct_info)
            return

        # Handle function definition
        if node.type == "function_definition":
            func_info = self._parse_function_definition(node, source_code, file_path)
            if func_info:
                functions.append(func_info)
            return

        # Handle function declaration
        if node.type == "declaration":
            func_info = self._parse_function_declaration(node, source_code, file_path)
            if func_info:
                functions.append(func_info)
            return

        # Recurse into children
        for child in node.children:
            self._extract_all(child, source_code, file_path, functions, structs)

    def _extract_functions(
        self,
        node,
        source_code: bytes,
        file_path: str,
        functions: list[FunctionInfo],
    ):
        """Recursively extract function definitions and declarations."""
        # Handle function definition
        if node.type == "function_definition":
            func_info = self._parse_function_definition(node, source_code, file_path)
            if func_info:
                functions.append(func_info)
            return

        # Handle function declaration
        if node.type == "declaration":
            func_info = self._parse_function_declaration(node, source_code, file_path)
            if func_info:
                functions.append(func_info)
            return

        # Recurse into children
        for child in node.children:
            self._extract_functions(child, source_code, file_path, functions)

    def _parse_function_definition(
        self, node, source_code: bytes, file_path: str
    ) -> Optional[FunctionInfo]:
        """Parse a function definition node."""
        # Get the function declarator
        declarator = self._find_child_by_type(node, "function_declarator")
        if not declarator:
            declarator = self._find_child_by_type(node, "parenthesized_declarator")
        if not declarator:
            return None

        # Get function name
        name = self._extract_function_name(declarator)
        if not name:
            return None

        # Get return type
        return_type = self._extract_return_type(node, source_code)

        # Get parameters
        parameters = self._extract_parameters(declarator, source_code)

        # Get line numbers
        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1

        # Get full code
        code = source_code[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

        # Extract called functions
        callees = self._extract_callees(node, source_code)

        # Extract struct member accesses
        struct_accesses = self._extract_struct_accesses(node, source_code, file_path, name)

        return FunctionInfo(
            name=name,
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
            code=code,
            return_type=return_type,
            parameters=parameters,
            is_definition=True,
            callees=callees,
            struct_accesses=struct_accesses,
        )

    def _parse_function_declaration(
        self, node, source_code: bytes, file_path: str
    ) -> Optional[FunctionInfo]:
        """Parse a function declaration node."""
        # Check if this is a function declaration
        declarator = self._find_child_by_type(node, "function_declarator")
        if not declarator:
            return None

        # Get function name
        name = self._extract_function_name(declarator)
        if not name:
            return None

        # Get return type
        return_type = self._extract_return_type(node, source_code)

        # Get parameters
        parameters = self._extract_parameters(declarator, source_code)

        # Get line numbers
        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1

        # Get full code
        code = source_code[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

        return FunctionInfo(
            name=name,
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
            code=code,
            return_type=return_type,
            parameters=parameters,
            is_definition=False,
        )

    def _extract_function_name(self, declarator) -> Optional[str]:
        """Extract function name from a declarator node."""
        # Try to find identifier directly
        for child in declarator.children:
            if child.type == "identifier":
                return child.text.decode("utf-8")
            if child.type == "qualified_identifier":
                # Handle qualified names like Class::method
                for subchild in child.children:
                    if subchild.type == "identifier":
                        return subchild.text.decode("utf-8")
            if child.type == "destructor_name":
                # Handle destructor
                for subchild in child.children:
                    if subchild.type == "identifier":
                        return "~" + subchild.text.decode("utf-8")
            if child.type == "operator_name":
                return "operator" + child.text.decode("utf-8")
            # For pointer/reference declarators
            if child.type in ("pointer_declarator", "reference_declarator"):
                name = self._extract_function_name(child)
                if name:
                    return name
        return None

    def _extract_return_type(self, node, source_code: bytes) -> str:
        """Extract return type from a function node."""
        parts = []
        for child in node.children:
            if child.type in ("primitive_type", "sized_type_specifier", "type_identifier"):
                parts.append(child.text.decode("utf-8"))
            elif child.type == "struct_specifier":
                parts.append(child.text.decode("utf-8"))
            elif child.type == "class_specifier":
                parts.append(child.text.decode("utf-8"))
            elif child.type in ("type_qualifier", "storage_class_specifier"):
                parts.append(child.text.decode("utf-8"))
            elif child.type == "function_declarator":
                break
            elif child.type == "declaration":
                break

        return " ".join(parts)

    def _extract_parameters(self, declarator, source_code: bytes) -> str:
        """Extract parameter list from a function declarator."""
        for child in declarator.children:
            if child.type == "parameter_list":
                return child.text.decode("utf-8")
        return ""

    def _extract_callees(self, node, source_code: bytes) -> list[str]:
        """Extract all function calls within a function body."""
        callees = set()

        def find_calls(n):
            if n.type == "call_expression":
                # Get the function being called
                func = n.child_by_field_name("function")
                if func:
                    if func.type == "identifier":
                        callees.add(func.text.decode("utf-8"))
                    elif func.type == "qualified_identifier":
                        # Handle qualified calls like std::cout
                        for child in func.children:
                            if child.type == "identifier":
                                # Get the last identifier (method name)
                                pass
                        # Get the full qualified name's last part
                        text = func.text.decode("utf-8")
                        if "::" in text:
                            callees.add(text.split("::")[-1])
                        else:
                            callees.add(text)
                    elif func.type == "field_expression":
                        # Handle method calls like obj.method()
                        for child in func.children:
                            if child.type == "field_identifier":
                                callees.add(child.text.decode("utf-8"))
                    elif func.type == "parenthesized_expression":
                        # Handle function pointer calls
                        pass

            for child in n.children:
                find_calls(child)

        find_calls(node)
        return sorted(callees)

    def _find_child_by_type(self, node, child_type: str):
        """Find first child of a specific type."""
        for child in node.children:
            if child.type == child_type:
                return child
        return None

    def extract_include_files(self, file_path: str) -> list[str]:
        """Extract #include directives from a file."""
        path = Path(file_path)
        if not path.exists():
            return []

        with open(path, "rb") as f:
            source_code = f.read()

        parser = self.get_parser(file_path)
        tree = parser.parse(source_code)

        includes = []

        def find_includes(node):
            if node.type == "preproc_include":
                for child in node.children:
                    if child.type in ("string_literal", "system_lib_string"):
                        text = child.text.decode("utf-8")
                        # Remove quotes
                        includes.append(text.strip('"<>'))
            for child in node.children:
                find_includes(child)

        find_includes(tree.root_node)
        return includes

    def parse_structs(self, file_path: str) -> list[StructInfo]:
        """Parse a file and extract struct definitions."""
        path = Path(file_path)
        if not path.exists():
            return []

        with open(path, "rb") as f:
            source_code = f.read()

        parser = self.get_parser(file_path)
        tree = parser.parse(source_code)

        structs = []
        self._extract_structs(
            tree.root_node,
            source_code,
            str(path.absolute()),
            structs,
        )

        return structs

    def _extract_structs(
        self,
        node,
        source_code: bytes,
        file_path: str,
        structs: list[StructInfo],
    ):
        """Recursively extract struct definitions."""
        if node.type == "struct_specifier":
            struct_info = self._parse_struct_definition(node, source_code, file_path)
            if struct_info:
                structs.append(struct_info)
            # Don't return - nested structs are handled in _parse_struct_definition
        elif node.type == "type_definition":
            # Handle typedef struct { ... } Name;
            struct_info = self._parse_typedef_struct(node, source_code, file_path)
            if struct_info:
                structs.append(struct_info)
            return

        for child in node.children:
            self._extract_structs(child, source_code, file_path, structs)

    def _parse_struct_definition(
        self, node, source_code: bytes, file_path: str
    ) -> Optional[StructInfo]:
        """Parse a struct specifier node."""
        # Get struct name (may be anonymous)
        name = None
        for child in node.children:
            if child.type == "type_identifier":
                name = child.text.decode("utf-8")
                break

        # Get struct body
        body = self._find_child_by_type(node, "field_declaration_list")
        if not body:
            return None

        # Extract members
        members = {}
        nested_structs = []

        for child in body.children:
            if child.type == "field_declaration":
                member_name, member_type = self._parse_field_declaration(child, source_code)
                if member_name:
                    members[member_name] = member_type
            elif child.type == "struct_specifier":
                # Nested anonymous struct
                nested_info = self._parse_struct_definition(child, source_code, file_path)
                if nested_info:
                    nested_structs.append(nested_info.name)

        # If no name, generate one from position
        if not name:
            name = f"__anon_struct_{node.start_point[0] + 1}"

        start_line = node.start_point[0] + 1
        end_line = node.end_point[0] + 1
        code = source_code[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

        return StructInfo(
            name=name,
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
            members=members,
            nested_structs=nested_structs,
            code=code,
        )

    def _parse_typedef_struct(
        self, node, source_code: bytes, file_path: str
    ) -> Optional[StructInfo]:
        """Parse a typedef struct definition."""
        # Find struct specifier
        struct_spec = None
        typedef_name = None

        for child in node.children:
            if child.type == "struct_specifier":
                struct_spec = child
            elif child.type == "type_identifier":
                typedef_name = child.text.decode("utf-8")

        if not struct_spec:
            return None

        # Parse the struct
        struct_info = self._parse_struct_definition(struct_spec, source_code, file_path)
        if not struct_info:
            return None

        # Override name with typedef name if available
        if typedef_name:
            struct_info.name = typedef_name

        # Update line numbers to include typedef
        struct_info.start_line = node.start_point[0] + 1
        struct_info.end_line = node.end_point[0] + 1
        struct_info.code = source_code[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

        return struct_info

    def _parse_field_declaration(self, node, source_code: bytes) -> tuple[Optional[str], str]:
        """Parse a field declaration, returning (name, type)."""
        name = None
        type_parts = []

        for child in node.children:
            if child.type == "field_identifier":
                name = child.text.decode("utf-8")
            elif child.type in ("primitive_type", "sized_type_specifier", "type_identifier"):
                type_parts.append(child.text.decode("utf-8"))
            elif child.type == "struct_specifier":
                type_parts.append(child.text.decode("utf-8"))
            elif child.type in ("pointer_declarator", "array_declarator"):
                # Handle pointers and arrays
                for subchild in child.children:
                    if subchild.type == "field_identifier":
                        name = subchild.text.decode("utf-8")
                    elif subchild.type in ("primitive_type", "type_identifier"):
                        type_parts.append(subchild.text.decode("utf-8"))

        member_type = " ".join(type_parts) if type_parts else "unknown"
        return name, member_type

    def _extract_struct_accesses(
        self, node, source_code: bytes, file_path: str, func_name: str
    ) -> list[StructMemberAccess]:
        """Extract struct member access patterns (e.g., player.pos.x) from a function body."""
        accesses = []

        def find_accesses(n):
            if n.type == "field_expression":
                # field_expression looks like: player.pos or player->pos
                access_chain = self._build_access_chain(n)
                if access_chain and len(access_chain) >= 2:
                    # The first element is typically a variable (potential struct instance)
                    # Remaining elements are member accesses
                    struct_name = access_chain[0]  # Variable name (may be struct name hint)
                    accesses.append(StructMemberAccess(
                        access_chain=access_chain,
                        line_number=n.start_point[0] + 1,
                        struct_name=struct_name,  # Will be resolved later using known structs
                    ))

            for child in n.children:
                find_accesses(child)

        find_accesses(node)
        return accesses

    def _build_access_chain(self, node) -> list[str]:
        """Build access chain from a field_expression node."""
        chain = []

        def traverse(n):
            if n.type == "identifier":
                chain.append(n.text.decode("utf-8"))
            elif n.type == "field_identifier":
                chain.append(n.text.decode("utf-8"))
            elif n.type == "field_expression":
                # field_expression has: object "."/-> field
                for child in n.children:
                    if child.type in ("identifier", "field_expression"):
                        traverse(child)
                    elif child.type == "field_identifier":
                        chain.append(child.text.decode("utf-8"))
            elif n.type == "pointer_expression":
                # Handle dereference like (*ptr).member
                for child in n.children:
                    traverse(child)
            elif n.type == "parenthesized_expression":
                for child in n.children:
                    traverse(child)
            elif n.type == "subscript_expression":
                # Handle array access like arr[i].member
                for child in n.children:
                    if child.type in ("identifier", "field_expression"):
                        traverse(child)

        traverse(node)
        return chain
