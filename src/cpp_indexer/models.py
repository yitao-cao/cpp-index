"""Data models for function and struct indexing."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FunctionInfo:
    """Represents a parsed function."""

    name: str
    file_path: str
    start_line: int
    end_line: int
    code: str = ""
    return_type: str = ""
    parameters: str = ""
    is_definition: bool = True
    callers: list[str] = field(default_factory=list)
    callees: list[str] = field(default_factory=list)
    struct_accesses: list["StructMemberAccess"] = field(default_factory=list)
    structs_used: list[str] = field(default_factory=list)  # 该函数使用的结构体名称列表

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "name": self.name,
            "file_path": self.file_path,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "code": self.code,
            "return_type": self.return_type,
            "parameters": self.parameters,
            "is_definition": self.is_definition,
            "callers": self.callers,
            "callees": self.callees,
            "struct_accesses": [
                {"access_chain": a.access_chain, "line_number": a.line_number, "struct_name": a.struct_name}
                for a in self.struct_accesses
            ],
            "structs_used": self.structs_used,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "FunctionInfo":
        """Create from dictionary."""
        struct_accesses = [
            StructMemberAccess(
                access_chain=a["access_chain"],
                line_number=a["line_number"],
                struct_name=a.get("struct_name", ""),
            )
            for a in d.get("struct_accesses", [])
        ]
        return cls(
            name=d["name"],
            file_path=d["file_path"],
            start_line=d["start_line"],
            end_line=d["end_line"],
            code=d.get("code", ""),
            return_type=d.get("return_type", ""),
            parameters=d.get("parameters", ""),
            is_definition=d.get("is_definition", True),
            callers=d.get("callers", []),
            callees=d.get("callees", []),
            struct_accesses=struct_accesses,
            structs_used=d.get("structs_used", []),
        )


@dataclass
class StructInfo:
    """Represents a parsed struct/typedef."""

    name: str
    file_path: str
    start_line: int
    end_line: int
    members: dict[str, str] = field(default_factory=dict)  # member_name -> member_type
    nested_structs: list[str] = field(default_factory=list)  # names of nested struct types
    code: str = ""


@dataclass
class StructAccess:
    """Represents a struct member access pattern."""

    access_chain: list[str]  # e.g., ["player", "pos", "x"] for player.pos.x
    file_path: str
    line_number: int
    function_name: str  # which function contains this access


@dataclass
class StructMemberAccess:
    """Lightweight struct member access record for function-level tracking."""

    access_chain: list[str]  # e.g., ["player", "pos", "x"]
    line_number: int
    struct_name: str  # inferred top-level struct name


@dataclass
class IndexStats:
    """Statistics about the index."""

    total_files: int = 0
    total_functions: int = 0
    total_structs: int = 0
    total_struct_accesses: int = 0
    total_definitions: int = 0
    total_declarations: int = 0
    files_by_extension: dict[str, int] = field(default_factory=dict)
