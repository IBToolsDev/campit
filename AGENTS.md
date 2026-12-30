# AGENTS.md

Notes for anyone, person or agent, who changes Campit. `README.md` says what the app does and how to install
it. This file holds the rules that you can't see in a diff. When you break one, nothing fails right away: a
family reads health data, or an app on the same site loses a record. So read it before you add a doctype, a
field, a hook, an endpoint or a page.

## Where things are

| Path | What it holds |
| --- | --- |
| `campit/cmp_camp/`, `cmp_health/`, `cmp_staff/`, `cmp_money/` | The four modules, one for each sidebar. |
| `campit/cmp_camp/household.py`, `derived.py` | Who is in a household and who may change it. Age, grade and life stage. |
| `campit/cmp_camp/seats.py`, `eligibility.py` | The places of a camp week and its waitlist. Who may register. |
| `campit/cmp_camp/cabins.py`, `campit/public/js/cabin_dialogs.js` | Who sleeps in which cabin, what the cabin board shows, and the schedule of a cabin. The dialogs of the office for them. |
| `campit/cmp_camp/seasons.py` | Which season comes and which was the last one. Who was at camp in a season, and who is back. |
| `campit/cmp_camp/season_close.py` | What is still open after the last camp week, for the report Season Close, and the thank-you of a season. |
| `campit/cmp_camp/copy_season.py` | Copy Season: the camp weeks of a season once more, a year later. Which camp weeks a copy comes from. |
| `campit/orders.py` | Registering several campers for several camp weeks at once. |
| `campit/office.py`, `connections.py` | Registering a camper for a family that calls, and approving several at once. What Connections counts on a person. |
| `campit/cmp_camp/staff.py` | Placing one person of the staff in several camp weeks at once, and who is placed. |
| `campit/charts.py` | The numbers of a dashboard chart. A chart of camp records is never kept for the next reader, and has no Heatmap. |
| `campit/office_notices.py` | The notices in the app when registrations or inquiries wait for the office. |
| `campit/cmp_camp/reports.py`, `numbers.py` | What the reports share. The number cards of the office. |
| `campit/cmp_money/amounts.py`, `account.py` | What a registration costs and who pays it. What an account owes, what its payments cover, and what is due when. |
| `campit/checkout.py` | Paying by card. |
| `campit/cmp_money/office_actions.py` | What the office does with money on a form: freely given, amounts, help, sponsors, refunds. |
| `campit/account_page.py`, `frontend/src/money.ts` | What the web app shows a family about its account and an order, and paying from there. An amount is written only with `format_money` and `formatMoney`, and a free camp sends the browser none. |
| `campit/groups.py`, `inquiries.py` | What the leader of a church group sees and does in the web app. How a group asks for places. |
| `campit/plain_text.py` | Keeps what people type as text, so that no page reads HTML in it. |
| `campit/roles.py`, `payment_mode.py`, `sealed.py` | Roles, the payment switch, the sealed doctypes. |
| `campit/navigation.py` | The dock, sidebars and workspaces, and what Free mode hides. |
| `campit/setup/` | The setup wizard, the sample waivers of a new camp, and sample data that removes itself fully. |
| `campit/public_sessions.py`, `campit/cmp_camp/questions.py` | The camp weeks that a guest sees. The forms that the camp makes, and the check of their answers. |
| `campit/public_pages.py`, `accounts.py` | The pages under `/camp` for a guest, family accounts, and which person a login belongs to. |
| `campit/register.py`, `home.py` | What Register and Home of the web app show, and how a family cancels. |
| `campit/family.py`, `photos.py` | What a family changes in the web app, and the photos of people. |
| `campit/cmp_camp/required_forms.py` | Which forms and waivers someone needs for a camp week, and whether they are done. |
| `campit/cmp_camp/readiness.py`, `forms_reminder.py` | All that someone still needs before camp, and its summary on the registration. The weekly email about it. |
| `campit/forms_page.py` | The Forms screen of the web app: what each one of a family still needs. The Staff screen lists the same items. |
| `campit/form_page.py` | A form in the web app, and the only code that makes a signature. |
| `campit/register_again.py`, `campit/cmp_camp/last_answers.py` | Whom a family can register again, for which camp week, and who may read the answers of last time. |
| `campit/health_form.py` | The health form in the web app, step by step, and the medicines on it. |
| `campit/cmp_health/flags.py`, `review.py` | What staff may know about someone's health. The nurse's review. |
| `campit/cmp_health/medicines.py`, `arrivals.py` | What the nurse decides about a medicine for one camp week, and her Arrivals tab. |
| `campit/cmp_health/passes.py`, `med_pass.py`, `as_needed.py` | Whose medicine is due and when. The doses of a pass, and those as needed. |
| `campit/cmp_health/doses.py`, `campers.py` | The only code that writes a dose. Whom the nurse has in front of her, with the allergies. |
| `campit/cmp_health/visits.py`, `after_camp.py` | The visits to the health center. What the nurse still has to finish after a camp week. |
| `campit/cmp_health/records.py`, `reports.py` | Joining and deleting health records. The number cards of the nurse, and the download of her reports. |
| `campit/cmp_camp/prints.py`, `kitchen.py`, `campit/cmp_health/sheets.py`, `campit/templates/prints/` | What the prints of a camp week and of the nurse say, and how they look. `public/js/prints.js` has their buttons. |
| `campit/cmp_staff/clearance.py`, `expiry.py` | Who may serve in a camp week, by the staff checks that the camp has of them. The daily job and the email about a check that ends. |
| `campit/cmp_staff/reports.py` | What the office reads about the checks: the report Camp Staff Clearance, its number, and the words of Add Staff. |
| `campit/staff_app.py`, `frontend/src/pages/staff/` | The staff app at `/camp/staff`: the jobs of a user, their tabs, and the photo of a camper. |
| `campit/cmp_staff/duty.py`, `gate.py` | Who may do which job in the staff app now, and whom they may see. How the office gives someone the gate. |
| `campit/cmp_camp/on_site.py`, `campit/cmp_health/counts.py` | Who is at camp now. Numbers about medicines and visits, for screens that may not name one. |
| `campit/cmp_camp/stays.py` | The rules of a stay: one open stay for each person, and what an undo gives back. The only code that saves a Cmp Check In. |
| `campit/arrive.py`, `depart.py`, `campit/cmp_camp/gate_search.py`, `day_codes.py` | The tabs Arrive and Depart, and the search that they share. The pickup code of the day. |
| `campit/cabin_life.py` | The Cabin tab: the campers of a counselor, the headcount, Report Missing and the swim levels. |
| `campit/incidents.py`, `campit/cmp_camp/alarms.py` | Reporting an incident from the staff app. Telling every Camp Manager or Camp Safeguarding at once. |
| `campit/today.py` | Today in the staff app: what needs a Camp Manager now, and the numbers of the camp day with their lists. The same numbers as cards on the Camp page. |
| `campit/urgent.py` | The Message tab: an urgent message to the families of everyone at camp, whom it reached and whom to call. A message to the staff. |
| `campit/decisions.py` | The decisions for Christ that a counselor writes down. |
| `campit/staff_applications.py`, `references.py` | Applying to serve at camp and the Staff screen of the web app. The referees, who answer by a key without an account. |
| `campit/cmp_camp/hiring.py` | The stages of an application, what a move does, and what the office is told before it hires someone. |
| `campit/uploads.py` | The photos and PDFs that a family adds to a form. `save_upload` checks them and makes photos small. |
| `campit/pickup_list.py` | The pickup list that a guardian keeps on the Family screen. |
| `campit/cmp_camp/pickup.py` | Who may collect a child, and what a pickup restriction keeps from whom. |
| `campit/cmp_camp/consent.py` | Who may get which message, by email and by text. |
| `campit/cmp_camp/recipients.py`, `sending.py` | Who reads what is about a child. Emails in the look of the camp. |
| `campit/cmp_camp/audiences.py`, `delivery.py` | Whom Send To of a message means. Sending it, part by part, once to each person. |
| `campit/unsubscribe.py` | The signed link at the end of a message, and the page that it opens. |
| `campit/web_app.py`, `campit/www/`, `frontend/` | The web app at `/camp` (Vue and frappe-ui). |
| `manual/`, `docs/build_manuals.py` | The user manual. The build writes the manual workspaces from it. |
| `campit/tests/` | Tests that cover more than one doctype. The hygiene tests hold the rules below. `reads.py` holds the ways of Frappe to read a sealed record. |

## Campit works on its own

A camp needs only Frappe and Payments. Never add another app to `required_apps`, never import one and never
name one of its functions.

The IBTools apps don't exchange data with each other. Sharing will come later from Orchestrate IT, outside the apps.

## Names

Churchit and other apps may share the site, and Frappe lets one app overwrite another's record of the same
name. So each name that Campit ships starts with "Cmp ", "Camp " or "camp-": doctypes and modules "Cmp ",
desk pages "camp-", roles, workspaces, reports and the rest "Camp ". A doctype label drops "Cmp " through
`campit/translations/en.csv`. Frappe reads that file for English only, so `navigation.add_english_names` also
gives the labels to a desk in a language without its own translation. Only the dock and the Apps tile carry the
name of the app.

## Roles

Camp Manager, Camp Finance, Camp Health and Camp Safeguarding work in the desk. Camp Gate, Camp Staff and
Camp User (a family) don't, and they **never get a permission row**. They read and write only through Campit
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

Frappe copies the whole request into its Error Log when a server error happens. So a method that takes or
returns such data, or what a family or the office wrote (answers, notes, reasons, cabin notes), has
`@sealed.sealed_request` as its last decorator, under `@orders.retry_when_busy`, and never calls
`frappe.log_error`. A button of a form sends the whole document, so each method of such a doctype has it.
The office saves these records with Frappe's own methods: for them `sealed.empty_error_log` empties the row.
`campit/tests/test_sealed_request.py` finds the methods and doctypes, and says why some need no seal.

A sealed doctype has `exclude_from_linked_with = True` in its controller, or Frappe tells everyone who can open
the person how many hidden records link to them. Its files go into `sealed.SEALED_MARKS`, by which
`empty_error_log` knows an error from them.

`sealed.QUIET_DOCTYPES` adds the check-ins and the decisions: the office exports them, and no email of Frappe has them.
A report leaves by scheduled email only past `sealed.CheckedReportEmail`: never one about one of these, and of the
other data of Campit only what whoever set the email up may export.

`campit/tests/test_who_reads_sealed_data.py` has tables of who reads a health fact, a restriction, or what somebody
wrote on a registration. A new method or report needs a line in it, and it tries each one as every role.

## Health forms

The profile holds everything, and only Camp Health reads it. Any other screen, print or method takes what staff may
know from `cmp_health.flags.get_flags`, which never returns a condition, a medicine or the nurse's question. It checks
no reader: the caller does that first.

Empty is no answer, and never a No. A warning such as an allergy shows before the review, in the words of the family.
Any other answer waits until the nurse has written it for staff. When a family changes a warning after the review,
staff see both values.

Two parents and the nurse can have one form open. So each write takes the `modified` that its user has seen, and
`check_is_seen` refuses another one. A save by the family sets `flags.from_family`, and only `set_review` changes the
fields of the review. The office cannot merge two people who both have a health form.

On the phone, an answer of a form lives in the open page only: never in the browser's storage, an address or a page
title. `frontend/src/api.ts` sends it: `post` throws a `Refusal` when the server said no, and any other error means
that nobody knows whether it arrived. `useKey` gives the same `send_key` until the content changes, so a second tap
is safe.

No report of Cmp Health offers a print or an export. It leaves only through `reports.download_report`, which keeps no
file and writes an Access Log row.

## Prints

- Frappe prints a format for whoever reads the record, and takes any format with any record. So the function that a format
  calls asks for the role and the doctype by itself. `campit/tests/test_who_prints.py` has a table of who prints what, and a
  new print needs a line in it.
- No role has the print right on a sealed doctype, because it prints whole lists too. The nurse prints with the buttons of
  `public/js/prints.js`.
- Each page with names on it begins with `head` of `parts.html`, which says who may read it. A roster has the flags that a
  counselor reads, never a diagnosis or a medicine. The pickup sheet and the packet are for Camp Manager alone.
- Photos go in with `photos.embed_photos`, which makes them small. Text of a family needs `| e`: a template of a print does
  not escape by itself.

## Medicines at camp

- A Cmp Medication without a `registration` is what a family wrote down, for every camp week. One with a `registration`
  is the camp's own copy for that camp week, and only `medicines.py` writes it. So whoever counts or shows medicines
  says which of the two they mean.
- `passes.get_due` is the one answer to who gets what when. The Med Pass, the job that writes Missed, the reports and
  Today all ask it. A dose with `came_on` is from before the camper came: nobody waits for it, and the nurse can still
  write down that she gave it at camp.
- A new time of a meal, and new hours of a day camp, count from tomorrow. `earlier_times.py` keeps the old ones in the
  row, and each day goes by its own times: ask `get_pass_times(medicine, day)` and `get_week_on(week, day)`, and never
  read the times of the settings for a dose.
- A dose is never changed or deleted. A correction is a new row with `corrects`, and the last of such a chain counts:
  read doses with `doses.get_last`. The unique `dose_key` has the name of the pass and never its time, so that a new
  time for breakfast allows no second dose.
- `doses.py` moves the count of a medicine under the same lock as the dose. `count_per_dose` 0 means that nobody counts it.
- `duty.check_duty(NURSE)` lets the nurse in while a camp week runs. `campers.check_closing` lets her finish what is left
  after it, and only `give_back` and the outcome of a visit take it.
- Each method that reads names of campers writes one Access Log row with `campers.note_read`: the method and the camp
  weeks, never whom or what.
- A refusal that is a question has `asks` in its answer. `useAsk.ts` shows it in a sheet and sends the same change again
  with the reply.

## Staff checks

Whoever is not known to be cleared is not cleared. So other code asks `clearance.is_cleared`, or `get_cleared` for many
registrations, with the last day of the camp week, and never reads the status of a Cmp Background Check itself. The
daily job in `expiry.py` that writes Expired is for the list of the office only: `clearance.py` compares the days.

Only a Camp Manager may read a result, a type or a day. Anyone else learns from a method at most that the camp still
needs a check, that it is working on it, or that they should call the camp. Nobody reads "Not Cleared" about
themselves, and no email says so.

The age decides who needs a check for adults only. So `family.check_new_birth_date` leaves the birth date of whoever
applied or serves to the camp, and any other method with which a family changes one asks it too. `staff.add_staff`
locks the person before it reads their age. A child with a login changes none of `family.GUARDIAN_FIELDS` about
themselves, whether they serve or not: a parent or guardian does, or the camp.

A result stays one, because the newest result decides: a new request is a new check.

Track Changes is off here too, so `note_changes` writes a comment on the check when a user changes what counts. The
reminder goes through `sending.queue_email`, because `send_email` keeps a copy on the timeline of the person, which
more people read. Its subject names no check: the Email Queue keeps the subject.

## Who must not collect a child

A pickup restriction keeps a person, who can be a guardian, from a child. So code that shows or changes something
of a child for a family never trusts the Guardian tick alone:

- A child of the household: `household.get_editable_children` or `household.can_edit`.
- Something of the whole household: `household.can_change_household`.
- A registration, a pass or a form: `recipients.get_readers`, which also decides who gets an email.
- Who may take a child home: `pickup.get_allowed_adults`.
- Any other way to a child: leave out `pickup.get_restricted_children`.

Nothing tells a family that there is a restriction: a refusal uses the words that everyone gets. Only
`pickup.tell_managers` writes about one, to the Camp Managers, and without the reason. A job about a restriction or
someone's health gets the ID of the record and no name, because every System Manager reads what a job was given.
Only a Camp Manager reads in Add Staff that someone of the staff would meet a child whom they must not collect.
`pickup.report_meetings` gives the notice when the two come into the same camp week later, and
`pickup.report_workers` when a restriction means someone whose role shows them the campers.

## What a family changes

The household role decides, not the birthday. `household.get_family_children` says whom a guardian registers and
whose registrations they see: each Child, of any age. `get_editable_children` says whose details they change, which
ends at the adult age. A registration that is not over follows its camper into another household
(`household.move_registrations`): the new household owes it, what was paid stays with the one that paid, and a payer
from outside goes on paying.

A method takes the household from the signed-in user, never from the browser. Two parents can save at the same
second, so a method that writes locks first (`household.get_own_person` or `check_can_edit` with
`for_update=True`) and reads later, because a plain read answers from before the wait. It has
`@seats.retry_when_busy` too. The browser sends only the fields that changed, and a field that it leaves out
keeps its value.

Anyone can type any address for an adult in their household. So nobody becomes that person before they say
that this is their family (`accounts.is_invitation`).

What people type is text and never HTML. `plain_text.keep_plain` runs on every save of a Campit doctype and breaks
each tag in its text fields, because Frappe prints such a field without escaping it. `frappe.db.set_value`
goes past it, so store with it only what was saved before.

A photo stays a private file. `photos.get_photo` shows it to those who may register the person. A file that a
family adds goes through `uploads.save_upload`, never through Frappe's own upload, which takes more kinds of
files and keeps the place where a photo was taken.

Frappe opens a private file for its owner for ever, and lets them delete it. So a file on a record of
`photos.PRIVATE_DOCTYPES` belongs to Administrator (`photos.keep_file`), and only who may read the record opens it.
A new doctype with files goes into that list, and into `keep_files` in `hooks.py` when it has a field for one. Never
look for the owner of a file to learn who added it: ask `questions.get_own_file`.

## Forms and signatures

What a family signed may matter in court, so nothing changes a stored Cmp Form Response. Each of its fields is Set
Only Once, except the few that the office uses. The response keeps the text itself, because the form can change.
Only `form_page.send_form`, `required_forms.receive_on_paper`, `staff_applications.send_application` and
`references.request_reference` make a response that counts, and they set `flags.set_by_code`: a response from the desk,
an import or the API is emptied of every proof. No role may delete one, and a data request of the site leaves a
signature whole. `required_forms.delete_response` deletes one for good.

`last_answers.can_read` says who sees the answers of last time, also of a form that the office sends back. Everyone else
starts empty. Forms shows the registrations that Home shows, both from `home.get_own_registrations`.

The newest response decides, and it counts for the season of its camp week, never of today.

A form for one camp week (`event`) is for the copies of that camp week too, and Copy Season never copies the form. So
ask `copy_season.get_origins` which camp weeks it is for, and don't compare `event` with the camp week.

`readiness.get_items` says what a registration still needs, and it is always right. A new kind of item is one more
function in `readiness.KINDS`: the web app, the registration, the reports and the weekly email then have it. Lists
and group pages read the summary, `forms_status` and `missing_items`, which only `readiness` sets. What changes an
item also needs its refresh in `doc_events`, and so does what changes who is a child. `missing_items` never names a
confidential form, because group leaders read it.

The camp does a staff check, so the weekly email and Home don't count an item of the kind Check, and the reports for
the forms leave it out. But no screen says that everything is done while a check is missing.

The deposit is an item too, but it is money and no form. Only who sees the account that pays it, and a Camp Manager,
may read it. A list, a count or an email about what is still to fill in asks `readiness.is_to_fill_in`, and a page of
the web app takes `get_family_items`, which leaves out what the user may not know.

## Applications and references

Both are a Cmp Form Response. So code that reads responses asks for the kind.

- An application has a `person` and a `stage`. The board, the list, the form and the API all save the stage, so
  `hiring.check_stage` and `follow_stage` run in the controller. Hired gives the profile Camp Counselor, and leaving it
  takes that away through `roles.take_camp_access`. The newest application of a person decides, also after a merge, and
  the access goes with their Login (`hiring.follow_login`). Being Hired is no right over a child: ask for a place in
  the camp week and `clearance.is_cleared`.
- A reference is stored before it is answered, with the status Requested. Until then only `save_by_code` changes it,
  after the caller has locked it and checked the right. It keeps the answer out of Version, which more people read.
- The key of a reference is in the email and nowhere else. Campit keeps its hash. Opening the link changes nothing,
  because mail programs open links. An unknown, an ended and a replaced key read the same.
- A request to delete personal data blanks what an applicant wrote and what the referees wrote, unless the camp Hired
  the applicant (`hiring.forget_answers`). Deleting an application deletes its references.
- Only a Camp Manager reads an answer. The applicant learns whether there is one. The referee reads the name of the
  applicant and the questions, and no error or notice says more.

## Messages

A family gets one reminder a day. A new reminder counts in `audiences.get_told_today`, or asks what the others sent.

Ask `consent.allowed_people` before a message to many, and `consent.allowed` before any text. Only an email
that answers what the person just did, such as a confirmation, needs neither. An answer is a new row and never
a change of the last one.

`recipients.get_readers` alone decides who reads what is about someone. A rule that keeps a person away from a
child goes there. Send with `sending.send_email`, which keeps a copy on the person's timeline, and never to the
owner of a record: that is the office user who typed it in. No health detail and no answer goes into a message.

The office writes texts with placeholders. Render them with `placeholders.render`, never with Frappe's Jinja,
which would hand their author the whole database, and check them on save with `check_placeholders`.

A job that writes to families makes one Cmp Message with `delivery.send_once` and a `send_key` that names what
it is about and for when, so a second run sends nothing. A new audience is a value of Send To and its people in
`audiences.get_subjects`.

A message to Everyone This Season or Returning Families keeps its season in `season_start`, which only the server
sets, so it means the same people on whatever day it goes out. A record that remembers a season stores a day inside it
(`seasons.get_day_inside`), never its first day: that one is in another season when the camp changes Season Starts In.
The `send_key` of a thank-you names the last camp week that it means, and `CmpMessage.get_thanked_days` goes by it.

The invitation to Returning Families is the one offer that needs no yes, only no no, and `consent.people_to_invite` alone
decides that. The newer one of a person's last answers to Camp Updates and Camp Promotions counts, but only a yes to Camp
Promotions undoes a no to them. A no closes the email address for everyone who reads there, and a later yes opens it for
who said it. So each place where somebody can say no must keep it from people who never said yes, as `unsubscribe.py` and
`family.can_refuse` do. Its first words are the Email Template Camp Season Invitation, with the link to Register Again
(`/camp/register/sessions?again=1`).

Only `urgent.send_urgent` makes an urgent message: an email and a text, two Cmp Messages with one `send_key`. Its jobs
go before all others, and its emails leave with the job. Nobody changes or stops one, and a copy of one is a normal draft.

A link in an email changes nothing when it is opened, because mail scanners open every link. The page shows a
button, and the button sends a POST. Never write Frappe's Email Unsubscribe: it stops the emails of every app.

## Desk navigation

Each module has one sidebar and one workspace, both of the same name. `navigation.py` shows a user the dock
entry of a module only when the user can open its workspace, so give a new workspace its roles.

## Places in a camp week

Two families can want the last place at the same second. So a change that takes or frees a place calls
`seats.lock_sessions` before it reads anything, and counts with `for_update=True`, because a plain read
answers from before the wait. The count has the places that a group still holds too, which only its own campers
get. Locks go in one order: all orders, sessions by name, cabins, group reservations, the household or the
organization that pays, registrations, payments.

The web app, the office and groups register people through `orders.make_order`: every line or none, and one
result for each order key, however often it is sent. A method that a browser calls and that takes these locks has
`@seats.retry_when_busy`, because the database can stop a request to let another one finish
(`test_lock_hygiene.py`). The save of a form cannot start over, so a doctype that an order or a payment changes
too extends `seats.SharedDocument`, which tells the user to try again.

Only `approve`, `decline`, `cancel`, `reinstate`, `move` and `promote_waitlist` change the status of a
registration, and for a place that waits for a payment `account.allocate` and `follow_camper`, which confirm it,
and `checkout.py`. Each of them gives a freed place to the waitlist and queues the message to the family.

A camp week can be deleted only while no family ever saw it and nothing belongs to it (`CmpSession.on_trash`). The
refusal doesn't say what belongs to it, because a Camp Manager may not know of a confidential incident.

## Cabins and the schedule

- `cabins.place` is the only way into a cabin, because `cabin` is a protected field of a registration. It locks the camp
  week, the cabin and then the registrations before it counts the beds, and they count over every camp week on the same
  days. The controller of the registration empties `cabin` and `bed_label` when someone cancels, waits or moves away.
- `get_misfit` can say that two people cannot share a cabin. Only a Camp Manager may read that sentence.
- What shows the schedule to a counselor or prints it takes its lines from `cabins.get_lines`, so that all of them agree.
- `is_rotation` marks a line of Fill Rotation. The next one replaces it, and no line that somebody typed.

## Staff in camp weeks

A counselor or a volunteer has a Cmp Registration too, with `is_staff`. Only `staff.add_staff` makes one, and nothing
turns a camper into staff or back. No method for a family offers or takes a staff selection.

So code that reads registrations decides about the staff: a list or a count of campers has `is_staff: 0` in its filters.
An adult on the staff reads what is about their place alone, also when their household calls them a child, and no
guardian sees that they serve. `recipients.get_subject` therefore needs `is_staff` in each row, and stops without it.

Staff pay nothing. `amounts.set_due` writes no amount on their registration, and `account.get_lines` leaves it out. So
it is on no account and in no report, receipt or reminder about money, and the prices of a camp week say nothing of it.

## The staff app

- Each method asks `duty.check_duty` for the job that it is for, and reads only the camp weeks that come back. A method
  that writes locks first and asks then, because a plain read answers from before the wait. Its test calls
  `DutyTestCase.assert_only`: no other job, no family, no guest, and nobody whose check has ended gets an answer.
- For the gate and a counselor, a method about one camper asks `duty.can_see` and refuses with `duty.refuse_camper`. A
  list leaves out `duty.get_hidden_children`. Never say that someone was left out.
- Campit keeps nothing of `duty.py` between two requests, and it reads roles from the database, because the cache of
  Frappe can still have a role that was just taken away.
- The phone keeps the last job and nothing else: no camper in `localStorage`, in a cache, in an address or in a page title.
  A module of `pages/staff/` keeps no camper either, only the page that shows them, or the next user of the phone reads it.
- A new tab goes into `JOBS` and `TABS` in `staff.ts` and into `staffPages` in `router.ts`.
- One part does one job on every tab: `useFresh` reads a page again each minute, `DayPicker` goes from day to day,
  `PersonPhoto` shows a face, `names.fits` finds a name and `allergies.ts` says what an allergy means.
- Page titles, tabs and buttons are in Title Case. The heading of a section, the question of a sheet and an empty page are
  in sentence case.

## Who is at camp

A Cmp Check In is one stay, and `on_site.py` alone says who is here. Never read the status of the row yourself: at a day
camp, a row that was left open yesterday no longer counts. Only code saves one (`save_by_code`). The desk, an import and the
API are refused, or a child could be released without the look at who takes them home.

Whoever is at camp cannot be cancelled or moved: `refuse_while_on_site`.

`stays.py` saves the rows. A method locks with `lock_registrations`, or with `lock_stays`, before it reads anything, and
then calls `begin`, `end` or `undo`. Nothing is deleted: an undo keeps what the row said in a comment of the type Info.
Frappe sends the text of a "Comment" to each browser with the row open, and the reason of a release must not go there.

## With whom a child leaves

When it is not known whether a child may leave, the child stays and the director comes. So each change of `depart.py` needs
a test for each refusal that it touches.

- `release` reads `pickup.get_allowed_adults` again under the lock, for each child alone. What the app sends is a key from
  the card. A name counts only from a Camp Manager, with a reason, and each other Camp Manager gets a notice.
- A child with a restriction never leaves with a group. A Camp Manager whom the restriction means can't release this child.
- While the second question about one child is open, nobody of the same tap leaves.
- The gate reads the description and the photo of a restriction, and never the name, the reason or the number. A pass and
  a day code only find a card. They prove nothing.
- The card names no medicine, no confidential form and no staff check. `arrive.KINDS` holds the kinds of missing items
  that the gate may read. A new kind stays out until somebody adds it there.

## Today

- `get_today` answers the whole page with one request, and each number comes with its list. Count a new number there, and
  let its card on the Camp page use the same function.
- A Camp Manager reads who is in the health center and how many doses were missed, and never why or whose.

## Incidents and decisions

- `incidents.save_report` stores a report of the staff app and tells who must know. It gives nothing back: whoever reported
  an incident can't read it.
- An incident stays as it was reported: the reporter, the time and the first text never change. After the review, only
  the status and the tick Confidential do.
- Nothing may tell that a confidential incident exists: not a list, a count, a number card, a notice, a file or a realtime
  message. `get_permission_query_conditions` and `has_permission` in its controller share one rule, and `frappe.get_all` knows
  neither. So other code reads incidents with `frappe.get_list`, or filters `is_confidential: 0`.
- `alarms.py` names nobody and nothing: a job gets the reader and one word of `NEWS`. The incident is stored before
  anyone is told, and each message is a job of its own, so that a text that fails stops no email.
- `decisions.require_decisions` comes after the guard in each method and report. A counselor reads what they wrote
  themselves, and no family, email or export hears of a decision.
- `orders.insert_once` stores a record once for each `send_key`, also when two taps come at the same moment. What stores
  something else checks its key with `orders.check_key`.
- `navigation.SWITCHED_LINKS` takes the links of a tool out of the sidebars, the workspaces and the search while its switch
  is off, and `SWITCHED_CARDS` its number cards. Hiding protects nothing: the method or report refuses by itself, as with
  `duty.require_health_center`.

## The payment switch

Camp is free unless the camp turns payments on. Free mode shows no money at all. A money field has a
`depends_on` that reads `frappe.boot.campit_paid`, and a money method or report calls
`payment_mode.require_paid()` first. A money number card or chart sits only on a money workspace. Frappe
prints a field without reading its `depends_on`, so a doctype with a money field, its own or in a table, also
has the `before_print` hook `navigation.hide_money_in_print`. The flow tests fail when a page or an email of a
free camp has a word of `MONEY` in `flow_tests/conftest.py`.

## Money

The account of a household or an organization is nothing but its registrations and its payments. After each
change of one of them, `account.allocate` works out again from nothing which registrations the money covers. So
never write `amount_paid`, `sponsor_paid` or `payment_status` yourself, and change a registration or a payment
with its `save_by_code`, which allocates. Prices and discounts come only from `amounts.py`, and what is due when
only from `account.get_due`.

The browser and the callback of a card payment can say anything. Only `checkout.confirm_payment` marks one as
Paid, for a Completed Integration Request with its amount and currency. It works in every payment mode, because a
charge is a fact. Hold no lock while a gateway answers, and call none in a test
(`campit/tests/payment_gateway.py`). `problem` of a payment names the charges that Camp Finance heard of, so
nothing may clear it.

A payment is never changed or deleted. A mistake is put right with a refund and a new payment.

At the gate only a Camp Manager reads what a household owes, and only a paid camp sends it: `arrive.get_card_accounts`.
`arrive.record_payment` compares the balance that the card showed with the one under the lock of the account, because a
payment has no key of a tap. So a second tap, and a second gate, store nothing.

Free hides all money, so Cmp Settings refuses the switch to Free while `account.get_open_accounts` finds one. When
the camp takes no cards any more, `account.confirm_held_places` confirms everyone who still had time to pay.

What a family pays is for the office and Camp Finance. Camp Health reads registrations too, so each money
field there has permission level 1. Frappe sends the history of a form with every field in it, so a doctype
with such a field and `track_changes` inherits from `history.PrivateHistory`. What Camp Finance may not read
either has level 2 and is in no history: which forms are missing, why someone cancelled or is an exception,
the answers, the notes, the friends to stay with, and the swim test, which says that someone was at camp. What
nobody reads, such as `key_hash`, has level 3. Each field of a table with a level needs that level too. Camp
Finance and Camp Health read the comments, so a reason or an answer goes into the notes with `add_note`.

A day at camp changes nothing that Camp Finance reads (`campit/tests/test_finance_and_camp_days.py`). So only
who may write a form gets the email problems on it: someone whom a pickup restriction keeps away is not in
that list. What points at a person or a registration and is not for everyone who opens these has
`exclude_from_linked_with`.

Of the family itself, only `household.get_account_readers` see the money: not an Other Adult, a child, an
adult who is no longer the guardian of the children, or one whom a pickup restriction keeps from a child on
the account. A total also tells who is there: ask `pickup.is_kept_from` before you show what an order or a
group costs.

## Sample data

Delete All Data must take a camp back to nothing, so a new doctype goes into `RECORD_TYPES` or `KEPT_TYPES` in
`campit/setup/sample_data.py`, and its sample records into a function that `create_sample_data` calls. What
happens at camp goes into `campit/setup/sample_camp_days.py`, where two camp weeks run now: each moment is counted
from now, and none lies in the future, also a few minutes after midnight. Sample addresses come from
`get_sample_email`, because Campit sends nothing to them. Don't backdate the `creation` of a sample record. On a
demo site (`demo.is_demo_site()`), take no real payment.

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
- Campit runs on Frappe 16 and 17. Frappe 17 keeps Access Log, Activity Log, Error Log, Route History and Web Page
  View in a database of their own. `frappe.db` does not reach them (its `exists` always says no), and a list ends
  after 20 rows. Delete such rows with `sample_data.delete_rows`. In a test, read them with
  `campit/tests/logs.py`.
- Run tests on a test site, never on a site with a camp's data. Before a pull request, run in `apps/campit`:

```bash
pre-commit run --all-files
bench --site <test site> run-tests --app campit     # in the bench
```
