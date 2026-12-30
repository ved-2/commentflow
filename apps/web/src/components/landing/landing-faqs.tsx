"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";

const faqs = [
  {
    q: "How does CommentFlow avoid making up wrong answers?",
    a: "Factual and technical questions go through hybrid vector + keyword RAG over your video's transcript and any uploaded PDF/TXT/MD documents. An evidence assessment gate checks confidence before a reply is ever drafted or auto-published.",
  },
  {
    q: "Can I attach my own PDFs or notes to a specific video?",
    a: "Yes. On the Comments page, select any video and click Upload PDF / TXT. The file is extracted, chunked, and embedded into pgvector immediately so future replies search both the transcript and your document.",
  },
  {
    q: "Does it auto-reply to every single comment?",
    a: "No — you control the confidence threshold and toggle auto-reply on or off right in Settings. Spam and prompt injections are blocked automatically, and complaints, disagreements, and business inquiries always wait for your approval.",
  },
  {
    q: "What happens if 50 viewers ask the exact same question?",
    a: "Per-video semantic caching in Redis reuses verified answers when a new question closely matches a cached one (configurable similarity threshold and TTL). When you upload or delete a document, that video's cache clears automatically.",
  },
  {
    q: "Is my Google password ever stored?",
    a: "Never. CommentFlow connects via Google OAuth 2.0 and encrypts access and refresh tokens at rest in PostgreSQL.",
  },
  {
    q: "Can I see and reply to viewer replies inside a thread?",
    a: "Yes. Click View YouTube replies on any comment to load the full thread live from YouTube, see your own Creator replies, and draft or publish grounded @mention replies to individual thread comments.",
  },
];

export function LandingFAQs() {
  const [active, setActive] = useState<number | null>(0);

  return (
    <section
      id="faq"
      className="w-full border-t border-zinc-200 bg-white px-6 py-24 transition-colors duration-150 dark:border-zinc-900 dark:bg-[#0c0c0e] sm:px-10 lg:px-16"
    >
      <div className="mx-auto grid max-w-7xl grid-cols-1 items-start gap-12 lg:grid-cols-12 lg:gap-16">
        <div className="lg:sticky lg:top-28 lg:col-span-5">
          <h2 className="text-4xl font-semibold leading-tight tracking-tight text-zinc-950 dark:text-white sm:text-5xl">
            Questions, answered
          </h2>
          <p className="mt-4 max-w-md text-base leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-lg">
            What creators ask before connecting their YouTube channel to
            CommentFlow.
          </p>
        </div>

        <div className="divide-y divide-zinc-200 border-b border-t border-zinc-200 dark:divide-zinc-800/80 dark:border-zinc-800/80 lg:col-span-7">
          {faqs.map((faq, i) => {
            const isOpen = active === i;
            return (
              <div key={faq.q} className="py-5 sm:py-6">
                <button
                  type="button"
                  onClick={() => setActive(isOpen ? null : i)}
                  aria-expanded={isOpen}
                  className="group flex w-full cursor-pointer items-center justify-between gap-4 text-left"
                >
                  <span className="text-base font-medium text-zinc-900 transition-colors group-hover:text-zinc-600 dark:text-white dark:group-hover:text-zinc-200 sm:text-lg">
                    {faq.q}
                  </span>
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-zinc-200 bg-zinc-100 text-zinc-600 transition-all group-hover:border-zinc-400 group-hover:text-zinc-950 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-400 dark:group-hover:border-zinc-700 dark:group-hover:text-white">
                    {isOpen ? <X size={14} /> : <Plus size={14} />}
                  </div>
                </button>
                {isOpen && (
                  <p className="max-w-2xl pb-1 pt-3 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-base">
                    {faq.a}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
