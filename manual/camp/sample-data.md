---
title: Sample data
emoji: 🧪
sidebar_position: 7
---
The sample data is a made-up camp, so that you can try Campit before you type in your own families. It holds twenty households, a few staff members and five sample logins: a camp director, a nurse, a counselor, a gate volunteer and a parent. Most of its children have signed waivers, some miss one, and one must sign again. Four have a health form, and one of these waits for the nurse. Two people are on a pickup list, and one must not collect a child. Two people applied to serve: one is hired, and one waits for an interview and for a second reference. Two counselors serve in the first camp weeks, and one of them is not cleared yet. Three staff members have staff checks, and one of these has ended. Eight children were at camp last season, and four of them are back, so [Season Close and Returning Campers](season-close.md) have something to show. Only a person with the System Manager role can add or delete it.

Two of its camp weeks run now, so that the camp app has something to show on the same day. Adventure Week has nights and began three days ago, and Explorer Day Camp began yesterday. The dates follow the day on which you add the sample camp, and they stay as they are. After a few days, delete the sample camp and add it again.

## Add the sample camp

Tick **Add a sample camp so I can try Campit** in the setup wizard, or open **Camp Setup** later and choose **Add a Sample Camp** on the **Sample Data** card. Campit adds it in the background. Adding it a second time changes nothing.

Every sample email address ends in campit.example.com. Campit never sends email to these addresses.

<picture>
  <source srcset="../../campit/public/manual/camp/sample-data-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/sample-data-light.webp" alt="The Sample Data card on Camp Setup, with the five sample logins and Delete All Data">
</picture>

## Try a role

A sample login has no password, so nobody can sign in with a known one. To see Campit as one of them, open that **User** from the **Sample Data** card, type a **New Password** and save. Then sign in with it in a private window of your browser.

With two-factor sign-in on, the office logins also need a code, which goes to an address that gets no email. Then sign in as **Administrator**, open the **User** and choose **Impersonate**. Only the Administrator has that button.

As the parent, open `/camp` and [sign up a child](family-registration.md) for Day Camp 1. No other family has done so yet.

The four others work in the [camp app for staff](../staff/staff-app.md) at `/camp/staff`. This is what waits for each of them:

| Sample login | What to try |
|---|---|
| Timothy Lystra, counselor | Count the campers of the cabin Eagle. One of the eleven is at the dentist. Open the card of Matthew Capernaum, who made a decision. |
| Nehemiah Susa, gate volunteer | On **Arrive**, look for Ramah: three children who are late, and two of them still miss something. On **Depart**, look for Kadesh and release both children. Then look for Jerusalem, and read the red box: one person must not collect this child. Look for Hope Fellowship to find a group that came by bus. |
| Luke Antioch, nurse | On **Med Pass**, one dose is late and one was missed. One camper is in the health center, and the medicine of Mark Jerusalem still waits on **Arrivals**. |
| Deborah Ephraim, director | **Today** has two red lines: a child of the day camp whom nobody released yesterday, and a staff member whose check has ended. Three campers have no cabin yet, and one incident is new. |

The sample camp has prices and checks too. You see them when you set **Payments** in Camp Settings to **Pay at Camp**: the Goshen family still has something to pay and forms to fill in, and the Kadesh family paid too much. The sample parent is Jochebed Goshen, so she finds both in the camp app. You can go back to **Free** at any time while only the sample families have open accounts.

## Delete all data

:::caution
**Delete All Data** deletes every household and person, the ones that you added too. You cannot undo it. Back up your site first when it holds anything that you want to keep.
:::

1. Open **Camp Setup** and choose **Delete All Data**.
2. Read the list of what you added after the sample data.
3. Type the name of your camp, and confirm.

The history, files and queued emails of those people and households go too, as do the spreadsheets that you imported them from, and so do the sample logins. The next person that you add is number 1 again. Camp Settings, the list of relationships and your other users stay, and the [sample waivers](forms-and-waivers.md#start-with-the-sample-waivers) and the sample questions for staff are as new. Records of other apps on the site stay. Once a family has paid online, Campit deletes nothing.

## Run a public demo

The person who looks after your server can make a site a demo, by setting **campit_demo** to 1 in the site configuration. Use a new site for it, with no records of your own.

Each night, Campit then deletes the sample camp with all that visitors changed, and the files, imports and notes that they added under a sample login. It then resets Camp Settings and adds the camp again. The first time, it does this only on a site with no records of its own. After that first night, the sign-in page offers the sample logins, and the site sends no email.
