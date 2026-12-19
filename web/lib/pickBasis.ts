/** Which line a game's model pick was taken from, in words, for the forecast history on game pages (display only).
 *  The official pick used the market-adjusted line in weeks 3 to 6 of 2026 and the model line (stats only) from week 7
 *  (`locked_pick.basis`). Never describe the model line as the number behind an early pick. No imports, so
 *  `scripts/check_labels.js` can run it outside a browser. */
export function historyBasisNote(basis: "stats_only" | "combined" | null | undefined): string {
  if (basis === "stats_only") {
    return "This game's model pick is taken from the model line (the rule from week 7; in weeks 3 to 6 the pick was "
      + "taken from the market-adjusted line).";
  }
  if (basis === "combined") {
    return "This game's model pick was taken from the market-adjusted line, not the model line (the rule in weeks 3 to "
      + "6; from week 7 the pick is taken from the model line).";
  }
  return "The model pick was taken from the market-adjusted line in weeks 3 to 6 and is taken from the model line from week 7.";
}
