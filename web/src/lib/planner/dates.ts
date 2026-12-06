// dates.ts: calendar arithmetic for the planner, on plain "YYYY-MM-DD" strings.
//
// The planner stores dates as calendar days without a time or time zone (a due date is
// "the 24th", wherever you are). Working on those strings avoids the classic bug where
// a Date at midnight UTC shows up as the previous day in a time zone west of London.

/** Today's date as YYYY-MM-DD, in the browser's own time zone. */
export function todayISO(now = new Date()): string {
  return toISO(now.getFullYear(), now.getMonth(), now.getDate());
}

/**
 * Builds a YYYY-MM-DD string. `month0` counts from 0 (January) like JavaScript's Date;
 * out-of-range values roll over (month 12 = January of the next year, day 0 = the last
 * day of the previous month), which keeps the arithmetic below simple.
 */
export function toISO(year: number, month0: number, day: number): string {
  // Date.UTC + getUTC* avoids time-zone surprises; padStart adds leading zeros: 7 → "07".
  const d = new Date(Date.UTC(year, month0, day));
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

/** Splits "2026-12-24" into numbers: year 2026, month0 11 (December), day 24. */
export function parseISO(iso: string): { year: number; month0: number; day: number } {
  const [year = 1970, month = 1, day = 1] = iso.split("-").map(Number);
  return { year, month0: month - 1, day };
}

/** The date `days` after `iso` (negative goes back). */
export function addDays(iso: string, days: number): string {
  const { year, month0, day } = parseISO(iso);
  return toISO(year, month0, day + days);
}

/** Day of the week with Monday = 0 … Sunday = 6 (JavaScript's getDay starts on Sunday). */
function weekdayMondayFirst(iso: string): number {
  const { year, month0, day } = parseISO(iso);
  return (new Date(Date.UTC(year, month0, day)).getUTCDay() + 6) % 7;
}

/**
 * The calendar page for a month: 6 weeks of 7 days, Monday first, including the days of
 * the neighbouring months that fill the first and last weeks. Always 6 rows, so the
 * calendar's height never jumps between months.
 */
export function monthGrid(year: number, month0: number): string[][] {
  const first = toISO(year, month0, 1);
  const start = addDays(first, -weekdayMondayFirst(first));
  // Array.from({ length: n }, fn) builds an array of n items, calling fn for each index.
  return Array.from({ length: 6 }, (_, week) =>
    Array.from({ length: 7 }, (_, weekday) => addDays(start, week * 7 + weekday)),
  );
}

// Intl.DateTimeFormat formats dates in a given language. "en-GB" writes "8 Dec", day first.
const monthYear = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
const dayMonth = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const weekdayDayMonth = new Intl.DateTimeFormat("en-GB", {
  weekday: "short",
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});

function asUTCDate(iso: string): Date {
  const { year, month0, day } = parseISO(iso);
  return new Date(Date.UTC(year, month0, day));
}

/** "December 2026" */
export function monthLabel(year: number, month0: number): string {
  return monthYear.format(new Date(Date.UTC(year, month0, 1)));
}

/** How a due date reads next to a task: "today", "tomorrow", "8 Dec", and whether it's late. */
export function describeDue(due: string, today: string): { text: string; overdue: boolean } {
  // YYYY-MM-DD strings sort like the dates they name, so < and > compare them correctly.
  if (due < today) return { text: `overdue · ${dayMonth.format(asUTCDate(due))}`, overdue: true };
  if (due === today) return { text: "today", overdue: false };
  if (due === addDays(today, 1)) return { text: "tomorrow", overdue: false };
  return { text: dayMonth.format(asUTCDate(due)), overdue: false };
}

/** A heading for a day: "Today · Sun 6 Dec", "Tomorrow · Mon 7 Dec", or "Thu 24 Dec". */
export function dayHeading(iso: string, today: string): string {
  const name = weekdayDayMonth.format(asUTCDate(iso)).replace(",", "");
  if (iso === today) return `Today · ${name}`;
  if (iso === addDays(today, 1)) return `Tomorrow · ${name}`;
  return name;
}

/** How long ago a moment was, the way people say it: "just now", "3 min ago", "2 h ago". */
export function ago(isoDateTime: string, now = new Date()): string {
  const minutes = Math.floor((now.getTime() - new Date(isoDateTime).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} h ago`;
  return `${Math.floor(minutes / (24 * 60))} days ago`;
}
