# Royauté Discord Bot - Architecture Overview

## Table of Contents
1. [Manager vs Worker Bots](#manager-vs-worker-bots)
2. [Dynamic Guild & Role Management](#dynamic-guild--role-management)
3. [Streaming Status](#streaming-status)
4. [Multi-Instance Coordination](#multi-instance-coordination)
5. [Deployment Guide](#deployment-guide)

---

## Manager vs Worker Bots

### Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                        Firebase Realtime DB                      │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────────────┐  │
│  │ Upload Queue │  │  Workers     │  │ Guild Configs       │  │
│  │   (tasks)    │  │ (heartbeats) │  │ (roles, settings)   │  │
│  └──────────────┘  └──────────────┘  └─────────────────────┘  │
└──────────────┬──────────────┬──────────────┬───────────────────┘
               │              │              │
               │              │              │
┌──────────────▼──────────────▼──────────────▼───────────────────┐
│                      MANAGER BOT                                │
│  ┌─────────────────────────────────────────────────────────┐  │
│  │ • Monitors worker heartbeats (every 30s)                 │  │
│  │ • Detects dead workers (no heartbeat > 2 min)            │  │
│  │ • Reassigns tasks from dead workers                      │  │
│  │ • Admin commands: /manager-status, /manager-workers      │  │
│  │ • Leader election (multiple managers compete)            │  │
│  │ • Token: MANAGER_BOT_TOKEN (separate Discord app)        │  │
│  │ • Single instance (with failover support)                │  │
│  └─────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
               ▲
               │ Monitoring & Health Checks
               │
┌──────────────┴──────────────────────────────────────────────────┐
│                      WORKER BOTS (3-5 instances)                │
│  ┌──────────────────┐  ┌──────────────────┐  ┌───────────────┐│
│  │  Worker #1       │  │  Worker #2       │  │  Worker #3    ││
│  │  corleo-         │  │  lonely-         │  │  corleo-      ││
│  │  diamonds-a3f2   │  │  nostylist-7b1e  │  │  ghost-f4a9   ││
│  ├──────────────────┤  ├──────────────────┤  ├───────────────┤│
│  │ • Process queue  │  │ • Process queue  │  │ • Process     ││
│  │ • User commands  │  │ • User commands  │  │   queue       ││
│  │ • Heartbeat→FB   │  │ • Heartbeat→FB   │  │ • User cmds   ││
│  │ • DISCORD_BOT_   │  │ • DISCORD_BOT_   │  │ • Heartbeat   ││
│  │   TOKEN          │  │   TOKEN          │  │ • TOKEN       ││
│  └──────────────────┘  └──────────────────┘  └───────────────┘│
└─────────────────────────────────────────────────────────────────┘
               ▲
               │ User Interactions
               │
┌──────────────┴──────────────────────────────────────────────────┐
│                    DISCORD GUILDS (ANY SERVER)                  │
│  Guild A, Guild B, Guild C... (auto-discovered)                 │
└─────────────────────────────────────────────────────────────────┘
```

### Manager Bot

**Purpose**: Centralized coordination service that monitors workers and manages task distribution.

**Key Features**:
- ✅ **Separate Discord Application**: Uses `MANAGER_BOT_TOKEN` (different from worker token)
- ✅ **Single Instance**: Only one manager runs at a time (with failover via leader election)
- ✅ **Health Monitoring**: Tracks worker heartbeats every 30 seconds
- ✅ **Dead Worker Detection**: Marks workers as dead if no heartbeat for 2 minutes
- ✅ **Task Reassignment**: Automatically reassigns tasks from dead workers back to queue
- ✅ **Admin Commands**: Special commands for monitoring (`/manager-status`, `/manager-workers`)
- ✅ **Leader Election**: Multiple managers can compete for leadership using Firebase leases

**How It Works**:
1. Manager starts and attempts to acquire leader lease in Firebase
2. If successful, becomes active leader and starts monitoring workers
3. Continuously checks worker heartbeats in Firebase (every 30s)
4. If worker heartbeat expires (>2 min), marks worker as dead
5. Finds all tasks assigned to dead worker and resets them to "pending"
6. Refreshes leader lease every 2 minutes to maintain leadership

**Entry Point**: `python manager_main.py`

**Required Environment**:
```bash
MANAGER_BOT_TOKEN=your_manager_bot_token_here
MANAGER_BOT_ENABLED=true
WORKER_MODE=false
```

---

### Worker Bots

**Purpose**: Process upload queue, handle user commands, and serve Discord users.

**Key Features**:
- ✅ **Multiple Instances**: Run 3-5 workers in parallel for load distribution
- ✅ **Same Discord Token**: All workers use `DISCORD_BOT_TOKEN` (same Discord application)
- ✅ **Unique Names**: Each worker gets unique name from Dom Corleo/Destroy Lonely songs
- ✅ **Queue Processing**: Workers atomically claim tasks from Firebase queue
- ✅ **User Commands**: All slash commands (`/status`, `/whitelist`, `/verify`, etc.)
- ✅ **Heartbeat**: Send heartbeat to Firebase every 30 seconds
- ✅ **Auto-Registration**: Automatically register with manager on startup

**Worker Naming Convention**:
Workers are named after Dom Corleo and Destroy Lonely songs:
- Format: `{artist}-{song}-{random}` (e.g., `corleo-diamonds-a3f2`)
- Dom Corleo: BACKPACK, DIAMONDS, MOLLY, PAPARAZZI, GHOST, ANTISOCIAL, etc.
- Destroy Lonely: NOSTYLIST, BANE, CAMEINWITHABLAME, ALLDAY, REDLIGHT, etc.

**How It Works**:
1. Worker starts and generates unique name (e.g., `lonely-nostylist-7b1e`)
2. Registers with manager by writing to Firebase `coordination/workers/{instance_id}`
3. Starts background task to consume upload queue
4. Sends heartbeat to Firebase every 30 seconds
5. Atomically claims tasks from queue using Firebase transactions
6. Processes tasks (upload to Discord) and marks as completed
7. Handles user slash commands in all guilds

**Entry Point**: `python main.py`

**Required Environment**:
```bash
DISCORD_BOT_TOKEN=your_worker_bot_token_here
WORKER_MODE=true
MANAGER_BOT_ENABLED=false
```

---

### Task Distribution Flow

```
┌─────────────┐       ┌──────────────┐       ┌─────────────┐
│  Producer   │──────>│ Upload Queue │<──────│  Consumer   │
│  (Scanner)  │ 1.    │  (Firebase)  │  2.   │  (Worker)   │
└─────────────┘Enqueue└──────────────┘ Dequeue└─────────────┘
                              │
                              │ 3. Monitor
                              ▼
                       ┌─────────────┐
                       │   Manager   │
                       │   (Health)  │
                       └─────────────┘
```

**Step-by-Step**:

1. **Producer** scans media directory and enqueues tasks
   ```javascript
   {
     "task_id": "task-abc123",
     "guild_id": 123456789,
     "folder_name": "alo",
     "file_path": "media/alo/video.mp4",
     "file_hash": "sha256...",
     "status": "pending",
     "assigned_to": null,
     "priority": 2
   }
   ```

2. **Worker** claims task atomically via Firebase transaction
   ```javascript
   // Transaction updates task:
   {
     "status": "processing",
     "assigned_to": "corleo-diamonds-a3f2",
     "started_at": "2026-01-01T12:00:00Z"
   }
   ```

3. **Worker** processes task (upload to Discord)

4. **Worker** marks task as completed
   ```javascript
   {
     "status": "completed",
     "completed_at": "2026-01-01T12:00:15Z"
   }
   ```

5. **Manager** monitors worker heartbeats
   - If worker dies mid-task, manager reassigns task back to "pending"
   - Another worker picks up the task automatically

---

## Dynamic Guild & Role Management

### Auto-Discovery (No .env Editing!)

**Old Approach** (manual configuration):
```bash
# Had to manually edit .env for each server
GUILD_IDS=123456789,987654321
ADMIN_ROLE_ID=111111
WHITELIST_ROLE_ID=222222
```

**New Approach** (automatic):
```python
# Bot automatically discovers guilds when it joins/leaves
# No .env editing required!

@bot.event
async def on_guild_join(guild):
    """Auto-register guild when bot joins"""
    Config.register_guild(guild.id)
    # Sync slash commands to new guild
    await bot.tree.sync(guild=guild)

@bot.event
async def on_guild_remove(guild):
    """Auto-unregister guild when bot is kicked"""
    Config.unregister_guild(guild.id)
```

### Per-Guild Role Management

**Roles are now stored in Firebase** per-guild:

```javascript
// Firebase: guild_configs/{guild_id}
{
  "guild_id": 123456789,
  "roles": {
    "admin_role_id": 111111,      // Guild-specific admin role
    "whitelist_role_id": 222222,  // Guild-specific whitelist role
    "view_only_role_id": 333333   // Guild-specific view-only role
  },
  "settings": {
    "category_name": "Media Uploads",
    "streaming_status": "Custom Status"
  }
}
```

**Setup Command** (runs once per guild):
```bash
/setup-roles
  admin_role: @Admins
  whitelist_role: @Verified Users
  view_only_role: @Viewers
```

**Benefits**:
- ✅ Each guild has its own role configuration
- ✅ No .env file editing needed
- ✅ Roles persist in Firebase (survive bot restarts)
- ✅ Can update roles dynamically via command

---

### Role Hierarchy

**1. Bot Owner (Hardcoded)**
```python
# Hardcoded in config.py for maximum security
AUTHORIZED_USER_IDS = {382368863544672258}
```
- Full access to all commands
- Can manage all guilds
- Cannot be changed via commands

**2. Admin Role (Per-Guild)**
- Set via `/setup-roles admin_role:@Admins`
- Access to admin commands: `/status`, `/scan`, `/config`
- Can manage whitelist, verification, invites

**3. Whitelist Role (Per-Guild)**
- Set via `/setup-roles whitelist_role:@Verified`
- Can upload to "unamed" folders (whitelist-only content)
- Can use whitelist commands

**4. View Only Role (Per-Guild)**
- Set via `/setup-roles view_only_role:@Viewers`
- Read-only access to certain commands
- Cannot upload or modify settings

**5. Everyone Else**
- Can upload to public folders
- Can use verification system
- Limited command access

---

## Streaming Status

### Worker Bot Status

**All worker bots display a simple streaming status**:

```python
# Worker status (set in config.py)
STREAMING_STATUS = ":p"
STREAMING_URL = "https://twitch.tv/royaute"
```

**Visual Result**:
```
🟣 :p
   Streaming https://twitch.tv/royaute
```

### Manager Bot Status (Rotating Lyrics)

**Manager bot rotates through Mac Miller - Fight the Feeling lyrics** every 15 minutes:

```python
MANAGER_STATUS_LYRICS = [
    "I don't know much at all",
    "But I'll fight to the death to do it well",
    "So live and let, live and let die",
    "I'm still living so I'm supposed to try",
    "They say drugs are bad, but I live a dream",
    "I don't need another day of your disdain",
    "Everything will be okay in the end",
    "If it's not okay, it's not the end",
    "Always felt like I'm supposed to be here",
    "Yeah, I'm supposed to be here",
    "Everything good, you know we got it",
    "I ain't worried about nothin'",
    "I put my one up in the air",
    "If you got love, baby we can share",
    "And we'll fight to the death to do it well",
    "So live and let, live and let die"
]
```

**How It Works**:
- Manager bot starts with first lyric
- Every 15 minutes, rotates to next lyric
- Loops back to beginning after last lyric
- Background task handles rotation automatically

**Visual Result** (changes every 15 min):
```
🟣 I don't know much at all
   Streaming https://twitch.tv/royaute

🟣 But I'll fight to the death to do it well
   Streaming https://twitch.tv/royaute

🟣 So live and let, live and let die
   Streaming https://twitch.tv/royaute
```

---

## Multi-Instance Coordination

### Firebase-Based Coordination

All coordination happens via Firebase Realtime Database (no REST API needed):

**1. Worker Registry**
```javascript
// Firebase: coordination/workers/{instance_id}
{
  "corleo-diamonds-a3f2": {
    "started_at": "2026-01-01T12:00:00Z",
    "last_heartbeat": "2026-01-01T12:05:30Z",
    "status": "active",
    "current_tasks": 2,
    "guild_ids": [123456789, 987654321]
  }
}
```

**2. Leader Lease** (for manager failover)
```javascript
// Firebase: coordination/leader_lease
{
  "instance_id": "manager-main",
  "acquired_at": "2026-01-01T12:00:00Z",
  "expires_at": "2026-01-01T12:05:00Z"  // 5 min TTL
}
```

**3. Distributed Locks** (for critical operations)
```javascript
// Firebase: coordination/locks/{lock_name}
{
  "upload_123456789_alo": {
    "held_by": "corleo-diamonds-a3f2",
    "acquired_at": "2026-01-01T12:00:00Z",
    "expires_at": "2026-01-01T12:01:00Z"  // 1 min TTL
  }
}
```

### Atomic Task Claiming

**Firebase Transactions** ensure only one worker claims a task:

```python
async def _claim_task_atomic(self, task_id: str, instance_id: str) -> bool:
    """Atomically claim task using Firebase transaction"""
    task_ref = self.queue_ref.child(task_id)

    def claim_transaction(current_value):
        # Check if task is still pending
        if current_value is None:
            return None  # Task doesn't exist

        if current_value.get('status') != 'pending':
            return None  # Task already claimed

        # Claim the task
        current_value['status'] = 'processing'
        current_value['assigned_to'] = instance_id
        current_value['started_at'] = datetime.utcnow().isoformat() + 'Z'
        return current_value

    result = task_ref.transaction(claim_transaction)
    return result is not None
```

**Why Transactions?**
- ✅ Only ONE worker can claim a task (no duplicates)
- ✅ Works across multiple instances (VPS + local)
- ✅ No race conditions

---

## Deployment Guide

### Local Development (Your Machine)

**1. Clone and Setup**
```bash
cd "c:\Users\Shadow\Desktop\Main Work\post\royauté"
pip install -r requirements.txt
cp .env.example .env
```

**2. Configure .env**
```bash
# Minimum required configuration
DISCORD_BOT_TOKEN=your_worker_token_here
FIREBASE_DATABASE_URL=https://your-project.firebaseio.com
FIREBASE_KEY_PATH=firebase-key.json

# For manager bot (optional locally)
MANAGER_BOT_TOKEN=your_manager_token_here

# Streaming status (optional)
STREAMING_STATUS=Royauté Dev | Local Testing
STREAMING_URL=https://twitch.tv/royaute_dev
```

**3. Run Worker Bot**
```bash
python main.py
```

**4. Run Manager Bot (separate terminal)**
```bash
# Edit .env:
# WORKER_MODE=false
# MANAGER_BOT_ENABLED=true

python manager_main.py
```

### VPS Deployment (Production)

**1. Deploy Manager Bot** (single instance)
```bash
ssh root@your-vps
cd /root/royaute
git pull

# Configure manager
echo "WORKER_MODE=false" >> .env
echo "MANAGER_BOT_ENABLED=true" >> .env
echo "MANAGER_BOT_TOKEN=your_token" >> .env

# Run with systemd or screen
screen -S manager
python manager_main.py
```

**2. Deploy Worker Bots** (3-5 instances)
```bash
# Worker 1
screen -S worker1
python main.py

# Worker 2 (new screen session)
screen -S worker2
python main.py

# Worker 3
screen -S worker3
python main.py
```

**3. Hybrid Deployment** (VPS + Local)
```
VPS (alone.best):
  - Manager Bot (1 instance)
  - Worker Bot #1
  - Worker Bot #2

Local Machine:
  - Worker Bot #3
  - Worker Bot #4 (optional)
```

All workers share the same Firebase queue and coordinate automatically!

---

## Summary

### Key Improvements from Old Architecture

| Feature | Old | New |
|---------|-----|-----|
| **Guild Management** | Manual .env editing | Auto-discovered |
| **Role Management** | Global hardcoded | Per-guild Firebase |
| **Streaming Status** | Not supported | Global + per-guild |
| **Scalability** | Single instance | Multi-worker |
| **Deployment** | One location only | Hybrid (VPS + local) |
| **Coordination** | None | Firebase-based |
| **Task Distribution** | Direct upload | Queued with retry |
| **Worker Naming** | Generic IDs | Song-based names |

### Quick Start Checklist

- [ ] Set `DISCORD_BOT_TOKEN` in .env
- [ ] Set `FIREBASE_DATABASE_URL` and `FIREBASE_KEY_PATH`
- [ ] (Optional) Set `STREAMING_STATUS` and `STREAMING_URL`
- [ ] Run `python main.py` for worker
- [ ] (Optional) Run `python manager_main.py` for manager
- [ ] Invite bot to any Discord server (auto-registers)
- [ ] Run `/setup-roles` in each guild to configure roles
- [ ] Start uploading files to `media/` directory

No more .env editing for new servers! 🎉
