# Asset and account classifications

Classifications are local, effective-dated assignments keyed by GnuCash GUID.
They survive replacement of the imported snapshot and require no price mapping.
Use a synced commodity's GUID or exact NAMESPACE:SYMBOL (including CURRENCY:CAD).
Use an account's GUID or full path, excluding the GnuCash root.

Each commodity can have one asset class and one instrument type on a given date.
New asset class assignments use `cash`, `fixed_income`, `equity`, `real_estate`,
`commodities`, `crypto`, `multi_asset`, `other`, or `unclassified`. Historical
custom asset class labels remain readable. New instrument type assignments use
`cash`, `gic`, `stock`, `bond`, `etf`, `fund`, `crypto`, `property`, `other`,
or `unclassified`. Existing custom types remain readable. Explicitly setting
`unclassified` counts as an assignment and overrides the commodity default.
Clearing an account override resumes inheritance. Assigning either
dimension leaves the other intact.

```sh
fot instrument classify TSX:XEQT --asset-class equity --instrument-type etf
fot instrument classify TSX:XEQT
fot account classify "Assets:Investments" --purpose investment
fot account classify "Assets:Investments:XEQT" --instrument TSX:XEQT --purpose reserve
fot account classify "Assets:Investments:XEQT" --instrument TSX:XEQT
```

With no assignment flags the command reads the effective classification.
Use --date YYYY-MM-DD to set or query a particular date (default today).
Assignments on the same date replace that day's value for that dimension
and scope. Earlier and later entries remain intact. Use --clear-asset-class,
--clear-instrument-type or --clear-purpose to remove an assignment from that date.

New account and holding purpose assignments use one of four values:

| Value | Meaning |
|---|---|
| `reserve` | Funds reserved for non-investment spending. |
| `pending_investment` | Investment allocation is not yet complete. |
| `investment` | Funds included in a defined investment strategy. |
| `unallocated` | The intended use of the funds is still undecided. |

An explicit `unallocated` assignment takes precedence over inherited purposes.
Clearing a purpose resumes inheritance. Existing custom purpose history remains readable.

The investment purpose for an account and commodity comes from its holding
override, then the account, then its nearest classified ancestor. Clearing an
override resumes inheritance. A holding override must match the account's
commodity. The Instrument column displays the synced account commodity even for
account-wide assignments. Source identifies the account supplying the purpose or
a holding override. Unclassified accounts show Not assigned as their source.
Historical lookups use assignment history and the current synced account tree.

Run `fot account list` to list synced account paths in hierarchy order.
Redirected output contains one full path per line.

## Account overrides

Use `fot account classify "Assets:Bank:GIC" --asset-class fixed_income --instrument-type gic`
for a GIC recorded in CAD. Each dimension uses the named account's effective
override first and otherwise uses the account commodity's classification. Other
accounts, including descendants, keep their own classifications. The investment
purpose continues to inherit independently. The Source column describes purpose.

Use `--clear-asset-class` or `--clear-instrument-type` to resume the commodity
default for that field as of the effective date. The `--instrument` option only
changes the scope of investment purpose. Asset class and instrument type overrides
always apply to the named account.

## Browser editor

Run `fot classify` from the workspace directory. The command starts a Flask
application served by Waitress on an available loopback port and opens the URL
in the default browser. If the browser does not open, use the printed URL.
Stop the server with Ctrl+C in the terminal.

Switch between the Accounts and Assets tabs, which display classified and unclassified records together. Search by name, account path or code, or the effective classification label or stored value. The effective date
defaults to today or to the date passed with `--date YYYY-MM-DD`.
Select rows and choose Keep, Set, or Clear for each field. Each field offers its allowed values with short usage notes. Selecting an example fills that field and switches it to Set. Preview shows the requested edit separately from
the effective value and source before and after saving. Account fields inherited
from an asset show its identifier (for example, TSX:XEQT) in muted text. Inherited
purposes show the source account path in the same style. Saving applies the
selected changes in a single transaction. Canceling a preview leaves the database
unchanged. Account purpose edits apply to the account, and a holding-specific
override still takes precedence.

The Accounts tab lists non-placeholder accounts by full path, ordered across the
list by account code (numeric ordering for digit groups, blank codes last),
then by path. The editor excludes income, expense, trading and equity account subtrees. Placeholder parents can still supply
inherited purposes to their editable descendants.
