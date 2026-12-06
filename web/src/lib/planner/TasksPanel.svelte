<!--
  TasksPanel.svelte: the to-do list. Add a task (with an optional due date), tick it off,
  delete it. Done tasks fold away under a toggle.
-->
<script lang="ts">
  import Panel from "../segments/Panel.svelte";
  import { describeDue } from "./dates";
  import { arrangeTasks } from "./planner";
  import type { PlannerState } from "./state.svelte";

  interface Props {
    planner: PlannerState;
    origin: { x: number; y: number } | null;
    delay?: number;
  }
  let { planner, origin, delay = 0 }: Props = $props();

  let title = $state("");
  let due = $state("");
  let showDone = $state(false);

  // $derived recomputes a value whenever what it reads changes: here, whenever the
  // planner's tasks change, the lists are re-arranged.
  const arranged = $derived(arrangeTasks(planner.tasks));

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault(); // don't reload the page
    if (!title.trim()) return;
    // Clear the form only if saving worked, so a failed save doesn't lose the text.
    if (await planner.addTask(title.trim(), due || undefined)) {
      title = "";
      due = "";
    }
  }
</script>

<Panel title="Tasks" {origin} {delay} area="tasks">
  {#snippet controls()}
    <span class="pl-muted">{arranged.open.length} open</span>
  {/snippet}

  <form class="pl-form" onsubmit={add}>
    <label class="sr-only" for="new-task">New task</label>
    <input id="new-task" class="pl-input" bind:value={title} placeholder="add a task…" maxlength="200" autocomplete="off" />
    <label class="sr-only" for="new-task-due">Due date (optional)</label>
    <input id="new-task-due" class="pl-input narrow" type="date" bind:value={due} />
  </form>

  {#if planner.error}<p class="pl-error" role="alert">{planner.error}</p>{/if}

  {#if planner.loaded && arranged.open.length === 0}
    <p class="pl-muted">Nothing to do. Add a task above, or type <em>todo …</em> below.</p>
  {/if}

  <ul class="pl-list">
    {#each arranged.open as task (task.id)}
      {@const dueInfo = task.due ? describeDue(task.due, planner.today) : null}
      <li class="pl-row">
        <input
          class="pl-check"
          type="checkbox"
          checked={false}
          aria-label={`Mark "${task.title}" done`}
          onchange={() => planner.toggleTask(task)}
        />
        <span class="title">
          {task.title}
          {#if dueInfo}<small class:overdue={dueInfo.overdue}>{dueInfo.text}</small>{/if}
        </span>
        <button class="pl-icon" aria-label={`Delete "${task.title}"`} onclick={() => planner.deleteTask(task)}>×</button>
      </li>
    {/each}
  </ul>

  {#if arranged.done.length > 0}
    <!-- aria-expanded tells screen readers whether the list below is open. -->
    <button class="pl-button toggle" aria-expanded={showDone} onclick={() => (showDone = !showDone)}>
      {showDone ? "▾" : "▸"} {arranged.done.length} done
    </button>
    {#if showDone}
      <ul class="pl-list">
        {#each arranged.done as task (task.id)}
          <li class="pl-row done">
            <input
              class="pl-check"
              type="checkbox"
              checked={true}
              aria-label={`Mark "${task.title}" not done`}
              onchange={() => planner.toggleTask(task)}
            />
            <span class="title">{task.title}</span>
            <button class="pl-icon" aria-label={`Delete "${task.title}"`} onclick={() => planner.deleteTask(task)}>×</button>
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</Panel>

<style>
  .title {
    flex: 1;
    overflow-wrap: anywhere;
  }

  small {
    display: block;
    font-size: 12px;
    color: rgba(var(--kaizen-edge), 0.75);
  }

  small.overdue {
    color: rgb(var(--kaizen-error));
  }

  .done .title {
    text-decoration: line-through;
    color: rgba(var(--kaizen-node), 0.4);
  }

  .toggle {
    margin-top: 10px;
    border: 0;
    padding: 0;
    color: rgba(var(--kaizen-node), 0.5);
  }

  em {
    color: rgba(var(--kaizen-node), 0.75);
  }
</style>
