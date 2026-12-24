---
title: Applications
emoji: 🙋
sidebar_position: 1
---
People can apply to serve at your camp on their phone. They answer your questions and name a few people who know them, and Campit asks these for a [reference](references.md). You follow each application on a board, from **Applied** to **Hired**.

## Take applications

1. Open **Forms** in the **Camp** part and look for **Staff Application** and **Staff Reference**. Both are samples. Change the questions that don't fit your camp.
2. In **Staff Application**, set **References Needed**: how many people the applicant names, up to 5.
3. Tick **Active** in both forms and save.
4. Turn on **Staff Applications** in [Camp Settings](../camp/camp-settings.md). If a form is still missing, Campit names it.

Then put a link on your website, such as `https://camp.example.org/camp/apply`. The page shows the title and the description of your form and a button.

:::tip[Your statement of faith]
The sample form asks people to agree with your camp's statement of faith. Write in **Help Text** where they can read it.
:::

To stop, turn the switch off. The page then says that the camp takes no applications right now. Whoever applied before still sees their own application.

## How someone applies

They sign in or make an account, and the application opens. Campit asks for:

1. their birth date, when it is not known yet
2. your questions
3. the name and the email address of each referee, and how they know each other.

<picture>
  <source srcset="../../campit/public/manual/staff/apply-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/staff/apply-light.webp" alt="The first step of an application on a phone, with questions about experience, weeks and church">
</picture>

The answers stay on the phone until they send them, so nobody writes a testimony twice. They go away when someone closes the tab or signs out.

- Someone under the adult age of your camp cannot apply here. They read that they should call you, and you can add them to the staff yourself.
- Each person has one application in a season. Until you decide, they can withdraw it and apply again, three times in all.
- Nobody can change an application after it is sent, not even you. If something is wrong, write a comment on it.
- A photo or a PDF that they add belongs to the camp after they send it, and they can't open it again. So they keep their own copy.

## Follow each application

**Staff Applications** on the page **Camp Staff** opens the board, with one column for each stage. Drag a card to move it. You can also open the application and change the **Stage** there. The applicant reads the new stage in the camp app under **Staff**, and gets no email.

| Stage | What the applicant reads |
| --- | --- |
| Applied | We have your application |
| Interview | We would like to talk with you |
| Offered | We offer you a place. Please call the camp to accept it. |
| Hired | You are on the staff |
| Not Hired | This application is closed. If you have a question, please call the camp. |
| Withdrawn | Nothing. The applicant took it back |

Call people when you invite them, and also when you don't hire them. A phone call is kinder than a line in an app.

Write what you learned in an interview as a comment on the application. The director and the office can read it, and the applicant can't. Don't name someone with @ in it: that sends the comment by email.

:::note
Only an application that someone sent in the camp app has a stage. A form response that you add yourself has none, so it is not on the board and nobody can be hired with it.
:::

## Before you hire someone

Open the application. Red lines at the top tell you when

- a [pickup restriction](../camp/pickup.md) names this person
- this person, or someone with the same name, has a [staff check](staff-checks.md) that is **Not Cleared**, or applied before and was **Not Hired**.

When you drag a card to **Hired** without opening it, Campit tells you that there is a red line.

Someone can come back with a second account, so look closely when the name is the same. No red line doesn't mean that all is well: read the references, and order the checks.

Below you see the referees, and who has answered.

## Hired

- The person gets the role profile **Camp Counselor**, so the camp app shows them the pages for staff.
- After 10 minutes, Campit writes to them with what comes next. When you move the card away before that, nobody gets the email. You can change the words in the email template **Camp Staff Welcome**.

Being hired puts nobody in charge of children. For that, a person also needs [a place in a camp week](staff-in-camp-weeks.md) and their [staff checks](staff-checks.md). [Who is ready to serve](who-is-ready.md) shows both.

If Campit says that the person has no account, open the person and choose the account in **Login**.

The staff pages belong to the account in **Login**. When you choose another account there, the new one gets them and the old one loses them. When you [merge two people](../camp/family-accounts.md#when-someone-is-in-campit-twice), the newest application of both decides.

## When someone leaves the staff

Move the card to **Not Hired**, or back to another stage. Campit takes the staff pages away and leaves the person's own family pages as they are. It tells you when there is more to do:

- **Still in a camp week**: they are still on the staff of a camp week. Cancel these registrations if they don't serve there.
- **The access is not taken away**: another role profile gives them the same role, as **Camp Nurse** does. Ask a System Manager to change it.

When a person applies again in the next season, only the newest application counts. An old card does not give or take anything while the newest one is **Hired**.

## When someone wants their data deleted

Someone can [ask for this](../camp/family-accounts.md#when-a-parent-wants-their-data-deleted) themselves. What Campit then does with their applications depends on the stage:

- **Hired:** the answers and the references stay, because you may have to show why you let this person serve.
- **Each other stage:** the answers, the files and what the referees wrote are gone. An application that you had not decided on counts as **Withdrawn**, and its referees get no more emails.

Your comments on the application stay in both cases.

Someone can also ask for a copy of their data on the page `/request-data` of your site. It has their application with its stage, also **Not Hired**. It has none of your comments and nothing that a referee wrote.

To remove an application with all that belongs to it, open it and choose **Actions**, then **Delete for Good**. The answers, the files, the references and your comments are gone, and nobody can bring them back. A copy stays in the backups of your site until they are deleted too. If it is their newest application and it is **Hired**, Campit takes the staff pages away too. First ask your camp's insurance company how long you must keep it.

## Who sees what

| Who | What they see |
| --- | --- |
| The director and the office | All applications and references |
| The applicant | The stage, and for each referee whether there is an answer. Never what a referee wrote |
| A referee | The name of the applicant, and your questions |
| The nurse, the treasurer and the safeguarding lead, without the Camp Manager role | Nothing |
| A System Manager | No application and no reference. But they can give anyone a role, also themselves, so choose them with care |
