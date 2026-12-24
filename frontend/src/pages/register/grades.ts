// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

import { __ } from "@/translate";

const FINAL_GRADE = 12;
const NOT_IN_SCHOOL = "0";

/** Each grade as the year in which a child who is in it now finishes school (campit/cmp_camp/derived.py). */
export function getGrades(schoolYearEnd: number) {
	const grades = Array.from({ length: FINAL_GRADE + 1 }, (_, grade) => ({
		label: grade ? __(`Grade ${grade}`) : __("Kindergarten"),
		value: String(schoolYearEnd + FINAL_GRADE - grade),
	}));
	return [{ label: __("Not in school yet"), value: NOT_IN_SCHOOL }, ...grades];
}

/** What most children of this age are in: kindergarten for one who turned five by the September before. */
export function guessGraduationYear(birthDate: string, schoolYearEnd: number): string {
	const [year, month] = birthDate.split("-").map(Number);
	const grade = schoolYearEnd - 1 - year - (month > 8 ? 1 : 0) - 5;
	if (grade < 0) return NOT_IN_SCHOOL;
	return String(schoolYearEnd + FINAL_GRADE - Math.min(grade, FINAL_GRADE));
}
