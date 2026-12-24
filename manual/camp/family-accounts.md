---
title: Family accounts
emoji: 👪
sidebar_position: 5
---
A parent makes their own account for the camp app, with an email address and a password. This page says how CampIT finds out who they are, and what the office does when it cannot.

## How a parent signs in

A parent opens your site's address with `/camp` after it. On the sign-in page they choose **Create an account** and type their name and email address. CampIT sends an email with a link, and there they choose a password. **Forgot password** on the same page sends a new link.

<picture>
  <source srcset="../../campit/public/manual/camp/sign-in-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/sign-in-light.webp" alt="The camp's sign-in page on a phone, with Sign in and Create an account">
</picture>

:::note
Accounts need email. While your site has no outgoing **Email Account**, the sign-in page asks parents to call the camp.
:::

## Who a new account belongs to

The first time that a parent opens the camp app, CampIT looks for their email address among your people.

| What CampIT finds | What happens |
| --- | --- |
| One adult with this **Email** and no **Login** | The account is linked to this person. |
| One adult whom another parent added with this address | The app asks "Is this your family?" first. See [The Family screen](family-screen.md#add-the-other-parent). |
| Nobody | The parent fills in **About you**: their name and mobile phone. CampIT makes a person and a household for them. |
| Two or more people, or one who may be a child | The parent reads "The office will link your account", with your phone number and email address. |

So write each parent's own email address on their page before you invite families. A child is never linked, also when their parent's address is on their page.

The phone number and email address come from **Contact Us Settings**. If you chose an account in **Send Emails From** in **Camp Settings**, parents see its email address instead.

To link an account by hand, open the **Person** and choose the parent's account in **Login**.

:::caution[Look twice before you link]
A login gives a guardian the say over the children of their household. Make sure that the account belongs to this parent.
:::

## When someone is in CampIT twice

A parent who used another email address, or a child whom two people added, can be in CampIT twice. Make one out of two:

1. If they are in two households that are really one, start with the **Household**. Else start at step 3.
2. Open the household that you do not need. In the menu with the three dots choose **Rename**, type the number of the household that stays, such as CHH-0012 (it is under the name, at the side of its page), tick **Merge with existing**, and confirm.
3. Open the **Person** whom you do not need, and do the same with the number of the person who stays, such as CPER-0034.

The household that stays lists each person once. The person who stays keeps their own details and their role in the household, and takes over the login if only the other one had it.

:::caution[A merge cannot be undone]
The details of the household or person that goes are not copied. First copy what you need, such as a phone number.
:::

When both people have a login, CampIT refuses the merge. Ask the family which account they use, clear **Login** on the other person, and merge again.

## When only the office adds families

Open **Camp Settings** and untick **Families Make Their Own Accounts**. The sign-in page then offers no new accounts, and a user whom CampIT does not know reads that the office will link their account.
