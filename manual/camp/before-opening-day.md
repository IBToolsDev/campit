---
title: Before opening day
emoji: ✅
sidebar_position: 9
---
This is the whole list, in the order in which you do it. Tick each step of parts 1 to 8 before you tell families where to register. Part 8 is a test on your own phone. When families pay for camp, part 5 is for you too. A free camp skips it. Part 9 comes later: [the rehearsal](#9-rehearse-the-camp-days) with your staff before the first camp week.

## 1. Make the site safe

The person who looks after your website or server does this part. It needs the System Manager role.

1. **Email goes out.** Choose **Send a Test Email** on **Camp Setup**, and read it in your inbox. See [Getting started](getting-started.md#set-up-email).
2. **Sign-in is safe.** Go through each line of the **Security** card on **Camp Setup**. See [Sign-in and two-factor](sign-in-and-two-factor.md) and [Security and AI apps](security-and-ai-apps.md).
3. **The sample camp is gone.** Choose **Delete All Data** before you add real families, because it deletes those too. See [Sample data](sample-data.md#delete-all-data).
4. **Backups work.** Ask when the site was last backed up, where the copy is, and whether someone has tried to bring one back.

## 2. Set up your camp and your team

1. **Families see the right camp.** Check **Camp Name**, **Phone**, **Logo** and **Color**, and that **Payments** is on **Free**, unless families pay for camp. See [Camp Settings](camp-settings.md).
2. **Each worker has their own login and their job.** See [Who can do what](who-can-do-what.md#add-someone-who-works-at-the-camp).
3. **You chose who makes accounts.** Families do it themselves, or only the office adds them. See [Family accounts](family-accounts.md#when-only-the-office-adds-families).

## 3. Add the families that you know

Skip this part when you start with no list.

1. **Your families are in Campit.** See [Import families](import-families.md) or [People and households](people-and-households.md).
2. **Each parent has their own email address**, and is an **Adult** of the household. Then their new account finds their children by itself. See [Family accounts](family-accounts.md#who-a-new-account-belongs-to).

## 4. Make the camp weeks

1. **Places, ages and extras are right.** See [Camp weeks](camp-weeks.md#places-ages-and-grades).
2. **You ask what you need to know, and nothing about health.** See [Registration questions](registration-questions.md).
3. **The confirmation email says what to bring and where to arrive.** Fill in **Note in the Confirmation Email**. See [Registrations](registrations.md#change-the-words).
4. **Someone reads the list each day** when **Registrations Need Approval** is ticked. See [Registrations](registrations.md#what-each-status-means).
5. **Churches have their places.** Hold them before families come, and set each group to **Open**. See [Church groups](groups.md#hold-places-for-a-group).
6. **Families get the forms that you need.** Tick **Active** on each waiver that a lawyer or your insurance company has read, and choose who fills in the health form. See [What is still missing](missing-forms.md).
7. **Your cabins are in Campit**, with their beds. See [Cabins](cabins.md#add-your-cabins). You place the campers when most of them have registered.
8. **The gate is ready.** Everyone who works there can sign in, and their staff checks are done. See [Arrival day](../staff/arrival-day.md#before-the-first-car-comes).
9. **Publish** is ticked. See [Camp weeks](camp-weeks.md#publish-it).

:::note[Only you know the address yet]
Leave **Registration Opens** empty until your test is done, because the camp app registers nobody before that time. Do not share the link yet.
:::

## 5. When families pay for camp

1. **Payments is on.** Choose **Pay at Camp** or **Online** in [Camp Settings](camp-settings.md#money), and set how many days before camp the rest is due.
2. **Each camp week has its price**, and a **Deposit** and a **Cancellation Fee** when you ask for them. See [Camp weeks](camp-weeks.md#prices-when-families-pay).
3. **You read the price as a family does**, on the page of the camp week and in the last step. See [What families see and pay](../money/what-families-see.md).
4. **Someone has the Camp Finance role**, records cash and checks, and answers who asks for [help with the cost](../money/help-with-the-cost.md).
5. **The card works**, when you take cards: with a test card first, and then with live keys. See [Families pay online](../money/pay-online.md#take-real-payments).

The deposit stands with the forms in the camp app, so that a family finds all that is open in one place. An open deposit keeps nobody out of camp by itself: Campit shows it, and you decide.

## 6. Get ready to tell families

1. **Your website has the link.** Prepare it, and put it online after the test. See [Camp weeks on your website](your-website.md#add-a-link-or-a-button).
2. **You can write to everyone in a camp week.** Write a message now and choose **Send Test to Me**. See [Messages to families](messages.md#write-to-the-families-of-a-camp-week).
3. **The office can help on the phone.** Keep [How families register](family-registration.md#when-a-parent-calls) and [Registrations](registrations.md#register-someone-who-calls) at hand. They say what to do when a parent calls.

## 7. When many families sign up at once

<picture>
  <source srcset="../../campit/public/manual/camp/sign-in-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/sign-in-light.webp" alt="The camp's sign-in page on a phone, with the button Create an account">
</picture>

Your site lets only about 60 new users an hour make an account. This counts every new user on the site, not only families. When more try, they read that many families are making an account and to try again in an hour.

If you expect more than that in one hour, for example when you announce camp at a church service, ask the person who looks after your website or server to raise **throttle_user_limit** in the site configuration. For 200 families in one evening, ask for 300, as a number without quotation marks.

There is a second limit that cannot be raised: one internet connection, such as the Wi-Fi of a church, can ask for 30 accounts in an hour. At a sign-up evening, ask families to use their own mobile data, or to make their account at home.

## 8. Register a test family on a phone

<picture>
  <source srcset="../../campit/public/manual/camp/register-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/register-light.webp" alt="The step Choose the camp weeks on a phone, with a camp week picked for a girl">
</picture>

Do what a parent will do. Register your own children, or those of a friend who agrees, because a person who has a registration cannot be deleted. Use a phone on mobile data, and an email address that is not a login of a camp worker.

1. Open your site's address with `/camp/sessions` after it, open a camp week and tap **Register**.
2. Choose **Create an account**. The email with the button must arrive within a few minutes.
3. Add two children, pick two camp weeks, answer the questions, and tap **Register now**. See [How families register](family-registration.md#the-steps).
4. Read the email that arrives: the names, the camp weeks, your note, and how to reach you.
5. Put the camp app [on the home screen](phone-app.md), open it there, and tap **Show pass**.
6. In the camp app, open **Forms**. It lists what each child still needs. When families pay, **Home** also says what is still to pay.
7. On your computer, open **Registrations** in the sidebar. All four are there, with the status that you expect.
8. On the phone, cancel what you do not need. The places are free again.

:::tip[No email, though the test email came?]
Then the site does not do its work in the background. Ask the person who looks after your server to check the workers and the scheduler.
:::

Then ask a parent who has never seen Campit to do the same, and watch without helping. Correct what they stumble over.

When all of this works, set **Registration Opens** if everyone should start at the same time, and share the link. You are open.

## 9. Rehearse the camp days

A week before the first camp week, meet for an hour with the people at the gate, the nurse and two or three counselors. Each one brings the phone that they will use at camp. Play one day of camp, from the first car to the last one.

### Who does what

Read this list aloud. Each job needs a name beside it, and a second name for when the first one is ill.

| Who | What they need in Campit | What opens on their phone |
| --- | --- | --- |
| The director and the office | The role profile **Camp Director** or **Camp Office** | Today, Message, Arrive, Depart |
| Two people at the gate | [Let Them Work at the Gate](../staff/staff-app.md#give-someone-the-gate) | Arrive, Depart |
| The nurse | The role profile **Camp Nurse** | Med Pass, Visits, Arrivals |
| Each counselor | A confirmed [place on the staff](../staff/staff-in-camp-weeks.md), and [a cabin](cabins.md#counselors) | Cabin, Schedule, Report |
| Two people for child safety | The role **Camp Safeguarding** | Nothing more. They read [confidential reports](../staff/incidents.md#when-it-is-about-someone-on-the-staff) on the office pages |

Then open **Staff Clearance** in the **Camp Staff** part, and see that nobody is left under **Not Cleared Only**. [Who is ready to serve](../staff/who-is-ready.md) says how.

### Make a practice day

The staff app opens on the day before a camp week. For the rehearsal you need a camp week that runs today.

1. Add a camp week with the title Practice Day. Choose **Day** as its **Type** and today as the **First Day**. Do not publish it, and no family sees it.
2. Register the two children of your test family from part 8 with **Register a Camper**. Type "Practice" in **Reason for an Exception**, because the day has begun already.
3. Choose **Add Staff** for your counselors. On the **Cabin Board**, put them and the two children into one cabin.

### The phones

Go through this with each phone, at the place where it will be used: the gate, the health center, and the cabin that is farthest away.

- The person signs in with their own login, and finds the tabs of their job.
- The camp app stands [on the home screen](phone-app.md).
- The phone has a screen lock, and there is a charger for it.
- At the gate, **Scan** opens the camera.
- The page loads there. Where it does not, plan for paper, or for another place.

### What to try

1. **The gate:** search for the family on **Arrive**, and scan the pass on the parent's phone. When a red line says that something is missing, call the director, who taps **Check In Anyway**. See [Arrival day](../staff/arrival-day.md).
2. **A counselor:** open **Headcount** and tap both campers. Then try **Report Missing**. Tell everybody first, because each Camp Manager gets an email and a text at once.
3. **The nurse:** find one of the children on **Arrivals**, and add a medicine with the name Practice. Tap **Given** on **Med Pass**, and correct it. Choose **Stop** at the end, and let the parent take it off the health form. See [Give medicines at camp](../health/med-pass.md).
4. **Someone in the office:** report a small incident with the word Practice, and [review it](../staff/incidents.md#for-the-office-review-an-incident).
5. **The director:** open **Today**. Only when **Campers at camp** says 2, send an [urgent message](today-and-urgent-messages.md#send-an-urgent-message). It goes to the test family, and to nobody else. See how long it takes until the parent reads it.
6. **The wrong adult:** somebody who is not on the list says that they are the uncle. The gate keeps the child and calls the director. Practice the words: "One moment please, the director will be right here."
7. **The right adult:** release both children on **Depart**. See [Going home](../staff/departure.md).
8. **No network:** turn on airplane mode, and tap a button. The screen says that it did not work. Turn airplane mode off, and tap again.

At the end, look at **Depart**: nobody may be left under **Still here**. Cancel the two registrations. The practice day stays in your list of camp weeks.

### What to print

Print it once for the rehearsal, so that you know the printer. Then print it again when it counts.

| Print | For | When |
| --- | --- | --- |
| Session Packet | The gate | The evening before the first day |
| Roster, one of the [reports](reports.md) | The director. It has the phone number of each family, and the packet has none | The evening before the first day |
| MAR Sheets | The nurse | The first evening, when the medicines are accepted |
| Cabin Roster | Each counselor | The first evening, when everyone has a cabin |
| Kitchen Sheet | The cook | The first and the last day, and when campers come or go |
| Pickup Sheet | The gate | The evening before the last day. At a day camp, each morning |

[Paper for the camp days](prints.md) says what each one shows, and [Reports and paper for the nurse](../health/reports.md#print-the-sheets) says it for the nurse. Shred the old ones each time.

### When the network is gone

The staff app then says **No connection**, and saves nothing. Everybody works on with paper and writes the time beside each line. When the network is back, one person types it in:

| Who | On paper | When the network is back |
| --- | --- | --- |
| The gate, when families come | Tick the names on the rosters | [Not here yet](../staff/arrival-day.md#when-there-is-no-network) on **Arrive** |
| The gate, when families leave | The pickup sheet: with whom, and when. Without the sheet, the child stays | **Depart**, as always |
| The nurse | The time and the initials on the MAR sheet | **Something Else** on [Med Pass](../health/med-pass.md#when-a-dose-is-not-given), with the real time |
| A counselor | Count the campers by their names | Nothing. Campit does not store a headcount |
| The director | Call the families from the roster | Nothing |

:::danger[A child is missing, or someone is badly hurt?]
Do not wait for a phone to load. Run or call, first the emergency number and then the director.
:::
