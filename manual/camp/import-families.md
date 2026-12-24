---
title: Import families from a spreadsheet
emoji: 📥
sidebar_position: 6
---
You can bring in families that you already have in a spreadsheet. Use two files, in this order: first the households, then the people.

The person who imports needs two roles: **System Manager**, because only a System Manager can open **Data Import**, and **Camp Manager**. If that is not you, prepare the files and ask the person who looks after your site to import them.

:::tip[Try a small file first]
Import two or three rows, look at them in CampIT, and then import the rest.
:::

## Get the two templates

Type the address of your camp's site, then one of these after it. Your browser saves the file. Open it in your spreadsheet program, replace the two example rows with your own, and save it as CSV.

| Template | Add to your site's address |
| --- | --- |
| Households | `/assets/campit/templates/camp-households.csv` |
| People | `/assets/campit/templates/camp-people.csv` |

## Import the households

One row is one household. Give each household its own **Household Name**, because the file of people finds it by that name. For two families with the same surname, write for example Miller (Oak Street) and Miller (Lake Road).

Search for **Data Import**, open it and add one. Choose **Household** as the **Document Type** and **Insert New Records** as the **Import Type**, and save. Upload your file, press **Next**, check the rows that it shows, and start the import.

<picture>
  <source srcset="../../campit/public/manual/camp/households-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/households-light.webp" alt="The list of households, with each family's primary contact and number of people">
</picture>

## Import the people

One row is one person. Do the same, and choose **Person** as the **Document Type**.

| Column | What to write |
| --- | --- |
| First Name | Needed. |
| Gender | Female, Male or Unverified, or nothing. |
| Birth Date | Year, month and day, such as 2016-04-09. |
| Grade | Kindergarten, or a number from 1 to 12. CampIT moves it up each school year. |
| Household Name | The name in your households file, written the same way. |
| Household Role | Adult for a parent or guardian, Child, or Other Adult for someone who lives there and has no say over the children. Always write Adult for a parent: an empty cell gives them no say. |
| Second Household Name | For a child who lives in two households: the other one. |

When everyone is in CampIT, delete both imports in the list **Data Import**. That deletes the uploaded files too, which hold the details of your families.

The first adult of a household becomes its primary contact, and each adult becomes a guardian. You can change both on the household's page.

## When a row does not come in

The import says why next to the row. The other rows come in, so correct only the rows that failed, and import a file with those rows.

| What it says | What to do |
| --- | --- |
| Is in CampIT already | A person with the same full name and the same email or birth date exists. Take the row out. |
| There is no household called | Import the households first, or correct the spelling. |
| Is not a grade | Write Kindergarten or a number from 1 to 12. For someone who has finished school, add a **Graduation Year** column. |

:::caution[Import a new file only once]
A person with no email and no birth date cannot be told from another with the same name, so a second import adds them again.
:::

## Change many people at once

Open the list of people and export the ones that you want to change, with their **ID**. Change the file, and import it with **Update Existing Records** as the **Import Type**. Keep the ID column.
