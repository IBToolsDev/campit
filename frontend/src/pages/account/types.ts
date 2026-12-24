// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** One charge, payment or refund. What the family owes is above 0. */
export interface Entry {
	date: string;
	kind: "Charge" | "Discount" | "Aid" | "Sponsor" | "Adjustment" | "Fee" | "Payment" | "Refund";
	description: string;
	amount: number;
	registration: string | null;
	/** Of the registration: "Anna Smith, Junior Week". */
	title: string | null;
}

export interface Payment {
	payment: string;
	date: string;
	method: string;
	/** Such as the number of a check. */
	reference: string | null;
	amount: number;
	refund: number;
}

export type Plan = "Pay in Full" | "Monthly";

/** What campit.account_page.get_account() answers. */
export interface Account {
	balance: number;
	/** What the family paid too much. */
	credit: number;
	/** What is due next, and until when. */
	pay_now: number;
	due_on: string | null;
	can_pay_online: boolean;
	/** Null while there is nothing to spread over months. */
	payment_plan: Plan | null;
	/** The oldest first. */
	entries: Entry[];
	/** The newest first. */
	payments: Payment[];
	/** The address to which the receipts of this user go. */
	receipts: string | null;
	/** The bank has taken the money of a payment, and the camp has not counted it yet. */
	is_on_its_way: boolean;
}
