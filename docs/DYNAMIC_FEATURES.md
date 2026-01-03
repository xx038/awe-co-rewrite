# Dynamic Features & Configuration Guide

## Overview

The Royauté bot now supports **fully dynamic configuration** - no more editing .env files for new servers or roles!

---

## 🌐 Dynamic Guild Management

### Auto-Discovery

**The bot can be used in ANY Discord server** without configuration:

```python
# Old way (manual configuration)
❌ GUILD_IDS=123456789,987654321  # Had to edit .env for each server

# New way (automatic)
✅ Bot auto-discovers guilds when invited
✅ No .env editing required
✅ Works with unlimited servers
```

### How It Works

**1. Bot Joins Server**
```python
@bot.event
async def on_guild_join(guild):
    """Automatically register guild when bot is invited"""
    Config.register_guild(guild.id)
    logger.info(f"Joined new guild: {guild.name} ({guild.id})")

    # Sync slash commands to new guild
    await bot.tree.sync(guild=guild)

    # Create default guild config in Firebase
    await create_default_guild_config(guild.id)
```

**2. Bot Leaves Server**
```python
@bot.event
async def on_guild_remove(guild):
    """Automatically unregister guild when bot is removed"""
    Config.unregister_guild(guild.id)
    logger.info(f"Left guild: {guild.name} ({guild.id})")
```

**3. Bot Starts**
```python
@bot.event
async def on_ready():
    """Discover all guilds on startup"""
    for guild in bot.guilds:
        Config.register_guild(guild.id)

    logger.info(f"Bot ready! Serving {len(bot.guilds)} guilds")
```

### Benefits

- ✅ **Zero Configuration**: Invite bot to any server, it just works
- ✅ **Scalable**: No limit to number of servers
- ✅ **Automatic Cleanup**: Guild data removed when bot is kicked
- ✅ **Persistent**: Guild configs stored in Firebase

---

## 🎭 Dynamic Role Management

### Per-Guild Roles

**Roles are now configured PER-GUILD** via commands (not .env):

```python
# Old way (global roles for all servers)
❌ ADMIN_ROLE_ID=111111
❌ WHITELIST_ROLE_ID=222222
❌ VIEW_ONLY_ROLE_ID=333333

# New way (per-guild roles)
✅ /setup-roles admin_role:@Admins whitelist_role:@Verified
✅ Each guild has its own role configuration
✅ Stored in Firebase, not .env
```

### Setup Command

**Run once per guild** to configure roles:

```bash
/setup-roles
  admin_role: @Admins
  whitelist_role: @Verified Users
  view_only_role: @Viewers
```

**What happens**:
1. Bot validates roles exist in guild
2. Stores role IDs in Firebase under `guild_configs/{guild_id}/roles`
3. Permissions system uses these roles for authorization

### Firebase Structure

```javascript
// Firebase: guild_configs/{guild_id}
{
  "guild_id": 123456789,
  "roles": {
    "admin_role_id": 111111,
    "whitelist_role_id": 222222,
    "view_only_role_id": 333333
  },
  "settings": {
    "category_name": "Media Uploads",
    "verification_required": true
  },
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:00:00Z"
}
```

### Updating Roles

**Change roles anytime** with the same command:

```bash
# Update just admin role
/setup-roles admin_role:@NewAdmins

# Update all roles
/setup-roles
  admin_role:@Admins
  whitelist_role:@Premium
  view_only_role:@Everyone
```

### Role Hierarchy

**1. Bot Owner** (Hardcoded)
```python
AUTHORIZED_USER_IDS = {382368863544672258}
```
- Full access to everything
- Cannot be changed via commands
- Bypasses all permission checks

**2. Admin Role** (Per-Guild)
- Configured via `/setup-roles`
- Can manage bot settings
- Can use admin commands: `/status`, `/scan`, `/config`
- Can manage whitelist and verification

**3. Whitelist Role** (Per-Guild)
- Configured via `/setup-roles`
- Can upload to whitelist-only folders (e.g., "unamed")
- Can use whitelist commands

**4. View Only Role** (Per-Guild)
- Configured via `/setup-roles`
- Read-only access to certain commands
- Cannot modify settings or upload

**5. Everyone Else**
- Can upload to public folders
- Can use verification system
- Limited command access

### Checking Permissions

**Internal permission checks** use guild-specific roles:

```python
async def check_admin(interaction: discord.Interaction) -> bool:
    """Check if user has admin role in this guild"""
    # Get guild-specific admin role ID
    guild_config = Config.get_guild_config(interaction.guild_id)
    admin_role_id = guild_config.get_admin_role_id()

    # Check if user has role
    if admin_role_id:
        return any(role.id == admin_role_id for role in interaction.user.roles)

    return False
```

---

## 🎵 Streaming Status

### Worker Bots: `:p`

**All worker bots display a simple, clean status**:

```python
# config.py
STREAMING_STATUS = ":p"
STREAMING_URL = "https://twitch.tv/royaute"
```

**Visual Result**:
```
🟣 corleo-diamonds-a3f2
   :p
   Streaming https://twitch.tv/royaute
```

**Customizable via .env**:
```bash
# Change worker status globally
STREAMING_STATUS=Custom Status Here
STREAMING_URL=https://youtube.com/channel/...
```

### Manager Bot: Rotating Mac Miller Lyrics

**Manager bot rotates through "Fight the Feeling" lyrics** every 15 minutes:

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

MANAGER_STATUS_ROTATION_INTERVAL = 900  # 15 minutes
```

**Implementation** (automatic rotation):

```python
class ManagerBot:
    async def rotate_status(self):
        """Background task to rotate status every 15 minutes"""
        await self.bot.wait_until_ready()

        index = 0
        while not self.bot.is_closed():
            # Get current lyric
            lyric = Config.MANAGER_STATUS_LYRICS[index]

            # Update status
            activity = discord.Streaming(
                name=lyric,
                url=Config.STREAMING_URL
            )
            await self.bot.change_presence(activity=activity)

            # Rotate to next lyric
            index = (index + 1) % len(Config.MANAGER_STATUS_LYRICS)

            # Wait 15 minutes
            await asyncio.sleep(Config.MANAGER_STATUS_ROTATION_INTERVAL)
```

**Visual Timeline**:
```
00:00 - "I don't know much at all"
00:15 - "But I'll fight to the death to do it well"
00:30 - "So live and let, live and let die"
00:45 - "I'm still living so I'm supposed to try"
01:00 - "They say drugs are bad, but I live a dream"
...continues rotating every 15 minutes
```

---

## 📋 Complete Setup Workflow

### For New Servers

**1. Invite Bot**
```
Invite URL: https://discord.com/oauth2/authorize?client_id=YOUR_CLIENT_ID&scope=bot+applications.commands&permissions=8
```

**2. Bot Auto-Registers**
```
✅ Guild added to Config.GUILD_IDS
✅ Slash commands synced to guild
✅ Default config created in Firebase
```

**3. Configure Roles (Optional)**
```bash
/setup-roles
  admin_role:@Admins
  whitelist_role:@Verified
  view_only_role:@Viewers
```

**4. Start Using Bot**
```bash
# Upload files
/scan             # Scan media directory
/status           # Check bot status

# Manage whitelist
/whitelist add @user
/whitelist list

# Verification
/verify           # Post verification button
/key              # Generate bypass key
```

**That's it!** No .env editing, no configuration files, no restarts needed.

---

## 🔄 Migration from Old Bot

### Old Configuration
```bash
# .env (old way)
GUILD_IDS=123456789,987654321
ADMIN_ROLE_ID=111111
WHITELIST_ROLE_ID=222222
VIEW_ONLY_ROLE_ID=333333
```

### New Configuration
```bash
# .env (new way) - MUCH SIMPLER!
DISCORD_BOT_TOKEN=your_token_here
FIREBASE_DATABASE_URL=https://your-project.firebaseio.com
FIREBASE_KEY_PATH=firebase-key.json

STREAMING_STATUS=:p
STREAMING_URL=https://twitch.tv/royaute
```

### Migration Steps

**1. Bot discovers guilds automatically**
   - No need to configure GUILD_IDS
   - Bot registers all guilds on startup

**2. Configure roles per-guild**
```bash
# Run in Guild A
/setup-roles admin_role:@AdminsA whitelist_role:@VerifiedA

# Run in Guild B
/setup-roles admin_role:@AdminsB whitelist_role:@VerifiedB
```

**3. Done!**
   - Each guild has its own role configuration
   - Roles stored in Firebase (persist across restarts)

---

## 🎯 Benefits Summary

| Feature | Old | New |
|---------|-----|-----|
| **Guild Setup** | Manual .env editing | Auto-discovery |
| **Role Config** | Global for all guilds | Per-guild |
| **Adding Servers** | Edit .env, restart bot | Just invite bot |
| **Role Changes** | Edit .env, restart bot | `/setup-roles` command |
| **Scalability** | Limited by config | Unlimited servers |
| **Status** | Static or none | Workers: `:p`, Manager: Rotating lyrics |
| **Deployment** | VPS only | VPS + Local (hybrid) |

---

## 🚀 Local Development

### Running Locally

**1. Install Dependencies**
```bash
cd "c:\Users\Shadow\Desktop\Main Work\post\royauté"
pip install -r requirements.txt
```

**2. Configure .env**
```bash
cp .env.example .env

# Edit .env with minimum config:
DISCORD_BOT_TOKEN=your_token_here
FIREBASE_DATABASE_URL=https://your-project.firebaseio.com
FIREBASE_KEY_PATH=firebase-key.json
```

**3. Run Worker Bot**
```bash
python main.py
```

**4. Invite to Discord Server**
- Bot auto-registers the guild
- No additional configuration needed!

**5. Configure Roles**
```bash
/setup-roles admin_role:@Admins
```

**6. Start Using**
- Upload files to `media/` folder
- Bot processes uploads automatically
- Works with any server you invite it to

---

## 🔧 Advanced Configuration

### Custom Streaming Status

**Override default `:p` status**:
```bash
# .env
STREAMING_STATUS=Custom Status
STREAMING_URL=https://youtube.com/channel/...
```

### Per-Guild Settings

**Coming Soon**: Per-guild streaming status override
```bash
/config set streaming_status "This Server's Custom Status"
```

### Manager Bot Configuration

**Manager bot automatically rotates lyrics** - no configuration needed!

To disable rotation:
```python
# In manager bot code
MANAGER_STATUS_ROTATION_INTERVAL = 0  # Disable rotation
```

---

## ❓ FAQ

**Q: Do I need to configure guild IDs?**
A: No! Bot auto-discovers guilds when invited.

**Q: How do I add the bot to a new server?**
A: Just invite it with the OAuth URL. Bot auto-registers on join.

**Q: Do all servers use the same roles?**
A: No! Each server has its own role configuration via `/setup-roles`.

**Q: Can I change roles without restarting?**
A: Yes! Use `/setup-roles` anytime to update roles.

**Q: Where are roles stored?**
A: Firebase Realtime Database under `guild_configs/{guild_id}/roles`.

**Q: What if I don't run `/setup-roles`?**
A: Bot works fine! Role checks will fall back to bot owner only.

**Q: Can I use the bot on multiple machines?**
A: Yes! Workers can run on VPS + local machine simultaneously.

**Q: How do I change the worker status?**
A: Edit `STREAMING_STATUS` in .env and restart worker.

**Q: Can I disable manager status rotation?**
A: Yes, set `MANAGER_STATUS_ROTATION_INTERVAL = 0` in code.

---

## 🎉 Summary

The new Royauté bot is **fully dynamic**:

- ✅ Works with **any Discord server** (no configuration needed)
- ✅ **Per-guild roles** managed via commands
- ✅ **No .env editing** for new servers or roles
- ✅ **Streaming status**: Workers show `:p`, Manager rotates Mac Miller lyrics
- ✅ **Scalable**: Unlimited servers, hybrid deployment (VPS + local)

**Just invite, configure roles, and start using!** 🚀
