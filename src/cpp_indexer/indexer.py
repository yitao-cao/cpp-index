"""Main indexer module for C/C++ code."""

import os
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn

from .database import IndexDatabase
from .models import FunctionInfo, IndexStats
from .parser import CppParser

console = Console()


class Indexer:
    """Main indexer class for C/C++ projects."""

    def __init__(self, db_path: str):
        """Initialize the indexer.

        Args:
            db_path: Path to the SQLite database file.
        """
        self.db_path = db_path
        self.db = IndexDatabase(db_path)
        self.parser = CppParser()

    def build_index(
        self,
        project_path: str,
        incremental: bool = True,
        verbose: bool = False,
    ) -> IndexStats:
        """Build an index for a C/C++ project.

        Args:
            project_path: Path to the C/C++ project directory.
            incremental: If True, only re-parse modified files.
            verbose: If True, print detailed progress.

        Returns:
            IndexStats with indexing statistics.
        """
        project_path = Path(project_path).resolve()
        if not project_path.exists():
            raise FileNotFoundError(f"Project path not found: {project_path}")

        if not project_path.is_dir():
            raise NotADirectoryError(f"Project path is not a directory: {project_path}")

        # Find all source files
        source_files = self._find_source_files(project_path)

        if not source_files:
            console.print("[yellow]No C/C++ source files found in the project.[/yellow]")
            return IndexStats()

        # Filter out up-to-date files for incremental indexing
        files_to_parse = []
        if incremental:
            for file_path in source_files:
                last_modified = os.path.getmtime(file_path)
                if not self.db.is_file_up_to_date(file_path, last_modified):
                    files_to_parse.append(file_path)
            console.print(
                f"[dim]Incremental: {len(files_to_parse)}/{len(source_files)} files need updating[/dim]"
            )
        else:
            files_to_parse = source_files
            # Clear existing data for full rebuild
            self.db.clear()

        if not files_to_parse:
            console.print("[green]Index is up to date.[/green]")
            return self.db.get_stats()

        # First pass: Parse all struct definitions
        total_structs = 0
        console.print("[dim]Pass 1: Parsing struct definitions...[/dim]")

        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TextColumn("({task.completed}/{task.total})"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Parsing structs", total=len(files_to_parse))

            for file_path in files_to_parse:
                try:
                    # Remove old struct data for this file
                    self.db.remove_file_structs(file_path)

                    structs = self.parser.parse_structs(file_path)
                    for struct in structs:
                        self.db.insert_struct(struct)
                        total_structs += 1

                    if verbose and structs:
                        console.print(f"  [dim]{file_path}[/dim]: {len(structs)} structs")

                except Exception as e:
                    console.print(f"[red]Error parsing structs in {file_path}: {e}[/red]")

                progress.advance(task)

        # Second pass: Parse functions and struct accesses
        total_functions = 0
        total_accesses = 0

        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TextColumn("({task.completed}/{task.total})"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Parsing functions", total=len(files_to_parse))

            for file_path in files_to_parse:
                try:
                    # Remove old data for this file
                    self.db.remove_file_functions(file_path)

                    # Parse the file
                    functions = self.parser.parse_file(file_path)

                    # Store functions and their struct accesses
                    for func in functions:
                        self.db.insert_function(func)
                        for access in func.struct_accesses:
                            self.db.insert_struct_access(
                                access.access_chain,
                                file_path,
                                access.line_number,
                                func.name,
                            )
                            total_accesses += 1

                    # Mark file as parsed
                    last_modified = os.path.getmtime(file_path)
                    self.db.mark_file_parsed(file_path, last_modified)

                    total_functions += len(functions)

                    if verbose:
                        access_count = sum(len(f.struct_accesses) for f in functions)
                        console.print(f"  [dim]{file_path}[/dim]: {len(functions)} functions, {access_count} accesses")

                except Exception as e:
                    console.print(f"[red]Error parsing {file_path}: {e}[/red]")

                progress.advance(task)

        # Store project path in metadata
        self.db.set_metadata("project_path", str(project_path))

        # Build callers mapping (reverse of callees)
        console.print("[dim]Computing caller relationships...[/dim]")
        self.db.update_all_callers()

        # Infer structs_used for each function from struct_accesses
        console.print("[dim]Inferring structs used by functions...[/dim]")
        self._infer_structs_for_functions()

        stats = self.db.get_stats()
        stats.total_structs = total_structs
        stats.total_struct_accesses = total_accesses
        console.print(
            f"[green]Indexed {stats.total_functions} functions, {total_structs} structs, "
            f"{total_accesses} struct accesses from {stats.total_files} files.[/green]"
        )

        return stats

    def _find_source_files(self, project_path: Path) -> list[str]:
        """Find all C/C++ source files in a project."""
        source_files = []

        # Directories to skip
        skip_dirs = {".git", ".svn", ".hg", "__pycache__", "node_modules", "build", "cmake-build-*", "*.xcodeproj"}

        for root, dirs, files in os.walk(project_path):
            # Filter out skip directories
            dirs[:] = [d for d in dirs if not self._should_skip_dir(d, skip_dirs)]

            for file in files:
                file_path = str(Path(root) / file)
                if self.parser.is_source_file(file_path):
                    source_files.append(file_path)

        return sorted(source_files)

    def _should_skip_dir(self, dir_name: str, skip_patterns: set) -> bool:
        """Check if a directory should be skipped."""
        import fnmatch

        for pattern in skip_patterns:
            if fnmatch.fnmatch(dir_name, pattern):
                return True
        return False

    def _infer_structs_for_functions(self):
        """Infer which structs each function uses from struct_accesses table.

        This method resolves variable names to actual struct types by:
        1. Looking up struct definitions in the database
        2. Matching the accessed member names against known struct members
        """
        # Get all struct definitions for member matching
        all_structs = self.db.get_all_structs()
        struct_member_map: dict[str, set[str]] = {}  # struct_name -> set of member names

        for struct in all_structs:
            struct_member_map[struct.name] = set(struct.members.keys())

        # Get all struct accesses grouped by function
        conn = self.db._get_conn()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT function_name, access_chain
            FROM struct_accesses
            WHERE function_name IS NOT NULL
        """)

        # Build mapping: function_name -> set of struct names
        structs_by_function: dict[str, set[str]] = {}

        for row in cursor.fetchall():
            func_name = row["function_name"]
            access_chain = row["access_chain"]

            if not func_name or not access_chain:
                continue

            parts = access_chain.split(".")
            if len(parts) < 2:
                continue

            # Try to resolve the variable to an actual struct type
            # by matching the first member access against known struct members
            var_name = parts[0]
            first_member = parts[1] if len(parts) > 1 else None

            inferred_struct = None

            # Strategy 1: Check if var_name matches a struct type directly
            if var_name in struct_member_map:
                inferred_struct = var_name

            # Strategy 2: Match member name against all structs
            if not inferred_struct and first_member:
                for struct_name, members in struct_member_map.items():
                    if first_member in members:
                        inferred_struct = struct_name
                        break

            # Fallback: Use the variable name as the identifier
            if not inferred_struct:
                inferred_struct = var_name

            if func_name not in structs_by_function:
                structs_by_function[func_name] = set()
            structs_by_function[func_name].add(inferred_struct)

        # Update the database with the inferred structs
        structs_map = {
            func_name: sorted(list(structs))
            for func_name, structs in structs_by_function.items()
        }
        self.db.update_all_structs_used(structs_map)

    def query(self, function_name: str) -> Optional[FunctionInfo]:
        """Query a function by name.

        Args:
            function_name: Name of the function to query.

        Returns:
            FunctionInfo if found, None otherwise.
        """
        return self.db.get_function(function_name)

    def query_all(self, function_name: str) -> list[FunctionInfo]:
        """Query all functions with a given name (including overloads).

        Args:
            function_name: Name of the function to query.

        Returns:
            List of FunctionInfo objects.
        """
        return self.db.get_all_functions(function_name)

    def search(self, pattern: str) -> list[FunctionInfo]:
        """Search functions by name pattern.

        Args:
            pattern: Pattern to search for (LIKE search).

        Returns:
            List of matching FunctionInfo objects.
        """
        return self.db.search_functions(pattern)

    def list_functions(self) -> list[str]:
        """List all unique function names in the index.

        Returns:
            Sorted list of function names.
        """
        return self.db.list_function_names()

    def get_call_graph(self, function_name: str, depth: int = 2) -> dict:
        """Get the call graph for a function.

        Args:
            function_name: Name of the function.
            depth: Maximum depth for the call graph.

        Returns:
            Dictionary representing the call graph.
        """
        func = self.query(function_name)
        if not func:
            return {}

        graph = {
            "name": func.name,
            "file": func.file_path,
            "lines": f"{func.start_line}-{func.end_line}",
            "callees": [],
            "callers": [],
        }

        # Get callees recursively
        if depth > 0:
            for callee_name in func.callees:
                callee_graph = self.get_call_graph(callee_name, depth - 1)
                if callee_graph:
                    graph["callees"].append(callee_graph)

        # Get callers
        for caller_name in func.callers:
            caller = self.query(caller_name)
            if caller:
                graph["callers"].append({
                    "name": caller.name,
                    "file": caller.file_path,
                    "lines": f"{caller.start_line}-{caller.end_line}",
                })

        return graph

    def get_stats(self) -> IndexStats:
        """Get statistics about the index."""
        return self.db.get_stats()

    def close(self):
        """Close the database connection."""
        self.db.close()
