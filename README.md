<div align="center">

<img src="./docs/campit-logo.svg" alt="Campit logo" width="128" height="128" />

# Campit

**Run camp from registration to the closing service.**

Camp management · part of the [IBTools](https://github.com/IBToolsDev) suite of open-source ministry tools · MIT-0

</div>

> [!NOTE]
> **Campit is in development and is not ready to use yet.** A camp can add camp weeks, free or with a price. In the
> web app at `/camp`, families can register for them, sign waivers and other forms, fill in the health form and keep
> the list of who may pick up their children. When a camp charges, they pay at camp or by card and see their
> account. Staff apply there too, and the camp keeps track of their checks and gives them places in camp weeks. The
> office places campers in cabins, and at `/camp/staff` the staff run the camp day on their phones: arrival,
> headcounts, medicines, incidents and going home.
> To help build it, or to tell us what your camp needs, please
> [open an issue](https://github.com/IBToolsDev/campit/issues/new).

## What it is for

Campit will help a camp through its whole season: families sign up before camp, cabins and counselors are ready
when campers arrive, and the camp knows who collected each child at the end.

**Who it's for:** Christian camps, retreat centers and church camp weeks.

## What it will do

- **Registration**: Families sign up online for each camp week. Camp is free unless you turn payments on.
- **Cabins and groups**: Cabin assignments that keep friends and age groups together.
- **Staff and counselors**: Applications, background checks and assignments for the summer staff.
- **Schedules**: The daily schedule, services and activities for each group.
- **Check-in, health forms and pickup**: Arrival check-in, health forms and allergies, and authorized pickup.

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
`allow_tests` is on and two-factor sign-in is off. Build `/camp` first, then run in your bench:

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
