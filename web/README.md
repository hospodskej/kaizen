# web: Svelte + TypeScript

Everything you see in the browser. Talks only to the Go backend, under `/api/v1`.

```bash
npm install         # once
npm run dev         # http://localhost:5173, live reload; /api is proxied to the backend
npm run check       # type-check (fails on warnings)
npm test            # unit tests (Vitest)
npm run build       # production files in dist/ (served by the backend)
npm run gen:api     # regenerate src/lib/api/schema.d.ts from ../api/http/backend.yaml
```

## Layout

```
src/
  main.ts                 entry point: mounts App into index.html
  App.svelte              the page
  theme.css               every colour, as CSS variables: change the look here
  app.css                 global styles
  lib/
    api/                  the only code that talks to the backend
      client.ts           typed fetch functions
      schema.d.ts         GENERATED from the contract: don't edit by hand
    network/              the floating neural network
      network.ts          graph + 3D projection (pure logic)
      activity.ts         signals and cascades (pure logic)
      camera.ts           which way the network is turned; turning a node to the front
      renderer.ts         canvas drawing
      palette.ts          reads the theme's colours for the canvas (pure logic)
      random.ts           seeded random numbers
      NeuralNetwork.svelte  wires canvas, loop and browser events
    segments/             what the command line can open (e.g. `plans`)
      segments.ts         the list of segments: id, label, which node is theirs
      pop.ts              panels popping out of the node (a Svelte transition)
      Panel.svelte        the frame every panel shares
    planner/              the planner segment
      dates.ts            calendar arithmetic on YYYY-MM-DD strings (pure logic)
      planner.ts          ordering tasks, a day's agenda, busy days (pure logic)
      state.svelte.ts     the shared live state and actions (runes, backend passed in)
      Planner.svelte      lays out the three panels below
      TasksPanel.svelte, CalendarPanel.svelte, AgendaPanel.svelte
    command/              the command line under the network
      commands.ts         what each command does (pure logic, backend passed in)
      history.ts          Up/Down command history (pure logic)
      expiry.ts           output lines disappear after 30 s (pure logic)
      CommandLine.svelte  the prompt, its output and the keyboard
```

To add a command, add an entry to `COMMANDS` in `commands.ts` (and a test): `help` lists
it automatically.

New features get their own folder under `src/lib/`. Keep logic in `.ts` modules with
tests; keep `.svelte` components about wiring and display.
