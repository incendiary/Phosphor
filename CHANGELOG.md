# Changelog

## 4.0.0

### Breaking changes

- The licence is now GPL-3.0-only (previously MIT).
- A broker login is required, from `PHOSPHOR_MQ_USER` and
  `PHOSPHOR_MQ_PASSWORD`. The broker ports listen on 127.0.0.1 only. An existing
  broker data volume keeps its old accounts.
- `--targets` is removed. Run one process per target.
- `-xgen` is removed.
- Exports never overwrite an existing file, and exporting an empty queue fails.
- The sample config holds no passwords, and every screen position in it is a
  placeholder. Positions Phosphor types at are read from `<screen_input>`.
- `-chg` stops unless `inc/private_includes.py` and a new password for every
  account are present.
- A command runs exactly one mode, and `-t` must be `HOST:PORT`.
- Output files are readable by the owner only.

### Fixes

- Commands now reach the emulator. Previously every call waited for ever.
- Values from queues can no longer add emulator commands, leave the output
  folders or become spreadsheet formulas.
- Bad queue entries are recorded and skipped instead of stopping a scan.
- Results stay queued until they are safely written.
- Passwords are no longer logged, and can come from the environment or a prompt.
- Failed connections and incomplete commands exit non-zero with a reason.

### Known limits

- TLS is not built in.
- `-chg` does not confirm that the host accepted the change.
