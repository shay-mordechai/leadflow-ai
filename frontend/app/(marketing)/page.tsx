// frontend/app/(marketing)/page.tsx
import { Metadata } from 'next';
import Hero from '@/components/marketing/Hero';
import Features from '@/components/marketing/Features';
import UseCaseExamples from '@/components/marketing/UseCaseExamples';
import Pricing from '@/components/marketing/Pricing';

export const metadata: Metadata = {
  title: 'MyLeads AI | מענה עסקי אוטומטי ללידים בוואטסאפ',
  description:
    'קליטת לידים אוטומטית מפייסבוק, אינסטגרם ודפי נחיתה ומענה עסקי טבעי בוואטסאפ תוך שניות — עם מספר נפרד ושליטה מלאה.',
};

export default function LandingPage() {
  return (
    <div className="flex flex-col bg-[#050B14] font-sans" dir="rtl">
      <Hero />
      <Features />
      <UseCaseExamples />
      <Pricing />
    </div>
  );
}
