"""MCP server (stdio). Tools are thin wrappers over `fitness_mcp.service`."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import service

mcp = MCPServer(
    "fitness-mcp",
    instructions=(
        "Cycling power analytics over synthetic sample data (or FITNESS_MCP_DATA). "
        "Start with list_activities to discover ids. FTP defaults to FITNESS_MCP_FTP or 250 W."
    ),
)


@mcp.tool()
def list_activities(
    since: str | None = None, limit: int = 50, ftp: float | None = None
) -> list[dict]:
    """List rides (newest last) with NP, IF and TSS. `since` is an ISO date (YYYY-MM-DD)."""
    return service.list_activities(ftp=ftp, since=since, limit=limit)


@mcp.tool()
def activity_summary(activity_id: str, ftp: float | None = None) -> dict:
    """Detailed metrics for one ride: NP, IF, TSS, VI, best 5/20 min power, HR, elevation."""
    return service.activity_summary(activity_id, ftp=ftp)


@mcp.tool()
def training_load(days: int = 28, ftp: float | None = None) -> dict:
    """Fitness (CTL), fatigue (ATL) and form (TSB) for the last `days` days."""
    return service.training_load_report(ftp=ftp, days=days)


@mcp.tool()
def compare_activities(activity_id_a: str, activity_id_b: str, ftp: float | None = None) -> dict:
    """Side-by-side metrics for two rides, with deltas (b minus a)."""
    return service.compare_activities(activity_id_a, activity_id_b, ftp=ftp)


@mcp.tool()
def weekly_report(week_start: str | None = None, ftp: float | None = None) -> dict:
    """Totals for the Mon-Sun week containing `week_start` (default: latest ride's week)."""
    return service.weekly_report(week_start, ftp=ftp)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
