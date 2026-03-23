"""Command-line interface for C/C++ indexer."""

import json
from pathlib import Path

import click
from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table

from .indexer import Indexer

console = Console()


@click.group()
@click.version_option(version="1.0.0", prog_name="cpp-indexer")
def main():
    """C/C++ Function Indexer - Build and query function indexes for C/C++ projects."""
    pass


@main.command()
@click.argument("project_path", type=click.Path(exists=True))
@click.option(
    "--output", "-o",
    default="index.db",
    type=click.Path(),
    help="Output database file path (default: index.db)",
)
@click.option(
    "--incremental/--full",
    default=True,
    help="Incremental indexing (only modified files) or full rebuild",
)
@click.option(
    "--parallel/--sequential",
    default=True,
    help="Use parallel processing (default: parallel)",
)
@click.option("--verbose", "-v", is_flag=True, help="Verbose output")
def build(project_path: str, output: str, incremental: bool, parallel: bool, verbose: bool):
    """Build an index for a C/C++ project.

    PROJECT_PATH is the path to the C/C++ project directory.
    """
    try:
        indexer = Indexer(output)
        stats = indexer.build_index(project_path, incremental=incremental, parallel=parallel, verbose=verbose)
        indexer.close()

        console.print("\n[bold]Index Statistics:[/bold]")
        console.print(f"  Total functions: {stats.total_functions}")
        console.print(f"  Definitions: {stats.total_definitions}")
        console.print(f"  Declarations: {stats.total_declarations}")
        console.print(f"  Total structs: {stats.total_structs}")
        console.print(f"  Total struct accesses: {stats.total_struct_accesses}")
        console.print(f"  Total files: {stats.total_files}")

        if stats.files_by_extension:
            console.print("\n[bold]Files by extension:[/bold]")
            for ext, count in sorted(stats.files_by_extension.items()):
                console.print(f"  {ext or 'no extension'}: {count}")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


@main.command()
@click.argument("function_name")
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
@click.option("--all", "-a", "show_all", is_flag=True, help="Show all overloads/definitions")
@click.option("--code", "-c", is_flag=True, help="Show full function code")
def query(function_name: str, index: str, show_all: bool, code: bool):
    """Query a function by name.

    FUNCTION_NAME is the name of the function to query.
    """
    try:
        indexer = Indexer(index)

        if show_all:
            functions = indexer.query_all(function_name)
            if not functions:
                console.print(f"[yellow]Function '{function_name}' not found.[/yellow]")
                return
        else:
            func = indexer.query(function_name)
            if not func:
                console.print(f"[yellow]Function '{function_name}' not found.[/yellow]")
                return
            functions = [func]

        indexer.close()

        for i, func in enumerate(functions):
            if i > 0:
                console.print("\n" + "-" * 60 + "\n")

            _print_function_info(func, show_code=code)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


def _print_function_info(func, show_code: bool = True):
    """Print formatted function information."""
    console.print(f"[bold cyan]Function:[/bold cyan] {func.name}")
    console.print(f"[bold]File:[/bold] {func.file_path}")
    console.print(f"[bold]Lines:[/bold] {func.start_line}-{func.end_line}")
    console.print(f"[bold]Type:[/bold] {'Definition' if func.is_definition else 'Declaration'}")

    if func.return_type:
        console.print(f"[bold]Return type:[/bold] {func.return_type}")

    if func.parameters:
        console.print(f"[bold]Parameters:[/bold] {func.parameters}")

    console.print(f"[bold]Calls:[/bold] {func.callees if func.callees else '[]'}")
    console.print(f"[bold]Called by:[/bold] {func.callers if func.callers else '[]'}")
    console.print(f"[bold]Structs used:[/bold] {func.structs_used if func.structs_used else '[]'}")

    if show_code and func.code:
        console.print("\n[bold]Code:[/bold]")
        syntax = Syntax(func.code, "cpp", theme="monokai", line_numbers=True)
        console.print(syntax)


@main.command("list")
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
@click.option("--pattern", "-p", help="Filter by name pattern")
@click.option("--json", "output_json", is_flag=True, help="Output as JSON")
def list_functions(index: str, pattern: str, output_json: bool):
    """List all functions in the index."""
    try:
        indexer = Indexer(index)

        if pattern:
            functions = indexer.search(pattern)
        else:
            functions = indexer.db.list_all_functions()

        indexer.close()

        if not functions:
            console.print("[yellow]No functions found in the index.[/yellow]")
            return

        if output_json:
            data = [f.to_dict() for f in functions]
            console.print_json(json.dumps(data, indent=2))
            return

        table = Table(title="Functions")
        table.add_column("Name", style="cyan")
        table.add_column("File", style="green")
        table.add_column("Lines", justify="right")
        table.add_column("Type")

        for func in functions[:100]:  # Limit output
            table.add_row(
                func.name,
                Path(func.file_path).name,
                f"{func.start_line}-{func.end_line}",
                "def" if func.is_definition else "decl",
            )

        console.print(table)

        if len(functions) > 100:
            console.print(f"\n[dim]... and {len(functions) - 100} more functions[/dim]")

        console.print(f"\n[bold]Total:[/bold] {len(functions)} functions")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


@main.command()
@click.argument("function_name")
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
@click.option("--depth", "-d", default=2, type=int, help="Maximum depth for call graph")
@click.option("--json", "output_json", is_flag=True, help="Output as JSON")
def graph(function_name: str, index: str, depth: int, output_json: bool):
    """Show the call graph for a function.

    FUNCTION_NAME is the name of the function.
    """
    try:
        indexer = Indexer(index)
        call_graph = indexer.get_call_graph(function_name, depth=depth)
        indexer.close()

        if not call_graph:
            console.print(f"[yellow]Function '{function_name}' not found.[/yellow]")
            return

        if output_json:
            console.print_json(json.dumps(call_graph, indent=2))
            return

        _print_call_graph(call_graph)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


def _print_call_graph(graph: dict, indent: int = 0):
    """Print formatted call graph."""
    prefix = "  " * indent
    name = graph["name"]
    file_info = f"({graph['file']}:{graph['lines']})"

    if indent == 0:
        console.print(f"\n[bold cyan]{name}[/bold cyan] {file_info}")
    else:
        console.print(f"{prefix}└── [cyan]{name}[/cyan] {file_info}")

    if graph["callees"]:
        console.print(f"{prefix}    [dim]Calls:[/dim]")
        for callee in graph["callees"]:
            _print_call_graph(callee, indent + 2)

    if graph["callers"] and indent == 0:
        console.print(f"\n[bold]Called by:[/bold]")
        for caller in graph["callers"]:
            console.print(
                f"  • [cyan]{caller['name']}[/cyan] ({Path(caller['file']).name}:{caller['lines']})"
            )


@main.command()
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
def stats(index: str):
    """Show statistics about the index."""
    try:
        indexer = Indexer(index)
        s = indexer.get_stats()
        indexer.close()

        console.print("\n[bold]Index Statistics[/bold]")
        console.print(f"  Total functions: {s.total_functions}")
        console.print(f"  Definitions: {s.total_definitions}")
        console.print(f"  Declarations: {s.total_declarations}")
        console.print(f"  Total structs: {s.total_structs}")
        console.print(f"  Total struct accesses: {s.total_struct_accesses}")
        console.print(f"  Total files: {s.total_files}")

        if s.files_by_extension:
            console.print("\n[bold]Files by extension:[/bold]")
            for ext, count in sorted(s.files_by_extension.items()):
                console.print(f"  {ext or 'no extension'}: {count}")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


@main.command()
@click.argument("pattern")
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
def search(pattern: str, index: str):
    """Search functions by name pattern.

    PATTERN is the search pattern (supports SQL LIKE wildcards).
    """
    try:
        indexer = Indexer(index)
        functions = indexer.search(pattern)
        indexer.close()

        if not functions:
            console.print(f"[yellow]No functions matching '{pattern}' found.[/yellow]")
            return

        table = Table(title=f"Functions matching '{pattern}'")
        table.add_column("Name", style="cyan")
        table.add_column("File", style="green")
        table.add_column("Lines", justify="right")
        table.add_column("Type")

        for func in functions:
            table.add_row(
                func.name,
                Path(func.file_path).name,
                f"{func.start_line}-{func.end_line}",
                "def" if func.is_definition else "decl",
            )

        console.print(table)
        console.print(f"\n[bold]Found:[/bold] {len(functions)} functions")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


@main.command()
@click.argument("struct_name")
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
def struct(struct_name: str, index: str):
    """Query a struct by name.

    STRUCT_NAME is the name of the struct to query.
    """
    try:
        indexer = Indexer(index)
        struct_info = indexer.db.get_struct(struct_name)
        indexer.close()

        if not struct_info:
            console.print(f"[yellow]Struct '{struct_name}' not found.[/yellow]")
            return

        console.print(f"[bold cyan]Struct:[/bold cyan] {struct_info.name}")
        console.print(f"[bold]File:[/bold] {struct_info.file_path}")
        console.print(f"[bold]Lines:[/bold] {struct_info.start_line}-{struct_info.end_line}")

        if struct_info.members:
            console.print(f"\n[bold]Members:[/bold]")
            for name, type_name in struct_info.members.items():
                console.print(f"  [green]{name}[/green]: {type_name}")

        if struct_info.nested_structs:
            console.print(f"\n[bold]Nested Structs:[/bold]")
            for nested in struct_info.nested_structs:
                console.print(f"  [cyan]{nested}[/cyan]")

        if struct_info.code:
            console.print(f"\n[bold]Definition:[/bold]")
            syntax = Syntax(struct_info.code, "cpp", theme="monokai", line_numbers=True)
            console.print(syntax)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


@main.command("struct-usage")
@click.argument("function_name")
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
def struct_usage(function_name: str, index: str):
    """Show struct member accesses within a function.

    FUNCTION_NAME is the name of the function to analyze.
    """
    try:
        indexer = Indexer(index)
        accesses = indexer.db.get_struct_usage_by_function(function_name)
        indexer.close()

        if not accesses:
            console.print(f"[yellow]No struct accesses found in function '{function_name}'.[/yellow]")
            return

        console.print(f"[bold cyan]Struct accesses in function '{function_name}':[/bold cyan]\n")

        table = Table()
        table.add_column("Access Chain", style="cyan")
        table.add_column("Line", justify="right")
        table.add_column("File", style="green")

        for access in accesses:
            table.add_row(
                access["access_chain"],
                str(access["line_number"]),
                Path(access["file_path"]).name,
            )

        console.print(table)
        console.print(f"\n[bold]Total:[/bold] {len(accesses)} struct accesses")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


@main.command("struct-users")
@click.argument("struct_name")
@click.option(
    "--index", "-i",
    default="index.db",
    type=click.Path(exists=True),
    help="Index database file path (default: index.db)",
)
def struct_users(struct_name: str, index: str):
    """Show functions that access a specific struct.

    STRUCT_NAME is the name of the struct to analyze.
    """
    try:
        indexer = Indexer(index)
        users = indexer.db.get_functions_using_struct(struct_name)
        indexer.close()

        if not users:
            console.print(f"[yellow]No functions found accessing struct '{struct_name}'.[/yellow]")
            return

        console.print(f"[bold cyan]Functions using struct '{struct_name}':[/bold cyan]\n")

        # Group by function name
        functions_map = {}
        for user in users:
            func_name = user["function_name"]
            if func_name not in functions_map:
                functions_map[func_name] = {
                    "file": user["file_path"],
                    "accesses": []
                }
            functions_map[func_name]["accesses"].append(user)

        table = Table()
        table.add_column("Function", style="cyan")
        table.add_column("File", style="green")
        table.add_column("Access Count", justify="right")
        table.add_column("Sample Accesses")

        for func_name, data in sorted(functions_map.items()):
            accesses = data["accesses"]
            sample = accesses[0]["access_chain"] if accesses else ""
            if len(accesses) > 1:
                sample += f" (+{len(accesses)-1} more)"
            table.add_row(
                func_name,
                Path(data["file"]).name,
                str(len(accesses)),
                sample,
            )

        console.print(table)
        console.print(f"\n[bold]Total:[/bold] {len(functions_map)} functions")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.Abort()


if __name__ == "__main__":
    main()
