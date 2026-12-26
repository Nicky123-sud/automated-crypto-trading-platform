# Backup and recovery (this computer)

For the platform owner. Copy one command at a time into PowerShell, from the repository folder. It covers the database on your own computer (S6-15, #333). Cloud backups are S6-03 (#85) and do not exist.

## Set it up once

1. Choose a folder **outside** the repository, best on another disk or a USB drive. This makes the first backup and remembers the folder:

   ```powershell
   .\afrikafx.cmd backup --folder D:\AfrikaFX-backups
   ```

2. Keep a copy of `infra\compose\.env` on paper or in a password manager. **Never put it in the backup folder**, a chat or an email. It holds the key that opens the backups and the keys that protect the logins inside them. Without it, no backup can be used.

3. Let Windows make a backup every night at 03:00, or as soon as it can if the computer was off:

   ```powershell
   .\afrikafx.cmd backup --nightly
   ```

AfrikaFX and Docker Desktop must be running for the nightly backup. `start` also makes one before it updates the tables, if the last one is more than 20 hours old. The newest 14 are kept.

## Is it working?

```powershell
.\afrikafx.cmd status
```

The `Backups` line is a **PROBLEM** when the last backup failed, is missing or changed, or is more than 36 hours old. Every attempt is in `backups.jsonl` in the backup folder.

## Prove that a backup restores

Do this once a month, and after every change of computer or disk:

```powershell
.\afrikafx.cmd restore-check
```

It restores the newest backup into a separate, temporary database and removes it afterwards. The database in use is only read. `PASSED` means: the file is intact to its last byte; every table came back identical, the capital ledger included; the audit chain verifies and ends where it ended; the table updates run; and everyone erased since the backup was erased again. The report stays in the backup folder. It holds counts only.

## After losing the database

A restore only fills an **empty** database. It refuses one that holds anything.

1. On a new computer, set AfrikaFX up as in [RUN_IN_BROWSER.md](RUN_IN_BROWSER.md), but put your own copy of `.env` in `infra\compose\` first. **Do not run `start` yet.**
2. Restore, then start:

   ```powershell
   .\afrikafx.cmd restore --file D:\AfrikaFX-backups\afrikafx-20270101T030000Z.backup
   ```

   ```powershell
   .\afrikafx.cmd start
   ```

   The data comes back **with every account and the platform halted**, and with everyone signed out, because it is older than the last thing you did. If the restore fails or is interrupted, the database is still empty: run the same command again before you run `start`.

3. Before you clear a halt ([INCIDENT_RESPONSE.md](../security/INCIDENT_RESPONSE.md)), repeat by hand whatever you did **after** the backup was made:
   - erase again anyone who was erased, unless the restore said it did (it reads the newer backups in the folder, and names any it could not read);
   - password changes, and authenticator resets;
   - security keys that were revoked, users who were disabled, invitations that were withdrawn;
   - strategy configurations that were withdrawn, and any halt with its reason.

If the old database still exists but is damaged, stop and ask before you delete its volume. It may still be readable.

## What is not in a backup

- `infra/compose/.env`, on purpose.
- The practice bot's own list of simulated trades (the `freqtrade-state` volume). After a restore the practice books can hold a position the bot no longer knows. Start a new practice account then; no real money is involved (ADR-017).
- Anything that happened after the backup.

## How the file is protected

The dump goes from the database through memory into the encrypted file; it is never on disk in plain form. Each file has its own key, derived with HKDF-SHA-256 from `BACKUP_KEY` and a random salt, and is written in AES-256-GCM frames whose nonce holds their number and whether they are the last. A changed, missing, reordered or added byte is refused. The dump and the facts it is checked against come from one database snapshot. A restore fills a second database, which takes the real name only when every check has passed. On Linux the file mode is 0600; on Windows the folder's own permissions apply. The code is `scripts/afrikafx_backup.py`.
