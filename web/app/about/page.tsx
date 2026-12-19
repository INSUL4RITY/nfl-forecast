import ReviewerSummary from "@/components/ReviewerSummary";

export const metadata = { title: "About" };

export default function About() {
  return (
    <>
      <div className="page-head"><div>
        <div className="small muted" style={{ fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" }}>Project case study</div>
        <h1>About Insularity NFL Forecast</h1>
        <div className="meta-line">Built and run by <b>Craig Fernandes</b></div>
      </div></div>
      {/* temporary summary for reviewers (user 2026-12-12); remove when the user says so */}
      <ReviewerSummary />
      <div className="panel" style={{ maxWidth: 820 }}>
        <p>Insularity NFL Forecast is a sports-analytics portfolio project: a reproducible pipeline that forecasts every NFL game (public forecasts since week 3 of the 2026 season) and publishes its
          forecasts before kickoff, then scores them honestly. The aim is prediction quality and transparency. The site shows projected outcomes,
          uncertainty and how each forecast compares with the market line, all graded openly; it is for analysis and education and gives no
          advice.</p>
        <h2>Design decisions</h2>
        <ul>
          <li><b>Benchmarks first.</b> Market-only, football-only and naive models were built and evaluated before any combined model, on identical games and cutoffs.</li>
          <li><b>Honest validation.</b> Walk-forward folds, a tuning period, a development period and a locked test season evaluated once. The headline
            finding is that the market line is very hard to beat; that result is reported rather than hidden.</li>
          <li><b>As-of data.</b> Every feature is built from what was available before the cutoff, and raw data snapshots are append-only.</li>
          <li><b>Frozen releases.</b> Forecasts are immutable JSON files with model, data and code versions; the website only renders them.</li>
        </ul>
        <h2>Stack</h2>
        <p>Python (nflreadpy, Polars, scikit-learn, NumPy) for data, features, models and evaluation; versioned JSON as the interface; Next.js and
          TypeScript for this static site.</p>
      </div>
    </>
  );
}
