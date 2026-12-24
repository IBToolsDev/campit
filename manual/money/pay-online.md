---
title: Families pay online
emoji: 💳
sidebar_position: 6
---
With **Online**, a family pays by card while it registers. The money goes from the bank of the family straight to your camp's own account at Stripe or PayPal. Campit never sees the number of a card.

You need a System Manager for the setup, and about half an hour. Try it with a test card first, long before families register.

## Connect Stripe with test keys

1. Make an account for your camp at [stripe.com](https://stripe.com). Switch its dashboard to test mode, which Stripe also calls a sandbox, and find the two API keys. Both have the word **test** in them.
2. In Campit, search for **Stripe Settings** and add one.
3. Type a short **Payment Gateway Name**, such as the name of your camp. Paste the **Publishable Key** and the **Secret Key**. Leave **Redirect URL** empty.
4. Save. Campit asks Stripe whether the keys are right.
5. Open **Camp Settings**. Set **Payments** to **Online** and choose your new gateway in **Card Payments**.

:::caution
Never send the Secret Key by email, and never put it into a note. Whoever has it can move your camp's money.
:::

## Pay with a test card

1. Make a camp week with a price, for example **Test Week**, and publish it.
2. Sign in with a family account and register a child. Choose to pay.
3. On the page for the card, type the number **4242 4242 4242 4242**, any day that is still to come and any three numbers. Stripe makes this card for tests, and no money moves.
4. Campit opens its own page again. The registration is **Confirmed**, and the list **Payments** shows the money.
5. Register again and type **4000 0000 0000 0002**. Stripe refuses this card. The place stays held for an hour, and the family can try again.

Then cancel the test registrations, use **Record Refund** on the test payment, and take the test week off your website.

## Take real payments

Do this before the first family registers, with the rest of the list [Before opening day](../camp/before-opening-day.md).

1. In Stripe, finish the questions about your camp and its bank account, and leave test mode.
2. Open the same **Stripe Settings** and paste the two live keys over the test keys.
3. If there is any other gateway with test keys on your site, give it live keys or delete it.
4. Pay a small amount with your own card, and refund it in Stripe.

:::danger
While a gateway on your site has test keys, anyone can register with a test card and pay nothing. Campit says so when you publish a camp week.
:::

## What happens while a family pays

- Each place is held for **one hour**. When nobody pays, it goes to the waitlist.
- Someone who gets a place later, from the waitlist or after your yes, has **2 days** to pay.
- A family can stop and give the place back at once.
- When the money comes a little too late, the family still gets the place if one is free.
- What the office registers is confirmed at once and shows **Unpaid**.

Campit books a payment only when Stripe or PayPal says that the right amount was charged. Mostly this takes a few seconds, and now and then up to an hour.

## When Camp Finance has to look

Everyone with the Camp Finance role gets a notice, and the payment says it under **Please Look at This**:

| What it says | What to do |
| --- | --- |
| There was no place any more | Refund the money, or find another camp week with the family. |
| A card paid a second time | Refund the second charge in Stripe or PayPal. Campit counts only the first one. |
| A card paid an amount that Campit did not ask for | Find the charge in Stripe or PayPal and refund it. Campit did not count it. |
| More than there was to pay | Refund the rest, or leave it as a credit for the next time. |

You find a charge in Stripe by the name of the payment, such as CPAY-000012. When you give back money that Campit counted, as in the first and the last row, also use [Record Refund](refunds.md) on the payment.

Once a month, compare the payouts of Stripe or PayPal with the payments in Campit.

## Good to know

- **PayPal** works too. A System Manager types the API name, password and signature into **PayPal Settings**. Tick **Use Sandbox** only for tests.
- **Braintree** does not work with Campit.
- Many banks in Europe ask their customers to confirm a payment in the app of the bank. The Stripe page here can't do that, so these cards are refused. Use PayPal, or **Pay at Camp**.
- Cards need a currency with cents, such as dollars or euros. For others, such as yen, use **Pay at Camp**.
- When you go back to **Pay at Camp**, everyone whose place is held is confirmed and shows **Unpaid**. A payment that comes after that still counts.
