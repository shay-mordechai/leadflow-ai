// frontend/app/layout.tsx
import type { Metadata } from "next";
// UX Upgrade: Swapped 'Inter' for 'Heebo' - the gold standard for modern Hebrew SaaS UI
import { Heebo } from 'next/font/google';
import ToastProvider from '@/components/ToastProvider';
import PostHogProvider from '@/components/PostHogProvider'; // NEW: Analytics
import SupportWidget from '@/components/SupportWidget'; // NEW: Floating WhatsApp Bot
import { GracePeriodBanner } from '@/components/GracePeriodBanner'; // NEW: Billing Alert Banner
import "./globals.css";

// Configure Heebo for Hebrew and Latin, with 'swap' for instant loading
const heebo = Heebo({ 
  subsets: ['hebrew', 'latin'],
  display: 'swap',
  weight: ['300', '400', '500', '700', '900'] 
});

// Global SEO Metadata - Enhanced for Social Sharing (OpenGraph/Twitter)
export const metadata: Metadata = {
  metadataBase: new URL('https://my-leads.app'),
  alternates: {
    canonical: 'https://my-leads.app',
  },
  title: "MyLeads AI | מענה עסקי אוטומטי ללידים בוואטסאפ",
  description:
    "קליטת לידים אוטומטית מפייסבוק, אינסטגרם ודפי נחיתה ומענה עסקי טבעי בוואטסאפ תוך שניות — עם מספר עסקי נפרד, מאגר ידע אישי ושליטה מלאה.",
  keywords: ["AI", "מכירות", "וואטסאפ עסקי", "אוטומציה לעסקים", "ניהול לידים", "MyLeads AI"],
  openGraph: {
    title: "MyLeads AI | מענה עסקי אוטומטי ללידים בוואטסאפ",
    description:
      "קליטת לידים אוטומטית מפייסבוק, אינסטגרם ודפי נחיתה ומענה עסקי טבעי בוואטסאפ תוך שניות — עם מספר עסקי נפרד, מאגר ידע אישי ושליטה מלאה.",
    url: 'https://my-leads.app',
    siteName: 'MyLeads AI',
    locale: 'he_IL',
    type: 'website',
    images: [
      {
        url: '/og-preview.png',
        width: 1200,
        height: 630,
        alt: 'MyLeads AI — מענה עסקי אוטומטי ללידים בוואטסאפ',
      },
    ],
  },
  twitter: {
    card: 'summary_large_image',
    title: "MyLeads AI | מענה עסקי אוטומטי ללידים בוואטסאפ",
    description:
      "קליטת לידים אוטומטית מפייסבוק, אינסטגרם ודפי נחיתה ומענה עסקי טבעי בוואטסאפ תוך שניות — עם מספר עסקי נפרד, מאגר ידע אישי ושליטה מלאה.",
    images: ['/og-preview.png'],
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="he" dir="rtl">
      {/* Apply the new sharp font globally */}
      <body className={heebo.className}>
        {/* Wrap the app with Analytics to track views and user journeys */}
        <PostHogProvider>
            
          {/* Billing Grace Period Global Banner */}
          <GracePeriodBanner />

          {/* Setting up site-wide pop-up bubbles correctly */}
          <ToastProvider />
          
          {/* Global Support Bot Button */}
          <SupportWidget />
          
          {children}
          
        </PostHogProvider>
      </body>
    </html>
  );
}
