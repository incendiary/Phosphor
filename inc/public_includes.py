# Derived from work by Soldier of Fortran (@mainframed767), "Copyright GPL 2012".
# Modified by Adam H, 2019-2026.
# SPDX-License-Identifier: GPL-3.0-only

import argparse
import getpass
import logging
import os
import sys
import xml.etree.ElementTree as ET

from openpyxl import Workbook

logger = logging.getLogger(__name__)


def str2bool(v):
    if v.lower() in ("yes", "true", "t", "y", "1"):
        return True
    elif v.lower() in ("no", "false", "f", "n", "0"):
        return False
    else:
        raise argparse.ArgumentTypeError("Boolean value expected.")


_LOGIN_MODES = (
    "logmein",
    "check_cics",
    "check_app",
    "bulk_auth",
    "department",
    "cemt_trans",
)


def _ask_password():
    if not sys.stdin.isatty():
        sys.exit("[!] No password: set PHOSPHOR_PASSWORD or run from a terminal")
    return getpass.getpass("Password: ")


def set_creds(args):
    password = args.password or os.environ.get("PHOSPHOR_PASSWORD")
    if not password and any(getattr(args, mode, False) for mode in _LOGIN_MODES):
        password = _ask_password()

    vtamcredentials = {"user": args.user, "password": password}
    appcredentials = {
        "user": args.user if args.appuser is None else args.appuser,
        "password": args.apppassword
        or os.environ.get("PHOSPHOR_APP_PASSWORD")
        or password,
    }

    return {"vtamcredentials": vtamcredentials, "appcredentials": appcredentials}


_SCAN_MODES = _LOGIN_MODES + ("check_user", "changepass")

_QUEUE_MODES = (
    "check_cics",
    "check_app",
    "bulk_auth",
    "check_user",
    "populate_cics",
    "populate_apps",
    "populate_users",
    "bulk_auth_create",
    "excel",
    "manual_inport",
    "manual_export",
)


def _check_usage(parser, args):
    """Refuse an incomplete or ambiguous command before anything is touched."""
    chosen = {m for m in _SCAN_MODES + _QUEUE_MODES if getattr(args, m)}
    # -ba is a way of running -app, so the two together are one mode.
    if len(chosen - ({"check_app"} if "bulk_auth" in chosen else set())) != 1:
        parser.error("choose exactly one mode")

    def needs(value, flag):
        if not value:
            parser.error("this mode needs " + flag)

    if chosen & set(_SCAN_MODES):
        needs(args.target, "-t HOST:PORT")
        host, _, port = args.target.rpartition(":")
        if not (host and ":" not in host and port.isdigit() and 0 < int(port) < 65536):
            parser.error("-t must be HOST:PORT")
    if chosen & set(_LOGIN_MODES):
        needs(args.user, "-u")
    if chosen & set(_QUEUE_MODES):
        needs(args.mq, "-mq")
        for name in ("PHOSPHOR_MQ_USER", "PHOSPHOR_MQ_PASSWORD"):
            needs(os.environ.get(name), name + " set")
    if args.manual_export:
        needs(args.que, "-q")
        needs(args.file_output, "-fo")
    if args.manual_inport:
        needs(args.que, "-q")
        needs(args.file_input, "-f")


def do_setup():
    parser = argparse.ArgumentParser(
        description="Phosphor helps with green screen app testing"
    )

    # Connectivity

    parser.add_argument(
        "-t",
        "--target",
        help="target IP address or host name, and port: HOST:PORT",
        dest="target",
    )
    parser.add_argument(
        "-s",
        "--sleep",
        help=(
            "Seconds to sleep between actions (increase on slower systems). "
            "The default is 0.5."
        ),
        default=0.5,
        type=float,
        dest="sleep",
    )
    # Config

    parser.add_argument(
        "-v",
        "--visable",
        help="uses x or s 3270.  X is an X window system and is visable\n"
        "Screen is generally used for scripting and goes really fast by "
        "comparision - Bool",
        default=False,
        type=str2bool,
    )
    parser.add_argument(
        "-c",
        "--clobber",
        help="remove target file on run, Bool",
        default=False,
        type=str2bool,
        required=False,
    )
    parser.add_argument(
        "-cfg",
        "--config",
        help="configuration file for application dictionary setup",
        default="default.xml",
    )
    parser.add_argument(
        "-e",
        "--env_switch",
        help="enters a character on the app screen to switch app instance - Bool",
        default=False,
        type=str2bool,
    )
    parser.add_argument(
        "-d", "--debug", help="More chatty - bool", default=False, type=str2bool
    )

    # Credentials

    parser.add_argument(
        "-u", "--user", help="supply a username name to connect with", default=None
    )
    parser.add_argument(
        "-p",
        "--password",
        help="password; better left out, then PHOSPHOR_PASSWORD or a prompt is used",
        default=None,
    )
    parser.add_argument(
        "-au",
        "--appuser",
        help="supply a username name to connect with to the app"
        "defaults to the same value as --user",
    )
    parser.add_argument(
        "-ap",
        "--apppassword",
        help="app password, or PHOSPHOR_APP_PASSWORD; "
        "defaults to the same value as --password",
    )

    # Helpers

    parser.add_argument(
        "-chg", "--changepass", help="Change passwords helper, Bool", type=str2bool
    )
    parser.add_argument(
        "-l",
        "--logmein",
        help="just starts an emulator and logs you in, bool",
        type=str2bool,
        default=False,
    )
    parser.add_argument(
        "-ct",
        "--cemt_trans",
        help="cemt transaction scraping , Bool",
        default=False,
        type=str2bool,
    )

    # MQ

    parser.add_argument("-q", "--que", help="which que do you want", default=False)
    parser.add_argument("-mq", "--mq", help="mq host address", default=False)
    parser.add_argument(
        "-popc",
        "--populate_cics",
        help="populates MQ for cics testing and thats it, Bool",
        type=str2bool,
        default=False,
    )
    parser.add_argument(
        "-popa",
        "--populate_apps",
        help="populates MQ for app testing and thats it, Bool",
        type=str2bool,
        default=False,
    )
    parser.add_argument(
        "-popu",
        "--populate_users",
        help="populates MQ for user testing and thats it, Bool",
        type=str2bool,
        default=False,
    )
    parser.add_argument(
        "-bac",
        "--bulk_auth_create",
        help="creates queues for bulk auth testing - Bool",
        default=False,
        type=str2bool,
    )
    parser.add_argument(
        "-des",
        "--destructive",
        help="Destroys Queues before creation",
        default=False,
        type=str2bool,
    )

    # Types of testing

    parser.add_argument(
        "-cics",
        "--check_cics",
        help="do you want to check cics - bool",
        type=str2bool,
        default=False,
    )
    parser.add_argument(
        "-app",
        "--check_app",
        help="do you want to check cics - bool",
        type=str2bool,
        default=False,
    )
    parser.add_argument(
        "-users",
        "--check_user",
        help="do you want to check userenum - bool",
        type=str2bool,
        default=False,
    )
    parser.add_argument(
        "-ba",
        "--bulk_auth",
        help="bulk app auth testing mode - Bool",
        default=False,
        type=str2bool,
    )
    parser.add_argument(
        "-o", "--overtype", help="overtype testing, Bool", default=False, type=str2bool
    )

    # Spread Sheets

    parser.add_argument(
        "-x",
        "--excel",
        help="everyone just loves spreadsheets - bool",
        default=False,
        type=str2bool,
    )
    # MQ Backup and restore

    parser.add_argument(
        "-man",
        "--manual_inport",
        help="do the manual inport thing",
        default=False,
        type=str2bool,
    )
    parser.add_argument(
        "-mane",
        "--manual_export",
        help="do the manual export thing",
        default=False,
        type=str2bool,
    )
    parser.add_argument(
        "-f", "--file_input", help="input file for manual thing", default=False
    )
    parser.add_argument(
        "-fo",
        "--file_output",
        help="new file for -mane, or for -x (default Example.xlsx)",
        default=False,
    )

    # Custom Testing

    parser.add_argument(
        "-dept",
        "--department",
        help="department scraping, Bool",
        default=False,
        type=str2bool,
    )

    # Results DB

    parser.add_argument(
        "--db",
        help="path to SQLite results database (default: phosphor.db)",
        default="phosphor.db",
    )

    args = parser.parse_args()
    _check_usage(parser, args)

    if args.logmein:
        args.visable = True

    return args


def read_xml(configfile, first_level_element_to_find):
    tree = ET.ElementTree(file=configfile)
    found = tree.findall(first_level_element_to_find)
    return [{field.tag: field.text for field in instance} for instance in found]


def make_excel_sheets(wb, user_list_dict, env_name):
    ws = wb.create_sheet(env_name, 0)  # insert at first position
    ws.sheet_properties.tabColor = "1072BA"
    ws.merge_cells(
        start_row=1,
        start_column=2,
        end_row=1,
        end_column=max(2, len(user_list_dict) + 1),
    )
    ws["A1"] = "Transaction"
    ws["B1"] = "Users"
    col = 2
    for user_dict in user_list_dict:
        ws.cell(row=2, column=col, value=user_dict["user"])
        col += 1

    return wb


def save_excel_workbook(wb, fn="Example.xlsx"):
    wb.save(fn)


def make_excel_workbook(user_list_dict, env_list_dict):
    wb = Workbook()

    for env_dictionary in env_list_dict:
        wb = make_excel_sheets(wb, user_list_dict, env_dictionary["name"])

    return wb


def search_for_user_column(ws, user):
    for cell in ws[2]:
        if cell.column > 1 and cell.value == user:
            return cell.column

    logger.warning("No user match for %s", user)
    return False


def process_mq_results_into_excel(
    wb, rows, user, enviroment, response_type, application_code
):
    """Add one result. rows remembers where codes and users already are."""
    ws = wb[enviroment]

    # openpyxl scans every cell for ws[2], max_row, max_column and append(), so
    # none of them may run once per result or a large export never finishes.
    if (enviroment, user) not in rows:
        rows[enviroment, user] = search_for_user_column(ws, user)
    user_column = rows[enviroment, user]

    if not user_column:
        logger.error("No user column found for %s, cannot write result", user)
        sys.exit()

    sheet_rows = rows.setdefault(enviroment, {})
    row = sheet_rows.get(application_code.lower())
    if row is None:
        # Two heading rows come first.
        row = sheet_rows[application_code.lower()] = len(sheet_rows) + 3
        # The code comes from a queue: store it as text, or a leading "=" would
        # make the spreadsheet run it as a formula.
        ws.cell(row=row, column=1, value=application_code).data_type = "s"

    ws.cell(row=row, column=user_column, value=response_type)

    return wb
