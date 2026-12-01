// frontend/components/marketing/Footer.tsx
import Link from 'next/link';

export default function Footer() {
  return (
    <footer
      dir="rtl"
      className="border-t border-white/[0.08] bg-[#050B14] py-12 text-slate-400"
    >
      <div className="max-w-6xl mx-auto px-6 flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="flex items-center gap-3">
          <img
            src="/logo-1024.jpg"
            alt="MyLeads AI Logo"
            className="w-8 h-8 rounded-lg object-cover ring-1 ring-emerald-400/25"
          />
          <div>
            <p className="text-sm font-bold text-white leading-tight">MyLeads AI</p>
            <p className="text-xs text-slate-500">
              &copy; {new Date().getFullYear()} כל הזכויות שמורות.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-6 text-xs font-medium flex-wrap justify-center">
          <Link href="/terms" className="hover:text-white transition-colors">
            תנאי שימוש
          </Link>
          <Link href="/privacy" className="hover:text-white transition-colors">
            מדיניות פרטיות
          </Link>
          <Link href="/accessibility" className="hover:text-white transition-colors">
            הצהרת נגישות
          </Link>
          <Link
            href="/partners/register"
            className="text-emerald-400 hover:text-emerald-300 font-semibold transition-colors"
          >
            תוכנית שותפים (סוכנויות)
          </Link>
        </div>
      </div>
    </footer>
  );
}
