# AGENTS.md

Notes for anyone, person or agent, who changes CampIT. `README.md` says what the app does and how to install
it. This file holds the rules that you can't see in a diff. When you break one, nothing fails right away: a
family reads health data, or an app on the same site loses a record. So read it before you add a doctype, a
field, a hook, an endpoint or a page.

## Where things are

| Path | What it holds |
| --- | --- |
| `campit/cmp_camp/`, `cmp_health/`, `cmp_staff/`, `cmp_money/` | The four modules, one for each sidebar. |
| `campit/cmp_camp/household.py`, `derived.py` | Who is in a household and who may change it. Age, grade and life stage. |
| `campit/roles.py`, `payment_mode.py`, `sealed.py` | Roles, the payment switch, the sealed doctypes. |
| `campit/navigation.py` | The dock, sidebars and workspaces, and what Free mode hides. |
| `campit/setup/` | The setup wizard, and sample data that removes itself fully. |
| `campit/public_pages.py`, `accounts.py` | The pages under `/camp` for a guest, family accounts, and which person a login belongs to. |
| `campit/web_app.py`, `campit/www/`, `frontend/` | The web app at `/camp` (Vue and frappe-ui). |
| `manual/`, `docs/build_manuals.py` | The user manual. The build writes the manual workspaces from it. |
| `campit/tests/` | Tests that cover more than one doctype. The hygiene tests hold the rules below. |

## CampIT works on its own

A camp needs only Frappe and Payments. Never add another app to `required_apps`, never import one and never
name one of its functions. Connect to another IBTools app only through a hook that the other app declares.

## Names

Churchit and other apps may share the site, and Frappe lets one app overwrite another's record of the same
name. So each name that CampIT ships starts with "Cmp ", "Camp " or "camp-": doctypes and modules "Cmp ",
desk pages "camp-", roles, workspaces, reports and the rest "Camp ". A doctype label drops "Cmp " through
`campit/translations/en.csv`. Frappe reads that file for English only, so `navigation.add_english_names` also
gives the labels to a desk in a language without its own translation. Only the dock and the Apps tile carry the
name of the app.

## Roles

Camp Manager, Camp Finance, Camp Health and Camp Safeguarding work in the desk. Camp Gate, Camp Staff and
Camp User (a family) don't, and they **never get a permission row**. They read and write only through CampIT
methods that check the household, the cabin or the job. A row would also give them the record's comments and
files through Frappe's own API. No permission row names a role of another app.

Frappe's Data Import is for System Managers. Never give a Camp role a row on it: an import works with files of
every app on the site, and a row of one app replaces the rows that Frappe and other apps have there.

`roles.add_missing_roles` makes the roles and role profiles once. After that they are the camp's, which may ask
Camp Staff for two-factor sign-in or put one more role into a profile. So a change of a shipped role or profile
also needs a patch.

Give camp access with `roles.grant_camp_access`. Frappe removes each role that a user's role profiles don't
give, so don't add roles by hand.

## Sealed doctypes

Children's health and safety records are sealed. `campit/sealed.py` lists them and who may hold a row on
each. They have no share, export, import, email or delete right and no System Manager row. Track Views is on
and Track Changes is off, because a Version row would copy health data to every System Manager. Keep them out
of global search, Web Forms, public pages and the dashboards of people and households.

A role reads a sealed record, or a method returns the few fields that another role needs. `frappe.get_all`
skips permissions, so a method names the fields that it returns. Delete sealed records with
`delete_permanently=True`, or Frappe keeps a full copy in Deleted Document.

## Desk navigation

Each module has one sidebar and one workspace, both of the same name. `navigation.py` shows a user the dock
entry of a module only when the user can open its workspace, so give a new workspace its roles.

## The payment switch

Camp is free unless the camp turns payments on. Free mode shows no money at all. A money field has a
`depends_on` that reads `frappe.boot.campit_paid`, and a money method or report calls
`payment_mode.require_paid()` first. A money number card or chart sits only on a money workspace.

## Sample data

Delete All Data must take a camp back to nothing, so a new doctype goes into `RECORD_TYPES` or `KEPT_TYPES` in
`campit/setup/sample_data.py`, and its sample records into a function that `create_sample_data` calls. Sample
addresses come from `get_sample_email`, because CampIT sends nothing to them. Don't backdate the `creation` of
a sample record. On a demo site (`demo.is_demo_site()`), take no real payment.

## Endpoints

- A read is `methods=["GET"]` and a write is `methods=["POST"]`. Frappe checks the CSRF token on POST only.
- Each parameter has a type, and there is no `**kwargs`.
- A method checks its caller itself: `frappe.only_for`, `check_permission`, `has_permission`,
  `household.can_edit` or `frappe.session.user`. `ignore_permissions=True` comes only after that check.
- A method of a document checks the stored record, not `self`, which the browser can change.
- A guest method has `@rate_limit`. Nothing calls `login_as`.
- No `frappe.db.commit()` in a request or a document event.

## Words

- Each string that a user sees goes through `_()` or `__()`, with numbered placeholders.
- Write for a camp volunteer: "camp week" and "person", never "desk", "doctype" or "record". Write
  "individual", never "human being". US spelling.
- No em dash and no en dash in any file.
- A change that a user sees also changes the manual in `manual/`.

## Doctype JSON

- After an edit by hand, set `modified` to the current time, or migrate skips the file. Never set a time to
  come.
- Give each doctype a `description`, and each field that isn't obvious one too.
- Turn `track_changes` on for people, registrations and money. Attachments stay private, except the logo in
  Cmp Settings.
- A new field with a default in Cmp Settings also needs a patch that writes the default. Frappe fills in the
  defaults of a settings page only when it was never saved, so a camp that runs already would get 0 or nothing.
- Only the title field goes in global search.

## Code and tests

- Start each Python, JavaScript, TypeScript and Vue file with the two-line IBTools notice.
- Use what Frappe has before you add a mechanism of your own.
- Tests use `from frappe.tests import IntegrationTestCase` or `UnitTestCase`, made-up names and `example.com`
  addresses. Test behavior and refusals.
- A new rule that fails with no error gets a hygiene test, with a planted breach that proves it.
- Run tests on a test site, never on a site with a camp's data. Before a pull request, run in `apps/campit`:

```bash
pre-commit run --all-files
bench --site <test site> run-tests --app campit     # in the bench
```
