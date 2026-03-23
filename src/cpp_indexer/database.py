"""SQLite database for storing function index."""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

from .models import FunctionInfo, IndexStats, StructInfo

logger = logging.getLogger(__name__)


class IndexDatabase:
    """SQLite-based storage for function index."""

    def __init__(self, db_path: str):
        """Initialize database connection."""
        self.db_path = db_path
        self.conn: Optional[sqlite3.Connection] = None
        self._ensure_tables()

    def _get_conn(self) -> sqlite3.Connection:
        """Get or create database connection."""
        if self.conn is None:
            self.conn = sqlite3.connect(self.db_path)
            self.conn.row_factory = sqlite3.Row
            # Performance optimizations
            cursor = self.conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA cache_size=-64000")  # 64MB cache
            cursor.execute("PRAGMA temp_store=MEMORY")
            cursor.execute("PRAGMA mmap_size=268435456")  # 256MB mmap
        return self.conn

    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None

    def _ensure_tables(self):
        """Create tables if they don't exist."""
        conn = self._get_conn()
        cursor = conn.cursor()

        # Functions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS functions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                code TEXT NOT NULL,
                return_type TEXT,
                parameters TEXT,
                is_definition INTEGER DEFAULT 1,
                callees TEXT,
                callers TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Migration: Add callers column if it doesn't exist
        cursor.execute("PRAGMA table_info(functions)")
        columns = [col[1] for col in cursor.fetchall()]
        if "callers" not in columns:
            cursor.execute("ALTER TABLE functions ADD COLUMN callers TEXT DEFAULT '[]'")
            conn.commit()

        # Migration: Add structs_used column if it doesn't exist
        if "structs_used" not in columns:
            cursor.execute("ALTER TABLE functions ADD COLUMN structs_used TEXT DEFAULT '[]'")
            conn.commit()

        # Index for faster queries
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_function_name ON functions(name)
        """)
        
        # Structs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS structs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                members TEXT,
                nested_structs TEXT,
                code TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_struct_name ON structs(name)
        """)
        
        # Struct accesses table (tracks A.B.c patterns)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS struct_accesses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                access_chain TEXT NOT NULL,
                file_path TEXT NOT NULL,
                line_number INTEGER NOT NULL,
                function_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_struct_access_chain ON struct_accesses(access_chain)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_file_path ON functions(file_path)
        """)

        # Files table for tracking parsed files
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT UNIQUE NOT NULL,
                last_modified REAL,
                parsed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Metadata table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        conn.commit()

    def insert_function(self, func: FunctionInfo) -> int:
        """Insert a function into the database."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO functions
            (name, file_path, start_line, end_line, code, return_type, parameters, is_definition, callees, structs_used)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            func.name,
            func.file_path,
            func.start_line,
            func.end_line,
            func.code,
            func.return_type,
            func.parameters,
            1 if func.is_definition else 0,
            json.dumps(func.callees),
            json.dumps(func.structs_used),
        ))

        conn.commit()
        return cursor.lastrowid

    def insert_functions(self, functions: list[FunctionInfo]):
        """Batch insert functions without committing (for use within transactions)."""
        if not functions:
            return
        conn = self._get_conn()
        cursor = conn.cursor()

        data = [
            (
                f.name,
                f.file_path,
                f.start_line,
                f.end_line,
                f.code,
                f.return_type,
                f.parameters,
                1 if f.is_definition else 0,
                json.dumps(f.callees),
                json.dumps(f.structs_used),
            )
            for f in functions
        ]

        cursor.executemany("""
            INSERT INTO functions
            (name, file_path, start_line, end_line, code, return_type, parameters, is_definition, callees, structs_used)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, data)

    def begin_transaction(self):
        """Begin a transaction."""
        conn = self._get_conn()
        conn.execute("BEGIN")

    def commit(self):
        """Commit current transaction."""
        if self.conn:
            self.conn.commit()

    def get_function(self, name: str) -> Optional[FunctionInfo]:
        """Get a function by name (returns definition if available)."""
        conn = self._get_conn()
        cursor = conn.cursor()

        # Prefer definitions over declarations
        cursor.execute("""
            SELECT * FROM functions
            WHERE name = ?
            ORDER BY is_definition DESC
            LIMIT 1
        """, (name,))

        row = cursor.fetchone()
        if row:
            return self._row_to_function(row)
        return None

    def get_all_functions(self, name: str) -> list[FunctionInfo]:
        """Get all functions with a given name (including overloads)."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM functions WHERE name = ?
            ORDER BY is_definition DESC, file_path, start_line
        """, (name,))

        return [self._row_to_function(row) for row in cursor.fetchall()]

    def search_functions(self, pattern: str) -> list[FunctionInfo]:
        """Search functions by name pattern (LIKE search)."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM functions
            WHERE name LIKE ?
            ORDER BY name, file_path, start_line
        """, (f"%{pattern}%",))

        return [self._row_to_function(row) for row in cursor.fetchall()]

    def list_all_functions(self) -> list[FunctionInfo]:
        """List all functions in the index."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM functions
            ORDER BY name, file_path, start_line
        """)

        return [self._row_to_function(row) for row in cursor.fetchall()]

    def list_function_names(self) -> list[str]:
        """List unique function names."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT name FROM functions
            ORDER BY name
        """)

        return [row["name"] for row in cursor.fetchall()]

    def _row_to_function(self, row: sqlite3.Row) -> FunctionInfo:
        """Convert database row to FunctionInfo."""
        callees = json.loads(row["callees"]) if row["callees"] else []
        callers = json.loads(row["callers"]) if row["callers"] else []
        structs_used = json.loads(row["structs_used"]) if row["structs_used"] else []

        return FunctionInfo(
            name=row["name"],
            file_path=row["file_path"],
            start_line=row["start_line"],
            end_line=row["end_line"],
            code=row["code"],
            return_type=row["return_type"] or "",
            parameters=row["parameters"] or "",
            is_definition=bool(row["is_definition"]),
            callers=callers,
            callees=callees,
            structs_used=structs_used,
        )

    def _compute_callers(self, func_name: str) -> list[str]:
        """Compute which functions call the given function."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT name FROM functions
            WHERE is_definition = 1 AND callees LIKE ?
        """, (f'%"{func_name}"%',))

        # Parse callees JSON to verify match
        callers = []
        for row in cursor.fetchall():
            try:
                cursor2 = conn.cursor()
                cursor2.execute("""
                    SELECT callees FROM functions WHERE name = ? AND is_definition = 1
                """, (row["name"],))
                for row2 in cursor2.fetchall():
                    callees_list = json.loads(row2["callees"]) if row2["callees"] else []
                    if func_name in callees_list:
                        if row["name"] not in callers:
                            callers.append(row["name"])
            except (json.JSONDecodeError, KeyError):
                pass

        return sorted(callers)

    def mark_file_parsed(self, file_path: str, last_modified: float):
        """Mark a file as parsed."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO files (file_path, last_modified)
            VALUES (?, ?)
        """, (file_path, last_modified))

        conn.commit()

    def is_file_up_to_date(self, file_path: str, last_modified: float) -> bool:
        """Check if file was parsed after its last modification."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT last_modified FROM files WHERE file_path = ?
        """, (file_path,))

        row = cursor.fetchone()
        if row:
            return row["last_modified"] >= last_modified
        return False

    def remove_file_functions(self, file_path: str):
        """Remove all functions from a specific file."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM functions WHERE file_path = ?
        """, (file_path,))

        cursor.execute("""
            DELETE FROM struct_accesses WHERE file_path = ?
        """, (file_path,))

        conn.commit()

    def remove_file_structs(self, file_path: str):
        """Remove all structs from a specific file."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM structs WHERE file_path = ?
        """, (file_path,))

        conn.commit()

    def remove_files_data_batch(self, file_paths: list[str]):
        """Remove all data for multiple files in one transaction."""
        if not file_paths:
            return
        conn = self._get_conn()
        cursor = conn.cursor()

        placeholders = ",".join("?" * len(file_paths))

        cursor.execute(f"DELETE FROM functions WHERE file_path IN ({placeholders})", file_paths)
        cursor.execute(f"DELETE FROM struct_accesses WHERE file_path IN ({placeholders})", file_paths)
        cursor.execute(f"DELETE FROM structs WHERE file_path IN ({placeholders})", file_paths)

    def mark_files_parsed_batch(self, file_mtimes: list[tuple[str, float]]):
        """Mark multiple files as parsed.

        Args:
            file_mtimes: List of (file_path, last_modified) tuples
        """
        if not file_mtimes:
            return
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.executemany("""
            INSERT OR REPLACE INTO files (file_path, last_modified)
            VALUES (?, ?)
        """, file_mtimes)

    def clear(self):
        """Clear all data from the database."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("DELETE FROM functions")
        cursor.execute("DELETE FROM files")
        cursor.execute("DELETE FROM metadata")

        conn.commit()

    def update_all_callers(self):
        """Compute and store callers for all functions.
        
        This should be called after all functions are indexed.
        It builds a reverse mapping: for each function, who calls it.
        """
        conn = self._get_conn()
        cursor = conn.cursor()
        
        # Get all function definitions with their callees
        cursor.execute("""
            SELECT name, callees FROM functions 
            WHERE is_definition = 1 AND callees IS NOT NULL AND callees != '[]'
        """)
        
        # Build callers mapping: func_name -> list of callers
        callers_map: dict[str, set[str]] = {}
        
        for row in cursor.fetchall():
            caller_name = row["name"]
            callees_json = row["callees"]
            
            try:
                callees = json.loads(callees_json) if callees_json else []
            except json.JSONDecodeError:
                callees = []
            
            for callee_name in callees:
                if callee_name not in callers_map:
                    callers_map[callee_name] = set()
                callers_map[callee_name].add(caller_name)
        
        # Update callers in database
        cursor2 = conn.cursor()
        for func_name, callers in callers_map.items():
            callers_json = json.dumps(sorted(list(callers)))
            cursor2.execute("""
                UPDATE functions 
                SET callers = ? 
                WHERE name = ?
            """, (callers_json, func_name))
        
        conn.commit()
        logger.info(f"Updated callers for {len(callers_map)} functions")

    def update_function_structs_used(self, function_name: str, structs_used: list[str]):
        """Update the structs_used field for a function."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE functions
            SET structs_used = ?
            WHERE name = ?
        """, (json.dumps(structs_used), function_name))

        conn.commit()

    def update_all_structs_used(self, structs_map: dict[str, list[str]]):
        """Update structs_used for multiple functions.

        Args:
            structs_map: Dictionary mapping function_name -> list of struct names
        """
        conn = self._get_conn()
        cursor = conn.cursor()

        for func_name, structs in structs_map.items():
            cursor.execute("""
                UPDATE functions
                SET structs_used = ?
                WHERE name = ?
            """, (json.dumps(structs), func_name))

        conn.commit()
        logger.info(f"Updated structs_used for {len(structs_map)} functions")

    # ==================== Struct Methods ====================
    
    def insert_struct(self, struct: StructInfo) -> int:
        """Insert a struct definition into the database."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT OR REPLACE INTO structs
            (name, file_path, start_line, end_line, members, nested_structs, code)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                struct.name,
                struct.file_path,
                struct.start_line,
                struct.end_line,
                json.dumps(struct.members),
                json.dumps(struct.nested_structs),
                struct.code,
            ),
        )
        conn.commit()
        return cursor.lastrowid

    def insert_structs_batch(self, structs: list[StructInfo]):
        """Batch insert structs without committing (for use within transactions)."""
        if not structs:
            return
        conn = self._get_conn()
        cursor = conn.cursor()

        data = [
            (
                s.name,
                s.file_path,
                s.start_line,
                s.end_line,
                json.dumps(s.members),
                json.dumps(s.nested_structs),
                s.code,
            )
            for s in structs
        ]

        cursor.executemany(
            """
            INSERT OR REPLACE INTO structs
            (name, file_path, start_line, end_line, members, nested_structs, code)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            data,
        )
    
    def get_struct(self, name: str) -> Optional[StructInfo]:
        """Get a struct by name."""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT * FROM structs WHERE name = ? COLLATE NOCASE",
            (name,),
        )
        row = cursor.fetchone()
        
        if row:
            return self._row_to_struct(row)
        return None
    
    def _row_to_struct(self, row: sqlite3.Row) -> StructInfo:
        """Convert database row to StructInfo."""
        members = json.loads(row["members"]) if row["members"] else {}
        nested_structs = json.loads(row["nested_structs"]) if row["nested_structs"] else []
        
        return StructInfo(
            name=row["name"],
            file_path=row["file_path"],
            start_line=row["start_line"],
            end_line=row["end_line"],
            members=members,
            nested_structs=nested_structs,
            code=row["code"] or "",
        )
    
    def get_all_structs(self) -> list[StructInfo]:
        """Get all structs."""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM structs ORDER BY name")
        return [self._row_to_struct(row) for row in cursor.fetchall()]
    
    def insert_struct_access(self, access_chain: list[str], file_path: str,
                             line_number: int, function_name: str = None):
        """Insert a struct access pattern."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO struct_accesses
            (access_chain, file_path, line_number, function_name)
            VALUES (?, ?, ?, ?)
            """,
            (
                ".".join(access_chain),
                file_path,
                line_number,
                function_name,
            ),
        )
        conn.commit()

    def insert_struct_accesses_batch(self, accesses: list[dict]):
        """Batch insert struct accesses without committing.

        Args:
            accesses: List of dicts with keys: access_chain, file_path, line_number, function_name
        """
        if not accesses:
            return
        conn = self._get_conn()
        cursor = conn.cursor()

        data = [
            (
                ".".join(a["access_chain"]) if isinstance(a["access_chain"], list) else a["access_chain"],
                a["file_path"],
                a["line_number"],
                a.get("function_name"),
            )
            for a in accesses
        ]

        cursor.executemany(
            """
            INSERT INTO struct_accesses
            (access_chain, file_path, line_number, function_name)
            VALUES (?, ?, ?, ?)
            """,
            data,
        )
    
    def get_struct_accesses(self, struct_name: str = None) -> list[dict]:
        """Get struct accesses, optionally filtered by struct name."""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        if struct_name:
            cursor.execute(
                "SELECT * FROM struct_accesses WHERE access_chain LIKE ? ORDER BY access_chain",
                (f"{struct_name}.%",),
            )
        else:
            cursor.execute("SELECT * FROM struct_accesses ORDER BY access_chain")
        
        return [dict(row) for row in cursor.fetchall()]
    
    def resolve_nested_access(self, access_chain: list[str]) -> dict:
        """
        Resolve a nested struct access like ['A', 'B', 'c'].
        Returns info about each level: A contains B, B contains c.
        """
        result = {
            "chain": access_chain,
            "resolved": [],
            "unresolved": []
        }

        structs = {s.name.lower(): s for s in self.get_all_structs()}

        for i, name in enumerate(access_chain[:-1]):  # All but the last (which is a member)
            struct = structs.get(name.lower())
            if struct:
                next_name = access_chain[i + 1]
                if next_name in struct.members:
                    member_type = struct.members[next_name]
                    result["resolved"].append({
                        "struct": struct.name,
                        "member": next_name,
                        "member_type": member_type,
                        "is_struct": member_type.lower() in structs
                    })
                else:
                    result["unresolved"].append({
                        "struct": struct.name,
                        "member": next_name,
                        "reason": "member not found"
                    })
            else:
                result["unresolved"].append({
                    "name": name,
                    "reason": "struct not found"
                })

        return result

    def get_struct_usage_by_function(self, function_name: str) -> list[dict]:
        """Get all struct accesses within a specific function."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT access_chain, file_path, line_number, function_name
            FROM struct_accesses
            WHERE function_name = ?
            ORDER BY line_number
        """, (function_name,))

        return [dict(row) for row in cursor.fetchall()]

    def get_functions_using_struct(self, struct_name: str) -> list[dict]:
        """Get all functions that access a specific struct."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT function_name, file_path, access_chain, line_number
            FROM struct_accesses
            WHERE access_chain LIKE ?
            ORDER BY function_name, line_number
        """, (f"{struct_name}.%",))

        return [dict(row) for row in cursor.fetchall()]

    def get_struct_member_accesses(self, struct_name: str, member_name: str = None) -> list[dict]:
        """Get all accesses to a specific struct member."""
        conn = self._get_conn()
        cursor = conn.cursor()

        if member_name:
            cursor.execute("""
                SELECT * FROM struct_accesses
                WHERE access_chain LIKE ?
                ORDER BY file_path, line_number
            """, (f"{struct_name}.%{member_name}%",))
        else:
            cursor.execute("""
                SELECT * FROM struct_accesses
                WHERE access_chain LIKE ?
                ORDER BY file_path, line_number
            """, (f"{struct_name}.%",))

        return [dict(row) for row in cursor.fetchall()]

    def get_stats(self) -> IndexStats:
        """Get statistics about the index."""
        conn = self._get_conn()
        cursor = conn.cursor()

        stats = IndexStats()

        # Total functions
        cursor.execute("SELECT COUNT(*) as count FROM functions")
        stats.total_functions = cursor.fetchone()["count"]

        # Definitions vs declarations
        cursor.execute("SELECT COUNT(*) as count FROM functions WHERE is_definition = 1")
        stats.total_definitions = cursor.fetchone()["count"]

        cursor.execute("SELECT COUNT(*) as count FROM functions WHERE is_definition = 0")
        stats.total_declarations = cursor.fetchone()["count"]

        # Total structs
        cursor.execute("SELECT COUNT(*) as count FROM structs")
        stats.total_structs = cursor.fetchone()["count"]

        # Total struct accesses
        cursor.execute("SELECT COUNT(*) as count FROM struct_accesses")
        stats.total_struct_accesses = cursor.fetchone()["count"]

        # Files by extension
        cursor.execute("""
            SELECT file_path FROM files
        """)
        for row in cursor.fetchall():
            ext = Path(row["file_path"]).suffix.lower()
            stats.files_by_extension[ext] = stats.files_by_extension.get(ext, 0) + 1

        stats.total_files = len(stats.files_by_extension)

        return stats

    def set_metadata(self, key: str, value: str):
        """Set a metadata value."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)
        """, (key, value))

        conn.commit()

    def get_metadata(self, key: str) -> Optional[str]:
        """Get a metadata value."""
        conn = self._get_conn()
        cursor = conn.cursor()

        cursor.execute("SELECT value FROM metadata WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row["value"] if row else None
