<!--
  AgendaPanel.svelte: the selected day (today, until you click another day in the
  calendar): its events and the tasks due, and a form to add an event that day.
-->
<script lang="ts">
  import Panel from "../segments/Panel.svelte";
  import { dayHeading } from "./dates";
  import { agendaFor } from "./planner";
  import type { PlannerState } from "./state.svelte";

  interface Props {
    planner: PlannerState;
    origin: { x: number; y: number } | null;
    delay?: number;
  }
  let { planner, origin, delay = 0 }: Props = $props();

  let title = $state("");
  let time = $state("");

  const day = $derived(agendaFor(planner.selected, planner.tasks, planner.events));

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (!title.trim()) return;
    if (await planner.addEvent(title.trim(), time || undefined)) {
      title = "";
      time = "";
    }
  }
</script>

<Panel title={dayHeading(planner.selected, planner.today)} {origin} {delay} area="agenda">
  {#if day.events.length === 0 && day.tasks.length === 0}
    <p class="pl-muted">Nothing planned. Add an event below.</p>
  {/if}

  <ul class="pl-list">
    {#each day.events as event (event.id)}
      <li class="pl-row">
        <span class="when">{event.time ?? "all day"}</span>
        <span class="what">
          {event.title}
          {#if event.googleId}<span class="g" title="In Google Calendar" aria-label="in Google Calendar">G</span>{/if}
        </span>
        <button class="pl-icon" aria-label={`Delete "${event.title}"`} onclick={() => planner.deleteEvent(event)}>×</button>
      </li>
    {/each}
    {#each day.tasks as task (task.id)}
      <li class="pl-row">
        <input
          class="pl-check"
          type="checkbox"
          checked={false}
          aria-label={`Mark "${task.title}" done`}
          onchange={() => planner.toggleTask(task)}
        />
        <span class="what">{task.title} <span class="pl-muted">· due</span></span>
      </li>
    {/each}
  </ul>

  <form class="pl-form add" onsubmit={add}>
    <label class="sr-only" for="new-event">New event</label>
    <input id="new-event" class="pl-input" bind:value={title} placeholder="add an event…" maxlength="200" autocomplete="off" />
    <label class="sr-only" for="new-event-time">Time (optional)</label>
    <input id="new-event-time" class="pl-input narrow" type="time" bind:value={time} />
  </form>
</Panel>

<style>
  .when {
    flex: 0 0 4.5em;
    color: rgb(var(--kaizen-glow));
  }

  .what {
    flex: 1;
    overflow-wrap: anywhere;
  }

  .add {
    margin: 10px 0 0;
  }

  /* A small badge on events that are also in Google Calendar. */
  .g {
    margin-left: 6px;
    padding: 0 4px;
    border: 1px solid rgba(var(--kaizen-edge), 0.35);
    font-size: 10px;
    color: rgba(var(--kaizen-edge), 0.8);
    vertical-align: 1px;
  }
</style>
