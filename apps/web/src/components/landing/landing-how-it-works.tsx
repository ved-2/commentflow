"use client";

const steps = [
  {
    number: "1",
    step: "Step 01",
    title: "Connect Your Channel",
    description:
      "Authorize securely with Google OAuth 2.0 to bring your YouTube videos, comments, and reply threads into one studio.",
  },
  {
    number: "2",
    step: "Step 02",
    title: "Index Transcripts & PDFs",
    description:
      "Video captions fetch automatically. Attach PDF, TXT, or MD files to any video so answers cover every detail.",
  },
  {
    number: "3",
    step: "Step 03",
    title: "Auto-Reply or Approve",
    description:
      "High-confidence answers post automatically with Redis caching. Uncertain or sensitive comments wait for your review.",
  },
];

export function LandingHowItWorks() {
  return (
    <section
      id="how-it-works"
      className="w-full border-t border-zinc-200 bg-zinc-50/60 px-4 py-24 transition-colors duration-150 dark:border-zinc-900 dark:bg-gradient-to-b dark:from-[#0c0c0e] dark:via-[#101014] dark:to-[#0c0c0e] sm:px-6 lg:px-8"
    >
      <div className="mx-auto mb-14 max-w-2xl text-center">
        <h2 className="text-3xl font-extrabold tracking-tight text-zinc-950 dark:text-white sm:text-4xl">
          How It Works
        </h2>
        <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-400 sm:text-base">
          From new viewer comment to grounded YouTube reply in three simple
          steps
        </p>
      </div>

      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 sm:grid-cols-3 lg:gap-8">
        {steps.map((s) => (
          <div
            key={s.number}
            className="group relative flex min-h-[240px] flex-col justify-between overflow-hidden rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm backdrop-blur-sm transition-all hover:border-zinc-300 dark:border-zinc-800/80 dark:bg-zinc-900/60 dark:shadow-lg dark:hover:border-zinc-700 sm:min-h-[270px] sm:p-8"
          >
            <span className="text-xs font-bold uppercase tracking-wider text-zinc-400 dark:text-zinc-500">
              {s.step}
            </span>

            <div className="relative z-10 mt-4">
              <h3 className="text-xl font-bold text-zinc-950 dark:text-white sm:text-2xl">
                {s.title}
              </h3>
              <p className="mt-2.5 text-xs leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-sm">
                {s.description}
              </p>
            </div>

            <svg
              className="pointer-events-none absolute -bottom-4 -right-1 h-36 w-32 select-none"
              viewBox="0 0 100 120"
              fill="none"
              aria-hidden="true"
            >
              <text
                x="88"
                y="112"
                textAnchor="end"
                fontSize="115"
                fontWeight="900"
                fontFamily="system-ui, sans-serif"
                fill="currentColor"
                className="text-zinc-950/[0.08] transition-colors dark:text-white/[0.22]"
              >
                {s.number}
              </text>
            </svg>
          </div>
        ))}
      </div>
    </section>
  );
}
