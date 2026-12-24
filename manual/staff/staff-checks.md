---
title: Staff checks
emoji: 🛡️
sidebar_position: 4
---
A staff check is a background check, a certificate or a training of one person. Campit keeps the results and tells you [who is cleared](who-is-ready.md) for a camp week. It orders no background check: you do that with your provider, and type in what comes back.

## Say what your camp needs

Open **Staff Check Types** under **Setup** in the sidebar. Four of them are there already:

| Staff check type | Who needs it | Valid for |
| --- | --- | --- |
| Background Check | All staff who are adults | 2 years |
| Child Protection Training | All staff | 1 year |
| First Aid and CPR | Lifeguard | 2 years |
| Lifeguard Certification | Lifeguard | 2 years |

:::caution[This is no advice]
Your camp's insurance company and the law of your state decide what you need, and for how long it counts. Ask them, and change these to fit.
:::

- **Required For** says who needs it: **All Staff**, **Some Positions** or **Not Required**.
- **Positions** are the names of the staff selections of your camp weeks, one on each line. Below the field you find the names that your camp weeks have. A tap adds one.
- **Adults Only** leaves out someone who is still under age on the last day of the camp week, such as a junior counselor of 16. Someone without a birth date counts as an adult. Because the age decides, [only you change the birth date](staff-in-camp-weeks.md#the-birth-date-of-staff) of someone who serves.
- **In Use** takes a type out of use. Then nobody needs it, and the old results stay.

<picture>
  <source srcset="../../campit/public/manual/staff/check-type-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/staff/check-type-light.webp" alt="The staff check type First Aid and CPR, which some positions need, with the position Lifeguard">
</picture>

## Add a check

1. Open the person, and choose **Add Staff Check**. Or open **Staff Checks** in the sidebar and choose **Add Staff Check**.
2. Choose the **Staff Check Type**.
3. Leave **Status** at **Requested**, or choose **Pending** when the provider has it, and save.
4. When the result is there, choose **Cleared** or **Not Cleared** and type the day in **Completed On**. Campit counts **Expires On** from the years of the type. If the card says another day, type that one.

You can add the paper in **Report**. The file stays private.

Once a check has ended, it says **Expired**. If only its day was typed wrong, correct **Expires On** and choose **Cleared** again.

For a new result of the same type, add a new check. Don't write over the old one, so that you can see later who was cleared when. A check with a result can't go back to **Requested** or **Pending**. If you chose a result by mistake, choose **Expired** and add a new check.

When you correct **Completed On**, Campit counts **Expires On** again. It keeps a day that you typed, and a day from before you changed the years of the type. Then it asks you to look at **Expires On**, and says which day the type gives.

## What counts

- The newest result of each type counts, by **Completed On**. Of two results on one day, the worse one counts.
- **Requested** and **Pending** change nothing. An earlier **Cleared** still counts until its last day.
- A check must be good until the last day of the camp week. A CPR card that ends on Wednesday does not cover a week that ends on Friday.
- Someone who is **Not Cleared** in a type of the kind **Background Check** is not cleared for any position, also when theirs doesn't need it, or when it is no longer in use. In a type of another kind, it matters only for the positions that need it.
- When a check that they need is missing, the person is not cleared.

## Before a check ends

From 30 days before **Expires On**, Campit writes once to whoever serves in a camp week that is not over. The email names the check and its last day. For someone under age it goes to a parent or guardian. Campit writes to nobody who has no place on the staff, and no email says that someone was not cleared.

You can change the words in the email template **Camp Check Expiring**. Other people can see the subject, so don't name the check there.

## Who sees what

| Who | What they see |
| --- | --- |
| The director and the office | All of it, and the files |
| The person, and the parents or guardians of someone under age | Which checks are still to do, in [the words of the camp app](who-is-ready.md#what-the-person-sees). No result and no file |
| The nurse and the treasurer, without the Camp Manager role | Only that **Staff checks** are still missing for a camp week. Never which one, or why |
| Everyone else | Nothing |
| A System Manager | Nothing. But they can give anyone a role, also themselves, so choose them with care |

When you change the status, the type, the person, **Completed On** or **Expires On**, the page of the check says who changed what, and when. Nobody can delete a check. When you [merge two people](../camp/family-accounts.md#when-someone-is-in-campit-twice), the checks of both stay.

:::danger[Keep a result out of other places]
Don't write in a message, a registration, a note or an email that someone was not cleared, or why. More people can read those. If you must talk about it, call the person.
:::
