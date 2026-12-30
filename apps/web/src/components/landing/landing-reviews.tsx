"use client";

const testimonials = [
  {
    text: "I used to spend an hour after every upload answering the exact same stack and setup questions. Now CommentFlow answers them straight from my transcript and PDF notes.",
    name: "Rohan Mehta",
    role: "Tech Tutorial Creator · 140K subs",
  },
  {
    text: "Being able to attach a PDF to each video is a game changer. Even questions I skipped while recording get answered accurately without hallucinating.",
    name: "Priya Nair",
    role: "Coding Educator · 68K subs",
  },
  {
    text: "Business inquiries and negative feedback automatically pause for my approval. High-confidence FAQs go live right away. Exact balance I wanted.",
    name: "Daniel Brooks",
    role: "SaaS Founder & YouTuber",
  },
  {
    text: "The prompt-injection and spam guardrails actually work. Promotional links and weird bot comments never get replied to.",
    name: "Karan Verma",
    role: "AI Engineering Channel",
  },
  {
    text: "Redis semantic caching cut our Gemini calls dramatically on a viral video where 50+ people asked the same question worded slightly differently.",
    name: "Sofia Alvarez",
    role: "DevRel Lead & Creator",
  },
  {
    text: "I love that I can toggle auto-reply, tweak the confidence threshold, and switch reply tone right in Settings without touching any config files.",
    name: "Aditya Rao",
    role: "Full-Stack Developer · 45K subs",
  },
  {
    text: "Seeing full YouTube reply threads and drafting @mention replies to nested viewer questions right inside the same screen saves so much tab switching.",
    name: "Hannah Lee",
    role: "Product Design Creator",
  },
  {
    text: "Simple appreciation comments like 'great video' finally get warm, human-sounding replies instead of getting rejected by strict RAG rules.",
    name: "Marcus Grant",
    role: "Hardware & Reviews Channel",
  },
  {
    text: "Clean, fast, and feels like a real extension of YouTube Studio instead of another bloated social media suite.",
    name: "Neha Kulkarni",
    role: "Data Science Educator",
  },
];

const col1 = testimonials.slice(0, 3);
const col2 = testimonials.slice(3, 6);
const col3 = testimonials.slice(6, 9);

function ReviewColumn({
  items,
  className = "",
  duration = 22,
}: {
  items: typeof testimonials;
  className?: string;
  duration?: number;
}) {
  const duplicated = [...items, ...items];

  return (
    <div className={`relative overflow-hidden ${className}`}>
      <ul
        style={{ animationDuration: `${duration}s` }}
        className="cf-marquee-y m-0 flex list-none flex-col gap-5 p-0 pb-5"
      >
        {duplicated.map(({ text, name, role }, i) => (
          <li
            key={`${name}-${i}`}
            className="group w-full max-w-xs cursor-default select-none rounded-2xl border border-zinc-200 bg-white p-6 shadow-md backdrop-blur-md transition-all duration-300 hover:-translate-y-1 hover:border-zinc-300 hover:bg-zinc-50/50 dark:border-zinc-800/80 dark:bg-zinc-900/70 dark:shadow-xl dark:hover:border-zinc-700 dark:hover:bg-zinc-900/90 sm:max-w-sm sm:rounded-3xl sm:p-7"
          >
            <blockquote>
              <p className="text-xs font-normal leading-relaxed text-zinc-700 dark:text-zinc-300 sm:text-sm">
                &ldquo;{text}&rdquo;
              </p>
              <footer className="mt-5 flex items-center gap-3 border-t border-zinc-100 pt-4 dark:border-zinc-800/80">
                <div
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-zinc-200 bg-zinc-100 text-sm font-bold text-zinc-900 ring-2 ring-zinc-200 transition-all dark:border-zinc-700/60 dark:bg-zinc-800 dark:text-zinc-200 dark:ring-zinc-800"
                  aria-hidden="true"
                >
                  {name.charAt(0)}
                </div>
                <div className="flex flex-col">
                  <cite className="text-sm font-semibold not-italic leading-snug tracking-tight text-zinc-950 dark:text-white">
                    {name}
                  </cite>
                  <span className="mt-0.5 text-[11px] font-medium leading-snug text-zinc-500 dark:text-zinc-400">
                    {role}
                  </span>
                </div>
              </footer>
            </blockquote>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function LandingReviews() {
  return (
    <section
      id="reviews"
      className="relative overflow-hidden border-t border-zinc-200 bg-zinc-50/60 px-4 py-24 transition-colors duration-150 dark:border-zinc-900 dark:bg-gradient-to-b dark:from-[#0c0c0e] dark:via-[#111116] dark:to-[#0c0c0e] sm:px-6 lg:px-8"
    >
      <style>{`
        @keyframes cf-marquee-y {
          0% { transform: translateY(0%); }
          100% { transform: translateY(-50%); }
        }
        .cf-marquee-y {
          animation: cf-marquee-y linear infinite;
        }
        .cf-marquee-y:hover {
          animation-play-state: paused;
        }
      `}</style>

      <div className="pointer-events-none absolute left-1/2 top-1/3 h-96 w-96 -translate-x-1/2 rounded-full bg-zinc-200/50 blur-3xl dark:bg-white/[0.03]" />

      <div className="relative z-10 mx-auto max-w-7xl px-4">
        <div className="mx-auto mb-14 flex max-w-xl flex-col items-center text-center">
          <div className="mb-4 rounded-full border border-zinc-200 bg-white/80 px-4 py-1 text-xs font-semibold uppercase tracking-wider text-zinc-700 shadow-xs backdrop-blur-sm dark:border-zinc-800 dark:bg-zinc-900/80 dark:text-zinc-300">
            Creator Stories
          </div>
          <h2 className="text-3xl font-extrabold tracking-tight text-zinc-950 dark:text-white sm:text-4xl md:text-5xl">
            Real Creators. Real Answers. Zero Noise.
          </h2>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-base">
            How YouTube channels use CommentFlow to reply faster while staying
            accurate and in control.
          </p>
        </div>

        <div className="mt-8 flex max-h-[680px] justify-center gap-5 overflow-hidden [mask-image:linear-gradient(to_bottom,transparent,black_12%,black_88%,transparent)] sm:gap-6">
          <ReviewColumn items={col1} duration={20} />
          <ReviewColumn items={col2} className="hidden md:block" duration={26} />
          <ReviewColumn items={col3} className="hidden lg:block" duration={23} />
        </div>
      </div>
    </section>
  );
}
