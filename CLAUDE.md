# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

dhtcrawler2 is a DHT (Distributed Hash Table) crawler written in Erlang that:
- Joins DHT P2P networks and collects torrent metadata (hashes, names, file sizes)
- Stores data in MongoDB
- Provides HTTP interface for searching torrents by keyword
- Supports MongoDB text search and Sphinx/CoreSeek full-text search

This branch contains pre-compiled Erlang beam files. Source code is on the `src` branch.

## Running the System

### Prerequisites
- Erlang R16B or newer
- MongoDB (with `--setParameter textSearchEnabled=true`)
- Optional: Sphinx/CoreSeek for advanced search

### Startup Commands (Linux)

```bash
# Start MongoDB first
mongod --dbpath /path/to/db --setParameter textSearchEnabled=true

# Start crawler (collects hashes from DHT network)
erl -pa ebin -noshell -s crawler_app start

# Start hash reader (downloads torrent metadata) - 4 workers
erl -pa ebin -noshell -run hash_reader_sup start_standalone localhost 27017 4

# Start HTTP server on port 8000 with 5 workers
erl -pa ebin -noshell -run crawler_http start localhost 27017 8000 5
```

Access web interface at `http://localhost:8000`

### Windows
Use the batch files: `win_start_crawler.bat`, `win_start_hash.bat`, `win_start_http.bat`

## Architecture

```
DHT Network
    ↓
[crawler_app] → Collects info_hash values from DHT
    ↓
[hash_cache_writer] → Batches writes (100 at a time)
    ↓
MongoDB (dht_hash collection)
    ↓
[hash_reader] → Downloads torrent metadata, parses files
    ↓
MongoDB (torrents collection)
    ↓
[crawler_http / sphinx_builder] → Search indexing and HTTP API
```

## MongoDB Collections

- **dht_hash**: Raw hashes from DHT (`info_hash`, `crawl_date`, `status`)
- **torrents**: Full torrent metadata (`name`, `info_hash`, `length`, `files`, `crawl_date`, `name_array`)
- **wait_download**: Download queue
- **date_index**: Pre-computed date ranges for Sphinx queries

## Key Modules (in ebin/)

| Module | Purpose |
|--------|---------|
| `crawler_app` | Main entry point, starts DHT crawler |
| `hash_reader_sup` | Supervisor for hash reader workers |
| `crawler_http` | HTTP server entry point |
| `db_store_mongo` | MongoDB storage abstraction (core DB logic) |
| `http_handler` | HTTP request routing (`/e/http_handler:search`, `/e/http_handler:today_top`, `/e/http_handler:stats`) |
| `sphinx_builder` | Builds Sphinx search indexes |

## HTTP API Endpoints

- `/e/http_handler:search?q=keyword` - Search torrents
- `/e/http_handler:today_top` - Top torrents today
- `/e/http_handler:stats` - System statistics

## Configuration Files (in priv/)

Config files are auto-generated on first run:
- `dhtcrawler.config` - Main crawler settings
- `hash_reader.config` - Hash reader settings (includes `search_method`)
- `httpd.config` - HTTP server settings (includes `search_method`)
- `sphinx_builder.config` - Sphinx indexing settings

Dictionary files for Chinese word segmentation:
- `chars.dic`, `words.dic`

## Dependencies (in deps/)

- **kdht**: DHT protocol implementation
- **mongodb**: MongoDB driver
- **bson**: BSON serialization
- **giza**: Sphinx client library
- **ibrowse**: HTTP client

## MCP Server

The `mcp-server/` directory contains a Python MCP server that exposes the torrent database to Claude.

### Setup

```bash
cd mcp-server
pip install mcp pymongo
```

### Running

```bash
MONGO_HOST=localhost MONGO_PORT=27017 python server.py
```

### Available Tools

- `search_torrents` - Search by keyword
- `get_torrent` - Get details by info_hash
- `list_recent_torrents` - List recently crawled torrents
- `list_top_torrents` - List by size or recency
- `get_database_stats` - Database statistics

### Claude Desktop Config

```json
{
  "mcpServers": {
    "dhtcrawler": {
      "command": "python",
      "args": ["/path/to/dhtcrawler2/mcp-server/server.py"],
      "env": {
        "MONGO_HOST": "localhost",
        "MONGO_PORT": "27017"
      }
    }
  }
}
```

## License

MIT License - Copyright 2013 Kevin Lynx
