<div align="center">

<img src="./docs/campit-logo.svg" alt="Campit logo" width="128" height="128" />

# Campit

**Run camp from registration to the closing service.**

Camp management · part of the [IBTools](https://github.com/IBToolsDev) suite of open-source ministry tools · MIT-0

</div>

> [!NOTE]
> **Campit is in development and is not ready to use yet.** What you read below is built, but there is no release yet.
> To help build it, or to tell us what your camp needs, please
> [open an issue](https://github.com/IBToolsDev/campit/issues/new).

## What it is for

Campit helps a camp through its whole season: families sign up before camp, cabins and counselors are ready when
campers arrive, and the camp knows who collected each child at the end.

**Who it's for:** Christian camps, retreat centers and church camp weeks.

## What it does

Before camp, in the web app at `/camp` and on the office pages:

- **Registration**: Families sign up online for each camp week, alone or with a church group, with a waitlist when it
  is full. Camp is free unless you turn payments on, at camp or by card.
- **Forms**: Waivers, the health form and the list of who may pick up a child.
- **Staff**: Applications, references, staff checks and places in the camp weeks.
- **Cabins and schedule**: A board that keeps friends together, and what each cabin does on each day.

On the camp days, in the staff app at `/camp/staff` on a phone:

- **Arrival and going home**: The gate checks in a whole family with one tap, sees who may take each child home, and
  gets a red stop for somebody who must not.
- **Cabins**: Counselors see the allergies and limits of their own campers, count them, and note swim levels and
  decisions for Christ.
- **Health center**: The nurse accepts the medicines, gives each dose once, and writes down each visit.
- **Director**: Who is at camp now, what needs somebody at once, incidents, and an urgent message to every family.
- **Paper**: Rosters, the pickup sheet, the kitchen sheet and medicine sheets for a morning without a network.

The staff app needs a network. The [manual](manual/README.md) explains each part, and has a
[rehearsal](manual/camp/before-opening-day.md#9-rehearse-the-camp-days) for the week before camp.

Campit works on its own. A camp needs no other IBTools app.

## Install

Campit is a [Frappe Framework](https://frappe.io/framework) app. It needs Frappe 16.50 or later and Frappe's
[Payments](https://github.com/frappe/payments) app. On a live site, use Frappe 16.55 or later: before that, a page
can show a server error when many people sign in at the same moment.

```bash
bench get-app payments --branch version-16
bench get-app https://github.com/IBToolsDev/campit
bench --site <site> install-app campit
```

## Contributing

Read [AGENTS.md](AGENTS.md) first: it holds the rules that a diff doesn't show.

Code in Campit never imports another IBTools app or names one of its functions, because a camp may not have that
app. `campit/tests/test_standalone.py` checks this. Run the same checks as GitHub does:

```bash
pre-commit run --all-files                          # in apps/campit
bench --site <test site> run-tests --app campit     # in the bench
```

Frappe allows 60 new users an hour, and the tests make more. Raise it once on a test site:
`bench --site <test site> set-config --parse throttle_user_limit 100000`.

The web app at `/camp` is in `frontend/` (Vue 3 and [frappe-ui](https://ui.frappe.io)). `bench build` builds it.
While you change it, run these in `apps/campit`:

```bash
yarn install                      # its packages
yarn dev                          # builds again after each change: reload /camp to see it
cd frontend && yarn typecheck
```

Its pages use the [small drawings](frontend/src/drawings/README.md).

A user can put the web app on the home screen of a phone. Its service worker (`campit/www/campit_sw.js`) keeps the
built files and a "No connection" page on the phone, and never an answer from `/api/` or a page of a user. Browsers
allow it only over HTTPS and at a `localhost` address.

The flow tests in `flow_tests/` open a running site in a phone-sized browser, sign in as each Camp role and check
the pages, also for WCAG 2.2 AA. The site is a test site that is only for them: its setup wizard is done,
it has no sample data, `allow_tests` is on and two-factor sign-in is off. Build `/camp` first, then run in your bench:

```bash
uvx --from playwright==1.63.0 playwright install chromium    # once
uvx --with-requirements apps/campit/flow_tests/requirements.txt pytest apps/campit/flow_tests \
  --site-url http://<test site>:8000
```

The tests make and remove their own users with `bench --site <host of the address>`. When that is not the
site's name, give the command with `--site-command`.

## Manuals

The user manual is Markdown in `manual/`, and the Camp Manual workspaces in the desk are built from it. After you change it, run `python docs/build_manuals.py`, then migrate. One folder is one manual: its `README.md` names the `workspace` and the `desk_title`, and each other file is one feature with `title`, `emoji` and `sidebar_position`. Write for a camp volunteer. Link pages to each other with relative `.md` links, never a `/desk` or `/camp` path, and use the wiki's callouts (`:::note`, `:::tip`, `:::caution`, `:::danger`) and tables, not code blocks. `docs/screenshots.py` takes the pictures, on a site that holds only the sample data. Frappe Wiki syncs the same folder to the online manual (`ONLINE_MANUAL` in `campit/manual_sources.py`).

## The IBTools suite

Churchit (church management) · Evangelizeit (personal evangelism) · Campit (camp management) · Missionsit
(missionary tools) · AgencyIT (missionary agencies) · Schoolit (school management) · Bibleit (Bible study tools)

## License

[MIT No Attribution (MIT-0)](LICENSE). Freely ye have received, freely give (Matthew 10:8).
