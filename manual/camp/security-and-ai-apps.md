---
title: Security and AI apps
emoji: 🛡️
sidebar_position: 11
---
Campit holds facts about children. An AI app or another program that a person connects to your site acts with that person's own permissions: it can read what they can read, and change what they can change. Campit adds no extra guard against it, so look after who may connect.

:::danger[Health data]
An AI app that a nurse, or anyone else with the Camp Health role, connects can see children's health data. Treat it like handing the health forms to the company that runs the app.
:::

## Turn off AI access unless the camp needs it

Frappe lets AI apps connect by default. A person with the System Manager role can open **System Settings**, go to the **AI Agents** tab, untick **Enable MCP** and save. MCP is how an AI app reads your site. Only people who use the office pages can connect through it.

## Turn off automatic app registration

Open **OAuth Settings** and untick **Enable Dynamic Client Registration**, unless an app must add itself to your site. Then an app can connect only after a person with the System Manager role adds it.

## Give API keys only to people who need them

An API key lets a program act as one user without their password, and without two-factor. Only a System Manager can make one: open the **User**, go to the **Settings** tab, and use **Generate Keys** under **API Access**. Give a key only to a person who needs one. To end it, make new keys for the same user, which stops the old ones, or disable the user.

## Where to check

The **Security** card on **Camp Setup** shows the state of each of these settings, and of the email account and two-factor. It changes nothing for you. Each setting affects every app on the site.

<picture>
  <source srcset="../../campit/public/manual/camp/security-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../campit/public/manual/camp/security-light.webp" alt="The Security card on Camp Setup, one line for each setting">
</picture>

## If something looks wrong

Change the person's password, make new API keys or disable their user, and tell your camp director. A person with the System Manager role can also end an AI app's sign-in: open the **OAuth Bearer Token** list and delete that person's tokens.
