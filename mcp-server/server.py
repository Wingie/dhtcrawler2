#!/usr/bin/env python3
"""
MCP Server for dhtcrawler2 torrent database.

This server exposes the MongoDB torrent database collected by dhtcrawler2
to Claude via the Model Context Protocol (MCP).
"""

import os
import re
from datetime import datetime, timedelta
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
from pymongo import MongoClient
from pymongo.database import Database


# Configuration from environment variables
MONGO_HOST = os.environ.get("MONGO_HOST", "localhost")
MONGO_PORT = int(os.environ.get("MONGO_PORT", "27017"))
MONGO_DB = os.environ.get("MONGO_DB", "dht")

server = Server("dhtcrawler-mcp")


def get_db() -> Database:
    """Get MongoDB database connection."""
    client = MongoClient(MONGO_HOST, MONGO_PORT)
    return client[MONGO_DB]


def format_size(size_bytes: int) -> str:
    """Format bytes into human-readable size."""
    if size_bytes is None:
        return "unknown"
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if abs(size_bytes) < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def format_torrent(doc: dict) -> dict:
    """Format a torrent document for output."""
    info_hash = doc.get("info_hash", "")
    if isinstance(info_hash, bytes):
        info_hash = info_hash.hex()

    files = doc.get("files", [])
    file_list = []
    if files:
        for f in files[:10]:  # Limit to first 10 files
            file_list.append({
                "path": "/".join(f.get("path", [])) if isinstance(f.get("path"), list) else f.get("path", ""),
                "size": format_size(f.get("length", 0))
            })
        if len(files) > 10:
            file_list.append({"note": f"... and {len(files) - 10} more files"})

    result = {
        "name": doc.get("name", "Unknown"),
        "info_hash": info_hash,
        "size": format_size(doc.get("length", 0)),
        "size_bytes": doc.get("length", 0),
        "magnet": f"magnet:?xt=urn:btih:{info_hash}",
    }

    if doc.get("crawl_date"):
        result["crawl_date"] = str(doc["crawl_date"])

    if file_list:
        result["files"] = file_list
        result["file_count"] = len(files)

    return result


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List available tools."""
    return [
        Tool(
            name="search_torrents",
            description="Search for torrents by keyword. Returns matching torrents with name, size, and magnet link.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (keywords to find in torrent names)"
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 20, max: 100)",
                        "default": 20
                    }
                },
                "required": ["query"]
            }
        ),
        Tool(
            name="get_torrent",
            description="Get detailed information about a specific torrent by its info_hash.",
            inputSchema={
                "type": "object",
                "properties": {
                    "info_hash": {
                        "type": "string",
                        "description": "The 40-character hex info_hash of the torrent"
                    }
                },
                "required": ["info_hash"]
            }
        ),
        Tool(
            name="list_recent_torrents",
            description="List recently crawled torrents from the DHT network.",
            inputSchema={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 20, max: 100)",
                        "default": 20
                    },
                    "hours": {
                        "type": "integer",
                        "description": "Only show torrents from the last N hours (default: 24)",
                        "default": 24
                    }
                }
            }
        ),
        Tool(
            name="list_top_torrents",
            description="List top/most popular torrents based on size or activity.",
            inputSchema={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 20, max: 100)",
                        "default": 20
                    },
                    "sort_by": {
                        "type": "string",
                        "enum": ["size", "recent"],
                        "description": "Sort by 'size' (largest first) or 'recent' (newest first)",
                        "default": "size"
                    }
                }
            }
        ),
        Tool(
            name="get_database_stats",
            description="Get statistics about the torrent database (total torrents, hashes, etc.).",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        )
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Handle tool calls."""
    db = get_db()

    if name == "search_torrents":
        query = arguments.get("query", "").strip()
        limit = min(arguments.get("limit", 20), 100)

        if not query:
            return [TextContent(type="text", text="Error: Search query is required")]

        # Use MongoDB text search on name_array field
        # The crawler stores tokenized names in name_array for text search
        try:
            # Try text search first (requires text index)
            cursor = db.torrents.find(
                {"$text": {"$search": query}},
                {"score": {"$meta": "textScore"}}
            ).sort([("score", {"$meta": "textScore"})]).limit(limit)
            results = list(cursor)
        except Exception:
            # Fallback to regex search if text index not available
            regex = re.compile(re.escape(query), re.IGNORECASE)
            cursor = db.torrents.find({"name": regex}).limit(limit)
            results = list(cursor)

        if not results:
            return [TextContent(type="text", text=f"No torrents found matching '{query}'")]

        formatted = [format_torrent(doc) for doc in results]
        output = f"Found {len(formatted)} torrents matching '{query}':\n\n"
        for i, t in enumerate(formatted, 1):
            output += f"{i}. {t['name']}\n"
            output += f"   Size: {t['size']}\n"
            output += f"   Magnet: {t['magnet']}\n\n"

        return [TextContent(type="text", text=output)]

    elif name == "get_torrent":
        info_hash = arguments.get("info_hash", "").strip().lower()

        if not info_hash or len(info_hash) != 40:
            return [TextContent(type="text", text="Error: Valid 40-character info_hash is required")]

        # Try to find by hex string or binary
        doc = db.torrents.find_one({"info_hash": info_hash})
        if not doc:
            # Try binary format
            try:
                doc = db.torrents.find_one({"info_hash": bytes.fromhex(info_hash)})
            except ValueError:
                pass

        if not doc:
            return [TextContent(type="text", text=f"Torrent with info_hash '{info_hash}' not found")]

        t = format_torrent(doc)
        output = f"Torrent Details:\n\n"
        output += f"Name: {t['name']}\n"
        output += f"Size: {t['size']}\n"
        output += f"Info Hash: {t['info_hash']}\n"
        output += f"Magnet: {t['magnet']}\n"

        if t.get("crawl_date"):
            output += f"Crawl Date: {t['crawl_date']}\n"

        if t.get("files"):
            output += f"\nFiles ({t['file_count']} total):\n"
            for f in t["files"]:
                if "note" in f:
                    output += f"  {f['note']}\n"
                else:
                    output += f"  - {f['path']} ({f['size']})\n"

        return [TextContent(type="text", text=output)]

    elif name == "list_recent_torrents":
        limit = min(arguments.get("limit", 20), 100)
        hours = arguments.get("hours", 24)

        cutoff = datetime.utcnow() - timedelta(hours=hours)
        cursor = db.torrents.find(
            {"crawl_date": {"$gte": cutoff}}
        ).sort("crawl_date", -1).limit(limit)

        results = list(cursor)

        if not results:
            # Try without date filter if no recent results
            cursor = db.torrents.find().sort("crawl_date", -1).limit(limit)
            results = list(cursor)
            if results:
                output = f"No torrents in the last {hours} hours. Showing {len(results)} most recent:\n\n"
            else:
                return [TextContent(type="text", text="No torrents found in database")]
        else:
            output = f"Found {len(results)} torrents in the last {hours} hours:\n\n"

        formatted = [format_torrent(doc) for doc in results]
        for i, t in enumerate(formatted, 1):
            output += f"{i}. {t['name']}\n"
            output += f"   Size: {t['size']}"
            if t.get("crawl_date"):
                output += f" | Crawled: {t['crawl_date']}"
            output += f"\n   Magnet: {t['magnet']}\n\n"

        return [TextContent(type="text", text=output)]

    elif name == "list_top_torrents":
        limit = min(arguments.get("limit", 20), 100)
        sort_by = arguments.get("sort_by", "size")

        if sort_by == "size":
            cursor = db.torrents.find().sort("length", -1).limit(limit)
            description = "largest"
        else:
            cursor = db.torrents.find().sort("crawl_date", -1).limit(limit)
            description = "most recent"

        results = list(cursor)

        if not results:
            return [TextContent(type="text", text="No torrents found in database")]

        formatted = [format_torrent(doc) for doc in results]
        output = f"Top {len(formatted)} {description} torrents:\n\n"
        for i, t in enumerate(formatted, 1):
            output += f"{i}. {t['name']}\n"
            output += f"   Size: {t['size']}\n"
            output += f"   Magnet: {t['magnet']}\n\n"

        return [TextContent(type="text", text=output)]

    elif name == "get_database_stats":
        stats = {
            "torrents_count": db.torrents.count_documents({}),
            "hashes_count": db.dht_hash.count_documents({}),
        }

        # Get recent activity
        now = datetime.utcnow()
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)

        stats["torrents_last_24h"] = db.torrents.count_documents({"crawl_date": {"$gte": day_ago}})
        stats["torrents_last_7d"] = db.torrents.count_documents({"crawl_date": {"$gte": week_ago}})

        # Database size info
        try:
            db_stats = db.command("dbstats")
            stats["database_size"] = format_size(db_stats.get("dataSize", 0))
            stats["storage_size"] = format_size(db_stats.get("storageSize", 0))
        except Exception:
            pass

        output = "Database Statistics:\n\n"
        output += f"Total Torrents: {stats['torrents_count']:,}\n"
        output += f"Total Hashes: {stats['hashes_count']:,}\n"
        output += f"Torrents (last 24h): {stats['torrents_last_24h']:,}\n"
        output += f"Torrents (last 7d): {stats['torrents_last_7d']:,}\n"

        if "database_size" in stats:
            output += f"\nDatabase Size: {stats['database_size']}\n"
            output += f"Storage Size: {stats['storage_size']}\n"

        return [TextContent(type="text", text=output)]

    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


async def main():
    """Run the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
