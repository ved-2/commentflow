import { LandingNavbar } from "@/components/landing/landing-navbar";
import { LandingHero } from "@/components/landing/landing-hero";
import { LandingFeatures } from "@/components/landing/landing-features";
import { LandingHowItWorks } from "@/components/landing/landing-how-it-works";
import { LandingExamples } from "@/components/landing/landing-examples";
import { LandingReviews } from "@/components/landing/landing-reviews";
import { LandingFAQs } from "@/components/landing/landing-faqs";
import { LandingCTA } from "@/components/landing/landing-cta";
import { LandingFooter } from "@/components/landing/landing-footer";

export default function Home() {
  return (
    <div className="min-h-screen w-full overflow-x-hidden bg-white font-sans text-zinc-900 transition-colors duration-150 selection:bg-zinc-200 selection:text-zinc-900 dark:bg-[#0c0c0e] dark:text-white dark:selection:bg-zinc-800 dark:selection:text-zinc-100">
      <LandingNavbar />

      <main className="w-full">
        <LandingHero />
        <LandingFeatures />
        <LandingHowItWorks />
        <LandingExamples />
        <LandingReviews />
        <LandingFAQs />
        <LandingCTA />
      </main>

      <LandingFooter />
    </div>
  );
}
