"""MCP server: gives any MCP client (for example Claude Code) the two antibody tools.

Run it with `python -m antibody_agent.agent.mcp_server` (stdio). It needs no AWS: the client's own model does the reasoning.
"""
from __future__ import annotations

from typing import Annotated, Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as McpToolError
from pydantic import Field

from antibody_agent.agent import tools

INSTRUCTIONS = (
    'Sequence-based developability screen for one antibody, from its VH and VL amino-acid sequences. '
    'get_properties returns 25 raw sequence properties with no reference range. find_liabilities returns chemical-liability '
    'motif hits and counts. Both are sequence screens, not measurements. Quote only numbers the tools return, and say what '
    'they cannot show, such as viscosity, effects of a mutation, whether a motif really degrades, or structure.'
)

VH = Annotated[str, Field(description='Heavy-chain variable domain (VH) amino-acid sequence')]
VL = Annotated[str, Field(description='Light-chain variable domain (VL) amino-acid sequence')]

server = MCPServer(name='antibody-developability', instructions=INSTRUCTIONS)


def _call(tool: Callable[[str, str], dict], vh: str, vl: str) -> dict[str, Any]:
    """Run a shared tool; a bad input becomes an MCP tool error with the same message the agent shows Claude."""
    try:
        return tool(vh, vl)
    except tools.ToolError as e:
        raise McpToolError(str(e)) from e


@server.tool(name='get_properties', description=tools.PROPERTIES_SPEC['toolSpec']['description'])
def get_properties(vh: VH, vl: VL) -> dict[str, Any]:
    return _call(tools.get_properties, vh, vl)


@server.tool(name='find_liabilities', description=tools.LIABILITIES_SPEC['toolSpec']['description'])
def find_liabilities(vh: VH, vl: VL) -> dict[str, Any]:
    return _call(tools.find_liabilities, vh, vl)


def main() -> None:
    server.run()


if __name__ == '__main__':
    main()
