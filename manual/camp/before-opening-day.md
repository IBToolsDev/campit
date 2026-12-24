---
title: Before opening day
emoji: ✅
sidebar_position: 9
---
Check these before many families use your site.

| Check | How |
| --- | --- |
| Email works | **Send a Test Email** on **Camp Setup**. |
| Sign-in is safe | The **Security** card on **Camp Setup**. |
| Each worker has their job | [Who can do what](who-can-do-what.md). |
| Sample data is gone | **Delete All Data**, before you add real families. See [Sample data](sample-data.md). |

## When many families sign up at once

<picture>
  <source srcset="../../campit/public/manual/camp/sign-in-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/sign-in-light.webp" alt="The camp's sign-in page on a phone, with the button Create an account">
</picture>

Your site lets only about 60 new users an hour make an account. This counts every new user on the site, not only families. When more try, they read that many families are making an account and to try again in an hour.

If you expect more than that in one hour, for example when you announce camp at a church service, ask the person who looks after your website or server to raise **throttle_user_limit** in the site configuration. For 200 families in one evening, ask for 300.

There is a second limit that cannot be raised: one internet connection, such as the Wi-Fi of a church, can ask for 30 accounts in an hour. At a sign-up evening, ask families to use their own mobile data, or to make their account at home.
