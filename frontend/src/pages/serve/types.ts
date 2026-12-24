// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import type { Question } from "@/forms/rule";

export type Stage = "Applied" | "Interview" | "Offered" | "Hired" | "Not Hired";

/** The application of this season. */
export interface Application {
	name: string;
	stage: Stage;
	/** What the stage means for the applicant. */
	text: string;
	sent_on: string;
	can_withdraw: boolean;
	referees: { name: string; is_answered: boolean }[];
}

interface Contact {
	phone: string | null;
	email: string | null;
}

/** What campit.staff_applications.get_staff_page() sends. */
export interface StaffPage {
	application: Application | null;
	can_apply: boolean;
	contact: Contact;
}

/** What campit.staff_applications.get_application_form() sends. */
export interface ApplicationForm {
	/** Null while the camp takes no applications. */
	form: { name: string; title: string; description: string | null; questions: Question[] } | null;
	references_needed: number;
	person: string;
	needs_birth_date: boolean;
	can_apply: boolean;
	why_not: string | null;
	contact: Contact;
}
