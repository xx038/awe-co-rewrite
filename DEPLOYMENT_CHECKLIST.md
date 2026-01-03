# Royauté Discord Bot - Deployment Checklist

## Pre-Deployment

### Firebase Setup
- [ ] Create Firebase project
- [ ] Enable Realtime Database
- [ ] Set up security rules
- [ ] Download service account key JSON
- [ ] Save key as `firebase-key.json` in project root

### Discord Setup
- [ ] Create Discord application for **worker bots**
  - [ ] Enable bot account
  - [ ] Copy bot token
  - [ ] Enable required intents (guilds, members, message content, invites)
  - [ ] Generate OAuth URL with `bot` + `applications.commands` scopes

- [ ] Create **separate** Discord application for **manager bot**
  - [ ] Enable bot account
  - [ ] Copy bot token
  - [ ] Enable required intents (guilds)
  - [ ] Generate OAuth URL with `bot` + `applications.commands` scopes

### Environment Configuration
- [ ] Copy `.env.example` to `.env`
- [ ] Set `DISCORD_BOT_TOKEN` (worker token)
- [ ] Set `MANAGER_BOT_TOKEN` (manager token)
- [ ] Set `FIREBASE_DATABASE_URL`
- [ ] Set `FIREBASE_KEY_PATH` (path to service account JSON)
- [ ] Optionally customize `STREAMING_STATUS`
- [ ] Optionally customize `MEDIA_DIR` path

### Python Environment
- [ ] Python 3.10+ installed
- [ ] Create virtual environment (optional but recommended)
- [ ] Install dependencies: `pip install -r requirements.txt`

---

## Local Testing

### Test Worker Bot
- [ ] Run `python main.py`
- [ ] Verify worker starts successfully
- [ ] Check console for instance ID (e.g., `corleo-diamonds-a3f2`)
- [ ] Verify streaming status shows `:p`
- [ ] Check Firebase for worker registration under `coordination/workers/{instance_id}`

### Test Manager Bot
- [ ] Edit `.env`: Set `WORKER_MODE=false` and `MANAGER_BOT_ENABLED=true`
- [ ] Run `python manager_main.py` (in separate terminal)
- [ ] Verify manager starts successfully
- [ ] Verify streaming status shows Mac Miller lyrics
- [ ] Check Firebase for manager coordination data

### Test Discord Integration
- [ ] Invite worker bot to test server
- [ ] Verify bot appears online
- [ ] Run `/help` to check slash commands loaded
- [ ] Run `/ping` to verify bot responds
- [ ] Run `/info` to check bot information

### Test Role Configuration
- [ ] Create test roles in Discord server (@TestAdmin, @TestWhitelist)
- [ ] Run `/setup-roles admin_role:@TestAdmin whitelist_role:@TestWhitelist`
- [ ] Verify roles saved in Firebase under `guild_configs/{guild_id}/roles`
- [ ] Run `/status` to verify admin access works

### Test Upload Pipeline
- [ ] Create `media/` directory if not exists
- [ ] Create test folder: `media/test/`
- [ ] Add test file: `media/test/sample.jpg`
- [ ] Run `/scan`
- [ ] Verify file enqueued in Firebase `upload_queue/`
- [ ] Verify worker processes task
- [ ] Verify channel created in Discord
- [ ] Verify file uploaded to channel

### Test Manager Coordination
- [ ] With both worker and manager running:
  - [ ] Verify manager sees active worker in `/manager-status`
  - [ ] Verify worker heartbeat updates in Firebase
  - [ ] Stop worker bot (Ctrl+C)
  - [ ] Wait 2 minutes for heartbeat timeout
  - [ ] Verify manager detects dead worker
  - [ ] Verify manager reassigns tasks from dead worker

---

## VPS Deployment

### Server Setup
- [ ] SSH access to VPS
- [ ] Python 3.10+ installed on VPS
- [ ] Git installed on VPS
- [ ] Screen or tmux installed for background processes

### Clone Repository
```bash
ssh root@your-vps
cd /root
git clone <repository-url> royaute
cd royaute
```

### Configure VPS Environment
- [ ] Copy `.env.example` to `.env`
- [ ] Configure all environment variables
- [ ] Upload `firebase-key.json` to VPS
- [ ] Install dependencies: `pip install -r requirements.txt`

### Deploy Manager Bot
```bash
# Edit .env for manager mode
echo "WORKER_MODE=false" >> .env
echo "MANAGER_BOT_ENABLED=true" >> .env

# Start in screen session
screen -S manager
python manager_main.py
# Detach with Ctrl+A, D
```

### Deploy Worker Bots
```bash
# Worker 1
screen -S worker1
python main.py
# Detach with Ctrl+A, D

# Worker 2
screen -S worker2
python main.py
# Detach with Ctrl+A, D

# Worker 3
screen -S worker3
python main.py
# Detach with Ctrl+A, D
```

### Verify VPS Deployment
- [ ] All screen sessions running: `screen -ls`
- [ ] Check logs in each session: `screen -r worker1`
- [ ] Verify all workers registered in Firebase
- [ ] Verify manager detecting all workers: `/manager-workers`
- [ ] Test upload pipeline with `/scan`

---

## Production Verification

### Bot Status
- [ ] Worker bots show `:p` streaming status
- [ ] Manager bot shows Mac Miller lyrics (rotating)
- [ ] All workers appear in `/manager-workers`
- [ ] `/status` command shows correct stats

### Upload Functionality
- [ ] Files detected in `media/` directory
- [ ] `/scan` enqueues files successfully
- [ ] Workers process queue
- [ ] Files uploaded to Discord
- [ ] Channels created automatically
- [ ] Webhooks created for uploads
- [ ] Deduplication works (same file not uploaded twice)

### Role Management
- [ ] `/setup-roles` works in production guilds
- [ ] Roles persist in Firebase
- [ ] Admin commands restricted to admin role
- [ ] Whitelist features work with whitelist role

### Verification System
- [ ] `/verify` posts verification button
- [ ] `/key` generates bypass keys
- [ ] Keys work correctly
- [ ] Verified users tracked in Firebase

### Worker Coordination
- [ ] Multiple workers process queue simultaneously
- [ ] No duplicate task processing
- [ ] Dead worker detection works (kill a worker, verify reassignment)
- [ ] Manager reassigns tasks correctly

### Error Handling
- [ ] Bot handles Discord API rate limits gracefully
- [ ] Failed uploads retry automatically (max 3 attempts)
- [ ] Errors logged properly
- [ ] Bot recovers from temporary Firebase outages

---

## Post-Deployment

### Monitoring
- [ ] Check Firebase console for data structure
- [ ] Monitor worker heartbeats in `coordination/workers/`
- [ ] Monitor upload queue in `upload_queue/`
- [ ] Check Discord for successful uploads

### Performance
- [ ] Verify upload processing speed
- [ ] Check Firebase quota usage
- [ ] Monitor VPS resource usage (CPU, RAM)
- [ ] Verify no memory leaks (long-running test)

### Documentation
- [ ] Share invite links with users
- [ ] Document guild-specific configurations
- [ ] Create runbook for common issues
- [ ] Document restart procedures

---

## Rollback Plan

If issues arise:

### Stop All Instances
```bash
# Kill all screen sessions
screen -X -S manager quit
screen -X -S worker1 quit
screen -X -S worker2 quit
screen -X -S worker3 quit
```

### Revert to Old Bot
```bash
cd /root/discord-bot
screen -S old-bot
python bot.py
```

### Investigate Issues
- [ ] Check logs in `logs/` directory
- [ ] Review Firebase data
- [ ] Check Discord bot status
- [ ] Review `.env` configuration

---

## Success Criteria

Deployment is successful when:

✅ Worker bots running stable for 24 hours
✅ Manager bot detecting workers correctly
✅ Upload queue processing without errors
✅ No task duplication
✅ Dead worker recovery working
✅ Role configuration persisting
✅ Slash commands working in all guilds
✅ Streaming status displaying correctly
✅ No critical errors in logs

---

## Emergency Contacts

**VPS Provider**: OVHCloud (account status: cancelled - deployment on hold)
**Firebase Project**: [Your Firebase project]
**Discord Developer Portal**: https://discord.com/developers/applications

---

## Notes

- Manager bot and workers can be restarted independently
- Firebase is the single source of truth
- Workers can be added/removed without affecting others
- Configuration changes require bot restart
- Guild configurations persist across restarts

---

## Deployment Date

**Target**: January 3rd, 2026
**Environment**: Local development (VPS deployment on hold)

---

**Checklist Complete!** Ready to deploy Royauté v2.0 🚀
