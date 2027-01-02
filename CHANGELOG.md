# Changelog

## 4.0.2

### Fixes

- `-app`, `-ba`, `-cics` and `-users` exit non-zero when they stop on an unknown
  screen, and `-ct` does on an unexpected one. They previously exited 0, so a
  script could not tell the stop from a finished run. Results and queues are
  handled as before.

## 4.0.1

### Changed behaviour

- A mode that logs in or changes passwords now stops before connecting unless
  `<screen_input>` in the config gives every position it types at. A 3.x config
  has no such block and was silently given placeholder positions, so `-chg`
  could type passwords in the wrong place. Copy the block from `default.xml` and
  tune it.

### Fixes

- `-x` finishes on large queues: export time no longer grows with the square of
  the number of results.
- `-dept` and `-ct` keep what they collected when a screen stays blank, and exit
  non-zero.
- Surrounding spaces, or text after the code, no longer get a code past the
  dangerous or bad transaction lists.
- `-app` and `-ba` stop when they see the sign-on screen, leaving the code
  queued. This needs an `app_signon` `<application>` block in the config.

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
