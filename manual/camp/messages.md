---
title: Messages to families
emoji: ✉️
sidebar_position: 9
---
With a **Message** you write once to everyone in a camp week, by email or by text. Before you send it, you see who gets it, and who is left out and why.

## Write to the families of a camp week

1. In the sidebar, open **Messages** and choose **Add Message**.
2. Choose the **Session**, and write the **Subject** and the **Message**.
3. Save. **Who Gets It** now shows the names.
4. Choose **Send Test to Me** and read what arrives.
5. Choose **Send**, and say yes.

You can't change a message after that. When a family registers later, open the same message and choose **Send to the Others**. Nobody gets it twice.

To send it at another time, fill in **Send At** before you choose Send. Until then, **Back to Draft** lets you change it.

## Who gets it

| Send To | Who that is |
| --- | --- |
| Session | The campers with a confirmed place in that camp week, without the staff |
| Staff of a Session | The [staff](../staff/staff-in-camp-weeks.md) with a confirmed place in that camp week, such as counselors and volunteers |
| Cabin | The confirmed campers of one [cabin](cabins.md) in that camp week, without its counselors |
| On Site | Everyone who is at camp now, of every camp week. A child's guardians in each of their homes get it. The adult staff don't, because they are there. When something urgent happens, use [Urgent Message](today-and-urgent-messages.md#send-an-urgent-message) in the camp app: it goes by email and by text at once |
| Group Reservation | The confirmed campers of that group, and its leader |
| One Household | The guardians of that household |
| Everyone This Season | Everyone with a confirmed place in a camp week of this season, the staff too. The message keeps the season in which you wrote it, and says which one that is |
| Returning Families | The families who were at camp last season and are not registered again. See [Invite families again](returning-families.md) |
| Missing Forms | Those in one camp week who still have a form to fill in, the staff too. Leave **Session** empty for everyone whose first form is due in the next four weeks, except those who got an email about that camp week today |

Campit writes to the last ones by itself every Monday. See [The weekly reminder](missing-forms.md#the-weekly-reminder).

For a child, the guardians get the message. Campit never writes to a child. Tick **Include Their Households** to send a copy to the other adults in the household too. For an adult on the staff, nobody else gets a copy.

The season starts in the month that **Camp Settings** gives in **Season Starts In**.

## Who is left out

**Who Gets It** names them, so that you can call:

- **No guardian in the household**: open the household and tick **Guardian** for an adult, or add one.
- **No email address** or **No phone number**: type one into the person.
- **Did not agree** or **Said no**: they turned off this purpose, or it needs a yes that they never gave. For an invitation, a no of somebody with the same email address counts too. See [Consent to messages](message-consent.md).
- **No camp week fits**: for Returning Families, a camper who is too old now.
- **Email blocked by a site-wide unsubscribe**: they once turned off every email from this site.
- **Same email address as someone who gets it**: two people share an address, and it gets one copy.
- **The email did not go out**: the mail server refused it. Check the address.

## Choose the right purpose

The **Purpose** decides who may get the message. Camp Updates is news about their camp weeks. Camp Promotions is for new camp weeks and offers, and goes only to people who said yes to those. One of them needs no yes: the email to [Returning Families](returning-families.md#who-said-no).

:::caution
Use Camp Safety only when something is urgent. It reaches people who turned off all other emails, and has no link to stop it.
:::

## Fill in names

These words in double braces are filled in for each reader: `{{ first_name }}`, `{{ last_name }}`, `{{ full_name }}` and `{{ camp_name }}`. Campit refuses any other when you save.

A **Template** fills in the subject and the message for you. A System Manager adds templates in **Email Template**.

:::caution
Never write about a child's health, or about one family, in a message to many.
:::

Files that you attach go along with the email. Anyone who has the link to a picture in the text can open it.

## Send texts

Choose **Text Message** in **Send As**. Texts need three things:

- A System Manager connects a text service in **SMS Settings**, and adds the role **Camp Manager** to **Allowed Roles** there.
- The reader agreed to texts on that number.
- Your text service allows it. In the United States you register your camp with the phone companies first. Ask your text service.

Start with `{{ camp_name }}`, because a text shows only a number. Up to 160 characters counts as one text.

## When something stops

If the mail server or the text service stops working halfway, Campit writes the reason in the comments of the message. The people who have no copy yet still wait: choose **Send**, or **Send to the Others**, when it works again.
