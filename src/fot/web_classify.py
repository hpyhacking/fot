import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import webbrowser
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, url_for
from waitress import create_server

from . import classification, market
from .portfolio import account_hierarchy

ASSET_FIELDS = ("asset-class", "instrument-type")


@dataclass
class Item:
    guid: str
    label: str
    values: list[str | None]
    sources: list[str]
    code: str = ""


def items(db: sqlite3.Connection, accounts_mode: bool, day: date) -> list[Item]:
    if not accounts_mode:
        return [
            Item(
                guid,
                label,
                [
                    classification.assignment(db, dim, "", guid, day)
                    for dim in ASSET_FIELDS
                ],
                [],
            )
            for guid, label in db.execute("""
                SELECT guid, namespace || ':' || mnemonic AS label FROM gnucash_commodities
                WHERE upper(namespace) != 'TEMPLATE' ORDER BY label, guid
            """)
        ]
    accounts, paths = account_hierarchy(db)
    codes = dict(db.execute("SELECT guid, coalesce(code, '') FROM gnucash_accounts"))
    excluded = set()
    result = []
    for guid, path in sorted(paths.items(), key=lambda item: (item[1], item[0])):
        parent, _, kind, _, _, _, placeholder = accounts[guid]
        if kind in {"INCOME", "EXPENSE", "TRADING", "EQUITY"} or parent in excluded:
            excluded.add(guid)
            continue
        if not path or placeholder:
            continue
        classes, purpose, source = classification.effective_account(
            db, accounts, paths, guid, accounts[guid][3], day
        )
        namespace, mnemonic = accounts[guid][4:6]
        sources = [
            "Set on this account"
            if classification.assignment(db, dim, guid, "", day)
            else f"{namespace}:{mnemonic}"
            for dim in ASSET_FIELDS
        ]
        inherited_from = (
            ":".join(source) if purpose and source and source != path else ""
        )
        result.append(
            Item(
                guid,
                ":".join(path),
                [*classes, purpose],
                [*sources, inherited_from],
                codes[guid],
            )
        )
    return sorted(result, key=account_order)


def account_order(entry: Item) -> tuple:
    code = entry.code.strip()
    parts = tuple(
        (1, int(part)) if part.isdecimal() else (0, part.casefold())
        for part in re.split(r"(\d+)", code)
        if part
    )
    return not bool(code), parts, entry.label.casefold(), entry.guid


def display_value(value: str | None, field: str) -> str | None:
    if field in ASSET_FIELDS and value is None:
        return "Not assigned"
    option = classification.FIXED_OPTIONS.get(field, {}).get(value)
    if option:
        return option.label
    return value


def matches_query(entry: Item, query: str) -> bool:
    fields = (*ASSET_FIELDS, "purpose") if entry.sources else ASSET_FIELDS
    terms = [entry.label, entry.code]
    for field, value in zip(fields, entry.values, strict=True):
        terms.extend([value or "", display_value(value, field) or "Unclassified"])
    return any(query.casefold() in term.casefold() for term in terms)


FIELD_NAMES = {
    "asset-class": "Asset class",
    "instrument-type": "Instrument type",
    "purpose": "Investment purpose",
}


def create_app(directory: Path, default_day: date) -> Flask:
    app = Flask(__name__)
    app.config.update(TRUSTED_HOSTS=["127.0.0.1"], MAX_CONTENT_LENGTH=2 * 1024 * 1024)
    token = secrets.token_urlsafe(32)
    signing_key = secrets.token_bytes(32)

    app.add_template_filter(display_value)

    @app.after_request
    def protect(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "same-origin",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return response

    @app.errorhandler(ValueError)
    def invalid(exc):
        return render_template("classify_error.html", message=str(exc)), 400

    @app.route("/", methods=["GET", "POST"])
    def editor():
        form = request.form if request.method == "POST" else request.args
        group = form.get("group", "assets")
        if group == "instruments":  # Accept bookmarked links to the former tab.
            group = "assets"
        if group not in {"accounts", "assets"}:
            raise ValueError("Unknown classification list.")
        day = date.fromisoformat(form.get("date", default_day.isoformat()))
        query = form.get("q", "").strip()
        accounts_mode = group == "accounts"
        fields = (*ASSET_FIELDS, "purpose") if accounts_mode else ASSET_FIELDS
        state = {"group": group, "date": day.isoformat(), "q": query}
        context = {
            "state": state,
            "fields": fields,
            "names": FIELD_NAMES,
            "token": token,
        }
        writing = request.method == "POST"
        if writing and (
            not secrets.compare_digest(form.get("token", "").encode(), token.encode())
            or request.headers.get("Origin", request.host_url.rstrip("/"))
            != request.host_url.rstrip("/")
        ):
            abort(403)
        with market.connection(directory, write=writing) as db:
            db.execute("BEGIN IMMEDIATE" if writing else "BEGIN")
            entries = items(db, accounts_mode, day)
            if not writing:
                entries = [e for e in entries if matches_query(e, query)]
                return render_template(
                    "classify.html",
                    entries=entries,
                    options=classification.FIXED_OPTIONS,
                    saved=request.args.get("saved", type=int),
                    **context,
                )
            ids = list(dict.fromkeys(form.getlist("guid")))
            changes = {}
            for f in fields:
                mode = form.get(f"mode-{f}", "keep")
                if mode == "clear":
                    changes[f] = None
                elif mode == "set":
                    value = form.get(f"value-{f}", "").strip()
                    if not value:
                        raise ValueError(f"Enter a value for {FIELD_NAMES[f]}.")
                    changes[f] = value
                elif mode != "keep":
                    raise ValueError("Invalid edit operation.")
            if not ids or not changes:
                raise ValueError(
                    "Select at least one row and change at least one field."
                )
            before = {e.guid: e for e in entries}
            if any(guid not in before for guid in ids):
                raise ValueError("A selected item no longer exists. Refresh the list.")
            direct_before = [
                [
                    classification.assignment(
                        db,
                        f,
                        guid if accounts_mode else "",
                        "" if accounts_mode else guid,
                        day,
                    )
                    for f in changes
                ]
                for guid in ids
            ]
            for guid in ids:
                if accounts_mode:
                    classification.account_classes(db, guid, None, day, changes)
                else:
                    classification.instrument_classes(db, guid, day, changes)
            after = {e.guid: e for e in items(db, accounts_mode, day)}
            pairs = [(before[guid], after[guid]) for guid in ids]
            payload = json.dumps(
                [
                    state,
                    changes,
                    direct_before,
                    [(asdict(a), asdict(b)) for a, b in pairs],
                ],
                sort_keys=True,
            )
            signature = hmac.new(
                signing_key, payload.encode(), hashlib.sha256
            ).hexdigest()
            action = form.get("action")
            if action == "save":
                if not secrets.compare_digest(
                    form.get("preview", "").encode(), signature.encode()
                ):
                    raise ValueError(
                        "The preview has changed. Review a fresh preview before saving."
                    )
                db.commit()
                return redirect(url_for("editor", **state, saved=len(ids)), code=303)
            if action != "preview":
                raise ValueError("Unknown edit operation.")
            db.rollback()
            return render_template(
                "classify_preview.html",
                pairs=pairs,
                changes=changes,
                signature=signature,
                **context,
            )

    return app


def run(directory: Path, day: date) -> int:
    with market.connection(directory) as db:
        if not db.execute(
            "SELECT 1 FROM _sqlite_migrations WHERE migration_set='fot' AND name='007_account_overrides'"
        ).fetchone():
            raise ValueError("Run fot migrate before using the classification editor.")
    server = create_server(create_app(directory, day), host="127.0.0.1", port=0)
    url = f"http://127.0.0.1:{server.effective_port}/"
    try:
        print(f"Classification editor: {url}\nPress Ctrl+C to stop.", flush=True)
        try:
            webbrowser.open(url)
        except webbrowser.Error:
            pass  # The printed URL also works when no browser is configured.
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return 0
