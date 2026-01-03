# Royauté Discord Bot v2.0

Multi-Agent Upload System with Dynamic Configuration

---

## Overview

Royauté is a complete architectural rewrite of the Discord media upload bot, featuring:

- **Multi-Worker Architecture**: 3-5 parallel worker instances + 1 manager bot
- **Dynamic Configuration**: Works in ANY Discord server without .env editing
- **Per-Guild Roles**: Roles managed via slash commands, stored in Firebase
- **Firebase Coordination**: Distributed task queue with atomic claiming
- **Streaming Status**: Workers show `:p`, Manager rotates Mac Miller lyrics
- **Hybrid Deployment**: Run workers on VPS + local machine simultaneously

---

## Quick Start

### 1. Install Dependencies
```bash
cd royauté
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
```

Edit `.env`:
```bash
# Required
DISCORD_BOT_TOKEN=your_worker_token_here
FIREBASE_DATABASE_URL=https://your-project.firebaseio.com
FIREBASE_KEY_PATH=firebase-key.json

# Optional (for manager bot)
MANAGER_BOT_TOKEN=your_manager_token_here

# Optional (customize status)
STREAMING_STATUS=:p
STREAMING_URL=https://twitch.tv/royaute
```

### 3. Run Worker Bot
```bash
python main.py
```

### 4. Run Manager Bot (Optional)
```bash
# In separate terminal
python manager_main.py
```

### 5. Invite Bot to Discord
Use OAuth URL with `bot` + `applications.commands` scopes and administrator permissions.

### 6. Configure Roles (In Discord)
```bash
/setup-roles
  admin_role: @Admins
  whitelist_role: @Verified
  view_only_role: @Viewers
```

### 7. Start Uploading
```bash
# Place files in media/ directory
/scan  # Scan and enqueue files
```

Done! The bot is ready to use in unlimited servers!

---

## Features

### Dynamic Guild Management
- Works in **any Discord server** - just invite the bot
- Auto-registers guilds on join, unregisters on leave
- No .env editing required for new servers

### Per-Guild Roles
- Admin, Whitelist, and View-Only roles configured per-guild
- Managed via `/setup-roles` command
- Stored in Firebase (persists across restarts)

### Multi-Worker System
- 3-5 worker instances process uploads in parallel
- Workers named after Dom Corleo & Destroy Lonely songs
- Example: `corleo-diamonds-a3f2`, `lonely-nostylist-7b1e`

### Manager Bot
- Separate Discord application for coordination
- Monitors worker heartbeats (every 30 seconds)
- Detects dead workers (2-minute timeout)
- Reassigns tasks from dead workers
- Rotates Mac Miller lyrics every 15 minutes

### Upload Pipeline
- Firebase-backed distributed queue
- Atomic task claiming (no duplicates)
- Priority-based ordering (HIGH → NORMAL → LOW)
- Automatic retry (max 3 attempts)
- SHA256 file deduplication
- Roblox profile link extraction from .txt files

---

## Commands

### Admin Commands
- `/status` - Show bot status and statistics
- `/scan [folder]` - Scan media directory and enqueue uploads
- `/setup-roles` - Configure guild roles
- `/reorganize` - Reorganize channels into categories

### Whitelist Commands
- `/whitelist-add` - Add user to whitelist
- `/whitelist-remove` - Remove from whitelist
- `/whitelist-list` - List whitelisted users
- `/whitelist-check [user]` - Check whitelist status

### Verification Commands
- `/verify` - Post verification button
- `/key [max_uses] [expires_hours]` - Generate bypass key
- `/verify-user` - Manually verify user
- `/unverify-user` - Remove verification
- `/verified-list` - List verified users

### Utility Commands
- `/ping` - Check bot latency
- `/info` - Show bot information
- `/help` - Show available commands

### Manager Commands (Owner Only)
- `/manager-status` - System status
- `/manager-workers` - List all workers
- `/manager-queue` - Queue statistics

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Firebase Realtime DB                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │ Upload Queue │  │   Workers    │  │ Guild Configs│ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
└───────────────┬──────────────┬──────────────┬──────────┘
                │              │              │
        ┌───────▼──────────────▼──────────────▼───────┐
        │           MANAGER BOT (Coordinator)         │
        │  • Monitors worker health                   │
        │  • Reassigns tasks from dead workers        │
        │  • Mac Miller lyric rotation (15 min)       │
        └─────────────────────┬───────────────────────┘
                              │
        ┌─────────────────────▼───────────────────────┐
        │     WORKER BOTS (3-5 instances)             │
        │  ┌───────────┐  ┌───────────┐  ┌─────────┐│
        │  │ Worker #1 │  │ Worker #2 │  │Worker #3││
        │  │ corleo-   │  │ lonely-   │  │ corleo- ││
        │  │ diamonds  │  │ nostylist │  │ ghost   ││
        │  └───────────┘  └───────────┘  └─────────┘│
        └─────────────────────────────────────────────┘
                              │
        ┌─────────────────────▼───────────────────────┐
        │         DISCORD GUILDS (Unlimited)          │
        └─────────────────────────────────────────────┘
```

---

## Project Structure

```
royauté/
├── commands/               # Discord slash commands (Cogs)
│   ├── admin_commands.py
│   ├── whitelist_commands.py
│   ├── verification_commands.py
│   └── utility_commands.py
├── core/                   # Core bot implementation
│   ├── exceptions.py
│   └── worker_bot_manager.py
├── database/               # Data access layer
│   ├── repositories/
│   │   ├── upload_repository.py
│   │   ├── whitelist_repository.py
│   │   ├── guild_config_repository.py
│   │   ├── worker_repository.py
│   │   ├── verification_repository.py
│   │   └── invite_repository.py
│   └── schema.py
├── docs/                   # Documentation
│   ├── ARCHITECTURE.md
│   ├── DYNAMIC_FEATURES.md
│   └── IMPLEMENTATION_COMPLETE.md
├── integrations/           # External integrations
│   ├── discord/
│   │   └── channel_manager.py
│   └── firebase/
│       └── client.py
├── manager/                # Manager bot
│   ├── manager_bot.py
│   └── manager_commands.py
├── models/                 # Data models
│   └── queue_task.py
├── shared/                 # Shared utilities
│   ├── constants.py
│   ├── logger.py
│   └── rate_limiter.py
├── upload/                 # Upload pipeline
│   ├── queue.py
│   ├── file_validator.py
│   ├── producer.py
│   ├── consumer.py
│   └── uploader.py
├── config.py               # Configuration management
├── main.py                 # Worker bot entry point
├── manager_main.py         # Manager bot entry point
├── requirements.txt        # Python dependencies
└── .env.example            # Environment template
```

---

## Deployment

### Local Development
```bash
python main.py              # Start worker bot
python manager_main.py      # Start manager bot (separate terminal)
```

### VPS Deployment
```bash
# Manager bot (single instance)
screen -S manager
python manager_main.py

# Worker bot #1
screen -S worker1
python main.py

# Worker bot #2
screen -S worker2
python main.py
```

### Hybrid Deployment
Run manager + some workers on VPS, additional workers on local machine.
All workers share the same Firebase queue and coordinate automatically!

---

## Configuration

### No .env Editing Required!
- Guilds are auto-discovered when bot joins
- Roles are configured via `/setup-roles` command
- Settings stored in Firebase per-guild

### Minimal .env Setup
```bash
# Only 3 required variables:
DISCORD_BOT_TOKEN=...
FIREBASE_DATABASE_URL=...
FIREBASE_KEY_PATH=firebase-key.json
```

### Everything Else is Dynamic
- Guild registration: Automatic
- Role configuration: `/setup-roles`
- Channel creation: Automatic
- Worker coordination: Firebase

---

## Documentation

- [ARCHITECTURE.md](docs/ARCHITECTURE.md) - Complete architecture guide (500+ lines)
- [DYNAMIC_FEATURES.md](docs/DYNAMIC_FEATURES.md) - Dynamic features & setup (400+ lines)
- [IMPLEMENTATION_COMPLETE.md](docs/IMPLEMENTATION_COMPLETE.md) - Full implementation summary

---

## Technical Highlights

- **7,000+ lines** of production code
- **33 files** created
- **Repository pattern** for data access
- **Firebase transactions** for atomic operations
- **Structured logging** with JSON + colored console
- **Type-safe configuration** with dataclasses
- **40+ custom exceptions** for error handling
- **Comprehensive command system** with permission checks

---

## Streaming Status

### Worker Bots
Display simple `:p` status while streaming

### Manager Bot
Rotates through Mac Miller - Fight the Feeling lyrics every 15 minutes:
1. "I don't know much at all"
2. "But I'll fight to the death to do it well"
3. "So live and let, live and let die"
4. ...and 13 more lyrics

---

## Requirements

- Python 3.10+
- Discord.py 2.3.2+
- Firebase Admin SDK
- See [requirements.txt](requirements.txt) for full list

---

## License

Private project for personal use.

---

## Support

For issues or questions, refer to documentation in `docs/` folder.

---

## Version

**v2.0.0** - Complete architectural rewrite
- Multi-agent system
- Dynamic configuration
- Firebase coordination
- Unlimited scalability

**Ready for deployment: January 3rd, 2026** 🚀
