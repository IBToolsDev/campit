---
title: Church groups
emoji: ⛪
sidebar_position: 7
---
A church, a school or another group can bring many campers to one camp week. You hold places for them, and each family still registers its own children.

## When a group asks for places

Each page of a camp week has the link **Bringing a group? Ask us for places.** It opens a short form at `/camp/inquire`, which you can also link to from your website. A leader types the church, their name, email and phone, about how many campers come, and the camp week. Nobody needs an account for it.

<picture>
  <source srcset="../../campit/public/manual/camp/inquire-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/inquire-light.webp" alt="The page Bring a group on a phone, which asks for the camp week, the name, the email, the church and the phone">
</picture>

Each request is in **Form Responses**. When a new one comes, the Camp Director and the Camp Office get a notice in Campit, at most once a day, so look at all the new ones. To get an email for each, a System Manager can add a **Notification** for Form Response.

1. Open the response, and choose **Make Reservation**.
2. Check the **Session** and the **Places Held**, and choose **Make**. Campit finds the church and the leader when it knows them already, and adds them when it doesn't. Check that they are the right ones.
3. The reservation is **Requested**, and holds nothing yet. When you agree with the leader, set its **Status** to Open.

:::caution
Anyone can send this form in the name of a church. Call the church at a number that you know before you open the group, because its leader then sees the names of the children who come.
:::

Campit answers each address at most once a day, only to say that the request arrived. You write or call yourself.

To ask other questions, open **Group Inquiry** in **Forms**. It is there after the first request, or add your own form of the kind Inquiry. Keep the **Answer Names** organization, phone and group_size, because the reservation is made from them. When you want no requests, untick **Active**. The page and the link are then gone.

## Hold places for a group

1. In the sidebar, open **Organizations** and add the church, unless it is there already.
2. Open **Groups** and choose **Add Group Reservation**.
3. Choose the **Church or Group** and the **Session**, and type how many **Places Held** you keep free. Then save.

Campit refuses to hold more places than are free. Hold fewer, or raise the **Capacity** of the camp week first.

**Taken by the Group** counts the campers of the group who have a place. While the group is open, the places that they have not taken yet are free for nobody else. Counselors and volunteers of the group take none of them.

:::note
The places are places of the camp week as a whole. When the places for girls, for boys or for one selection run out, a camper of the group goes on the waitlist too.
:::

## What each status means

| Status | Meaning |
| --- | --- |
| Requested | The group asked for places. None are held yet |
| Open | The places are held |
| Closed | The places that nobody took are free for everyone |
| Cancelled | The group does not come. Campers who registered already keep their places |

## The day in Hold Until

On this day the group closes, and the places that nobody took go to the [waitlist](registrations.md#the-waitlist) and then to everyone. Campit chooses the day two weeks before camp when you leave **Hold Until** empty.

To give places back sooner, type a smaller number in **Places Held**. The campers who wait get them at once.

## Name the leader

Choose the person who leads the group in **Group Leader**: an adult with an email address in **People**. When the group is open and you save, Campit sends the leader the link for the families, and tells them how to go on.

The leader signs in to the camp app with the same address, and finds one more tab there, **Group**. It shows only the groups of this leader:

- how many places you hold, and how many are free
- the link and the group code
- who comes: the name, the selection, whether each one has a place, and which [items are missing](missing-forms.md). No address, birth date or health note, and nothing about what a family pays
- only when the group pays for its campers: [what it still has to pay](../money/what-families-see.md#the-bill-of-a-group)

<picture>
  <source srcset="../../campit/public/manual/camp/group-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/group-light.webp" alt="The Group tab of a leader on a phone, with 12 places held, 2 taken and 10 free, and the link and the group code for the families">
</picture>

There the leader can also:

- **Share the link**, or **Invite by email**. The email goes only to the addresses that the leader types, at most 100 a day.
- **Give back places** that the group doesn't need. The campers who wait get them at once, and the leader can't take them back. When the group grows again, raise **Places Held** yourself.
- Write **Notes for the camp**, such as who wants to stay together. You read them in **Cabin Notes**, and what you write there the leader reads.

## A group that travels together

When a group comes and goes by bus, tick **Travels Together** on its reservation. It needs a **Group Leader** first, because it is the leader who takes the campers home. So tick it only when you trust this adult with every child of the group.

| What changes | How |
| --- | --- |
| Before they register | The page of the link says that the leader takes each camper home, so that the parents know it before they agree. |
| On Home of the camp app | Each camper has the line **Travels home with** and the name of the church. |
| At the gate | [Arrive](../staff/arrival-day.md#a-bus-and-the-last-ones) and [Depart](../staff/departure.md#a-group-by-bus) have one card for the whole group. |

The parents and the pickup list of each family still count. A mother can come and take her daughter home early.

A child with a [pickup restriction](pickup.md#for-the-office-someone-who-must-not-collect-a-child) never leaves with the group. The gate looks at the card of this child alone.

When you tick it after families have registered, write to them, because they agreed to something else. When you take the leader away, Campit takes the tick away, too.

## Give families the link

The leader does this in the camp app. To do it yourself, open the group and choose **Copy Link for Families**, and put the link in the church's own message to its families.

A family that opens the link sees the camp week and the name of the church, and taps **Register**. A family can also open `/camp/register` at your site's address, tap **I have a group code**, and type the **Group Code** of the reservation. Then it registers [as every family does](family-registration.md).

Each camper of the group takes one of the places that are held. When they are all taken, the next camper takes a normal place or goes on the waitlist.

:::note
Anyone with the link can register with the group. Once the group closes, the link and the code no longer work, and families register without them.
:::

## Put a camper in a group

When a family registered without the link, choose the **Group** on its **Registration**. A camper who moves to another camp week leaves the group.

## Change the words of the emails

A System Manager changes them in **Email Template**. Camp Inquiry Received is the answer to a request, and only `{{ camp_name }}` is filled in there: anyone can type any address into the form, so nothing that they typed goes out by email.

Camp Group Join Link is the email with the link. The leader and the families get the same one, and these words in double braces are filled in:

| Placeholder | Becomes |
| --- | --- |
| `{{ organization }}` | The name of the church or group |
| `{{ camp_week }}`, `{{ dates }}` | The camp week and its days |
| `{{ join_link }}`, `{{ join_code }}` | The link and the group code |
| `{{ leader_note }}` | How the leader goes on. Empty in the email to a family |
| `{{ camp_name }}` | The name of your camp |
