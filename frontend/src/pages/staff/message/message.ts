// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router";

import { __ } from "@/translate";

export interface Adult {
  name: string;
  /** Missing without a number, and when somebody has the same one who must not hear about the camper. */
  phone: string | null;
  reasons: string[];
  is_reached: boolean;
}

/** A family that did not get an urgent message both ways. */
export interface FamilyToCall {
  reached_by: "nobody" | "not_everyone" | "email" | "text";
  campers: { name: string; cabin: string | null }[];
  adults: Adult[];
}

/** How many families an urgent message reaches, as campit/urgent.py counts them. */
export interface Reach {
  families: number;
  email: number;
  text: number;
  nobody: number;
  to_call: FamilyToCall[];
}

/** Before the send: why no email or no text can go out, and the words to begin with. */
export interface FirstReach extends Reach {
  problems: string[];
  subject: string;
  message: string;
}

export interface Result extends Reach {
  subject: string | null;
  message: string;
  sent_at: string;
  sent_by: string;
  is_on_its_way: boolean;
  gone: number;
  all: number;
  can_send_again: boolean;
}

export interface SentMessage {
  message: string;
  subject: string | null;
  sent_at: string;
  sent_by: string;
}

/** The pages of the tab. */
export const WAYS = [
  {
    to: "/staff/message/urgent",
    icon: "lucide-siren",
    title: __("Urgent Message"),
    about: __(
      "By email and text at once, to the families of everyone at camp."
    ),
    isRed: true,
  },
  {
    to: "/staff/message/staff",
    icon: "lucide-users",
    title: __("Message the Staff"),
    about: __("By email or text, to everyone who serves in a camp week."),
    isRed: false,
  },
];

/** Where the result of an urgent message stands. */
export const getResultRoute = (message: string) => ({
  path: "/staff/message/urgent",
  query: { sent: message },
});

/** "80 by email, 41 by text, 3 by nothing". Many families get both. */
export const describeWays = ({ email, text, nobody }: Reach): string =>
  __("{0} by email, {1} by text, {2} by nothing", [email, text, nobody]);

export const countFamilies = (count: number): string =>
  count === 1 ? __("1 family") : __("{0} families", [count]);

/** Ask before the page goes with words that nobody sent, because no phone keeps them. */
export function useUnsent(hasWords: () => boolean): void {
  const ask = () =>
    !hasWords() ||
    window.confirm(
      __("Leave this page? Your message is not sent yet, and it is not kept.")
    );
  onBeforeRouteLeave(ask);
  onBeforeRouteUpdate(ask);
}
