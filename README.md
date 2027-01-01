# Phosphor

Phosphor is a mainframe security assessment automation tool for TN3270
green-screen applications. It drives x3270/s3270 terminal sessions to perform
enumeration, authentication testing and application code discovery against
z/OS CICS-based environments: tasks that are taken for granted in web testing
but painful to do by hand on a mainframe.

Named after the phosphor-coated CRTs that gave old terminal screens their green
glow.

> **Authorised use only.** Only run this tool against systems you have explicit
> written permission to test. It is provided with no warranty of any kind, and
> you assume all responsibility for how you use it and for any effect it has.

Some modes are disruptive: they type into live applications, can lock accounts
out (`-users`, `-ba`, `-chg`) and can hang a CICS region (`-cics`). Agree them
with the system owner first.

---

## Background

This project started around 2015 to 2018 during a period of fairly regular
mainframe and mid-range work: z/OS CICS environments, but also IBM i (iSeries /
AS400) systems. Mainframe security testing is one of those areas where the
underlying techniques are well understood but the tooling has lagged far behind
the web world. If you do web testing you reach for Burp and it handles the
mechanics, so you can focus on what the application is doing. On a mainframe you
are tabbing through green screens, hand-crafting transaction codes and writing
responses down in a spreadsheet.

Phosphor automates that mechanical work: fill a queue with candidate values,
start several terminal sessions, let them run and collect the results. It will
not replace judgement about what the results mean, but it removes the tedium of
producing them.

It started as a fairly rough Python 2 script and has since been ported to Python
3, with the assistance of [Claude Code](https://claude.ai/code) (Anthropic).

---

## What it does

- **User enumeration** (`-users`): identify valid usernames from differences in
  the login screen response
- **CICS transaction fuzzing** (`-cics`): find accessible transactions
- **Application code discovery** (`-app`): try 3-character application codes and
  categorise the responses
- **Bulk authorisation testing** (`-ba`): the same, per user and environment
- **Department and account scraping** (`-dept`)
- **CEMT transaction enumeration** (`-ct`)
- **Password change** (`-chg`): reset test account passwords
- **Excel reporting** (`-x`): export bulk results to a workbook

---

## Requirements

- Python 3.10+
- A patched `s3270` (and `x3270` for visible mode), see below
- RabbitMQ, for the queue-driven modes (`-users`, `-cics`, `-app`, `-ba`, `-x`,
  and filling, importing or exporting queues)

**Install as a command:**

```
pip install .
phosphor --help
```

**Or run from the checkout:**

```
pip install -r requirements.txt
python phosphor.py --help
```

For development, `pip install -e ".[dev]"` adds Ruff and pre-commit.

---

## x3270 / s3270 binaries

Phosphor needs a patched build of
[suite3270](https://x3270.miraheze.org/wiki/Main_Page) that removes
field-protection checks, so that it can write to protected fields. The easiest
way to get one is the Docker image, which builds `s3270` from source with
`suite3270-full.patch`.

To run outside Docker, build it yourself (the steps are in the `Dockerfile`) and
place the binaries where Phosphor looks, **relative to the directory you run it
from**: `lin_Binaries/s3270` and `lin_Binaries/x3270` on Linux, `MAC_Binaries/`
on macOS. The same applies to an installed `phosphor` command, which also does
not carry `default.xml`: pass your config with `-cfg <path>`.

---

## Configuration

Phosphor is driven by an XML config file (`default.xml`, or `-cfg`). It defines
the strings that classify each screen, the screen positions it types into, the
environments, and the accounts used by `-bac`, `-x` and `-chg`. Every value
shipped is a placeholder: tune them for your target. A mode that logs in or
changes passwords stops before connecting unless `<screen_input>` gives every
position it types at, so a config written for an earlier version needs that
block adding.

---

## Credentials

Leave `-p` and `-ap` off the command line. Phosphor reads `PHOSPHOR_PASSWORD`
(and `PHOSPHOR_APP_PASSWORD` if the application password differs), or prompts.

The broker login comes from `PHOSPHOR_MQ_USER` and `PHOSPHOR_MQ_PASSWORD`. There
is no default: choose your own.

```
export PHOSPHOR_MQ_USER=<broker-user> PHOSPHOR_MQ_PASSWORD=<broker-password>
export PHOSPHOR_PASSWORD=<password>
```

---

## Running a scan

`-t` takes `HOST:PORT`, and one run uses exactly one mode. Fill a queue first,
then start the sessions that work through it.

```
# Application codes
python phosphor.py -mq localhost -popa True
python phosphor.py -t <host>:<port> -u <user> -mq localhost -app True

# CICS transactions
python phosphor.py -mq localhost -popc True
python phosphor.py -t <host>:<port> -u <user> -mq localhost -cics True

# User names
python phosphor.py -mq localhost -popu True
python phosphor.py -t <host>:<port> -mq localhost -users True

# Bulk authorisation: one queue per <account> and <environment> in the config
python phosphor.py -mq localhost -bac True
python phosphor.py -t <host>:<port> -u <user> -mq localhost -ba True

# Modes that need no queue
python phosphor.py -t <host>:<port> -u <user> -dept True
python phosphor.py -t <host>:<port> -u <user> -ct True
python phosphor.py -t <host>:<port> -u <user> -l True
```

`-app` and `-ba` recognise a session that has dropped to sign-on only if the
config has an `<application>` of type `app_signon` with a string from that
screen. They then stop, leave the code queued and exit non-zero. If the same code
does this on every run, first check that the login works. If it does, the code
ends the session itself: add it as a `<bad_app_code>`.

`-l True` logs in and leaves the session open, and needs `x3270`. Add `-e True`
to use the first non-default environment, and `-s <seconds>` for slow systems.

To run several sessions against one target, as many as your agreement permits:

```
for i in 1 2 3 4 5; do
    python phosphor.py -t <host>:<port> -u <user> -mq localhost -app True &
done
wait
```

To test several targets, run one process per target, each with its own broker or
at different times: queue names do not include the target.

---

## Results

- Screens are saved as HTML under `app/`, `cics/`, `login/` and `dept/`.
- Every result is also recorded in `phosphor.db` (`--db` to change it).
- Results are queued by category, for example `app_auth` or `user_valid`.

```
python phosphor.py -mq localhost -mane True -q app_auth -fo found.txt
python phosphor.py -mq localhost -man True -q app -f codes.txt
python phosphor.py -mq localhost -x True -fo results.xlsx
```

`-mane` moves a queue into a new file and `-man` loads a queue from one. `-x`
moves the bulk authorisation results into a new workbook. Neither export replaces
an existing file, and entries leave the queue only once the file is written.

> **The output is sensitive.** The patched emulator can show fields that the
> application hides, so saved screens may contain data that was never visible on
> a terminal. Phosphor creates its files readable by the owner only. Store and
> destroy them as your engagement rules require.

---

## Password change

`-chg` sets new passwords on test accounts. It stops before connecting unless
every `<account>` in the config has a new password, and
`inc/private_includes.py` (gitignored) provides a function
`return_password_reset_string()` returning the current one.

```
python phosphor.py -t <host>:<port> -chg True
```

It does not confirm that the host accepted the change. Check by signing in.

---

## TLS

TLS is not built in yet: Phosphor speaks plain TN3270. For a TLS-only target, a
wrapper such as [stunnel](https://www.stunnel.org/) is an option, and it also
lets a tester inspect the traffic, which is in clear text between Phosphor and
the wrapper. For example:

```
[tn3270]
client = yes
accept = 127.0.0.1:2323
connect = <host>:992
verifyChain = yes
CAfile = <ca.pem>
```

Then give Phosphor `-t 127.0.0.1:2323`.

---

## Docker

```
docker compose build
docker compose up rabbitmq -d
docker compose run --rm phosphor -mq rabbitmq -popa True
docker compose run --rm phosphor -t <host>:<port> -u <user> -mq rabbitmq -app True
```

Several sessions at once:

```
for i in 1 2 3 4 5; do
    docker compose run -d phosphor -t <host>:<port> -u <user> -mq rabbitmq -app True
done
```

- Export the variables under Credentials first. Compose needs the broker login
  for every command.
- Results are kept in `output/` on the host. Write the database and exports to
  `results/`, for example `--db results/phosphor.db` or `-fo results/found.txt`,
  or they are lost with the container. On Linux the files belong to root and are
  readable by root only.
- `default.xml` is mounted from the checkout.
- The image has `s3270` only, so `-v True` and `-l True` do not work in it.
- For `-chg`, mount your `inc/private_includes.py` with
  `-v ./inc/private_includes.py:/app/inc/private_includes.py`.

```
docker compose run --rm phosphor -t <host>:<port> -u <user> -mq rabbitmq -app True --db results/phosphor.db
```

The broker listens on 127.0.0.1 only, with its management UI at
http://localhost:15672. A broker data volume created by an earlier version keeps
its old accounts, so remove it with `docker compose down -v`, which also deletes
queued entries.

---

Changes between versions, including breaking ones, are listed in
[CHANGELOG.md](CHANGELOG.md).

## Authors

- **Adam H (Incendiary)**: [github.com/incendiary](https://github.com/incendiary)

## Licence

GPL-3.0-only, see [LICENSE](LICENSE). Third-party work and its licences are
listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), including
`suite3270-full.patch` from [SensePost BIRP](https://github.com/sensepost/birp)
(CC BY-SA 4.0).

## Acknowledgements

Phosphor would not exist without the work of **Phil Young / Soldier of Fortran ([@mainframed767](https://twitter.com/mainframed767))**.

- The original [MFscreen](https://github.com/mainframed/MFscreen) tool is the direct ancestor of this project, the core approach of driving x3270 to interact with mainframe applications came from there.
- The **Ethical Mainframe Hacking** course (co-created by Phil Young and Chad Rikansrud, originally released as *Evil Mainframe*) provided an excellent grounding in mainframe security concepts and was attended during the development of this tool. The course has since been acquired by Broadcom, see the [announcement](https://news.broadcom.com/mainframe-software/broadcom-acquires-unique-mainframe-pentesting-class). If you are doing any mainframe security work, it is strongly recommended.
- His broader body of mainframe security research, talks, tools, and writeups, is an invaluable resource for anyone working in this space.

The CICS exception list (`cicsexceptions`) of transactions known to hang or crash CICS is also drawn from his public research.
