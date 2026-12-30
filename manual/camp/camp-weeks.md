---
title: Camp weeks
emoji: 🏕️
sidebar_position: 5
---
A camp week, a day, a weekend, a family camp or a retreat is one **Session**. The director or the office makes it. The nurse can open it but not change it.

## Make a camp week

In the search bar, open **Session** and choose **Add Session**. Give it a title that families will know, such as Junior Week 1, and set the **First Day**. Leave **Last Day** empty for a camp of one day.

Fill in **Arrive At** and **Leave At**. At a camp without nights, these times count on each day: after **Leave At**, the staff app shows in red [who is still here](../staff/departure.md#who-is-still-here).

When you change the hours of such a camp while it runs, [medicines](../health/med-pass.md) follow the new ones from tomorrow. Today and the days before go on by the old ones.

The **Type** starts as your camp's type, and it brings the selections that go with it. A selection is what someone comes as, such as Camper or Counselor. Change them, remove them or add your own before you save.

| Type | Selections | Extras |
| --- | --- | --- |
| Resident Week and Day | Camper, Counselor, Volunteer | None |
| Day Camp Week | Camper, Counselor, Volunteer | Before Care, After Care |
| Family Camp | Adult, Child, Infant, Volunteer | None |
| Weekend and Retreat | Volunteer | None |

Counselor and Volunteer have a tick at **Staff**. Families cannot choose them: you [add the staff](../staff/staff-in-camp-weeks.md) yourself. A camp week that has only selections for staff, such as a retreat, still takes campers, and they choose no selection.

## Places, ages and grades

**Capacity** is the most people who can register. 0 means no limit. You can also set places for girls and women, for boys and men, and for each selection. None of them can be more than the capacity, except a selection marked **Staff**.

Under **Ages and Grades**, set the youngest and oldest age, or the lowest and highest grade. The age counts on the first day. [Registrations](registrations.md) says which grade counts, and what happens when a camp week is full.

## Prices, when families pay

A free camp sees none of this. When **Payments** in [Camp Settings](camp-settings.md) is **Pay at Camp** or **Online**, a camp week has a few more fields:

- **Price**, for each selection and each extra. Empty means free. A new price counts for those who register from then on. Staff pay nothing, so a row with a tick at **Staff** takes no price. If your camp week has only such rows, such as a retreat, add a row **Camper** and give it the price.
- **Deposit**: what a family pays at once to hold the place. Without one, a family that pays by card pays everything at once, and the others pay by the last day to pay.
- **Cancellation Fee**: what the camp keeps when a family cancels.
- **Discounts**. See [Discounts and free weeks](../money/discounts-and-free-weeks.md).

## Publish it

Tick **Publish** when the camp week is ready for families. If something is still missing, Campit does not publish the camp week. It names each step, with a link to where you can do it:

| Missing | What to do |
| --- | --- |
| An outgoing email account | Ask the person who manages your site to add one. Families get their news by email. |
| Capacity | Under **Places**, enter the most people who can register. |
| Dates that are still to come | Set the **First Day** and the **Last Day**. |
| A payment gateway, only when families pay online | Choose one in **Camp Settings**. |

It also names the [sample waivers](forms-and-waivers.md#start-with-the-sample-waivers) that you do not use yet, and publishes the camp week all the same.

The sample camp is made up, so Campit publishes it without an email account.

The list shows where each one stands.

| Status | Meaning |
| --- | --- |
| Draft | Not published |
| Open | Published and taking registrations |
| Closed | Published, but **Take Registrations** is off, or today is before **Registration Opens** or after **Registration Closes**. With no **Registration Closes**, it closes when the camp week starts |
| Over | Its last day has passed |

Choose **Calendar** at the top of the list to see the camp weeks on a calendar. To change a date, open the camp week.

## Change a camp week that families registered for

Campit saves your change and says whom it touches: how many registered, who is then in two camp weeks on the same days, and whether more places are taken than the new **Capacity**. It does not write to anyone by itself, so choose **Write the campers a Message** or **Write the staff a Message** there. A selection that someone registered as cannot be removed or renamed, and keeps its tick at **Staff**.

## Cabins and schedule

**Cabin Board** on the camp week shows who sleeps where. See [Cabins](cabins.md). [The schedule of a camp week](schedule.md) says how to write what happens on each day.

## Copy a camp week

Open a camp week, choose **Duplicate** in the menu, and set the new title and dates. The copy has the same selections, extras, discounts and schedule. It is not published.

For all the camp weeks of a season at once, [copy the season](copy-a-season.md).

## Delete a camp week that was made by mistake

Open the camp week and choose **Delete** in its menu. The director and the office can do this while both are true:

- It was never published, so no family saw it.
- Nothing belongs to it yet: no registration, not even a cancelled one, and no message, cabin plan, church group or copy.

Otherwise it stays, because it is part of what happened at your camp. Take out the tick at **Publish**, and nobody can choose it any more.

## Churches, schools and groups

In the sidebar, open **Organizations** to keep a church, school, agency, rental group or sponsor, with its contact person, phone and address. [Church groups](groups.md) says how to hold places for one.

## Bring in a list from a spreadsheet

The person who imports needs two roles: **System Manager**, because only a System Manager can open **Data Import**, and **Camp Manager**. If that is not you, prepare the files and ask the person who looks after your site to import them.

Type the address of your camp's site, then one of these after it. Your browser saves the file. Open it in your spreadsheet program, replace the example rows with your own, and save it as CSV.

| File | Add to your site's address |
| --- | --- |
| Camp weeks | `/assets/campit/templates/camp-sessions.csv` |
| Organizations | `/assets/campit/templates/camp-organizations.csv` |

In the search bar, open **Data Import** and add one. Choose **Session** or **Organization** as the **Document Type** and **Insert New Records** as the **Import Type**, and save. Upload your file and start the import. Each camp week that you bring in gets the selections of its type, and none is published.
