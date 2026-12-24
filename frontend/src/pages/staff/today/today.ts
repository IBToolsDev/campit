// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { __ } from "@/translate";

import { joinNames } from "../gate/gate";

/** Somebody in a list. The staff on duty without their checks have no cabin and no time. */
export interface Person {
  name: string;
  position: string | null;
  cabin?: string | null;
  session_title: string | null;
  is_staff?: boolean;
  at?: string | null;
}

/** An open incident. Its words stay in the report. */
export interface Incident {
  incident: string;
  incident_type: string;
  is_urgent: boolean;
  people: { name: string; cabin: string | null }[];
  reporter: string;
  at: string;
}

/** A family at camp that owes money. */
export interface Family {
  name: string;
  household: string;
  balance: number;
}

export type Row = Person | Incident | Family;

export type NumberKey =
  | "campers"
  | "staff"
  | "health_center"
  | "missed_doses"
  | "to_come"
  | "came"
  | "to_leave"
  | "left"
  | "incidents"
  | "forms_missing"
  | "balances";

/** A number of the day with the list behind it, which only the nurse has for the missed doses. */
export interface CampNumber {
  key: NumberKey;
  count: number;
  rows: Row[] | null;
}

export type Red =
  | { kind: "incident"; rows: Incident[] }
  | {
      kind: "still_here" | "not_released" | "checks" | "staff_still_here";
      rows: Person[];
    };

/** What campit/today.py answers. */
export interface Today {
  at: string;
  red: Red[];
  numbers: CampNumber[];
}

export const LABELS: Record<NumberKey, string> = {
  campers: __("Campers at camp"),
  staff: __("Staff at camp"),
  health_center: __("In the health center"),
  missed_doses: __("Missed doses"),
  to_come: __("Still to come"),
  came: __("Came today"),
  to_leave: __("Still to leave"),
  left: __("Left today"),
  incidents: __("Open incidents"),
  forms_missing: __("Forms missing"),
  balances: __("Balances due"),
};

export const GROUPS: { title: string; keys: NumberKey[] }[] = [
  {
    title: __("At camp now"),
    keys: ["campers", "staff", "health_center", "missed_doses"],
  },
  { title: __("Today"), keys: ["to_come", "came", "to_leave", "left"] },
  {
    title: __("To look after"),
    keys: ["incidents", "forms_missing", "balances"],
  },
];

/** So many names stand on a line, and then a number. */
const SHOWN = 3;

/** "Ben Reed, Mia Cole, Ada Bell, and 4 more" */
export function joinSome(people: { name: string }[]): string {
  const names = people.slice(0, SHOWN).map((person) => person.name);
  const rest = people.length - names.length;
  return joinNames(rest ? [...names, __("{0} more", [rest])] : names);
}

/** The report in the office. A browser that comes back from there finds Today again. */
export const getIncidentAddress = ({ incident }: Incident): string =>
  `/desk/cmp-incident/${incident}`;
