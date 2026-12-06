<!--
  CalendarPanel.svelte: a month at a glance. Today is outlined, days with events or tasks
  due get a dot, and clicking a day shows it in the agenda panel.
-->
<script lang="ts">
  import Panel from "../segments/Panel.svelte";
  import { monthGrid, monthLabel } from "./dates";
  import { busyDays } from "./planner";
  import type { PlannerState } from "./state.svelte";

  interface Props {
    planner: PlannerState;
    origin: { x: number; y: number } | null;
    delay?: number;
  }
  let { planner, origin, delay = 0 }: Props = $props();

  const WEEKDAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];

  const grid = $derived(monthGrid(planner.month.year, planner.month.month0));
  const busy = $derived(busyDays(planner.tasks, planner.events));
  // The month as "YYYY-MM", to tell this month's days from the neighbours' greyed ones.
  const monthPrefix = $derived(`${planner.month.year}-${String(planner.month.month0 + 1).padStart(2, "0")}`);
</script>

<Panel title={monthLabel(planner.month.year, planner.month.month0)} {origin} {delay} area="calendar">
  {#snippet controls()}
    <button class="pl-button" aria-label="Previous month" onclick={() => planner.shiftMonth(-1)}>‹</button>
    <button class="pl-button" onclick={() => planner.select(planner.today)}>today</button>
    <button class="pl-button" aria-label="Next month" onclick={() => planner.shiftMonth(1)}>›</button>
  {/snippet}

  <!-- role="grid" and friends tell screen readers this is a table of days. -->
  <div class="month" role="grid" aria-label="Calendar">
    <div class="week" role="row">
      {#each WEEKDAYS as name (name)}<span class="weekday" role="columnheader">{name}</span>{/each}
    </div>
    {#each grid as week (week[0])}
      <div class="week" role="row">
        {#each week as day (day)}
          <button
            role="gridcell"
            class="day"
            class:other={!day.startsWith(monthPrefix)}
            class:today={day === planner.today}
            class:selected={day === planner.selected}
            aria-selected={day === planner.selected}
            aria-label={day + (busy.has(day) ? ", has plans" : "")}
            onclick={() => planner.select(day)}
          >
            {Number(day.slice(8))}
            {#if busy.has(day)}<span class="dot" aria-hidden="true"></span>{/if}
          </button>
        {/each}
      </div>
    {/each}
  </div>
</Panel>

<style>
  .month {
    display: grid;
    gap: 2px;
  }

  /* Each week is a row of 7 equal columns: 1fr = one share of the free width. */
  .week {
    display: grid;
    grid-template-columns: repeat(7, 1fr);
    gap: 2px;
  }

  .weekday {
    text-align: center;
    font-size: 11px;
    color: rgba(var(--kaizen-node), 0.4);
  }

  .day {
    position: relative;
    height: 30px;
    border: 1px solid transparent;
    background: transparent;
    color: rgba(var(--kaizen-node), 0.85);
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }

  .day:hover,
  .day:focus-visible {
    border-color: rgba(var(--kaizen-edge), 0.4);
    outline: none;
  }

  .other {
    color: rgba(var(--kaizen-node), 0.25);
  }

  .today {
    border-color: rgba(var(--kaizen-glow), 0.8);
  }

  .selected {
    background: rgba(var(--kaizen-glow), 0.22);
    color: rgb(var(--kaizen-hot));
  }

  .dot {
    position: absolute;
    bottom: 3px;
    left: 50%;
    width: 4px;
    height: 4px;
    margin-left: -2px;
    border-radius: 50%;
    background: rgb(var(--kaizen-glow));
    box-shadow: 0 0 6px rgba(var(--kaizen-glow), 0.9);
  }
</style>
