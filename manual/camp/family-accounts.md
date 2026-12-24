---
title: Family accounts
emoji: 👪
sidebar_position: 5
---
A parent makes their own account for the camp app, with an email address and a password. This page says how Campit finds out who they are, and what the office does when it cannot.

## How a parent signs in

A parent opens your site's address with `/camp` after it. On the sign-in page they choose **Create an account** and type their name and email address. Campit sends an email that says "Welcome to" with your camp's name, and its button opens the page where they choose a password. The link in it works for 20 minutes. After that, **Forgot password** on the sign-in page sends a new one.

<picture>
  <source srcset="../../campit/public/manual/camp/sign-in-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/sign-in-light.webp" alt="The camp's sign-in page on a phone, with Sign in and Create an account">
</picture>

:::note
Accounts need email. While your site has no outgoing **Email Account**, the sign-in page asks parents to call the camp.
:::

## Who a new account belongs to

The first time that a parent opens the camp app, Campit looks for their email address among your people.

| What Campit finds | What happens |
| --- | --- |
| One adult with this **Email** and no **Login** | The account is linked to this person. |
| One adult whom another parent added with this address | The app asks "Is this your family?" first. See [The Family screen](family-screen.md#add-the-other-parent). |
| Nobody | The parent fills in **About you**: their name and mobile phone. Campit makes a person and a household for them. |
| Two or more adults, or only a child or someone who may be one | The parent reads "The office will link your account", with your phone number and email address. |

So write each parent's own email address on their page before you invite families. It may be on their child's page too. When it is only there, the parent has to wait for you, because Campit never links a child.

The phone number is the one in **Phone** in **Camp Settings**, and the email address is the one of the account in **Send Emails From** there. What is empty comes from **Contact Us Settings**.

When a parent waits for the office, each user with the role **Camp Manager** gets a notification (the bell at the left) with the parent's name and email address. Open it to see the people with that address. To link the account, open the right **Person** and choose the account in **Login**. If the parent is not in Campit yet, add them first.

:::caution[Look twice before you link]
A login gives a guardian the say over the children of their household. Make sure that the account belongs to this parent.
:::

## Take access away

When an adult must no longer look after the children of a household, open the **Household** and untick **Guardian** in their row. They keep their login and see only themselves, and no longer the money of the household.

To close an account, ask a System Manager to open the **User** and untick **Enabled**. It is not enough to clear **Login** on the person: the account links itself again as long as **Email** is its address.

## When a parent wants their data deleted

A parent can ask the site at `/request-for-account-deletion` to delete their data. A System Manager gets an email about it, and after three days it happens without them. So before that:

- If the parent is the **Primary Contact** and another adult stays in the household, choose the other adult as **Primary Contact**. Else the name and address of the household go too.
- Remove their photo from their page, and delete the file in **Attachments** there. The request leaves it.

After that, Campit has no address and no phone number of theirs, and writes to them no more. If they are registered for a camp week, call them before.

What stays, because your camp may need it for years:

- **The waivers that they signed**, with the name that they typed. When you no longer need one, [delete it by hand](forms-and-waivers.md#delete-a-form-that-you-no-longer-need).
- **The health forms of their children.** The nurse [deletes them](../health/keep-and-delete.md#delete-what-the-camp-knows-about-someones-health).
- **The application and the references of someone who is Hired.** The director or the office [deletes them](../staff/applications.md#when-someone-wants-their-data-deleted). Their staff checks stay too, and nobody can delete these.

## When someone is in Campit twice

A parent who used another email address, or a child whom two people added, can be in Campit twice. Make one out of two:

1. If they are in two households that are really one, start with the **Household**. Else start at step 3.
2. Open the household that you do not need. In the menu with the three dots choose **Rename**, type the number of the household that stays, such as CHH-0012 (it is under the name, at the side of its page), tick **Merge with existing**, and confirm.
3. Open the **Person** whom you do not need, and do the same with the number of the person who stays, such as CPER-0034.

The household that stays lists each person once. The person who stays keeps their own details and their role in the household, and takes over the login if only the other one had it.

:::caution[A merge cannot be undone]
The details of the household or person that goes are not copied. First copy what you need, such as a phone number.
:::

When both people have a login, Campit refuses the merge. Ask the family which account they use, clear **Login** on the other person, and merge again.

## When only the office adds families

Open **Camp Settings** and untick **Families Make Their Own Accounts**. The sign-in page then offers no new accounts, and a user whom Campit does not know reads that the office will link their account.

:::caution[When your camp shares the site]
Your camp can have its site together with your church or another ministry. An account then signs in to that whole site, not only to the camp app. So ask the people who run the other apps before you let families make their own accounts. When Campit is added to such a site and nobody can make an account there, it starts with the switch off.
:::
