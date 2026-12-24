---
title: Who can do what
emoji: 🔑
sidebar_position: 2
---
Campit has two places. The **office pages** are for the director, the office, the treasurer and the nurse, on a computer. The **camp app**, at your site's address with `/camp` after it, is for families and camp staff, mostly on a phone.

## The four parts of the office pages

The narrow bar at the left has one icon for each part. A person sees only the parts that their job needs.

| Part | What it holds | Who sees it |
| --- | --- | --- |
| Camp | People, households, settings | Director, office, safeguarding lead |
| Camp Health | [Health forms](../health/health-forms.md) and medicines | Director, nurse |
| Camp Staff | [Applications](../staff/applications.md), [staff checks](../staff/staff-checks.md) and [who is cleared](../staff/who-is-ready.md) | Director, office |
| Camp Money | What families owe and what they paid. Hidden while camp is free. | Director, office, treasurer |

<picture>
  <source srcset="../../campit/public/manual/camp/office-pages-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/office-pages-light.webp" alt="The office pages of a camp director, with the icons of the three parts at the left">
</picture>

The nurse can also find a person or a household with the search at the left, to read it. Only the director and the office can change them.

The treasurer and the nurse see who is registered, but not what the family answered, whom a camper wants to stay with, your notes, which forms are missing, or why somebody cancelled or got an exception.

## Give this person a role profile

A role profile is one job, with everything that the job needs.

| Give this person | This role profile | Roles in it | They work in |
| --- | --- | --- | --- |
| The director | Camp Director | Camp Manager, Camp Finance, Camp Health, Camp Safeguarding | Office pages |
| Someone in the office, or the registrar | Camp Office | Camp Manager | Office pages |
| The treasurer | Camp Treasurer | Camp Finance | Office pages, only when camp charges |
| The nurse or health officer | Camp Nurse | Camp Health, Camp Staff | Office pages |
| A counselor or other staff | Camp Counselor | Camp Staff, Camp User | Camp app |
| A gate volunteer | Camp Gate Volunteer | Camp Gate, Camp Staff | Camp app |
| A parent or guardian | Camp Family | Camp User | Camp app |

There is no profile for a safeguarding lead who is not the director. Tick the role **Camp Safeguarding** on their user instead. Only this role reads [a confidential report](../staff/incidents.md#when-it-is-about-someone-on-the-staff). A System Manager looks after the site, but cannot open people or households without one of these profiles.

:::caution[A role profile removes other roles]
When a user has a role profile, each save keeps only the roles of their profiles. A role that you ticked by hand, or that another app gave, is removed. To give a person one more job, give them one more profile. If you are a System Manager and your roles are ticked by hand, do not choose a profile for yourself, or you lose the System Manager role. Tick **Camp Manager** instead.
:::

Counselors find their camp weeks and what they still need under **Staff** in the camp app. During a camp week, the staff work in [the staff app](../staff/staff-app.md) on their phone. That includes the director and the nurse.

You can change what a role profile holds: open **Role Profile**, choose it and add or remove a role. Everyone who has it gets the change, and an update of Campit keeps it.

## Add someone who works at the camp

Someone who [applies to serve](../staff/applications.md) makes their own account, and gets **Camp Counselor** when you move them to **Hired**. For everyone else you add a user.

The office can also let someone who has an account already [work at the gate](../staff/staff-app.md#give-someone-the-gate).

Only a person with the System Manager role can add users. It is the same for the office, the nurse and a counselor: only the role profile differs.

1. Search for **User** and open the list. Choose **Add User**.
2. Type their email address and first name. Keep **Send Welcome Email** ticked, so that they choose their own password, and save.
3. Open the **Roles & Permissions** tab, choose their profile in **Role Profiles**, such as **Camp Nurse**, and save.

<picture>
  <source srcset="../../campit/public/manual/camp/role-profile-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/role-profile-light.webp" alt="The Roles and Permissions tab of a user, with the role profile Camp Nurse chosen">
</picture>

Then the office adds them as a [person](people-and-households.md) and chooses their account in **Login**. The director, office, treasurer, nurse and safeguarding lead should also use [two-factor sign-in](sign-in-and-two-factor.md).
