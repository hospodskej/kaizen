// history.ts: remembers past commands, so Up and Down can bring them back like in a
// terminal.
//
// Browsing works like a shell: Up walks back through older commands, Down walks forward,
// and stepping past the newest one gives back whatever you had typed before you started
// browsing (the "draft"), so nothing you typed is lost.

export class CommandHistory {
  // `private`: only code inside this class can use these fields.
  private readonly entries: string[] = [];
  /** Where we are while browsing: entries.length means "not browsing". */
  private cursor = 0;
  private draft = "";

  /** `limit` = how many commands to keep; the oldest are dropped first. */
  constructor(private readonly limit = 100) {}

  /** Remember a submitted command. Blank lines and immediate repeats are skipped. */
  add(command: string): void {
    const trimmed = command.trim();
    // .at(-1) is the last item of an array (undefined when it's empty).
    if (trimmed !== "" && this.entries.at(-1) !== trimmed) {
      this.entries.push(trimmed);
      if (this.entries.length > this.limit) this.entries.shift(); // drop the oldest
    }
    this.cursor = this.entries.length;
    this.draft = "";
  }

  /**
   * Step back to an older command (the Up key). `current` is what's in the input now; it's
   * saved as the draft when browsing starts. Returns the text to show.
   */
  previous(current: string): string {
    if (this.cursor === this.entries.length) this.draft = current;
    if (this.cursor > 0) this.cursor--;
    return this.entries[this.cursor] ?? current;
  }

  /** Step forward to a newer command (the Down key); past the newest, the draft returns. */
  next(): string {
    if (this.cursor < this.entries.length) this.cursor++;
    return this.cursor === this.entries.length ? this.draft : (this.entries[this.cursor] ?? "");
  }
}
