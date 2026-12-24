---
title: Sign-in and two-factor
emoji: 🔐
sidebar_position: 10
---
Two-factor sign-in asks for a code after the password, so a stolen password is not enough to open the facts about your campers. The staff who use the office pages (director, office, treasurer, nurse and safeguarding lead) should use it. A person with the System Manager role does these steps.

:::note
Two-factor is one setting for the whole site. It affects every app on the site, such as a church app that shares it.
:::

## Turn it on in this order

1. Set up an outgoing **Email Account**, as in [Getting started](getting-started.md), and check that an email reaches you (**Forgot Password?** on the sign-in page sends one to your own user). Without email, nobody can finish their first two-factor sign-in.
2. Open **System Settings**, go to the **Login** tab, tick **Enable Two Factor Auth**, and save. Keep **OTP App** as the method, so that people use an authenticator app on their phone.
3. On the same tab, untick **Login with email link** and save. That link signs a person in without a code.
4. Open **Role**, open **All**, untick **Two Factor Authentication**, and save. Frappe ticks it when you turn two-factor on, and then every family would need a code too.
5. Open **Role**, open **System Manager**, tick **Two Factor Authentication**, and save. The camp's office roles have it ticked already.

:::caution
Stay signed in while you test. Sign in as yourself in another browser and finish the code steps before you close your first window.
:::

## The first sign-in with an authenticator app

After the password, Campit sends the person an email with a link to a square code (a QR code). They scan it with an authenticator app on their phone, and then type the six digits that the app shows. Later sign-ins ask only for the digits.

## Families and two-factor

<picture>
  <source srcset="../../campit/public/manual/camp/sign-in-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/sign-in-light.webp" alt="The camp's sign-in page on a phone">
</picture>

Families sign in with their email address and a password. They need no code while the role **All** is unticked and they have no role that has two-factor ticked. A parent who forgot a password uses **Forgot password** on the camp's sign-in page. [Family accounts](family-accounts.md) says how they get an account.

:::note
An app that uses an API key or a sign-in token never asks for a code. See [Security and AI apps](security-and-ai-apps.md).
:::
