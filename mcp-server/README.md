# dhtcrawler2 MCP Server

An MCP (Model Context Protocol) server that exposes the dhtcrawler2 torrent database to Claude.

## Prerequisites

- Python 3.10+
- MongoDB running with the dhtcrawler2 database
- The dhtcrawler2 crawler must have collected some data

## Installation

```bash
cd mcp-server
pip install -e .
```

Or install dependencies directly:

```bash
pip install mcp pymongo
```

## Configuration

Set environment variables to configure MongoDB connection:

| Variable | Default | Description |
|----------|---------|-------------|
| `MONGO_HOST` | `localhost` | MongoDB host |
| `MONGO_PORT` | `27017` | MongoDB port |
| `MONGO_DB` | `dht` | Database name |

## Running the Server

```bash
python server.py
```

Or after installation:

```bash
dhtcrawler-mcp
```

## Claude Desktop Configuration

Add to your Claude Desktop config (`~/.config/claude/claude_desktop_config.json` on Linux, `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "dhtcrawler": {
      "command": "python",
      "args": ["/path/to/dhtcrawler2/mcp-server/server.py"],
      "env": {
        "MONGO_HOST": "localhost",
        "MONGO_PORT": "27017",
        "MONGO_DB": "dht"
      }
    }
  }
}
```

## Available Tools

### search_torrents
Search for torrents by keyword.

**Parameters:**
- `query` (required): Search keywords
- `limit` (optional): Max results, default 20, max 100

### get_torrent
Get detailed information about a specific torrent.

**Parameters:**
- `info_hash` (required): 40-character hex info_hash

### list_recent_torrents
List recently crawled torrents.

**Parameters:**
- `limit` (optional): Max results, default 20
- `hours` (optional): Only show torrents from the last N hours, default 24

### list_top_torrents
List top torrents by size or recency.

**Parameters:**
- `limit` (optional): Max results, default 20
- `sort_by` (optional): "size" or "recent", default "size"

### get_database_stats
Get database statistics (total counts, recent activity, storage size).

## Example Usage in Claude

Once configured, you can ask Claude:

- "Search for Linux ISO torrents"
- "Show me the 10 largest torrents in the database"
- "What are the database statistics?"
- "Get details for torrent with hash abc123..."
- "List torrents added in the last 6 hours"
