---
title: Before opening day
emoji: ✅
sidebar_position: 9
---
This is the whole list, in the order in which you do it. Tick each step before you tell families where to register. It ends with a test on your own phone. When families pay for camp, part 5 is for you too. A free camp skips it.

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
  <img src="../../campit/public/manual/camp/register-light.webp" alt="The step Choose the camp weeks on a phone, with a camp week picked for a boy">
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

Before the first camp week starts, open **Staff Clearance** in the **Camp Staff** part, and see that nobody is left under **Not Cleared Only**. [Who is ready to serve](../staff/who-is-ready.md) says how.
